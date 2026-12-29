# Microsoft Fabric 無料試用版（Trial Capacity）技術フィージビリティ ＆ 実機スモークテストガイド

作成日: 2026年12月28日

本ドキュメントは、企画絞り込み（2次リサーチ）の一環として、**Microsoft Fabric 無料試用版（60日間・0円）** で利用可能な機能・実機特有の制約（ハマりどころ）・および本実装前に15分で完了できる**実機スモークテスト手順**を整理したものです。

---

## 1. 無料試用版での機能別フィージビリティ一覧（Microsoft Learn 裏取り済）

| Fabric 機能 / ワークロード | 試用版可否 | 判明した重要な制約・設計上の必須ガードレール | Track A / B での役割 |
| :--- | :---: | :--- | :--- |
| **Lakehouse / OneLake** | **⭕ 利用可** | 1TBまで利用可。`TIMESTAMP_NTZ` 型は SQL 分析エンドポイントで非表示になるため `spark.sql.session.timeZone = "UTC"` 固定で標準 `timestamp` として扱う。 | Bronze（生ファイル）〜 Silver / Gold（Delta Table）の中核 |
| **Notebook (PySpark / Python)** | **⭕ 利用可** | セッション単位で `%pip install janome scikit-learn openpyxl` 等が可能。ただし Built-in AI Functions / Copilot は試用版では利用不可。 | 非構造テキスト分類・JSONスキーマ統合・名寄せ・特徴量計算 |
| **Eventstream + Eventhouse (KQL)** | **⭕ 利用可** | カスタムエンドポイント（Event Hub互換SAS接続文字列）からリアルタイム投入可能。Eventhouse の **OneLake Availability** をONにすると KQL テーブルが OneLake Delta として自動公開され Lakehouse からショートカット参照可能。 | Track A の1分センサー異常検知（`series_decompose_anomalies`）やアプリログストリーム |
| **SQL database in Fabric** | **⭕ 利用可** | **試用版容量あたり最大3データベースまで**作成可能。**削除したDBと同名での再作成不可**。特殊文字や日本語名を避け **半角英数字とアンダースコアのみ**（例：`contoso_ops_db`）で命名すること。 | 業務アプリの書き戻し先（OLTP：`action_tickets` テーブル）＋ OneLake 自動ミラーリング |
| **User Data Functions (UDF) + Power BI Translytical Task Flows** | **⭕ 利用可** | **【最重要の罠】接続するリソース名（ワークスペース内の Lakehouse / SQL DB / UDF 自体）に日本語（非ASCII文字）や波括弧が含まれると接続エラーになる**ため、必ず英語スネークケースで統一する。また関数 Publish 後 **最低2分間のクールダウン制限** あり。一部リージョン非対応の場合あり。 | Power BI レポート上のボタン＋テキストスライサーから直接 Python 関数を叩いて SQL DB に書き戻すネイティブ業務アプリ |
| **API for GraphQL** | **⭕ 利用可** | Lakehouse（SQL分析エンドポイント）がソースの場合は **Read-Only（Queryのみ）**。一方、**`SQL database in Fabric` をソースにすると Query だけでなく Mutation（INSERT / UPDATE / DELETE）もネイティブ自動生成**される！Eventhouse 直接接続は非対応（OneLake経由にする）。 | 自作フロントエンド（Web業務アプリ）を作る場合のバックエンドAPI（UDFの代替・併用ルートとしても最強） |
| **Copilot / Data Agent / AI Functions** | **❌ 利用不可** | 無料試用版ではブロックされる。すべて Notebook 内の Python OSS（形態素解析・TF-IDF・軽量モデル）またはローカル MCP クライアント側 LLM で代替する設計とする。 | 使用しない（0円・100%再現性を担保） |

---

## 2. 命名規則の絶対ルール（UDF / GraphQL / SQL エンドポイント事故防止）

実機検証・本実装ともに、ワークスペース内のアイテム名はすべて **ASCII（英小文字・数字・アンダースコア）** に統一します。

- ワークスペース名: `ws_contoso_fabric_2026`
- Lakehouse 名: `lh_contoso_medallion`
- Eventhouse 名: `eh_contoso_rti`
- Eventstream 名: `es_contoso_telemetry`
- SQL database 名: `sqldb_contoso_ops`（※3個上限のため1つに集約し、スキーマ/テーブルで分ける）
- User Data Functions 名: `udf_contoso_actions`
- API for GraphQL 名: `gql_contoso_ops`

---

## 3. 実機スモークテスト手順（所要約15分）

本実装に入る前に、`https://app.fabric.microsoft.com/`（組織アカウント `fabricadmin@<tenant>.onmicrosoft.com`）で以下の4点だけ疎通確認を行います。

### Step 1: 試用版ワークスペース作成とリージョン確認
1. Fabric ポータル左メニュー **［ワークスペース］→［+ 新しいワークスペース］** を開く。
2. 名前を `ws_contoso_fabric_2026` とし、**［ライセンス モード］で［試用版］** を選択して作成する。
3. **［新しい項目］** パネルを開き、以下が表示・作成できるか目視確認する：
   - `Lakehouse`
   - `SQL database`（プレビュー表記含む）
   - `User data functions`
   - `Eventhouse` / `Eventstream`
   - `API for GraphQL`

### Step 2: `SQL database in Fabric` + 書き戻しテーブル作成テスト
1. `sqldb_contoso_ops` を作成する。
2. クエリエディタが開いたら、`scripts/fabric_smoke_test/smoke_test_ops_db.sql` の DDL を実行し、`dbo.action_tickets` テーブルが作成できることを確認する。

### Step 3: `User Data Functions` または `API for GraphQL` の書き戻し疎通
- **ルート1（Power BI ネイティブ書き戻し）**:
  1. `udf_contoso_actions` を作成し、**［接続の管理］** から `sqldb_contoso_ops` を追加（エイリアス `opsdb`）。
  2. サンプル Python 関数で `INSERT INTO dbo.action_tickets ...` をテスト実行し、1行入るか確認。
- **ルート2（GraphQL Webアプリ書き戻し・フォールバック兼発展ルート）**:
  1. `gql_contoso_ops` を作成し、データソースに `sqldb_contoso_ops` の `dbo.action_tickets` を選択。
  2. GraphQL エディタ上で `createAction_ticket` ミューテーションが自動生成され、1行 INSERT できるか確認。

### Step 4: `Eventstream` → `Eventhouse` ストリーム疎通（Track A 採用時）
1. ローカルで `scripts/fabric_smoke_test/replay_jsonl_to_eventstream.py --dry-run`（または公式 `tools/replay_sensor_to_eventstream.py --dry-run`）が動作することを確認。
2. `es_contoso_telemetry`（カスタムエンドポイント → `eh_contoso_rti` 直接インジェスト）を発行し、`--limit 5` で5件送信して KQL テーブルに着弾することを確認（※接続文字列は絶対に `.env` 管理とし、画面キャプチャ時はマスクする）。
