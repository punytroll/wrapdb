project(
  'openssl',
  'c',
  version: '3.5.10',
  license: 'Apache-2.0',
  meson_version: '>=0.64.0',
  default_options: ['warning_level=1'],
)

c_compiler = meson.get_compiler('c')

common_dependencies = [
  # all generated OpenSSL configurations have thread support enabled
  dependency('threads'),
]
common_defines = []
common_c_args = []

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
is_riscv64 = host_machine.cpu_family() == 'riscv64'
is_loongarch64 = host_machine.cpu_family() == 'loongarch64'

asm_opt = get_option('asm')
if asm_opt.disabled()
  assembler_mode = 'no-asm'
else
  assembler_mode = 'asm'
endif
architecture = ''

if is_bsd
  if is_x86
    architecture = 'BSD-x86'
  elif is_x86_64
    architecture = 'BSD-x86_64'
  endif
elif is_darwin
  if is_x86
    architecture = 'darwin-i386-cc'
  elif is_aarch64
    architecture = 'darwin64-arm64-cc'
  elif is_x86_64
    architecture = 'darwin64-x86_64-cc'
  endif
elif is_linux
  if is_aarch64
    architecture = 'linux-aarch64'
  elif is_arm
    architecture = 'linux-armv4'
  elif is_ppc64
    architecture = 'linux-ppc64le'
  elif is_x86_64
    architecture = 'linux-x86_64'
  elif is_x86
    architecture = 'linux-x86-latomic'
  elif is_loongarch64
    architecture = 'linux64-loongarch64'
  elif is_mips64
    architecture = 'linux64-mips64'
  elif is_riscv64
    architecture = 'linux64-riscv64'
  elif is_s390x
    architecture = 'linux64-s390x'
  endif
elif is_sunos
  if is_x86
    architecture = 'solaris-x86-gcc'
  elif is_x86_64
    architecture = 'solaris64-x86_64-gcc'
  endif
elif is_windows
  if is_x86 or is_x86_64
    architecture = is_x86 ? 'VC-WIN32' : 'VC-WIN64A'
    # Windows x86 assembly requires compiler.preprocess() with working compile_args support
    if is_x86 and meson.version().version_compare('<1.3.2')
      if asm_opt.enabled()
        error('Windows x86 assembly requires Meson >= 1.3.2.')
      else
        assembler_mode = 'no-asm'
      endif
    elif not add_languages(
      'nasm',
      native: false,
      required: asm_opt,
    )
      assembler_mode = 'no-asm'
    endif
  elif is_aarch64
    # fallback without assembler
    architecture = 'VC-WIN64-ARM'
    assembler_mode = 'no-asm'
    if asm_opt.allowed()
      foreach driver : ['clang-cl', 'clang']
        arm64_assembler = find_program(
          driver,
          native: true,
          required: false,
        )
        if arm64_assembler.found()
          # check for aarch64 support
          arm64_assembler_args = [
            '--driver-mode=gcc',
            '--target=arm64-pc-windows-msvc',
          ]
          targets = run_command(
            arm64_assembler,
            arm64_assembler_args,
            '--print-targets',
            check: false,
          )
          if targets.returncode() == 0 and targets.stdout().contains('aarch64 ')
            architecture = 'VC-WIN64-CLANGASM-ARM'
            assembler_mode = 'asm'
            break
          endif
        endif
      endforeach
      if asm_opt.enabled() and assembler_mode == 'no-asm'
        error(
          'Windows ARM64 assembly requires clang-cl or clang with AArch64 support.',
        )
      endif
    endif
  endif
endif

# do we have a pre-generated sub directory for the CPU/OS combination
if architecture == ''
  error(
    'Unsupported CPU/OS combo: ' + host_machine.cpu_family() + ' / ' + host_machine.system(),
  )
endif

# do we have assembler support, if requested
if asm_opt.enabled() and assembler_mode == 'no-asm'
  error(
    'Assembler unsupported on CPU/OS combo: ' + host_machine.cpu_family() + ' / ' + host_machine.system(),
  )
endif

# probe the assembler for AVX-IFMA support
if assembler_mode == 'asm' and is_x86_64
  if is_windows
    nasm_compiler = meson.get_compiler('nasm')
    supports_avx_ifma = nasm_compiler.compiles(
      '{vex} vpmadd52luq ymm3, ymm1, [rsi]',
      name: 'NASM supports AVX-IFMA',
    )
  else
    supports_avx_ifma = c_compiler.compiles(
      'void f(void) { __asm__("{vex} vpmadd52luq 0(%rsi), %ymm1, %ymm3"); }',
      name: 'C compiler supports AVX-IFMA',
    )
  endif
  if supports_avx_ifma == false
    assembler_mode = 'asm_avx2'
  endif
endif

# Prefer a packaged profile when permitted and available.
pregenerated_configuration_root = 'pregenerated-config'
configuration_profile = architecture / assembler_mode
configuration_directory = pregenerated_configuration_root / 'archs' / configuration_profile
fs_module = import('fs')
use_pregenerated_configuration = (
  get_option('use_pregenerated_configuration')
  and fs_module.is_file(configuration_directory / 'meson.build')
)
generate_local_configuration = false
if not use_pregenerated_configuration
  configuration_directory = 'local-config'
  profile_file = configuration_directory / 'profile'
  # (re)generate the local configuration if it is missing or the wrong profile
  generate_local_configuration = (
    not fs_module.is_file(configuration_directory / 'meson.build')
    or not fs_module.is_file(profile_file)
    or fs_module.read(profile_file).strip() != configuration_profile
  )
endif

summary(
  {
    'OS': host_machine.system(),
    'CPU family': host_machine.cpu_family(),
    'architecture': architecture,
    'assembler mode': assembler_mode,
    'configuration origin': use_pregenerated_configuration ? 'pre-generated' : 'locally generated',
    'configuration directory': configuration_directory,
  },
)

if generate_local_configuration
  # Generate the selected local profile only when it is missing.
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
    'Locally generating OpenSSL configuration for ' + architecture + ' with ' + assembler_mode + ' ...',
  )
  run_command(
    'generator.py',
    '--root-directory',
    meson.current_source_dir(),
    '--profile',
    configuration_profile,
    '--make',
    make_program.full_path(),
    '--perl',
    perl_program.full_path(),
    check: true,
  )
endif

subdir(configuration_directory)

openssl_soversion = meson.project_version().split('.')[0] + openssl_soversion_suffix

# OS-specific build options
if is_windows
  common_defines += [
    ## default of Win. See INSTALL in openssl repo.
    'OPENSSLDIR="C:\\Program Files\\Common Files\\SSL"',
    'ENGINESDIR="NUL"',
    'MODULESDIR="NUL"',
  ]
  if c_compiler.get_argument_syntax() == 'msvc'
    # Upstream OpenSSL also suppresses C4090 due to false positives.
    # '-Gs0' was removed from OpenSSL 3.5.9.
    common_c_args += ['-wd4090']
  endif
elif is_darwin
  common_defines += [
    'OPENSSLDIR="/System/Library/OpenSSL/"',
    'ENGINESDIR="/dev/null"',
    'MODULESDIR="/dev/null"',
  ]
  common_c_args += ['-Wno-missing-field-initializers']
elif is_sunos
  common_defines += [
    'OPENSSLDIR="/etc/ssl"',
    'ENGINESDIR="/dev/null"',
    'MODULESDIR="/dev/null"',
    '__EXTENSIONS__',
  ]
else
  # Linux and others
  common_defines += [
    'OPENSSLDIR="/etc/ssl"',
    'ENGINESDIR="/dev/null"',
    'MODULESDIR="/dev/null"',
  ]
  common_c_args += ['-Wno-missing-field-initializers']
  if c_compiler.get_id() != 'clang'
    common_c_args += ['-Wno-old-style-declaration']
  endif
endif

foreach library : openssl_libraries
  common_dependencies += [
    c_compiler.find_library(library),
  ]
endforeach

foreach common_define : common_defines
  common_c_args += ['-D' + common_define]
endforeach

libcrypto_link_depends = []
libssl_link_depends = []
libcrypto_kwargs = {}
libssl_kwargs = {}

if is_windows
  # handle assembler files that need preprocessing by the compiler
  sources_for_preprocessing = []
  other_sources = []
  foreach source : libcrypto_sources
    if source.endswith('.S')
      sources_for_preprocessing += source
    else
      other_sources += source
    endif
  endforeach
  if is_aarch64 and sources_for_preprocessing.length() > 0
    # clang preprocesses and assembles in one step
    foreach directory : libcrypto_include_directories
      arm64_assembler_args += '-I@0@'.format(
        meson.current_source_dir() / directory,
      )
    endforeach
    assemble_generator = generator(
      arm64_assembler,
      output: '@BASENAME@.obj',
      depfile: '@BASENAME@.d',
      arguments: arm64_assembler_args + libcrypto_c_args + [
        '-MMD',
        '-MF',
        '@DEPFILE@',
        '-c',
        '@INPUT@',
        '-o',
        '@OUTPUT@',
      ],
    )
    libcrypto_sources = other_sources + assemble_generator.process(
      sources_for_preprocessing,
    )
  elif meson.version().version_compare('>=1.3.2') and sources_for_preprocessing.length() > 0
    preprocessing_c_args = ['-D__ASSEMBLER__']
    if c_compiler.get_argument_syntax() == 'msvc'
      preprocessing_c_args += '/TC'
    endif
    libcrypto_sources = other_sources + c_compiler.preprocess(
      sources_for_preprocessing,
      output: '@BASENAME@.asm',
      compile_args: common_c_args + libcrypto_c_args + preprocessing_c_args,
      include_directories: include_directories(libcrypto_include_directories),
    )
  endif

  windows_module = import('windows')
  openssl_sources += windows_module.compile_resources(openssl_winres)
endif

# handle library symbol exports and version resources for shared libraries
if get_option('default_library') != 'static'
  if is_windows
    libcrypto_kwargs += {
      'vs_module_defs': libcrypto_vs_module_defs,
    }
    libssl_kwargs += {
      'vs_module_defs': libssl_vs_module_defs,
    }
    # pass DLL resources directly to the linker to keep them out of static libraries
    # even if default_library=both
    foreach compiled_resource : windows_module.compile_resources(
      libcrypto_winres,
    )
      libcrypto_link_args += compiled_resource.full_path()
      libcrypto_link_depends += compiled_resource
    endforeach
    foreach compiled_resource : windows_module.compile_resources(libssl_winres)
      libssl_link_args += compiled_resource.full_path()
      libssl_link_depends += compiled_resource
    endforeach
  else
    # add version scripts if set and supported
    if libcrypto_ld_script != ''
      libcrypto_link_args += c_compiler.get_supported_link_arguments(
        '-Wl,--version-script,@0@'.format(
          meson.current_source_dir() / libcrypto_ld_script,
        ),
      )
      libcrypto_link_depends += libcrypto_ld_script
    endif
    if libssl_ld_script != ''
      libssl_link_args += c_compiler.get_supported_link_arguments(
        '-Wl,--version-script,@0@'.format(
          meson.current_source_dir() / libssl_ld_script,
        ),
      )
      libssl_link_depends += libssl_ld_script
    endif
  endif
endif

public_include_directories = [
  'include',
  configuration_directory / 'include',
]

libcrypto_lib = library(
  'crypto',
  dependencies: common_dependencies,
  sources: libcrypto_sources,
  include_directories: libcrypto_include_directories,
  c_args: [common_c_args, libcrypto_c_args],
  link_args: libcrypto_link_args,
  link_depends: libcrypto_link_depends,
  kwargs: libcrypto_kwargs,
  soversion: openssl_soversion,
  name_prefix: 'lib',
  install: true,
)

libcrypto_dep = declare_dependency(
  include_directories: public_include_directories,
  dependencies: common_dependencies,
  link_with: libcrypto_lib,
)
meson.override_dependency('libcrypto', libcrypto_dep)

libssl_lib = library(
  'ssl',
  dependencies: common_dependencies + [libcrypto_dep],
  sources: libssl_sources,
  include_directories: libssl_include_directories,
  c_args: [common_c_args, libssl_c_args],
  link_args: libssl_link_args,
  link_depends: libssl_link_depends,
  kwargs: libssl_kwargs,
  soversion: openssl_soversion,
  name_prefix: 'lib',
  install: true,
)

libssl_dep = declare_dependency(
  include_directories: public_include_directories,
  dependencies: common_dependencies + [libcrypto_dep],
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
  dependencies: common_dependencies + [openssl_dep],
  sources: openssl_sources,
  include_directories: openssl_include_directories,
  c_args: [common_c_args, openssl_c_args],
  install: cli_opt,
)
