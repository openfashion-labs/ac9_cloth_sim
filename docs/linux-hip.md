# Linux + AMD の検証の手順

[English](linux-hip.en.md)

Linux（x86-64）と AMD の GPU で、AC9 Cloth Sim の動作を検証するための手順です。計算には、検証専用の Python と AMD 版の Warp を使います。

協力者の環境（Fedora 45、ROCm 7.2、Radeon RX 6900 XT、Blender 5.3）では、着装と記録の再生ができたという報告があります。ほかの GPU と、今回の ZIP での検証を募集しています。

全体の流れと報告のしかたは、[検証の手順](gpu-testing.md)にあります。

## 必要なもの

次のものがすでに入っている PC が対象です。

- ROCm 7.2 の開発環境（`rocm-hip-devel`、`rocm_agent_enumerator`）
- C++ コンパイラー、Git、uv、Python 3.12
- GPU へのアクセス権限
- Blender 5.2 以降

この手順は、Fedora の `rpm` と ROCm の配置を前提にしています。Ubuntu など、ROCm を `rpm` で管理しない環境では使用できません。SDK や OS のパッケージは、この手順では追加も更新もしません。使用できない環境の場合や、不足しているものがある場合は、OS と GPU の型番だけを報告してください。

## GPU が 2 つ以上ある場合

内蔵 GPU も 1 つに数えます。環境を作る前に、次の 2 つを指定してください。GPU が 1 つだけの場合は不要です。

```sh
export HIP_ARCH=gfx1030
export HIP_VISIBLE_DEVICES=1
```

- `HIP_ARCH`: ビルドの対象。上の値は例です。検証する GPU の `gfx` の値を `rocm_agent_enumerator` で調べて指定します。
- `HIP_VISIBLE_DEVICES`: 計算に使う GPU の番号。ビルド、GPU の確認、Blender の起動まで、同じ値にします。

## 検証専用の環境を作る

Linux + AMD 用の ZIP を新しいフォルダーに展開し、そのフォルダーで次のコマンドを実行します。`--work-dir` には、まだ存在しないフォルダーを絶対パスで指定してください。

```sh
bash tools/hip/build_runtime.sh --work-dir "$HOME/ac9-test/hip-worker-new"
```

計算用のプログラムのソースと必要なパッケージをダウンロードし、指定したフォルダーの中だけでビルドします。既存の Python 環境や作業フォルダーは上書きしません。Python 本体はダウンロードせず、PC に入っている 3.12 を使います。

失敗した場合は、記録を残したまま、`--work-dir` に別の新しいフォルダーを指定してやり直してください。同じフォルダーは使用できません。

## GPU の認識と短い計算を確認する

ビルドが終わると、AMD の GPU での短い計算（2、4、8、16 の幅での力とヘッセ行列の集約）が自動で実行されます。GPU が無い場合や、CPU に切り替わった場合は失敗になります。

- `build_report.json`: ビルドの記録
- `gpu-check/gpu-summary.json`: 短い計算の結果。計算に使われた GPU の名前と `gfx` の値が、検証する GPU と一致することも確認してください。

失敗した場合、`gpu-summary.json` は作られません。端末に表示されたエラーをコピーして残し、そこで止めてください。

もう一度確認する場合は、新しい出力先を指定します。

```sh
python3.12 tools/hip/check_gpu.py --worker "$HOME/ac9-test/hip-worker-new" --output-dir "$HOME/ac9-test/hip-check-new"
```

## 検証専用の Blender を起動する

```sh
python3.12 tools/hip/launch_test.py --worker "$HOME/ac9-test/hip-worker-new" \
  --blender /path/to/blender --addon-zip /path/to/the-linux-hip.zip \
  --work-dir "$HOME/ac9-test/blender-session-new"
```

`--blender` には Blender 5.2 以降の実行ファイルを、`--addon-zip` にはダウンロードした ZIP を指定します。

短い計算をもう一度確認してから、検証専用の設定で Blender が開きます。普段の Blender の設定は使わず、プリファレンスも保存しません。起動の記録は、`--work-dir` のフォルダーの `blender-start.json` に、Blender のログは `blender.log` に残ります。コマンドが終了コード 0 で終わっただけでは成功と判断せず、`blender-start.json` の `ok` が `true` になっていることを確認してください。やり直す場合は、`--work-dir` に別の新しいフォルダーを指定します。

Blender が開いたら、[検証の手順](gpu-testing.md)の「検証用の服を用意する」へ進みます。

検証専用の環境は、作った PC でだけ使用してください。別の PC にコピーしても動作しません。
