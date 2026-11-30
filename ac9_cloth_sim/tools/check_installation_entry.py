# SPDX-License-Identifier: GPL-3.0-or-later
"""Reject an unavailable installation entry even when ZIPs and HTTP 200 pass."""
import argparse
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import urllib.request
from urllib.parse import parse_qs, urlsplit

BASE = 'https://openfashion-labs.github.io/ac9_cloth_sim/'
ENTRY = BASE + 'extensions/preview/'
INDEX = ENTRY + 'index.json'
SOURCES = ('README.md', 'README.en.md', 'docs/ja/index.md', 'docs/en/index.md',
           'docs/ja/install.md', 'docs/en/install.md')
ROUTES = ('', 'ja/', 'install/', 'ja/install/')
STALE = re.compile(r'公開準備中|正式公開前|まだ利用できません|まだ配布していません|'
                   r'in preparation|not available yet|not published yet|candidate is not published|'
                   r'public release remains\s+\d+\.\d+\.\d+', re.I)


class Page(HTMLParser):
    def __init__(self):
        super().__init__(); self.links = []; self.parts = []; self.skip = 0
        self.headings = []; self.heading = None

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style', 'template'):
            self.skip += 1
        if not self.skip and tag == 'a':
            self.links.append(dict(attrs))
        if not self.skip and tag == 'h1':
            self.heading = []

    def handle_endtag(self, tag):
        if not self.skip and tag == 'h1' and self.heading is not None:
            self.headings.append(' '.join(' '.join(self.heading).split()))
            self.heading = None
        if tag in ('script', 'style', 'template') and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)
            if self.heading is not None:
                self.heading.append(data)


def check_sources(root):
    result = []
    for name in SOURCES:
        text = (Path(root) / name).read_text(encoding='utf-8')
        text = re.sub(r'<!--.*?-->', '', text, flags=re.S)
        text = re.sub(r'^```.*?^```[^\n]*', '', text, flags=re.S | re.M)
        visible = re.sub(r'<details\b.*?</details>', '', text, flags=re.S | re.I)
        link = re.search(r'\[[^\]\n]+\]\(' + re.escape(ENTRY) + r'\)', visible)
        if not link or STALE.search(text):
            raise ValueError('Installation entry is missing or still unpublished: ' + name)
        result.append(name)
    return {'source_pages': len(result), 'entry_pages': result}


def check_page(text, label):
    page = Page(); page.feed(text)
    visible = ' '.join(' '.join(page.parts).split())
    if STALE.search(visible) or not any(link.get('href') == ENTRY for link in page.links):
        raise ValueError('Rendered installation entry is missing or unpublished: ' + label)
    return page


def check_drag_page(text, index):
    page = Page(); page.feed(text)
    rows = {row['id']: row for row in index['data']}
    for package_id in ('ac9_cloth_sim', 'ac9_cloth_sim_runtime'):
        row = rows[package_id]
        archive = row['archive_url']
        if not archive.startswith('https://github.com/openfashion-labs/ac9_cloth_sim/releases/download/'):
            raise ValueError('Unexpected archive origin in installation index')
        candidates = []
        for link in page.links:
            url = urlsplit(link.get('href', ''))
            query = parse_qs(url.query)
            archive_base = url._replace(query='', fragment='').geturl()
            if (link.get('draggable') == 'true' and archive_base == archive
                    and query.get('repository') == [INDEX]
                    and query.get('platforms') == ['windows-x64']):
                candidates.append(link)
        if len(candidates) != 1:
            raise ValueError('Missing or ambiguous public drag link: ' + package_id)
    version = rows['ac9_cloth_sim']['version']
    if not re.fullmatch(r'\d+\.\d+\.\d+', version):
        raise ValueError('Unexpected public main version')
    if page.headings != ['AC9 Cloth Sim ' + version]:
        raise ValueError('Installation page displayed version differs from the catalog')
    full = f'https://github.com/openfashion-labs/ac9_cloth_sim/releases/download/v{version}/ac9_cloth_sim-{version}-full.zip'
    if not any(link.get('href') == full for link in page.links):
        raise ValueError('Missing all-in-one alternative on public installation page')
    return {'drag_links': 2, 'version': version}


def check_build(directory, expected_version=None):
    directory = Path(directory)
    for route in ROUTES:
        files = [directory / route / 'index.html']
        if route:
            files.append(directory / (route.rstrip('/') + '.html'))
        path = next((p for p in files if p.is_file()), None)
        if path is None:
            raise ValueError('Missing built user entry: ' + route)
        check_page(path.read_text(encoding='utf-8'), route or '/')
    drag = check_drag_page((directory / 'extensions/preview/index.html').read_text(encoding='utf-8'),
                           json.loads((directory / 'extensions/preview/index.json').read_text(encoding='utf-8')))
    if expected_version is not None and drag['version'] != expected_version:
        raise ValueError('Built installation page/catalog version differs from the application manifest')
    return {'rendered_pages': len(ROUTES), **drag}


def check_public(expected_version):
    def get(url):
        request = urllib.request.Request(url, headers={'Cache-Control': 'no-cache'})
        with urllib.request.urlopen(request, timeout=30) as response:
            if response.status != 200:
                raise ValueError('Public entry did not return HTTP 200')
            return response.read().decode('utf-8')
    for route in ROUTES:
        check_page(get(BASE + route), BASE + route)
    drag = check_drag_page(get(ENTRY), json.loads(get(INDEX)))
    if drag['version'] != expected_version:
        raise ValueError('Public installation page still points to a different application version')
    return {'public_pages': len(ROUTES), **drag,
            'physical_browser_to_blender_drag': 'not certified by HTML/index checks'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument('--site-build', type=Path)
    parser.add_argument('--public', action='store_true')
    parser.add_argument('--expected-version')
    args = parser.parse_args()
    report = check_sources(args.root)
    if args.site_build:
        report.update(check_build(args.site_build, args.expected_version))
    if args.public:
        if not args.expected_version:
            parser.error('--public requires --expected-version')
        report.update(check_public(args.expected_version))
    print(json.dumps({'passed': True, **report}))


if __name__ == '__main__':
    main()
