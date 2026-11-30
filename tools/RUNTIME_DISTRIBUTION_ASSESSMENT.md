# Runtime分離配布の条項適用判断

記録日: 2026-11-30。対象はAC9 Cloth Sim 0.5.0とAC9 Cloth Sim Runtime 1.0.0。
本記録は、配布条件の確認に基づき `asset_publication_approved` をtrueにした判断の根拠を示す。

## 判断主体と範囲

- 原文・ソース・配布物の調査と以下の条項適用判断は、AC9の公開担当が自動化支援を用いて作成した。調査は2026-11-25に行い、今回の公開記録に際して固定原文と配布物を再照合した。
- プロジェクトmaintainerが本体とRuntimeを一体の製品として供給する方針と、公開準備候補の許可設定への反映を指示した。最終公開もmaintainerが判断する。
- エンジニアには、この根拠と実装の見落としをOSS公開可否の範囲で確認してもらう。エンジニアのApproveをNVIDIAからの許諾として扱わない。NVIDIAから本構成について個別回答を得た、または法律専門家による適法性保証を得たという事実はない。

**当方の判断:** 以下の実装・運用条件を維持する限り、本体とその固定計算部品を一つのAC9アプリとして分離供給を進める。別ZIP/別Releaseという形式だけで許諾が得られるとは判断せず、実際の追加機能・呼出し経路・配布内容に許諾条項と制限条項を適用する。この判断は下記の「未確認・判断の限界」を含む当方の解釈である。

## 条項を当てはめる対象はAC9アプリ全体

Runtimeの登録用wrapperだけをアプリの追加機能とは数えない。本体には型紙の作成/読込み/編集、縫い目・配置の指定、服の形の表示/編集、採寸と診断、これらを入力にした着装シミュレーションがある。これらの利用者向け機能を持つ本体と、その計算処理で使用するRuntimeを評価単位とする。

本体は[distribution.py](../distribution.py)の `contract` / `own_runtime` / `launch_error` / `validate_child` を通じ、同じExtensionsリポジトリの対応Runtime、module版とwheel SHA、実際のimport先を照合する。計算は本体が準備した服の入力を子プロセスへ渡して行う。Runtimeから別アプリ向けのSDKサービスや開発環境を提供する経路を製品機能として設けていない。これらの照合は正規のAC9利用経路を限定するもので、第三者からのアクセスを遮断する仕組みではない。

## 原文ごとの条項と適用判断

原文はリポジトリ内の同梱ファイルを正とする。CUDA/NVRTCとlibmathdxは条項番号が異なるため、実際の番号で記す。

| 原文・条項 | 要件の要旨 | 当方の適用判断 |
|---|---|---|
| [CUDA](../licenses/warp-lang-cuda-LICENSE.txt) 1.1.1(3)、CUDA Supplement 2.2/Attachment A | 再配布対象部分を、要件を満たすアプリへオブジェクト形式で組み込む許諾 | 固定Warp wheelのバイナリ依存部分として使用する。Toolkit全体や開発ツールを新たに切り出す許諾とは読まない。再配布対象の範囲と各部品の原文は保持する。 |
| CUDA 1.1.2(1) | SDK部分を超える実質的な追加機能が必要 | 上記の型紙CAD・服の配置/編集・縫合指定・採寸/診断をAC9側の追加機能として評価する。wrapperの存在や名称を根拠にしない。 |
| CUDA 1.1.2(2) | 再配布部分へのアクセスを当該アプリに限定 | 本配布で用意する利用経路はAC9本体の計算処理であり、別アプリ用のSDK利用を提供しない義務として適用する。対応部品の照合と本体からの起動が実装上の根拠。ただし共有wheel領域の技術的な排他性は証明していない。下記の限界を参照。 |
| CUDA 1.2(2) | 明示的な許諾以外の配布を制限し、SDK単独製品としての配布を禁止 | 別Releaseを新しいSDK製品として売り出すのではなく、追加機能を持つAC9の依存部品として供給する。アプリ全体への組込み許諾と併せて判断する。単体のSDK配布へ用途を広げることは本判断の対象外。 |
| [NVRTC](../licenses/warp-lang-nvrtc-LICENSE.txt) 1.1.1(3)、1.1.2(1) | 対象部分のアプリ組込み許諾と追加機能 | NVRTC原文も別に照合した。配布するのはWarpが含む固定計算/コンパイル用バイナリで、利用者向け機能はAC9本体にある。NVRTC単独の開発環境を供給する判断ではない。 |
| NVRTC 1.1.2(2) | アクセスを当該アプリに限定 | AC9が起動する計算経路としてのみ供給するというCUDAと同じ適用判断。別repo/module・版・import先の不一致は拒否するが、共有領域への外部アクセス遮断を主張しない。 |
| NVRTC 1.2(2) | SDK単独製品の配布禁止 | 本体と対応するRuntimeの組合せを製品として供給する。別Releaseであるという事実だけを許諾根拠にも禁止該当の理由にもせず、上記の実際の供給内容で評価する。 |
| [libmathdx](../licenses/warp-lang-libmathdx-LICENSE.txt) 1.1(ii)、1.2(i) | バイナリ等のアプリ組込み許諾と追加機能 | Warp原文はlibmathdxを静的リンクする依存部分と説明している。別のlibmathdx SDKを追加せず、固定Warp wheelとAC9本体の追加機能を評価する。 |
| libmathdx 1.2(ii) | アクセスを当該アプリに限定 | AC9計算経路への限定と共有領域に関する限界はCUDA/NVRTCと同じ。libmathdx向けの汎用SDK経路を用意しているとは扱わない。 |
| libmathdx 2.3 | 明示的許諾以外の配布等を制限 | この原文にはCUDA/NVRTC 1.2(2)と同じ番号やSDK単独製品禁止の明文はない。類似文を補って引用せず、2.3の原則制限と1.1(ii)の組込み許諾を併せて上記のアプリ構成に適用する。 |

## 表示文以外の実装・実物の根拠

1. [固定部品表](distribution_spec.py)はNewton 1.6.0、Warp 1.17.0、Runtime 1.0.0と2wheelのSHAを指定する。[分離生成](split_distribution.py)はcanonicalの全部入りから同じwheelのbytesを移し、mainとRuntimeへ同じ対応情報を入れる。Runtimeを別SDKへ加工したものではない。ただし、無改変であることだけで配布条件全体が満たされるとは判断しない。
2. mainは自前の機能コードを保持し、Runtimeは計算依存部品を供給する。同じrepo・導入目録・本体からのインストール入口・対応情報の照合で結びつける。[配布元生成](build_public_repository.py)と[本体連携](../distribution.py)がこの経路を実装する。Runtimeの説明文だけに依存した区分ではない。
3. [実配布物入力の回帰](../tests/test_runtime_release_inputs.py)で、分離によるmain側の共通ファイル保持、固定wheel、NOTICEとRuntime版の扱いを検査する。Runtime内へwheel内のライセンスをコピーする経路も[分離生成](split_distribution.py)にある。NVIDIA各原文と帰属を保持し、OSS部分とNVIDIA部分のライセンスを混同しない。Newton/WarpのOSS部分へ新しい利用制限を付ける判断ではない。
4. 0.5.0候補CIのcanonical ZIPを再検査し、固定2wheelのSHAと、Warp wheel内/このrepo内/公式Warp v1.17.0の3原文のbytes一致を確認した。Warp wheelのWindows DLLは `warp.dll` / `warp-clang.dll` の2件で、別のToolkit一式を追加していない。既存の全部入りへのApprove自体を、分離配布の許諾根拠として流用してはいない。

| 確認対象 | SHA256 |
|---|---|
| Newton wheel | `5eedebe17d7261ca39e8f97c2f2f20e22e7264d0aed01782f3cb1dd60180b872` |
| Warp wheel | `ca35c82242a7553046f09023bbe56750b5c3d9af72625bd1a905a56d3189771d` |
| CUDA原文 | `13706475591754a762162b3a27b17cb543515eeb1b5d0aa7df69b587339b19b8` |
| NVRTC原文 | `b981e1c574a9e8fc2f2aabe7ebed000e4a9e2874c6d50b49174ec0d5a8a5a831` |
| libmathdx原文 | `9d3181174f93b2298bca794725cdb8dc577948ed4da882e4fcd1efd229e70137` |

公式の固定原文: [CUDA](https://raw.githubusercontent.com/NVIDIA/warp/v1.17.0/licenses/cuda-LICENSE.txt)、[NVRTC](https://raw.githubusercontent.com/NVIDIA/warp/v1.17.0/licenses/nvrtc-LICENSE.txt)、[libmathdx](https://raw.githubusercontent.com/NVIDIA/warp/v1.17.0/licenses/libmathdx-LICENSE.txt)。

## 未確認・判断の限界

- 本体の実装はBlender Extensionsの共有 `.local` 配下のsite-packagesを使用する。同一環境の他のPythonコードからwheelをimportできないことは、設計上も全ユーザー環境の実測でも証明していない。本体側の対応確認は、SDKへのアクセス制御やOSレベルの隔離の代用ではない。
- 1.1.2(2)/1.2(ii)を、本配布で他アプリ向けのSDK利用を提供しない義務として読むのが当方の解釈である。物理的な排他アクセスが必要だという解釈を否定する権利元回答は得ていない。この点を単なる「SDKではない」との表示で解消済みとは扱わず、本構成を選ぶ際の判断前提として明示する。
- 原文は本構成の別ZIP/別Releaseを具体例として説明していない。本体との結合、用途、無改変部品、原文保持を根拠に判断している。技術的排他性が必須との確認や、それ以外の具体的な条件不適合が判明した場合は、この許可判断を停止して隔離方法の変更またはNVIDIAへの確認を行う。
- wheel/版/内容/利用経路を変える、Runtimeを他アプリ向け共用SDKとして供給する、原文や帰属を失う場合には本判断をそのまま適用しない。最終成果物で条件を維持できなければ公開を止める。

## 公開設定との関係

この判断に基づく最終候補のasset許可と、公開済みという状態は区別する。`ready` はfalseで、公開後の実HTTPS初回導入/更新確認は未完。今回の文書追加で新たな公開実行を許可したり、CI/最終headのApprove/main tree/タグ/明示実行の関門を緩めたりしない。手順は[PUBLISHING.md](PUBLISHING.md)に従う。
