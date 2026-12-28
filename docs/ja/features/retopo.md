---
title: AC9 Cloth Retopo へ渡す
sidebar_position: 18
---

# AC9 Cloth Retopo へ渡す

着装した服をAC9 Cloth Retopoへ渡します。**同じ名前のGuideがある場合は作り直されるため、残したい作業がないか先に確認します。**

着装した服から、Cloth Retopo に渡す `AC9_Guide_<服の名前>` を作ります。縫い目はぴったり閉じます。型紙の平らな形はシェイプキー `UVMap_Flattened`（実寸）に入ります。Cloth Retopo が有効なら、その Guide に自動で設定します。

- 前提: 着せた結果があること。
- 操作: 画面に出ているフレームを使うので、普通はタイムラインを最後のフレームにしてから、「**セットアップ**」パネルの最下段の「**AC9 Cloth Retopo へ渡す**」を押します。
- 期待結果: 画面に頂点数と、縫い目がどれだけ開いていたか（閉じる前）が出ます。同じ名前の Guide があれば作り直します。

![「セットアップ」の一番下の「AC9 Cloth Retopo へ渡す」](../img/d_to_retopo.png)

## 渡した後にすること

Guideは、Retopoで新しいメッシュを作るときの形の見本です。元の型紙を編集するデータとは別です。AC9 Cloth Retopoを未導入の場合は、Retopo側の作業を始める前にそのアドオンを導入し、Guideを設定します。

渡した後はAC9 Cloth Retopo側でGuideを確認し、その説明書の手順へ進みます。Retopoを使わず、着装した服をレンダリングやシーン制作に使うこともできます。
