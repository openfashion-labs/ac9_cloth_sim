// Generated before either docs plugin loads; no catalog fetch runs in the browser.
const fs = require('node:fs');
const path = require('node:path');
const BASE = 'https://openfashion-labs.github.io/ac9_cloth_sim/';
const INDEX = BASE + 'extensions/preview/index.json';
const escape = value => String(value).replaceAll('&', '&amp;').replaceAll('"', '&quot;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');

function generateInstallationPages(root) {
  const file = path.join(root, 'website/static/extensions/preview/index.json');
  if (!fs.existsSync(file)) throw new Error('Installation catalog missing: run catalog_site.py overlay before building the site');
  const index = JSON.parse(fs.readFileSync(file, 'utf8'));
  if (index.version !== 'v1' || !Array.isArray(index.data) || index.data.length !== 2) throw new Error('Invalid installation catalog');
  const rows = new Map(index.data.map(row => [row.id, row]));
  const main = rows.get('ac9_cloth_sim');
  const runtime = rows.get('ac9_cloth_sim_runtime');
  for (const row of [main, runtime]) {
    if (!row || !/^\d+\.\d+\.\d+$/.test(row.version) || !row.platforms?.includes('windows-x64')) throw new Error('Missing package/version/platform in installation catalog');
    const url = new URL(row.archive_url);
    if (url.origin !== 'https://github.com' || !url.pathname.startsWith('/openfashion-labs/ac9_cloth_sim/releases/download/') || url.search || url.hash || !url.pathname.endsWith('.zip')) throw new Error('Invalid installation archive URL');
  }
  const drag = row => {
    const url = new URL(row.archive_url);
    url.searchParams.set('repository', INDEX);
    url.searchParams.set('platforms', 'windows-x64');
    if (row.blender_version_min) url.searchParams.set('blender_version_min', row.blender_version_min);
    if (row.blender_version_max) url.searchParams.set('blender_version_max', row.blender_version_max);
    if (row.python_versions) url.searchParams.set('python_versions', row.python_versions.join(','));
    return escape(url.href);
  };
  const full = `https://github.com/openfashion-labs/ac9_cloth_sim/releases/download/v${main.version}/ac9_cloth_sim-${main.version}-full.zip`;
  const button = (row, label) => `<a class="button button--primary margin-bottom--md install-drag" draggable="true" href="${drag(row)}">${escape(label)}</a>`;
  const content = {
    ja: `Blender 5.2・Windows x64向けです。初回は本体と物理エンジン（Runtime）の両方が必要です。

## 本体を入れる

${button(main, '本体をBlenderへドラッグ')}

1. Blenderの「編集 → プリファレンス → システム」でオンラインアクセスを許可します。
2. 上のリンクをBlenderのウィンドウへドラッグします。
3. 初回に配布元の追加が出たら、URLを確認して追加します。その後、同じリンクをもう一度ドラッグして本体をインストールします。

## 物理エンジンを入れる

${button(runtime, `Runtime ${runtime.version}をBlenderへドラッグ`)}

本体の後に、こちらのリンクもBlenderへドラッグしてインストールします。対応するRuntimeが同じ本体更新では、Runtimeを取り直す必要はありません。

## ZIPから入れる場合

[全部入りZIPをダウンロード](${full})。既存環境から自動で切り替わる方式ではありません。[ZIPからの導入手順](install.md)を確認してください。

導入後は「[使い始める前に](before-start.md)」へ進みます。`,
    en: `For Blender 5.2 on Windows x64. A first installation needs both the main add-on and the physics engine (Runtime).

## Install the main add-on

${button(main, 'Drag the main add-on into Blender')}

1. Allow online access in Blender's Edit > Preferences > System.
2. Drag the link above into the Blender window.
3. If Blender asks to add the repository, check its URL and confirm. Then drag the same link again to install the main add-on.

## Install the physics engine

${button(runtime, `Drag Runtime ${runtime.version} into Blender`)}

After the main add-on, drag this link into Blender and install it too. A main add-on update using the same Runtime does not need another Runtime download.

## Install from a ZIP instead

[Download the all-in-one ZIP](${full}). This does not automatically migrate an existing installation. See the [manual ZIP installation steps](install.md).

After installation, continue to [Before you start](before-start.md).`,
  };
  for (const lang of ['ja', 'en']) {
    const target = path.join(root, 'docs', lang, 'installation.md');
    const text = `---\ntitle: AC9 Cloth Sim ${main.version}\nsidebar_position: 0\n---\n\n# AC9 Cloth Sim ${main.version}\n\n${content[lang]}\n`;
    fs.writeFileSync(target, text, 'utf8');
  }
  return {version: main.version, runtime: runtime.version};
}
module.exports = {generateInstallationPages};
