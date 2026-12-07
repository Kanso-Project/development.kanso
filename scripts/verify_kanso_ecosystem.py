#!/usr/bin/env python3
"""Master bottom-up verification gate for all Kanso-Project repositories."""

import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

KANSO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))

ORDERED_REPOS = (
    'database.anime.kanso',
    'resource.images.studios.kanso.coloured',
    'resource.images.studios.kanso.white',
    'plugin.autowidget.kanso',
    'service.kanso.flaresolverr',
    'service.kanso.megacloud',
    'metadata.anime.kanso',
    'service.kanso',
    'context.kanso',
    'service.subtitles.kanso',
    'service.scraper.kanso',
    'plugin.video.kanso',
    'repository.kanso',
    'kanso-project.github.io',
)

NON_ADDON_REPOS = frozenset({'database.anime.kanso', 'kanso-project.github.io'})


def _run_step(cmd, cwd):
    res = subprocess.run(cmd, cwd=cwd, check=False)
    return res.returncode == 0


def verify_repository(repo_name: str) -> bool:
    repo_path = os.path.join(KANSO_ROOT, repo_name)
    if not os.path.exists(repo_path):
        sys.stdout.write(f"[SKIP] {repo_name} (not yet staged)\n")
        return True

    if repo_name not in NON_ADDON_REPOS:
        addon_xml = (
            os.path.join(repo_path, 'repo', 'repository.kanso', 'addon.xml')
            if repo_name == 'repository.kanso'
            else os.path.join(repo_path, 'addon.xml')
        )
        if not os.path.isfile(addon_xml):
            sys.stderr.write(f"[FAIL] Missing addon.xml in {repo_name}\n")
            return False
        root = ET.parse(addon_xml).getroot()
        if root.attrib.get('id') != repo_name:
            sys.stderr.write(
                f"[FAIL] {repo_name}/addon.xml id={root.attrib.get('id')!r} != directory name {repo_name!r}\n"
            )
            return False

    verify_script = os.path.join(repo_path, 'scripts', 'verify_all.py')
    if os.path.isfile(verify_script):
        if not _run_step([sys.executable, verify_script, '--fail-below', '95'], cwd=repo_path):
            return False
    else:
        ruff_bin = shutil.which('ruff')
        if ruff_bin:
            if not _run_step([ruff_bin, 'check', '--select', 'E9,F63,F7,F82,F811,F405,F541', '.'], cwd=repo_path):
                return False

        tests_dir = os.path.join(repo_path, 'tests')
        if os.path.isdir(tests_dir):
            pytest_bin = shutil.which('pytest')
            if pytest_bin:
                cmd = [sys.executable, '-W', 'default', '-m', 'pytest', 'tests']
            else:
                cmd = [sys.executable, '-W', 'default', '-m', 'unittest', 'discover', 'tests']
            if not _run_step(cmd, cwd=repo_path):
                return False

        if not _run_step([sys.executable, '-m', 'compileall', '-q', '-x', r'py2_raise\.py', '.'], cwd=repo_path):
            return False

    return True


def main() -> int:
    failed = []
    for repo in ORDERED_REPOS:
        if not verify_repository(repo):
            sys.stderr.write(f"[FAIL] Verification failed on {repo}\n")
            failed.append(repo)
        elif os.path.exists(os.path.join(KANSO_ROOT, repo)):
            sys.stdout.write(f"[PASS] {repo}\n")
    if failed:
        sys.stderr.write(f"\nEcosystem verification failed in: {', '.join(failed)}\n")
        return 1
    sys.stdout.write("\n[OK] Kanso-Project ecosystem verification complete.\n")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
