#!/usr/bin/env python3

import re
import sys

args = sys.argv[1:]
if args == ['-dM', '-E', '-x', 'c', '/dev/null']:
    # Configure enables GCC-style dependency generation for GCC 3 and later.
    # GCC 4 satisfies that check without advertising Clang extensions.
    print('#define __GNUC__ 4')
elif (len(args) == 7 and args[:3] == ['-Wa,--help', '-c', '-o']
      and re.fullmatch(r'null\.\d+\.o', args[3]) and args[4:] == ['-x', 'assembler', '/dev/null']):
    # Configure searches the assembler help for this option before adding
    # -Wa,--noexecstack to the compiler flags. The output name contains its PID.
    print('--noexecstack')
elif args == ['-Wl,-V', '/dev/null']:
    # The Solaris GCC target selects GNU linker flags when the linker banner
    # starts with "GNU ld", as it does on the Linux release runner.
    print('GNU ld')
elif args == ['-Wa,-v', '-c', '-o', '/dev/null', '-x', 'assembler', '/dev/null']:
    # Match Node.js v22.23.3 fake_gcc.pl. This assembler version lets perlasm
    # emit AVX2 instructions while excluding AVX-512 and AVX-IFMA paths.
    print('GNU assembler version 2.23.52.0.1')
elif args in (['-v'], ['-x', 'c', '/dev/null', '-dM', '-E']):
    # Some perlasm scripts also check the Clang banner and __clang_major__.
    # Return neither so a newer host Clang cannot re-enable AVX-IFMA.
    pass
else:
    raise SystemExit(f'Unexpected compiler.py arguments: {args!r}')
