# Zenn × Microsoft Fabric コンテスト 2026：5部署横断 Revenue Rescue（売上救出）基盤

Zenn 公式コンテスト「[データの取り込みから可視化、業務アプリ構築まで、Microsoft Fabric で『おもしろい』を作ってみよう](https://zenn.dev/contests/microsoft-fabric-2026)」応募プロジェクトの再現用コード・検証レポート一式です。

![Microsoft Fabric 双方向 RevOps アーキテクチャ](images/microsoft-fabric-2026-revenue-rescue/fig02_architecture_closed_loop.jpg)

## プロジェクト概要

各部署のダッシュボード単体では「異常なし」に見えていた5領域データ（営業・広告、人事・勤怠、CS問い合わせ、アプリ操作ログ、EC注文・価格履歴）を **Microsoft Fabric 無料試用版（60日間・0円・Mac Webブラウザのみ）** の OneLake 上で横断結合し、年間3,000万円超の売上漏出を特定。さらに Power BI Web レポート上のボタン1クリックから、**当月残業25時間超の過重労働をブロックする労務ガードレール付き Python User Data Functions (UDF)** 経由で **Fabric SQL Database** へ救出チケットを書き戻す双方向 RevOps 基盤を構築しています。

### すぐ試せる主要ファイル（Track B 本命構成）

- **Zenn 記事原稿**: [`articles/microsoft-fabric-2026-revenue-rescue.md`](articles/microsoft-fabric-2026-revenue-rescue.md)
- **Fabric 1クリック再現ノートブック（公式ZIP自動取得＋全12 Deltaテーブル構築）**: [`scripts/prototype_track_b/nb_track_b_revenue_rescue.ipynb`](scripts/prototype_track_b/nb_track_b_revenue_rescue.ipynb)（PySpark ソース版: [`fabric_notebook_track_b.py`](scripts/prototype_track_b/fabric_notebook_track_b.py)）
- **SQL 分析エンドポイント検証クエリ ＆ SQL Database DDL / Cross-DB View**: [`scripts/prototype_track_b/sql_track_b_queries.sql`](scripts/prototype_track_b/sql_track_b_queries.sql)
- **労務ガードレール付き Translytical 書き戻し User Data Functions**: [`scripts/prototype_track_b/udf_track_b_writeback.py`](scripts/prototype_track_b/udf_track_b_writeback.py)
- **実機20分再現ランブック**: [`docs/phase3-track-b-runbook.md`](docs/phase3-track-b-runbook.md)
- **実データ150万行の検証詳細レポート**: [`reports/track_b/track_b_prototype_report.md`](reports/track_b/track_b_prototype_report.md)

## ディレクトリ構成

```text
zenn-microsoft-fabric-2026/
├── articles/
│   └── microsoft-fabric-2026-revenue-rescue.md # Zenn応募記事原稿
├── images/
│   └── microsoft-fabric-2026-revenue-rescue/   # アーキテクチャ図解4枚＋実機エビデンススクショ6枚
├── scripts/
│   ├── prototype_track_b/                      # 本命 Track B コード一式（.ipynb / PySpark / T-SQL / UDF）
│   ├── prototype_track_a/                      # 比較検証 Track A コード一式（CSハブ×工場IoT×店舗分析）
│   └── fabric_smoke_test/                      # 試用版スモークテスト用 DDL・Eventstream 再生スクリプト
├── reports/
│   ├── track_b/                                # Track B 実測メトリクスJSON・検証報告書・HTMLプレビュー
│   └── track_a/                                # Track A 実測メトリクスJSON・検証報告書・HTMLプレビュー
└── docs/
    ├── phase3-track-b-runbook.md               # Fabric 無料試用版での構築・再現手順書
    ├── fabric-trial-feasibility.md             # 試用版機能制約まとめ
    ├── contest-overview-and-cost.md            # コンテスト要項・0円運用調査
    └── handoff.md                              # プロジェクト進行メモ
```

## データセット出典・ライセンス

本リポジトリのコードおよび分析は、以下の公式ダミーデータセットを対象としています（大容量の生データ `data/` 本体はリポジトリに含めていません。Notebook 実行時に公式配信元から自動取得・展開されます）。

> 出典：Zenn × Microsoft Fabric 記事投稿コンテスト ダミーデータ（日本マイクロソフト株式会社）, CC BY 4.0
