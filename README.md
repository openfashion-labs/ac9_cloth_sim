# AC9 Cloth Sim

[English](README.en.md)

Blenderの中で服の型紙を読み込み、編集し、縫い合わせてアバターに着せるアドオンです。
型紙を直して、もう一度着せ、布の落ち着き方を物理シミュレーションで確かめられます。

**[説明書（日本語）](https://openfashion-labs.github.io/ac9_cloth_sim/ja/) · [User guide (English)](https://openfashion-labs.github.io/ac9_cloth_sim/)**

## 動作環境・開発状況

Windows 64ビット / Blender 5.2 / NVIDIA GeForce RTX 20・30・40・50シリーズ。
詳しい対応条件やGPUの確認範囲は、説明書をご覧ください。

現在はα版です。機能・操作は今後変わります。保存した.blendが次の版で開けない場合があります。

## インストール

**[Extensionsの導入ページを開く](https://openfashion-labs.github.io/ac9_cloth_sim/extensions/preview/)**

1. 導入ページの本体のボタンを、Blender 5.2の画面へドラッグ＆ドロップします。
2. 初めてのときは配布元の追加を確認し、同じボタンをもう一度ドラッグします。以後の更新はBlenderの拡張機能の画面に届きます。
3. シミュレーションに必要な計算部品（Newton）は、アドオン設定の「計算部品を入れる」から追加します。対応する計算部品が変わらない更新では、大きな部品を再ダウンロードしません。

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
