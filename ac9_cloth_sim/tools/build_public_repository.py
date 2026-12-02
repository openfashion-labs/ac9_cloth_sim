# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate a public preview catalog from independently verified asset references.

This writes only a new local directory. It performs no upload, deployment or
network verification; the publisher must provide actual downloaded-asset checks.
"""
import argparse
import json
from pathlib import Path
import tempfile
from urllib.parse import urlencode, urlsplit

from build_candidate_repository import build_candidate
from installation_redirect import render_redirect
from verify_release_assets import valid_asset_url, valid_sha256

EXPECTED_BASE = 'https://openfashion-labs.github.io/ac9_cloth_sim/extensions/preview/'


def build_public(source, references, existing, output, base_url, version):
    output, source = Path(output), Path(source)
    if base_url != EXPECTED_BASE or references.get('channel') != 'preview':
        raise ValueError('Unexpected preview channel or repository URL')
    if output.exists() or type(existing) is not list:
        raise ValueError('New output directory and explicit retained ledger are required')
    packages = references.get('packages', {})
    if set(packages) != {'full', 'main', 'runtime'}:
        raise ValueError('All three publication references are required')
    retained = {}
    records = []
    for record in existing:
        if (not isinstance(record, dict) or not valid_asset_url(record.get('url'))
                or not valid_sha256(record.get('sha256'))):
            raise ValueError('Invalid retained publication record')
        if record['url'] in retained and retained[record['url']] != record['sha256']:
            raise ValueError('Conflicting retained publication records')
        retained[record['url']] = record['sha256']; records.append(record)
    for role, record in packages.items():
        url, sha, size = record.get('url'), record.get('sha256'), record.get('bytes')
        if (not valid_asset_url(url) or not url.startswith('https://github.com/openfashion-labs/ac9_cloth_sim/releases/download/')
                or not valid_sha256(sha) or type(size) is not int or size <= 0):
            raise ValueError('Invalid publication reference')
        if url in retained and retained[url] != sha:
            raise ValueError('Refusing retained URL content changes')
        if url not in retained:
            records.append({'url': url, 'sha256': sha, 'bytes': size}); retained[url] = sha
    if Path(urlsplit(packages['full']['url']).path).name != f'ac9_cloth_sim-{version}-full.zip':
        raise ValueError('Unexpected full distribution filename')
    # Reuse ZIP/manifest/contract checks without copying wheels into the website.
    with tempfile.TemporaryDirectory() as temporary:
        checked = build_candidate(source, Path(temporary) / 'checked', base_url, version, copy_archives=False)
    index = json.loads((source / 'index.json').read_text(encoding='utf-8'))
    links = {}
    for row in index['data']:
        role = 'main' if row['id'] == 'ac9_cloth_sim' else 'runtime'
        record, local = packages[role], checked['packages'][row['id']]
        if record['sha256'] != local['sha256'] or record['bytes'] != local['bytes']:
            raise ValueError('References differ from checked repository bytes')
        if Path(urlsplit(record['url']).path).name != local['filename']:
            raise ValueError('Published filename differs from the checked artifact')
        row['archive_url'] = record['url']
        query = {'repository': base_url + 'index.json'}
        for key in ('blender_version_min', 'blender_version_max'):
            if row.get(key):query[key] = row[key]
        for key in ('platforms', 'python_versions'):
            if row.get(key):query[key] = ','.join(row[key])
        links[role] = record['url'] + '?' + urlencode(query)
    page = render_redirect()
    output.mkdir(parents=True)
    (output / 'index.json').write_text(json.dumps(index, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (output / 'index.html').write_text(page + '\n', encoding='utf-8')
    (output / 'publication-ledger.json').write_text(json.dumps(records, indent=2) + '\n', encoding='utf-8')
    return {'channel': 'preview', 'links': links, 'retained_records': len(records)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-repo', type=Path, required=True); parser.add_argument('--references', type=Path, required=True)
    parser.add_argument('--existing', type=Path, required=True); parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--base-url', required=True); parser.add_argument('--main-version', required=True)
    args = parser.parse_args()
    print(json.dumps(build_public(args.source_repo, json.loads(args.references.read_text()),
                                 json.loads(args.existing.read_text()), args.out, args.base_url, args.main_version)))


if __name__ == '__main__':main()
