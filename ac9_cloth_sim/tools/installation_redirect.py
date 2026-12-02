# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep historical catalog URLs as a static bilingual installation guide."""
BASE = 'https://openfashion-labs.github.io/ac9_cloth_sim/'
ENTRIES = {'ja': BASE + 'ja/installation/', 'en': BASE + 'installation/'}


def render_redirect():
    # No language guessing or client script: both targets remain inspectable.
    return f'''<!doctype html>
<html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>AC9 Cloth Sim — インストール / Installation</title></head>
<body><h1>インストール / Installation</h1>
<p>導入ページは説明書の中へ移りました。 / Installation is now in the user guide.</p>
<ul><li><a href="../../ja/installation/">日本語の導入ページへ</a></li>
<li><a href="../../installation/">Open the installation page in English</a></li></ul>
</body></html>
'''


def write_redirect(folder):
    from pathlib import Path
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'index.html').write_text(render_redirect(), encoding='utf-8')
