// Generate the English release history at build time; validate the Japanese source.
const fs = require('node:fs');
const path = require('node:path');

function versions(text) {
  return [...text.matchAll(/^## \[?(\d+\.\d+\.\d+)\]?[^\n]*$/gm)].map(m => m[1]);
}

function releaseBody(text) {
  // The bilingual guide starts at 0.6.0. Never publish the Unreleased draft.
  const sections = text.split(/(?=^## )/m);
  return sections.filter(s => {
    const match = /^## \[?(\d+)\.(\d+)\.(\d+)\]?[^\n]*/.exec(s);
    return match && (Number(match[1]) > 0 || Number(match[2]) >= 6);
  }).map(s => s.trim()).join('\n\n');
}

function checkVersions(english, japanese) {
  const en = versions(english), ja = versions(japanese);
  if (new Set(en).size !== en.length || new Set(ja).size !== ja.length || JSON.stringify(en) !== JSON.stringify(ja)) {
    throw new Error(`Changelog versions/order differ: English ${en}, Japanese ${ja}`);
  }
}

function checkTerms(text, catalog) {
  const names = new Set(['自己接触', '物理エンジン']);
  for (const line of catalog.split('\n').filter(s => s.startsWith('|'))) {
    for (const cell of line.replace(/^\||\|$/g, '').split('|')) {
      for (const part of cell.split('→')) names.add(part.trim().replace(/…+$/, '').trim());
    }
  }
  for (const match of text.matchAll(/「([^」]+)」/g)) {
    const term = match[1];
    if (names.has(term)) continue;
    if (/\d/.test(term)) {
      const pattern = term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/\d+/g, '\\{[^}]*\\}');
      if ([...names].some(n => new RegExp(`^${pattern}$`).test(n))) continue;
    }
    throw new Error(`Unknown Japanese changelog UI name: 「${term}」`);
  }
}

function generateChangelogPages(root) {
  if (!fs.existsSync(path.join(root, 'docs/en')) || !fs.existsSync(path.join(root, 'docs/ja'))) return;
  const english = releaseBody(fs.readFileSync(path.join(root, 'CHANGELOG.md'), 'utf8'));
  const japanese = fs.readFileSync(path.join(root, 'docs/ja/changelog.md'), 'utf8');
  checkVersions(english, japanese);
  checkTerms(japanese, fs.readFileSync(path.join(root, 'docs/ui_text_catalog.md'), 'utf8'));
  const page = '---\ntitle: Changelog\nsidebar_position: 9\n---\n\n# Changelog\n\n'
    + (english || 'Changes in published releases are listed here.') + '\n';
  fs.writeFileSync(path.join(root, 'docs/en/changelog.md'), page);
  return {versions: versions(english)};
}

module.exports = {versions, releaseBody, checkVersions, checkTerms, generateChangelogPages};
