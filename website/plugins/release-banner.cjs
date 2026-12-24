// The bar at the top of every page about the newest release, made at build time from the newest section of the
// changelogs (docs/ja/changelog.md, docs/en/changelog.md): nothing to edit by hand when a version comes out.
// The bar's id carries the version, so a reader who closed it sees it again for the next version.
const fs = require('node:fs');
const path = require('node:path');

// "## 0.7.0 — 2026-12-16" (Japanese) / "## [0.7.0] - 2026-12-16" (English)
const HEADING = /^## \[?(\d+\.\d+\.\d+)\]?\s*[—–-]\s*(\d{4}-\d{2}-\d{2})\s*$/m;

function newestRelease(text) {
  const match = HEADING.exec(text);
  if (!match) throw new Error('No released version with a date in the changelog');
  return {version: match[1], date: match[2]};
}

function escapeHtml(s) {
  return s.replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
}

function releaseBanner(root, baseUrl) {
  const ja = newestRelease(fs.readFileSync(path.join(root, 'docs/ja/changelog.md'), 'utf8'));
  const en = newestRelease(fs.readFileSync(path.join(root, 'docs/en/changelog.md'), 'utf8'));
  if (ja.version !== en.version || ja.date !== en.date) {
    throw new Error(`Newest changelog sections differ: ja ${ja.version} ${ja.date}, en ${en.version} ${en.date}`);
  }
  const link = (href, text) => `<a href="${escapeHtml(href)}">${escapeHtml(text)}</a>`;
  return {
    id: `release-${ja.version}`,
    version: ja.version,
    date: ja.date,
    texts: {
      ja: link(`${baseUrl}ja/changelog/`, `AC9 Cloth Sim ${ja.version} を公開しました（${ja.date}）。更新履歴を見る →`),
      en: link(`${baseUrl}changelog/`, `AC9 Cloth Sim ${en.version} is out (${en.date}). See the changelog →`),
    },
  };
}

module.exports = {newestRelease, releaseBanner, HEADING};
