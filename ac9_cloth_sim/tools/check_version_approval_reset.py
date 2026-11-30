# SPDX-License-Identifier: GPL-3.0-or-later
"""Require both publication flags to be false in the commit that changes version.

Inspect each commit, so a later approval commit cannot conceal a missing reset.
No configuration is written and no remote API is called.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess
import tomllib


def validate_transition(old_version, new_version, scope):
    if old_version == new_version:
        return False
    publication = scope.get('publication', {})
    if (scope.get('version') != new_version
            or publication.get('asset_publication_approved') is not False
            or publication.get('ready') is not False):
        raise ValueError('Version-changing commit must match scope and reset both publication flags to false')
    return True


def check_history(root, base, head='HEAD'):
    root = Path(root)
    def git(*args, allow_missing=False):
        result = subprocess.run(['git', '-C', str(root), *args], capture_output=True, text=True, encoding='utf-8')
        if result.returncode:
            if allow_missing:
                return None
            raise ValueError('Cannot inspect version history: ' + result.stderr.strip())
        return result.stdout.strip()
    # Resolve before composing a revision range. Do not accept arbitrary rev-list options.
    refs = []
    for ref in (base, head):
        if not re.fullmatch(r'[A-Za-z0-9_./-]+', ref) or ref.startswith('-'):
            raise ValueError('Invalid history reference')
        refs.append(git('rev-parse', '--verify', ref + '^{commit}'))
    git('merge-base', '--is-ancestor', *refs)
    def version(commit):
        for name in ('ac9_cloth_sim/blender_manifest.toml', 'blender_manifest.toml'):
            text = git('show', commit + ':' + name, allow_missing=True)
            if text is not None:
                return tomllib.loads(text)['version']
        raise ValueError('Missing extension manifest at ' + commit)
    resets = []
    commits = git('rev-list', '--reverse', refs[0] + '..' + refs[1]).splitlines()
    for commit in commits:
        parents = git('rev-list', '--parents', '-n', '1', commit).split()[1:]
        new = version(commit)
        for parent in parents[:1]:
            old = version(parent)
            if old != new:
                scope = json.loads(git('show', commit + ':.github/release_scope.json'))
                validate_transition(old, new, scope)
                resets.append({'commit': commit, 'from': old, 'to': new})
    return {'commits_checked': len(commits), 'version_resets': resets}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument('--base', required=True)
    parser.add_argument('--head', default='HEAD')
    args = parser.parse_args()
    print(json.dumps(check_history(args.root, args.base, args.head)))


if __name__ == '__main__':
    main()
