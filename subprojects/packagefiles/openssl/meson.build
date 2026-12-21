project(
  'openssl',
  'c',
  version: '3.5.10',
  license: 'Apache-2.0',
  meson_version: '>=1.11.0',
  default_options: ['warning_level=1'],
)

compiler = meson.get_compiler('c')

dependencies = [
  # TODO: Make this optionally added once we have threading configurable via options
  dependency('threads'),
]
defines = [
  # Compile out hardware engines. Most are stubs that dynamically load
  # the real driver but that poses a security liability when an attacker
  # is able to create a malicious DLL in one of the default search paths.
  'OPENSSL_NO_HW',
]
c_args = []

is_bsd = host_machine.system() in ['dragonfly', 'freebsd', 'netbsd', 'openbsd']
is_darwin = host_machine.system() == 'darwin'
is_linux = host_machine.system() in ['linux', 'android']
is_sunos = host_machine.system() == 'sunos'
is_windows = host_machine.system() == 'windows'

is_x86 = host_machine.cpu_family() == 'x86'
is_x86_64 = host_machine.cpu_family() == 'x86_64'
is_aarch64 = host_machine.cpu_family() == 'aarch64'
is_mips64 = host_machine.cpu_family() == 'mips64'
is_s390x = host_machine.cpu_family() == 's390x'
is_arm = host_machine.cpu_family() == 'arm'
is_ppc64 = host_machine.cpu_family() == 'ppc64'
is_riskv64 = host_machine.cpu_family() == 'riscv64'
is_loongarch64 = host_machine.cpu_family() == 'loongarch64'

asm_opt = get_option('asm')
if asm_opt.disabled()
  asm = 'no-asm'
else
  asm = 'asm'
endif
arch_subdir = ''

if is_bsd
  if is_x86
    arch_subdir = 'BSD-x86'
  elif is_x86_64
    arch_subdir = 'BSD-x86_64'
  else
    asm = 'no-asm'
  endif
elif is_darwin
  if is_x86
    arch_subdir = 'darwin-i386-cc'
  elif is_aarch64
    arch_subdir = 'darwin64-arm64-cc'
  elif is_x86_64
    arch_subdir = 'darwin64-x86_64-cc'
  else
    asm = 'no-asm'
  endif
elif is_linux
  if is_aarch64
    arch_subdir = 'linux-aarch64'
  elif is_arm
    arch_subdir = 'linux-armv4'
  elif is_ppc64
    arch_subdir = 'linux-ppc64le'
  elif is_x86_64
    arch_subdir = 'linux-x86_64'
  elif is_x86
    arch_subdir = 'linux-x86-latomic'
  elif is_loongarch64
    arch_subdir = 'linux64-loongarch64'
  elif is_mips64
    arch_subdir = 'linux64-mips64'
  elif is_riskv64
    arch_subdir = 'linux64-riscv64'
  elif is_s390x
    arch_subdir = 'linux64-s390x'
  else
    asm = 'no-asm'
  endif
elif is_sunos
  if is_x86
    arch_subdir = 'solaris-x86-gcc'
  elif is_x86_64
    arch_subdir = 'solaris64-x86_64-gcc'
  else
    asm = 'no-asm'
  endif
elif is_windows
  if is_x86 or is_x86_64
    arch_subdir = is_x86 ? 'VC-WIN32' : 'VC-WIN64A'
    if not add_languages(
      'nasm',
      native: false,
      required: asm_opt,
    )
      asm = 'no-asm'
    endif
  elif is_aarch64
    arch_subdir = 'VC-WIN64-ARM'
    asm = 'no-asm'
  else
    asm = 'no-asm'
  endif
else
  asm = 'no-asm'
endif

# do we have a pre-generated sub directory for the CPU/OS combination
if arch_subdir == ''
  error(
    'Unsupported CPU/OS combo: ' + host_machine.cpu_family() + ' / ' + host_machine.system(),
  )
endif

# do we have assembler support, if requested
if asm_opt.enabled() and asm == 'no-asm'
  error(
    'Assembler unsupported on CPU/OS combo: ' + host_machine.cpu_family() + ' / ' + host_machine.system(),
  )
endif

# The x86_64 `asm` configs contain AVX-IFMA instructions, which require
# binutils >= 2.40 or LLVM >= 16 to assemble. With an older assembler use the
# `asm_avx2` configs, which OpenSSL generates without the AVX-512 and AVX-IFMA
# code paths.
# Windows assembler code is not processed by the compiler!
if asm == 'asm' and is_x86_64 and not is_windows and not compiler.compiles(
  'void f(void) { __asm__("{vex} vpmadd52luq 0(%rsi), %ymm1, %ymm3"); }',
  name: 'assembler supports AVX-IFMA',
)
  asm = 'asm_avx2'
endif

summary(
  {
    'OS': host_machine.system(),
    'CPU family': host_machine.cpu_family(),
    'architecture': arch_subdir,
    'assembler': asm,
  },
)

if asm == 'no-asm'
  c_args += ['-DOPENSSL_NO_ASM']
endif

# Make sure to generate configs in case they are not already
configuration_directory = 'generated-config' / 'archs' / arch_subdir / asm
fs = import('fs')
if not fs.is_file(configuration_directory / 'meson.build')
  perl_program = find_program(
    'perl',
    native: true,
  )
  if run_command(
    perl_program,
    '-MJSON::PP',
    '-e',
    '1',
    check: false,
  ).returncode() != 0
    error(
      'The OpenSSL generator requires the Perl module JSON::PP (included with Perl 5.14 and newer).',
    )
  endif
  if is_windows
    make_program = find_program(
      'nmake',
      'jom',
      native: true,
    )
  else
    make_program = find_program(
      'make',
      native: true,
    )
  endif
  message(
    'Generating OpenSSL configuration for ' + arch_subdir + ' with ' + asm + ' ...',
  )
  run_command(
    'generator.py',
    '--outdir',
    meson.current_source_dir(),
    '--arch',
    arch_subdir,
    '--asm',
    asm,
    '--make',
    make_program.full_path(),
    '--perl',
    perl_program.full_path(),
    check: true,
    console: true,
  )
  summary('generated configuration', configuration_directory)
else
  summary('pre-generated configuration', configuration_directory)
endif

subdir(configuration_directory)

soversion = meson.project_version().split('.')[0] + openssl_soversion_suffix

# Build options specific to OS, engines are disabled on purpose for the same reasons as `OPENSSL_NO_HW` above
if is_windows
  defines += [
    ## default of Win. See INSTALL in openssl repo.
    'OPENSSLDIR="C:\\Program Files\\Common Files\\SSL"',
    'ENGINESDIR="NUL"',
    'MODULESDIR="NUL"',
    'OPENSSL_SYS_WIN32',
    'WIN32_LEAN_AND_MEAN',
    'L_ENDIAN',
    '_CRT_SECURE_NO_DEPRECATE',
    'UNICODE',
    '_UNICODE',
  ]
  if compiler.get_argument_syntax() == 'msvc'
    c_args += ['-wd4090', '-Gs0', '-GF', '-Gy', '-nologo']
  endif
elif is_darwin
  defines += [
    'OPENSSLDIR="/System/Library/OpenSSL/"',
    'ENGINESDIR="/dev/null"',
    'MODULESDIR="/dev/null"',
  ]
  c_args += ['-Wno-missing-field-initializers']
elif is_sunos
  defines += [
    'OPENSSLDIR="/etc/ssl"',
    'ENGINESDIR="/dev/null"',
    'MODULESDIR="/dev/null"',
    '__EXTENSIONS__',
  ]
else
  # Linux and others
  defines += [
    'OPENSSLDIR="/etc/ssl"',
    'ENGINESDIR="/dev/null"',
    'MODULESDIR="/dev/null"',
  ]
  c_args += ['-Wno-missing-field-initializers']
  if compiler.get_id() != 'clang'
    c_args += ['-Wno-old-style-declaration']
  endif
endif

foreach library : openssl_libraries
  dependencies += [
    compiler.find_library(library),
  ]
endforeach

# We may need to add some defines for static builds
if get_option('default_library') == 'static'
  defines += [
    'OSSL_CRYPTO_DSO_CONF_H',
    'DSO_NONE',
    'DSO_EXTENSION=".so"',
    'OPENSSL_NO_DSO',
  ]
endif

foreach define : defines
  c_args += ['-D' + define]
endforeach

libcrypto_link_depends = []
libssl_link_depends = []
openssl_link_depends = []
libcrypto_kwargs = {}
libssl_kwargs = {}
if is_windows
  # handle assembler files that need preprocessing by the compiler
  asm_for_preprocessing_sources = []
  other_sources = []
  foreach source : libcrypto_sources
    if source.endswith('.S')
      asm_for_preprocessing_sources += source
    else
      other_sources += source
    endif
  endforeach
  if asm_for_preprocessing_sources.length() > 0
    preprocessing_c_args = ['-D__ASSEMBLER__']
    if compiler.get_argument_syntax() == 'msvc'
      preprocessing_c_args += '/TC'
    endif
    libcrypto_sources = other_sources + compiler.preprocess(
      asm_for_preprocessing_sources,
      output: '@BASENAME@.asm',
      compile_args: c_args + libcrypto_c_args + preprocessing_c_args,
      include_directories: libcrypto_includes,
    )
  endif

  # handle Windows symbol and versioning files
  windows = import('windows')
  libcrypto_sources += windows.compile_resources(libcrypto_winres)
  libcrypto_kwargs += {
    'vs_module_defs': libcrypto_vs_module_defs,
  }
  libcrypto_link_depends += [
    libcrypto_winres,
    libcrypto_vs_module_defs,
  ]
  libssl_sources += windows.compile_resources(libssl_winres)
  libssl_kwargs += {
    'vs_module_defs': libssl_vs_module_defs,
  }
  libssl_link_depends += [
    libssl_winres,
    libssl_vs_module_defs,
  ]
  openssl_sources += windows.compile_resources(openssl_winres)
  openssl_link_depends += openssl_winres
else
  # add version scripts if set and supported
  if libcrypto_ld_script != ''
    libcrypto_link_args += compiler.get_supported_link_arguments(
      '-Wl,--version-script,@0@'.format(
        meson.current_source_dir() / libcrypto_ld_script,
      ),
    )
    libcrypto_link_depends += libcrypto_ld_script
  endif
  if libssl_ld_script != ''
    libssl_link_args += compiler.get_supported_link_arguments(
      '-Wl,--version-script,@0@'.format(
        meson.current_source_dir() / libssl_ld_script,
      ),
    )
    libssl_link_depends += libssl_ld_script
  endif
endif

public_include_directories = [
  'include',
  'generated-config' / 'archs' / arch_subdir / asm,
]

libcrypto_lib = library(
  'crypto',
  dependencies: dependencies,
  sources: libcrypto_sources,
  include_directories: libcrypto_includes,
  c_args: [c_args, libcrypto_c_args],
  link_args: libcrypto_link_args,
  link_depends: libcrypto_link_depends,
  kwargs: libcrypto_kwargs,
  soversion: soversion,
  name_prefix: 'lib',
  install: true,
)

libcrypto_dep = declare_dependency(
  include_directories: public_include_directories,
  dependencies: dependencies,
  link_with: libcrypto_lib,
)
meson.override_dependency('libcrypto', libcrypto_dep)

libssl_lib = library(
  'ssl',
  dependencies: dependencies + [libcrypto_dep],
  sources: libssl_sources,
  include_directories: libssl_includes,
  c_args: [c_args, libssl_c_args],
  link_args: libssl_link_args,
  link_depends: libssl_link_depends,
  kwargs: libssl_kwargs,
  soversion: soversion,
  name_prefix: 'lib',
  install: true,
)

libssl_dep = declare_dependency(
  include_directories: public_include_directories,
  dependencies: dependencies + [libcrypto_dep],
  link_with: libssl_lib,
)
meson.override_dependency('libssl', libssl_dep)

openssl_dep = declare_dependency(
  dependencies: [libcrypto_dep, libssl_dep],
)
meson.override_dependency('openssl', openssl_dep)

cli_opt = get_option('build_cli')
openssl_cli = executable(
  'openssl',
  build_by_default: cli_opt,
  dependencies: dependencies + [openssl_dep],
  sources: openssl_sources,
  include_directories: openssl_includes,
  link_depends: openssl_link_depends,
  c_args: [c_args, openssl_c_args],
  install: cli_opt,
)
