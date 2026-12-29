# Phase 3: Track B（B2B×B2C Revenue Rescue 基盤）Fabric 実機構築ランブック

更新日: 2026年12月29日  
対象環境: **Microsoft Fabric 無料試用版（60日間・完全0円）** — `https://app.fabric.microsoft.com/`  
アカウント: `fabricadmin@<tenant>.onmicrosoft.com`

> **命名の絶対ルール**: User Data Functions (UDF) の接続エラーを防ぐため、**ワークスペース内のアイテム名はすべて半角英小文字・数字・アンダースコア（ASCIIのみ）** で作成します。

---

## 全体マップ（所要目安：初回セットアップ〜実機疎通まで約45〜60分）

1. **Step 1（5分）**: 試用版ワークスペース `ws_contoso_fabric_2026` ＆ Lakehouse `lh_contoso_revops` 作成
2. **Step 2（10分）**: Track B 必須の **5フォルダのみ（約237MB）** を OneLake `Files` へアップロード
3. **Step 3（10分）**: 1クリックインポート用ノートブック `nb_track_b_revenue_rescue.ipynb` をインポート＆全セル実行（Silver / Gold Delta テーブル12本を一括生成）
4. **Step 4（10分）**: SQL 分析エンドポイントで `sql_track_b_queries.sql` の主キー制約＆検証クエリを実行（実測値の一致確認）
5. **Step 5（15〜20分）**: `sqldb_contoso_ops`（Fabric SQL Database）＋ `udf_contoso_actions`（User Data Functions）＋ Power BI（Direct Lake × Translytical Task Flows 書き戻しボタン）または `gql_contoso_ops`（API for GraphQL）を接続して書き戻し閉ループを完成！

---

## Step 1: ワークスペースと Lakehouse の作成

1. `https://app.fabric.microsoft.com/` に `fabricadmin@<tenant>.onmicrosoft.com` でサインイン。
2. 左メニュー **［ワークスペース］→［+ 新しいワークスペース］**：
   - 名前: **`ws_contoso_fabric_2026`**
   - 詳細設定 → ライセンス モード: **［試用版］** を選択して **［適用］**。
3. `ws_contoso_fabric_2026` 内で **［+ 新しい項目］→［レイクハウス（Lakehouse）］**：
   - 名前: **`lh_contoso_revops`**

---

## Step 2: 必要5フォルダの OneLake アップロード（時短ポイント！）

全8フォルダ（380MB）のうち、Track B で使うのは以下の **5フォルダのみ（約237MB）** です（`02_manufacturing_iot` 112MB、`05_facility_energy` 28MB、`07_excel_reports` 251ファイルは不要なのでアップロード時間を大幅短縮できます）。

`lh_contoso_revops` のエクスプローラーで **［Files］の「…」→［アップロード］→［フォルダーのアップロード］** から、ローカルの `/Users/toshi/Developer/contests/zenn-microsoft-fabric-2026/data/contoso-coffee-dummy-data/data/` 配下の以下5フォルダを順にアップロードしてください：

1. `03_sales_marketing`（2.9MB — 最速）
2. `06_customer_support`（11MB）
3. `04_hr_attendance`（28MB）
4. `08_app_logs`（80MB）
5. `01_retail_ec`（115MB）

> **確認ポイント**: `Files/` の直下に `01_retail_ec`, `03_sales_marketing`, `04_hr_attendance`, `06_customer_support`, `08_app_logs` の5フォルダが見えていればOKです（`data/` を1段挟まないように注意）。

---

## Step 3: Notebook インポート ＆ 全セル実行（Bronze → Silver → Gold 一括構築）

1. `ws_contoso_fabric_2026` の画面上部 **［インポート］→［ノートブック］→［このコンピューターから］** をクリック。
2. リポジトリ内の **[scripts/prototype_track_b/nb_track_b_revenue_rescue.ipynb](../scripts/prototype_track_b/nb_track_b_revenue_rescue.ipynb)** を選択してアップロード。
3. インポートされたノートブックを開き、左ペインの **［レイクハウス］→［追加］→［既存のレイクハウス］→ `lh_contoso_revops`** を既定のレイクハウスとしてアタッチする。
4. 上部の **［すべて実行（Run all）］** をクリック（Spark セッション起動含め約2〜4分で完了）。
5. 完了後、左ペインの `Tables` を更新（リフレッシュ）し、以下の **12テーブル** が生成されていることを確認：
   - 基本テーブル（7）: `opportunities`, `b2b_orders`, `customers`, `employees`, `departments`, `subscriptions`, `products`
   - Silver テーブル（2）: `silver_leads_resolved`, `silver_app_events_keyed`
   - Gold テーブル（3）: `gold_campaign_true_roi`, `gold_hr_sla_monthly`, `gold_revenue_rescue_actions`

> **記事用スクショ推奨①**: `Tables` 一覧と、最終セルの出力 `Saved gold_revenue_rescue_actions: XX rows` をスクショして `reports/track_b/` に保存しておくと記事映えします。

---

## Step 4: SQL 分析エンドポイントでの主キー制約 ＆ 分析クエリ検証

1. `lh_contoso_revops` 画面右上のドロップダウンを **［レイクハウス］→［SQL 分析エンドポイント］** に切り替える。
2. **［新しい SQL クエリ］** を開き、[scripts/prototype_track_b/sql_track_b_queries.sql](../scripts/prototype_track_b/sql_track_b_queries.sql) の **PART 1（主キー制約 DDL）** と **PART 2-A〜2-D** を順に実行する。
3. 以下の実測値が出ればローカルプロトタイプと 100% 一致確認完了！
   - PART 2-A（マルチタッチ企業リフト）: 1回接触受注率 `3.70%` vs 7回以上 `34.48%`（計 1,582社・¥337,455,200）
   - PART 2-B（赤字広告監査）: Meta広告 2026年2施策（`CP022`, `CP023`）が受注 `¥0`、ワースト1位 `CP025` が `-¥1,019,573`
   - PART 2-C（72時間の壁・スコア層別推計）: 期待逸失商談 `+106.0件`、期待逸失受注額 `¥22,693,060`
   - PART 2-D（Android 5.4.0 VIP復元）: `naive_logged_cart_jpy = 0` なのに `master_restored_cart_jpy` で被害額とプラチナ/ゴールド会員が復元される

---

## Step 5: オペレーショナル書き戻し基盤（SQL Database + User Data Functions + Power BI）

### 5-1. `SQL database in Fabric` 作成
1. `ws_contoso_fabric_2026` で **［+ 新しい項目］→［SQL データベース］** を作成。
   - 名前: **`sqldb_contoso_ops`**（※試用版は最大3個まで・削除後同名不可なのでスペルに注意！）
2. クエリエディタで [sql_track_b_queries.sql](../scripts/prototype_track_b/sql_track_b_queries.sql) の **PART 3**（`dbo.action_tickets` と `dbo.action_audit_log` の CREATE TABLE）を実行。

### 5-2. `User Data Functions` 作成 ＆ 労務ガードレール付き書き戻しテスト
1. `ws_contoso_fabric_2026` で **［+ 新しい項目］→［ユーザー データ機能（User data functions）］** を作成。
   - 名前: **`udf_contoso_actions`**
2. 画面上部 **［接続の管理（Manage connections）］→［データ接続の追加］** から **`sqldb_contoso_ops`** を選択（エイリアス名が `sqldb_contoso_ops` になっていることを確認）。
3. 開発モードで `function_app.py` の中身を [scripts/prototype_track_b/udf_track_b_writeback.py](../scripts/prototype_track_b/udf_track_b_writeback.py) で置き換え、**［発行（Publish）］** をクリック（※発行後2分間のクールダウンあり）。
4. **［テスト］** パネルで `dispatch_rescue_ticket` を実行し、2パターンを検証：
   - **正常系**（`assignee_oct_ot_hours = 6.5`）→ `dbo.action_tickets` と `dbo.action_audit_log` に1行ずつ書き込まれる！
   - **ガードレール発動系**（`assignee_oct_ot_hours = 30.0`）→ `労務ガードレール警告` エラーでブロックされる！（※記事のハイライトスクショ！）

### 5-3. Power BI（Direct Lake × Translytical Task Flows）または `API for GraphQL` 接続
- **Power BI 側**: `lh_contoso_revops` の Gold テーブル（Direct Lake）＋ `sqldb_contoso_ops.dbo.action_tickets`（DirectQuery）をレポートに配置し、ボタンのアクション種別を **［データ関数（Data function）］** に設定して `udf_contoso_actions / dispatch_rescue_ticket` へ各列（`action_id`, `target_name`, `recommended_assignee_id`, `assignee_oct_ot_hours` 等）とテキストスライサー（`action_note`）をバインドする。
- **（任意の発展）`API for GraphQL`**: `gql_contoso_ops` を作成し、`sqldb_contoso_ops` をソースに追加すれば、`createAction_ticket` / `updateAction_ticket` の Mutation API もノーコードで即時公開可能。
