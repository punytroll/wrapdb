#!/usr/bin/env python3

"""Generate OpenSSL build configurations for Meson.

This generator uses OpenSSL's native Configure script to generate
configdata.pm, containing source lists, include directories, compiler
arguments and linker arguments required to build OpenSSL. This build
information is extracted and written to a meson.build file.

The generator also uses OpenSSL's build system to generate all
required headers, C and assembly sources, linker scripts and Windows
module definitions. This can be used to build OpenSSL using meson
without requiring Perl and Make/NMake.

There are two variants of using the generator:
- with --profile: Generate a single configuration in a given output
  directory. Meson uses this mode when no pregenerated configuration
  has been found or pregenerated configuration have been disabled.

- without --profile: Generate all supported configurations for the
  current operating system family in a given output directory.
  Windows configurations can only be generated on Windows, all others
  on any Unix. This mode is used during WrapDB release preparation.
"""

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
LOCAL_ROOT = 'local-config'

COPTS = ['no-afalgeng', 'no-comp', 'no-module', 'no-uplink']

def generate_profile_configuration(configuration_output_directory, profile, make_program_path, perl_program_path):
    configuration_output_directory.mkdir(parents=True, exist_ok=True)

    architecture, assembler_mode = profile.split('/')
    # Windows is special in some ways
    is_win = architecture.startswith('VC-WIN')

    generator_environment = os.environ.copy()
    # Configure writes the currently running perl (the one we found with meson and passed here) into the Makefiles, but only if PERL is not set.
    generator_environment.pop('PERL', None)
    # reproducible builds: OpenSSL's release tarball timestamps VERSION.dat with the release commit
    generator_environment.setdefault('SOURCE_DATE_EPOCH', str(int(Path('VERSION.dat').stat().st_mtime)))
    # configure OpenSSL
    configure_command = [perl_program_path, 'Configure'] + COPTS + [architecture]
    if assembler_mode == 'no-asm':
        configure_command.append(assembler_mode)
    elif assembler_mode == 'asm_avx2':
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
    unified_info_section = configdata('unified_info')
    target_section = configdata('target')
    config_section = configdata('config')

    def quote(value):
        return f'\'{value}\''

    def to_posix_path(path):
        return Path(path).as_posix()

    def source_tree_path(path):
        return quote(to_posix_path(path))

    def configuration_path(path):
        return f'configuration_directory / {quote(to_posix_path(path))}'

    class Target:
        def __init__(self, name):
            self.name = name
            self._includes = []
            defines = unified_info_section['defines'].get(name, []) + target_section['defines']
            self.cargs = [quote(f'-D{define}') for define in defines]
            self.link_args = []
            if name in ('libcrypto', 'libssl'):
                self.cargs += [quote(flag) for flag in (target_section.get('lib_cppflags') or '').split()]
                for section in (target_section, config_section):
                    self.cargs += [quote(f'-D{lib_define}') for lib_define in section.get('lib_defines') or []]
                self.link_args = [
                    quote(flag)
                    for flag in (target_section.get('shared_ldflag') or '').split()
                    if flag in ('-Wl,-Bsymbolic', '-Wl,-znodelete')
                ]
            self.sources = set()
            self.files_to_generate = set()
            self.winres = set()
            self.windef = "''"
            self.ld_script = "''"
            self._add_sources(name, set())

        @property
        def include_directories(self):
            result = []
            for directory in self._includes:
                result.append(source_tree_path(directory))
                if (configuration_output_directory / directory).exists():
                    result.append(configuration_path(directory))
            result.append(configuration_path('crypto'))
            result.append(configuration_path('apps'))
            return result

        # Recursively collect all source files. It does not build intermediary
        # static libraries.
        def _add_sources(self, target, visited):
            if target in visited:
                return
            visited.add(target)

            # Only collect sources belonging to the library currently being processed.
            if '.' not in target and target != self.name:
                return

            for directory in unified_info_section['includes'].get(target, []):
                if directory not in self._includes:
                    self._includes.append(directory)

            if target in unified_info_section['generate']:
                # On Windows configdata.pm seems to be using unix filenames
                # which don't match nmake target name.
                # Only rewrite real lower case 's' assembler files to asm.
                # Upper case 'S' assembler files need preprocessing by the C compiler,
                # and are passed to meson as is. Meson does the preprocessing.
                if is_win and target.endswith('.s'):
                    target = target[:-2] + '.asm'
                if is_win and target.lower().endswith('.ld'):
                    target = target[:-3] + '.def'
                self.files_to_generate.add(target)
                self._add_target(target, configuration_path)
                return

            for d in unified_info_section['depends'].get(target, []):
                self._add_sources(d, visited)

            sources = (
                unified_info_section['sources'].get(target, [])
                + unified_info_section['shared_sources'].get(target, [])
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

    # take the target name of the openssl cli from the OpenSSL build info, no matter what filesystem separator are used
    openssl_cli_target = next((name for name in unified_info_section['programs'] if name.replace('\\', '/') == 'apps/openssl'), None)
    if openssl_cli_target is None:
        raise SystemExit('OpenSSL CLI target not found in configuration.')

    targets = {
        'libcrypto': Target('libcrypto'),
        'libssl': Target('libssl'),
        'openssl': Target(openssl_cli_target),
    }

    # Collect common generated dependencies.
    files_to_generate = set()
    for filename in unified_info_section['depends']['']:
        # skip OpenSSL's CMake, pkg-config and test configuration files
        if filename.endswith(('.cmake', '.pc', '.cnf')):
            continue
        if filename in unified_info_section['generate']:
            files_to_generate.add(filename)

    # Collect target-specific generated dependencies.
    for target in targets.values():
        files_to_generate.update(target.files_to_generate)

    def _copy(filename):
        destination = Path(configuration_output_directory, filename)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(filename, destination)

    # generate files through OpenSSL's make machinery and copy to output
    filenames = sorted(files_to_generate)
    subprocess.check_call([make_program_path, *filenames], env=generator_environment)
    for filename in filenames:
        _copy(filename)

    # copy additional files generated during configuration to output
    for filename, attributes in unified_info_section['attributes']['generate'].items():
        if 'skip' in attributes:
            _copy(filename)

    libraries = []
    for lib in target_section.get('ex_libs', '').split():
        # threading is handled by meson's dependency('threads')
        if not lib or lib == '-pthread':
            continue
        if lib.startswith('-l'):
            lib = lib[2:]
        if lib.endswith('.lib'):
            lib = lib[:-4]
        libraries.append(quote(lib))

    soversion_suffix = ''
    if is_win:
        soversion_suffix = (target_section.get('multilib') or '') + (target_section.get('shlib_variant') or '')

    def write_list(f, name, expressions):
        f.write(f'{name} = [\n')
        for expression in expressions:
            f.write(f'  {expression},\n')
        f.write(']\n')

    meson_build_file = configuration_output_directory / 'meson.build'
    with meson_build_file.open('w', encoding='utf-8') as f:
        write_list(f, 'openssl_libraries', libraries)
        f.write(f'openssl_soversion_suffix = {soversion_suffix!r}\n')
        for meson_target_name, target in targets.items():
            write_list(f, f'{meson_target_name}_sources', sorted(target.sources))
            write_list(f, f'{meson_target_name}_include_directories', target.include_directories)
            write_list(f, f'{meson_target_name}_c_args', target.cargs)
            write_list(f, f'{meson_target_name}_winres', sorted(target.winres))
            write_list(f, f'{meson_target_name}_link_args', target.link_args)
            f.write(f'{meson_target_name}_ld_script = {target.ld_script}\n')
            f.write(f'{meson_target_name}_vs_module_defs = {target.windef}\n')

    # cleanup OpenSSL source tree
    subprocess.check_call([make_program_path, 'distclean'])

def executable(path: str) -> str:
    executable_path = shutil.which(path)
    if executable_path is None:
        raise argparse.ArgumentTypeError(f"'{path}' does not exist or is not executable.")
    return executable_path

def run():
    runs_on_win = os.name == 'nt'
    profiles = [
        f'{architecture}/{assembler_mode}'
        for architecture, assembler_modes in ARCHITECTURES.items()
        for assembler_mode in assembler_modes
    ]
    parser = argparse.ArgumentParser(description='OpenSSL configuration generator.')
    parser.add_argument('--root-directory', default=Path.cwd(), type=Path)
    parser.add_argument('--profile', choices=profiles, metavar='ARCHITECTURE/ASSEMBLER_MODE', help=f'Generate one configuration profile in {LOCAL_ROOT}.')
    parser.add_argument('--make', default='nmake' if runs_on_win else 'make', type=executable)
    parser.add_argument('--perl', default='perl', type=executable)
    args = parser.parse_args()

    root_directory = args.root_directory.resolve()
    if args.profile is not None:
        configuration_directory = root_directory / LOCAL_ROOT
        # the generator owns local-config, so it is free to remove all files
        if configuration_directory.exists():
            shutil.rmtree(configuration_directory)
        generate_profile_configuration(configuration_directory, args.profile, args.make, args.perl)
        # write the profile identifier for meson to find
        (configuration_directory / 'profile').write_text(args.profile + '\n', encoding='utf-8')
    else:
        for profile in profiles:
            if profile.startswith('VC-WIN') != runs_on_win:
                continue
            generate_profile_configuration(root_directory / PREGENERATED_ROOT / 'archs' / profile, profile, args.make, args.perl)

    return 0

if __name__ == '__main__':
    try:
        raise SystemExit(run())
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.returncode)
