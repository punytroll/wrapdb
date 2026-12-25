#!/usr/bin/env python3

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess

ASSEMBLY_ONLY = ('asm',)
WITHOUT_ASSEMBLY = ('no-asm',)
WITH_ASSEMBLY = ('asm', 'no-asm')
WITH_AVX2_FALLBACK = ('asm', 'asm_avx2', 'no-asm')

ARCHITECTURES = {
    'BSD-x86': WITH_ASSEMBLY,
    'BSD-x86_64': WITH_AVX2_FALLBACK,
    'darwin-i386-cc': WITH_ASSEMBLY,
    'darwin64-arm64-cc': WITH_ASSEMBLY,
    'darwin64-x86_64-cc': WITH_AVX2_FALLBACK,
    'linux-aarch64': WITH_ASSEMBLY,
    'linux-armv4': WITH_ASSEMBLY,
    'linux-ppc64le': WITH_ASSEMBLY,
    'linux-x86-latomic': WITH_ASSEMBLY,
    'linux-x86_64': WITH_AVX2_FALLBACK,
    'linux64-s390x': WITH_ASSEMBLY,
    'linux64-loongarch64': WITH_ASSEMBLY,
    'linux64-mips64': WITH_ASSEMBLY,
    'linux64-riscv64': WITH_ASSEMBLY,
    'solaris-x86-gcc': WITH_ASSEMBLY,
    'solaris64-x86_64-gcc': WITH_AVX2_FALLBACK,
    'VC-WIN32': WITH_ASSEMBLY,
    'VC-WIN64-ARM': WITHOUT_ASSEMBLY,
    'VC-WIN64-CLANGASM-ARM': ASSEMBLY_ONLY,
    'VC-WIN64A': WITH_AVX2_FALLBACK,
}

PREGENERATED_ROOT = 'pregenerated-config'

COPTS = ['no-afalgeng', 'no-comp', 'no-module', 'no-uplink']

def gen_arch(output_directory, arch, asm, make_program_path, perl_program_path):
    # Windows arch is special in some ways
    is_win = arch.startswith('VC-WIN')

    generator_environment = os.environ.copy()
    # Configure writes the currently running perl (the one we found with meson and passed here) into the Makefiles, but only if PERL is not set.
    generator_environment.pop('PERL', None)
    # reproducible builds: OpenSSL's release tarball timestamps VERSION.dat with the release commit
    generator_environment.setdefault('SOURCE_DATE_EPOCH', str(int(Path('VERSION.dat').stat().st_mtime)))
    # Configure OpenSSL for this arch
    configure_command = [perl_program_path, 'Configure'] + COPTS + [arch]
    if asm == 'no-asm':
        configure_command.append(asm)
    elif asm == 'asm_avx2':
        if is_win:
            stubs_directory = Path(__file__).resolve().parent / 'avx2_stubs'
            generator_environment['PATH'] = str(stubs_directory) + os.pathsep + generator_environment['PATH']
        else:
            # OpenSSL records CC verbatim in crypto/buildinf.h and in Makefile for its perlasm scripts
            generator_environment['CC'] = 'python3 avx2_stubs/compiler.py'
    subprocess.check_call(configure_command, env=generator_environment)

    # Convert configdata.pm to json, then load it in python
    def configdata(varname):
        code = f'print encode_json(\\%{varname});'
        stdout = subprocess.check_output([perl_program_path, '-MJSON::PP', '-I.', '-Mconfigdata', '-e', code])
        return json.loads(stdout)
    unified_info = configdata('unified_info')
    target = configdata('target')
    config = configdata('config')

    configuration_output_directory = output_directory / 'archs' / arch / asm

    def _copy(filename):
        destination = Path(configuration_output_directory, filename)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(filename, destination)

    # the set of generated files to avoid generating the same file for multiple targets
    generated_files = set()

    def _generate(filename):
        if filename in generated_files:
            return
        subprocess.check_call([make_program_path, filename], env=generator_environment)
        generated_files.add(filename)
        _copy(filename)

    # generate common dependencies
    for filename in unified_info['depends']['']:
        # skip OpenSSL's CMake, pkg-config and test configuration files
        if filename.endswith(('.cmake', '.pc', '.cnf')):
            continue
        if filename in unified_info['generate']:
            _generate(filename)

    # copy files generated during configuration
    for filename, attributes in unified_info['attributes']['generate'].items():
        if 'skip' in attributes:
            _copy(filename)

    def quote_meson_string(value):
        return repr(value)

    def source_tree_path(path):
        if is_win:
            path = Path(path).as_posix()
        return quote_meson_string(path)

    def configuration_path(path):
        return f'configuration_directory / {source_tree_path(path)}'

    class Target:
        def __init__(self, name):
            self.name = name
            self.includes = []
            defines = unified_info['defines'].get(name, []) + target['defines']
            self.cargs = [
                quote_meson_string(f'-D{define}')
                for define in defines
            ]
            self.link_args = []
            if name in ('libcrypto', 'libssl'):
                self.cargs += [
                    quote_meson_string(flag)
                    for flag in (target.get('lib_cppflags') or '').split()
                ]
                for source in (target, config):
                    self.cargs += [
                        quote_meson_string(f'-D{lib_define}')
                        for lib_define in source.get('lib_defines') or []
                    ]
                self.link_args = [
                    quote_meson_string(flag)
                    for flag in (target.get('shared_ldflag') or '').split()
                    if flag in ('-Wl,-Bsymbolic', '-Wl,-znodelete')
                ]
            self.sources = set()
            self.winres = set()
            self.windef = "''"
            self.ld_script = "''"
            self._add_sources(name, set())

        # Recursively collect all source files. It does not build intermediary
        # static libraries.
        def _add_sources(self, target, visited):
            if target in visited:
                return
            visited.add(target)

            # Only collect sources belonging to the library currently being processed.
            if '.' not in target and target != self.name:
                return

            for directory in unified_info['includes'].get(target, []):
                if directory not in self.includes:
                    self.includes.append(directory)

            if target in unified_info['generate']:
                # On Windows configdata.pm seems to be using unix filenames
                # which don't match nmake target name.
                # Only rewrite real lower case 's' assembler files to asm.
                # Upper case 'S' assembler files need preprocessing by the C compiler,
                # and are passed to meson as is. Meson does the preprocessing.
                if is_win and target.endswith('.s'):
                    target = target[:-2] + '.asm'
                if is_win and target.lower().endswith('.ld'):
                    target = target[:-3] + '.def'
                _generate(target)
                self._add_target(target, configuration_path)
                return

            for d in unified_info['depends'].get(target, []):
                self._add_sources(d, visited)

            sources = (
                unified_info['sources'].get(target, [])
                + unified_info['shared_sources'].get(target, [])
            )
            if sources:
                for src in sources:
                    self._add_sources(src, visited)
            else:
                self._add_target(target, source_tree_path)

        def _add_target(self, filename, format_path):
            if filename.endswith(('.c', '.s', '.S', '.asm')):
                self.sources.add(format_path(filename))
            elif filename.endswith(('.rc', '.res')):
                self.winres.add(format_path(filename))
            elif filename.endswith('.ld'):
                self.ld_script = format_path(filename)
            elif filename.endswith('.def'):
                self.windef = format_path(filename)
            elif filename.endswith('.h'):
                pass
            else:
                raise Exception('Unexpected target type: ' + filename)

    libraries = []
    for lib in target.get('ex_libs', '').split():
        # threading is handled by meson's dependency('threads')
        if not lib or lib == '-pthread':
            continue
        if lib.startswith('-l'):
            lib = lib[2:]
        if lib.endswith('.lib'):
            lib = lib[:-4]
        libraries.append(quote_meson_string(lib))

    soversion_suffix = ''
    if is_win:
        soversion_suffix = (target.get('multilib') or '') + (target.get('shlib_variant') or '')

    def write_list(f, name, expressions):
        f.write(f'{name} = [\n')
        for expression in expressions:
            f.write(f'  {expression},\n')
        f.write(']\n')

    # take the target name of the openssl cli from the OpenSSL build info, no matter what filesystem separator are used
    openssl_cli_target = next((name for name in unified_info['programs'] if name.replace('\\', '/') == 'apps/openssl'), None)
    if openssl_cli_target is None:
        raise SystemExit('OpenSSL CLI target not found in configuration.')

    configuration_output_directory.mkdir(parents=True, exist_ok=True)
    meson_build_file = configuration_output_directory / 'meson.build'
    temporary_meson_build_file = configuration_output_directory / 'meson.build.tmp'
    with temporary_meson_build_file.open('w', encoding='utf-8') as f:
        write_list(f, 'openssl_libraries', libraries)
        f.write(f'openssl_soversion_suffix = {soversion_suffix!r}\n')
        for openssl_target, meson_target in [
            ('libcrypto', 'libcrypto'),
            ('libssl', 'libssl'),
            (openssl_cli_target, 'openssl')
        ]:
            t = Target(openssl_target)
            includes = []
            for directory in t.includes:
                includes.append(source_tree_path(directory))
                if (configuration_output_directory / directory).exists():
                    includes.append(configuration_path(directory))
            includes.append(configuration_path('crypto'))
            includes.append(configuration_path('apps'))

            write_list(f, f'{meson_target}_sources', sorted(t.sources))
            write_list(f, f'{meson_target}_includes', includes)
            write_list(f, f'{meson_target}_c_args', t.cargs)
            write_list(f, f'{meson_target}_winres', sorted(t.winres))
            write_list(f, f'{meson_target}_link_args', t.link_args)
            f.write(f'{meson_target}_ld_script = {t.ld_script}\n')
            f.write(f'{meson_target}_vs_module_defs = {t.windef}\n')

    # cleanup and finalisation
    subprocess.check_call([make_program_path, 'distclean'])
    temporary_meson_build_file.replace(meson_build_file)

def executable(path: str) -> str:
    executable_path = shutil.which(path)
    if executable_path is None:
        raise argparse.ArgumentTypeError(f"'{path}' does not exist or is not executable.")
    return executable_path

def run():
    runs_on_win = os.name == 'nt'
    parser = argparse.ArgumentParser(description='OpenSSL arch generator.')
    parser.add_argument('--outdir', default=Path.cwd(), type=Path)
    parser.add_argument('--configuration-root', default=PREGENERATED_ROOT, help='Configuration directory under --outdir.')
    parser.add_argument('--arch', choices=ARCHITECTURES)
    parser.add_argument('--asm', choices=('asm', 'asm_avx2', 'no-asm'))
    parser.add_argument('--make', default='nmake' if runs_on_win else 'make', type=executable)
    parser.add_argument('--perl', default='perl', type=executable)
    args = parser.parse_args()

    # Generate for all architectures with all assembler profiles, unless specific arch/asm is specified.
    # Windows is special, because it must only be generated, if we are actually running on Windows.
    if args.arch is not None:
        gen_archs = [args.arch]
    else:
        gen_archs = [
            arch for arch in ARCHITECTURES
            if arch.startswith('VC-WIN') == runs_on_win
        ]

    if args.arch is not None and args.asm is not None:
        if args.asm not in ARCHITECTURES[args.arch]:
            parser.error(f'ASM {args.asm} not supported for arch {args.arch}.')

    for arch in gen_archs:
        for asm in ARCHITECTURES[arch]:
            if args.asm is not None and asm != args.asm:
                continue
            gen_arch(args.outdir.resolve() / args.configuration_root, arch, asm, args.make, args.perl)

    return 0

if __name__ == '__main__':
    try:
        raise SystemExit(run())
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.returncode)
