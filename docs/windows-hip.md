# Windows + AMD の検証の手順（開発者向け）

[English](windows-hip.en.md)

Windows と AMD の GPU で、AC9 Cloth Sim の動作を検証するための手順です。計算用のプログラムをご自分の PC でビルドするため、開発ツールの使用経験がある方を対象としています。

gfx1030 と gfx1100 向けのビルドと、DLL の読み込みは確認できています。AMD の GPU を搭載した Windows の PC では、GPU の認識、着装、記録の再生、計算時間のどれも未確認です。すべての AMD の GPU に対応するという意味ではありません。

全体の流れと報告のしかたは、[検証の手順](gpu-testing.md)にあります。

## 必要なもの

次のものがすでに入っている PC が対象です。

- 64 ビット（x64）の Windows、Blender 5.2
- Python 3.12、Git
- Visual Studio Build Tools（MSVC x64）
- HIP SDK 7.2
- 約 12 GiB の空き容量（HIP SDK を除く）

SDK、ドライバー、開発ツールのインストールや、利用許諾への同意は、この手順では行いません。不足しているものがある場合は、OS と GPU の型番だけを報告してください。

## 必要なものがそろっているかを確認する

Windows + AMD 用の ZIP を新しいフォルダーに展開し、そのフォルダーで PowerShell を開きます。次のパスは例です。ご自分の環境に合わせて書き換えてください。

- `$worker` には、まだ存在しないフォルダーを指定します。
- `$arch` には、検証する GPU の `gfx` の値を調べて指定します。`gfx1030` や `gfx1100` をそのまま使わないでください。

```powershell
$python = 'C:/Python312/python.exe'
$sdk = 'C:/Program Files/AMD/ROCm/7.2'
$msvc = 'C:/Program Files (x86)/Microsoft Visual Studio/2022/BuildTools'
$worker = 'C:/AC9-Test/hip-worker-new'
$arch = '自分のGPUに対応するgfx値'
& $python tools/hip/build_windows_runtime.py --python $python --rocm-path $sdk --msvc-path $msvc --arch $arch --check
```

`ok: true` と表示されれば、必要なファイルがそろっています。GPU の動作やビルドの成功を確認したものではありません。

### GPU が 2 つ以上ある場合

内蔵 GPU も 1 つに数えます。計算に使う GPU を、`HIP_VISIBLE_DEVICES` で指定してください。

```powershell
$env:HIP_VISIBLE_DEVICES = '1'
```

ビルド、GPU の確認、Blender の起動まで、同じ PowerShell で続けます。`$arch` も、その GPU の値にします。

## 検証専用の環境を作る

```powershell
& $python tools/hip/build_windows_runtime.py --python $python --rocm-path $sdk --msvc-path $msvc --arch $arch --work-dir $worker --build
```

計算用のプログラムのソース、必要なパッケージ、LLVM をダウンロードし、`$worker` のフォルダーの中だけでビルドします。Warp 用の LLVM SDK をすでにお持ちの場合は、`--llvm-path 'そのフォルダー'` を付けると、それを使用します。

失敗した場合は、記録を残したまま、`$worker` に別の新しいフォルダーを指定してやり直してください。同じフォルダーは使用できません。

終わると、次の 2 つのファイルが作られます。

- `build_report.json`: ビルドの記録。`gpu_tested: false` は、GPU での計算をまだ確認していないという意味です。
- `worker-check.json`: 専用の Python、Newton、Warp と HIP の DLL が正しく読み込まれたかの記録。

検証専用の環境は、作った PC でだけ使用してください。別の PC にコピーしても動作しません。

## GPU の認識と短い計算を確認する

```powershell
& $python tools/hip/check_gpu.py --worker $worker --output-dir 'C:/AC9-Test/gpu-check-new'
```

AMD の GPU で、短い計算（2、4、8、16 の幅での力とヘッセ行列の集約）を実行します。CPU や NVIDIA の GPU に切り替わった場合は失敗になります。

`gpu-summary.json` が `ok: true` の場合だけ、次へ進んでください。このファイルにはフォルダーのパスが含まれないので、報告に使用できます。失敗した場合、`gpu-summary.json` は作られません。PowerShell に表示されたエラーをコピーして残し、そこで止めてください。もう一度確認する場合は、`--output-dir` に別の新しいフォルダーを指定します。

## 検証専用の Blender を起動する

```powershell
& $python tools/hip/launch_test.py --worker $worker --blender 'C:/Program Files/Blender Foundation/Blender 5.2/blender.exe' --addon-zip '取得したWindows HIP用ZIPの絶対パス' --work-dir 'C:/AC9-Test/blender-session-new'
```

短い計算をもう一度確認してから、検証専用の設定で Blender が開きます。普段のアドオンは上書きせず、プリファレンスも保存しません。使われた Python と設定は `blender-start.json` に、Blender のログは `blender.log` に残ります。コマンドが終了コード 0 で終わっただけでは成功と判断せず、`blender-start.json` の `ok` が `true` になっていることを確認してください。やり直す場合は、`--work-dir` に別の新しいフォルダーを指定します。

Blender が開いたら、[検証の手順](gpu-testing.md)の「検証用の服を用意する」へ進みます。
