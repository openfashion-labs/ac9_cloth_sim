# Linux + NVIDIA の検証の手順

[English](linux-cuda-testing.en.md)

Linux（x86-64）と NVIDIA の GPU で、AC9 Cloth Sim の動作を検証するための手順です。

WSL2（Windows 上の Linux）では、短い計算と Blender の起動を確認しました。通常の Linux での着装、記録の再生、計算時間は未確認です。WSL2 で検証した場合は、報告にそのことを書いてください。

全体の流れと報告のしかたは、[検証の手順](gpu-testing.md)にあります。

## 必要なもの

- 64 ビット（x86-64）の Linux と、NVIDIA の GPU、インストール済みのドライバー
- Blender 5.2
- Python 3.12（venv を含む）
- 検証用の ZIP の Linux + NVIDIA 版（名前の末尾が `linux-cuda-test.zip`）

ドライバーや OS のパッケージは、自動ではインストールしません。必要なものが見つからない場合は、そこで止まります。Linux + AMD 用の ZIP は、この検証には使用できません。

## 環境を作って、起動する

新しい空のフォルダーで、次のコマンドを順に実行します。ZIP と Blender のパスは、実際の絶対パスに書き換えてください。

```sh
python3.12 -m zipfile -e /path/to/linux-cuda-test.zip addon
python3.12 addon/tools/cuda/prepare_runtime.py --work-dir "$PWD/runtime"
python3.12 addon/tools/cuda/launch_test.py \
  --blender /absolute/path/to/blender \
  --python "$PWD/runtime/venv/bin/python" \
  --addon-zip /path/to/linux-cuda-test.zip \
  --work-dir "$PWD/test-session"
```

2 つ目のコマンドで、検証専用の Python 環境を新しく作り、Warp 1.17.0 と Newton 1.6.0 をインストールして、NVIDIA の GPU で短い計算を実行します。既存の Python 環境は変更しません。CPU に切り替わった場合や、AMD 用の Warp で計算した場合は失敗になります。

3 つ目のコマンドで、短い計算をもう一度確認してから、検証専用の設定で Blender が開きます。普段のアドオンやプリファレンスは使わず、設定も保存しません。検証が終わったら、その Blender を閉じてください。

失敗した場合は、記録を残したまま、別の空のフォルダーでやり直してください。

## 起動できたことを確認する

1. `test-session/runtime-check-summary.json` で、`ok` と `is_cuda` が `true`、`is_hip` が `false` になっていること
2. `test-session/blender-start.json` で、`ok` が `true` になっていること

両方を確認できたら、[検証の手順](gpu-testing.md)の「検証用の服を用意する」へ進みます。

報告に載せるのは、`runtime-check-summary.json` などの共有用の要約にしてください。ほかの JSON やログには、ユーザー名やフォルダー名が含まれる場合があります。

## ZIP の作り方（開発チーム向け）

```sh
python3.12 ac9_cloth_sim/tools/build_linux_cuda.py \
  --blender /absolute/path/to/blender \
  --output-dir /absolute/path/to/new-output
```

計算用のパッケージ、Windows 用のプログラム、AMD 用の設定を含まない Linux x64 用の ZIP を作り、Blender の検査を実行します。公開する前の検査は、これとは別に必要です。
