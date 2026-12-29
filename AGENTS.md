# AGENTS.md — Zenn Microsoft Fabric コンテスト 2026

このファイルは、本プロジェクト（`zenn-microsoft-fabric-2026`）で作業する AI エージェント向けの最小限の前提・制約・ドキュメント地図です。

## プロジェクト概要
- **目的**: Zenn 公式コンテスト「[Microsoft Fabric で『おもしろい』を作ってみよう](https://zenn.dev/contests/microsoft-fabric-2026)」の PoC 実装・検証・記事執筆
- **応募締切**: 2027年1月11日(月)（公開目標: 2027年1月10日(日)）
- **審査基準**: ①課題解決と Fabric 活用の合理性 / ②再現性・発展性 / ③独創性・発想の面白さ

## 絶対に守る制約
- **0円運用・課金禁止**: Azure の有料プラン作成・従量課金アップグレード・支払い情報の入力は行わない。
- **検証環境**: Entra ID 組織アカウント（`fabricadmin@<tenant>.onmicrosoft.com`）の **Microsoft Fabric 無料試用版（60日間・2026/12/28開始）** を使用する。
- **機能制約**: 無料試用版では **Copilot / Data Agent / Private Link** は利用不可。OneLake / Lakehouse / Data Factory / Eventstream / Notebook / SQL Database / User Data Functions / Power BI（Direct Lake）などコア機能で構成する。
- **データ退避**: 試用版終了後のデータ削除に備え、Notebook・SQL/KQL・ダミーデータ生成スクリプト・構成図・スクショは必ず本リポジトリへ保存する。

## ドキュメント地図（必要なファイルだけ読むこと）
- **現在地・引き継ぎ**: `docs/handoff.md`（新しい会話ではまずここを読む）
- **全体進捗**: `README.md`
- **コンテスト要項・費用調査**: `docs/contest-overview-and-cost.md`
- **環境構築ログ**: `docs/setup-guide.md`

## 記憶の更新ルール
- 企画の決定事項や設計変更は `docs/` に残し、フェーズが進んだら `docs/handoff.md` と `README.md` を更新する。
- 認証情報・パスワード・トークンは絶対にファイルやコミットへ書き込まない。
