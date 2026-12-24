# website

[Docusaurus](https://docusaurus.io/) で作ったドキュメントサイト。マニュアル本文は
このディレクトリの外、リポジトリルートの `docs/en/` と `docs/ja/` に置く
（画像は `docs/images/`）。`docs/en` が無い間はトップページに準備中メッセージを出す。

## ローカル開発

```bash
npm install
npm run start                 # 英語
npm run start -- --locale ja  # 日本語
```

`npm run start` は 1 言語ずつ動く。言語の切り替えは `npm run build` のあと `npm run serve` で確かめる。
言語の一覧は `ac9_cloth_sim/docs_languages.json`（アドオンのドキュメントへのリンクと共通）。

## ビルド

```bash
npm run build
```

`build/` に静的ファイルが出る。デプロイは `.github/workflows/docs.yml` が
GitHub Pages へ行う（このディレクトリから手動デプロイはしない）。
