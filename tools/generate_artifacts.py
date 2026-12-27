#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import typing as T

from pathlib import Path

from utils import CIConfig, Releases, read_wrap

def generate_artifacts(name: str, ci: CIConfig, output_directory: Path, include_directory: T.Optional[Path]) -> None:
    wrap = read_wrap(name)
    section = wrap[wrap.sections()[0]]
    patch_directory = section.get('patch_directory')
    if patch_directory is None:
        return
    srcdir = Path('subprojects', 'packagefiles', patch_directory)
    if not (srcdir / 'generator.py').is_file():
        return

    # wraps with a generator may need artifacts generated in runners
    incoming_directory = include_directory / patch_directory if include_directory is not None else None
    if incoming_directory is not None and not any(p.is_file() for p in incoming_directory.rglob('*')):
        raise RuntimeError(f'Missing generated artifacts for {name} in {incoming_directory}')

    environment = ci.install_packages(name)
    subprocess.check_call(['meson', 'subprojects', 'download', name], env=environment)

    # call the generator for this runner
    working_directory = Path('subprojects', section.get('directory', name))
    generator = (working_directory / 'generator.py').resolve()
    destination_directory = (output_directory / patch_directory).resolve()
    destination_directory.mkdir(parents=True, exist_ok=True)
    subprocess.check_call([sys.executable, generator, '--root-directory', destination_directory], cwd=working_directory, env=environment)

    # the runners share directories, but their output files must be disjoint
    if incoming_directory is not None:
        for path in incoming_directory.rglob('*'):
            relative = path.relative_to(incoming_directory)
            if path.is_file() and (destination_directory / relative).exists():
                raise RuntimeError(f'Conflicting generated artifact for {name}: {relative}')
        shutil.copytree(incoming_directory, destination_directory, dirs_exist_ok=True)

def run() -> None:
    parser = argparse.ArgumentParser(description='Generate artifacts for unreleased wraps.')
    parser.add_argument('--output', type=Path, default=Path('subprojects', 'packagefiles'))
    parser.add_argument('--include', type=Path, help='Merge artifacts from another runner.')
    args = parser.parse_args()
    ci = CIConfig.load()
    for name, latest_tag in Releases.load().unreleased():
        generate_artifacts(name, ci, args.output, args.include)

if __name__ == '__main__':
    run()
