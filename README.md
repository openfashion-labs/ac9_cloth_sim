# AC9 Cloth Sim

[English](README.en.md)

Blender の中で、2D の型紙と 3D の服を行き来しながら服を作るアドオンです。
型紙を描いて縫い合わせ、アバターに着せて、物理シミュレーションでシルエットやドレープを確かめます。
手持ちの型紙（BOM.xml・DXF）や、UV シーム付きのメッシュから始めることもできます。

**[説明書（日本語）](https://openfashion-labs.github.io/ac9_cloth_sim/ja/) · [User guide (English)](https://openfashion-labs.github.io/ac9_cloth_sim/)**

## 動作環境・開発状況

Windows 64ビット / Blender 5.2 / NVIDIA GeForce RTX 20・30・40・50シリーズ。
詳しい対応条件やGPUの確認範囲は、説明書をご覧ください。

現在はα版です。機能・操作は今後変わります。保存した.blendが次の版で開けない場合があります。

## インストール

**[Extensionsの導入ページを開く](https://openfashion-labs.github.io/ac9_cloth_sim/extensions/preview/)**

1. 導入ページの本体のボタンを、Blender 5.2の画面へドラッグ＆ドロップします。
2. 初めてのときは配布元の追加を確認し、同じボタンをもう一度ドラッグします。以後の更新はBlenderの拡張機能の画面に届きます。
3. シミュレーションに使う物理エンジン Newton は、アドオン設定の「物理エンジンを入れる」から追加します。対応する Newton が変わらない本体更新では、Newton 自体を再ダウンロードせずに使えます。

<details>
<summary>ZIPから手動でインストールする場合</summary>

[最新のRelease](https://github.com/openfashion-labs/ac9_cloth_sim/releases/latest)のAssetsから全部入りZIP（`ac9_cloth_sim-<版>-full.zip`）を選び、展開せずに使います。
手動で入れた場合、更新は自動で届きません。詳しい手順は説明書をご覧ください。

</details>

## 困ったとき

使い方とトラブル対処は説明書へ。不具合は[Issues](https://github.com/openfashion-labs/ac9_cloth_sim/issues)へご報告ください。

## ライセンス

アドオン本体は無料で、商用にも使えます。[GPL-3.0-or-later](LICENSE)。Copyright (C) 2026 OpenFashion。
Newtonの改変部分は[Apache-2.0](ac9_cloth_sim/solver/newton_patch/LICENSE)（[NOTICE](ac9_cloth_sim/solver/newton_patch/NOTICE)）。
第三者部品はそれぞれの条件に従います。[THIRD_PARTY_NOTICES.txt](ac9_cloth_sim/THIRD_PARTY_NOTICES.txt)をご覧ください。
付属アバターは[CC0 1.0](ac9_cloth_sim/avatar_LICENSE.txt)です。
