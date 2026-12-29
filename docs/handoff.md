# Zenn Microsoft Fabric コンテスト 2026：引き継ぎメモ（Phase 3 完了 → Phase 4 記事ドラフト完成・推敲フェーズ）

更新日: 2026年12月29日

このファイルは、現在の到達点と次に実施する **Phase 4（Zenn 応募記事の最終推敲・公開・エントリー）** を即座に再開するための引き継ぎドキュメントです。

---

## 1. コンテスト基本情報 ＆ 検証環境（完全0円・課金リスクなし）
- **公式ページ**: https://zenn.dev/contests/microsoft-fabric-2026（応募締切: **2027年1月11日(月)** / 公開目標: **1月10日(日)**）
- **検証環境**: Entra ID `fabricadmin@<tenant>.onmicrosoft.com` / **Microsoft Fabric 無料試用版（60日間・2026/12/28開始・Azure課金経路ゼロ）**
- **機能制約**: Copilot / Data Agent / AI関数は試用版不可。**Lakehouse / Notebook / SQL Analytics Endpoint / SQL database in Fabric（上限3個） / User Data Functions（ASCII命名必須） / Power BI Direct Lake / API for GraphQL** で完全0円・100%再現可能な構成とする。

---

## 2. Phase 2 確定事項（2次リサーチ・並列プロトタイプ比較の結論）
公式ページ全43記事の競合調査および実データ全件（376ファイル・約380MB）の並列プロトタイプ検証を経て、**本命企画を Track B に確定**しました（Track B を完成させた上で、余力があれば共通OneLake基盤を活かして Track A のブラッシュアップ・姉妹記事化を検討）。

- **本命企画（Track B）**: **『B2B × B2C Revenue Rescue 基盤 ― 広告5,207万円監査・退職ドミノ×72時間の壁・CS埋没法人・アプリ `price: null` 障害を OneLake × UDF 書き戻しで救出』**
  - **実データで証明済みの5大発見（先行43記事と被りゼロ）**:
    1. **社名表記ゆれ名寄せ（4,092通り → 1,582社・一致率 67.48%→100.00%）**: 受注企業の97.3%がマルチタッチ（1回接触受注率 `3.7%` vs 7回以上 `34.5%`）。
    2. **Meta広告「698 CV の蜃気楼」**: 広告費428万円・媒体CV 698件なのに実受注3件（ROAS 46.4%・2026年2施策は受注0円）。完了済赤字5施策の純損失 `¥3,363,399`。
    3. **人事退職 × 営業SLA「72時間の壁」**: 退職者オーナー放置の現役リード1,432件（ホットMQL 276件）と **交渉中商談 `OP2609-1491 北斗不動産（¥831,200）`** を発見。スコア層別厳密推計による `>72h` 放置1,291件の期待逸失受注額は **`¥22,693,060`**。
    4. **CS埋没法人34件 ＋ 隠れ法人EC会員90名（累計購入584万円）**: インボイス領収書要求テキストから総務の立替オフィス需要を発掘。
    5. **Android `v5.4.0` `price: null` カゴ落ち復元（¥762,570）**: 被害会員の79%がプラチナ/ゴールドVIP（38名中30名）。さらに **当月残業25h超をブロックする労務ガードレール付き UDF 書き戻し** で現場アサインまで閉ループ化。
- **検証済み成果物**:
  - Track B レポート＆HTMLプレビュー: [reports/track_b/track_b_prototype_report.md](../reports/track_b/track_b_prototype_report.md) / [track_b_revops_preview.html](../reports/track_b/track_b_revops_preview.html)
  - Track A 控え検証資産: [reports/track_a/track_a_prototype_report.md](../reports/track_a/track_a_prototype_report.md) / [track_a_triage_preview.html](../reports/track_a/track_a_triage_preview.html)
  - 試用版制約＆スモークテスト資料: [docs/fabric-trial-feasibility.md](fabric-trial-feasibility.md)

---

## 3. Phase 3 進行中タスク（Fabric 実機構築ランブック）
詳細手順は **[docs/phase3-track-b-runbook.md](phase3-track-b-runbook.md)** を参照。

- [x] Track B 移植コード精査・バグ修正（基本7テーブルの Delta 保存追加、UDF引数整合）
- [x] Fabric 1クリックインポート用ノートブック生成（`scripts/prototype_track_b/nb_track_b_revenue_rescue.ipynb`）
- [x] **Step 1〜2**: `ws_contoso_fabric_2026`（試用版・4 CU・Japan West）/ `lh_contoso_revops` 作成 ＆ Notebook 自動展開で必須5フォルダ取得完了（`User-Agent` 付き `requests` 改善済み）
- [x] **Step 3〜4**: `nb_track_b_revenue_rescue.ipynb` 実機完走（12テーブル・`gold_revenue_rescue_actions: 78 rows`）＆ SQL分析エンドポイント検証（マルチタッチ受注率・金額がローカル実測と100%完全一致）
- [x] **Step 5-1 & 5-2**: `sqldb_contoso_ops`（`action_tickets` / `action_audit_log`）＋ `udf_contoso_actions`（`camelCase`引数・エイリアス `sqldbcontosoops`）公開＆正常書き戻し（`TKT-0001-1892D6`）・労務ガードレール発動（残業30.0hブロック）を実機実証完了
- [x] **Step 5-3 & Last-One-Mile 改修（Phase 3 完全完了！）**:
  - コード完全整合化: `nb_track_b_revenue_rescue.ipynb` をレポート完全一致の **82件（¥7,647,322）** ロジックへ更新、`udf_track_b_writeback.py` の再アサイン監査 `ticket_id` 厳密整合化、`sql_track_b_queries.sql` に OneLake ゼロETL閉ループ還流 View（`dbo.vw_rescue_actions_closed_loop`）を追加。
  - 実機 Power BI（`rpt_contoso_revops`）受賞レベル改修: KPIカード3枚、純損益チャート（Meta広告 `-2M` 赤字強調）、時系列昇順＆平均商談化率コンボチャートに加え、**Fabric Web エディタ上で Translytical Task Flow ボタン（`救出チケット起票 (UDF)` → `udf_contoso_actions.dispatch_rescue_ticket` 全10引数バインド）まで実装・実クリック起票（`TKT-0002-8B1AE5` `AD_PAUSE_REQUESTED`）実証完了**。
  - 実機知見の発見: `sqldb_contoso_ops` で `MERGE`/`UPDATE` すると OneLake ミラーに Delta Deletion Vector（`deletion_vector_*.bin`）が生成され Lakehouse テーブルショートカットではグレーアウトするため、SQL 分析エンドポイントの `[+ ウェアハウス]` による 3部構成 Cross-DB View（`dbo.vw_rescue_actions_closed_loop`）または `API for GraphQL`（3ms応答）が最適解であることを実証・記事反映済み。
- [ ] **Phase 4（12/29〜1/10公開目標）**:
  - [x] 実機スクリーンショット6枚＋ライト系カスタム図解4枚（計10枚）を `images/microsoft-fabric-2026-revenue-rescue/` へ整備・文字検品完了
  - [x] AI臭を排除した自然な技術記事へ全面リライト: `articles/microsoft-fabric-2026-revenue-rescue.md`
  - [x] GitHub 公開リポジトリ（`https://github.com/toshi8/zenn-microsoft-fabric-2026`）整備・記事内リンク反映
  - [ ] Zenn プレビュー最終確認 → `published: true` 化・公開 ＆ コンテスト公式ページからエントリー紐づけ
