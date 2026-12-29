---
title: "Power BIから残業25h超のアサインを止める：Microsoft Fabricで作る5領域横断の売上救出基盤"
emoji: "☕"
type: "tech"
topics: ["microsoftfabric", "powerbi", "pyspark", "dataengineering", "azure"]
published: false
---

## はじめに：単体集計だと「被害0円・広告絶好調」に見えるデータたち

アプリ操作ログで障害時のカゴ落ち金額を `SUM(price)` すると `0円`。広告管理画面では Meta広告がコンバージョン（CV）698件・獲得単価（CPA）6,129円で全媒体トップクラスの効率。

架空のコーヒー企業「Contoso Coffee」の配布データ（全376ファイル・約380MB）を領域ごとに単体で見ている限り、どのチームもそれなりに順調に見えます。ところが、5領域のデータ（営業・広告、人事・勤怠、CS問い合わせ、アプリ操作ログ、EC注文・価格履歴）を Microsoft Fabric の OneLake で横串結合してみると、部門のつなぎ目で **総額3,000万円超の売上死角**（過去2年間の機会損失推計 2,269万円を含む）が起きていました。

![部署別サイロの死角とMicrosoft Fabricによる売上救出の全体像](/images/microsoft-fabric-2026-revenue-rescue/fig01_concept_silo_blindspot.jpg)
*各管理画面では正常に見えるKPIの裏で起きていた売上漏出と、OneLake横断結合から現場書き戻しまでの全体像*

もちろん、過去に放置されたリードの逸失分は今からタイムマシンで取り戻せません。実務で大事なのは、構造原因を特定したうえで **「今この瞬間に手を打てる案件」だけを抽出して現場へ戻すこと** です。さらに、ただ営業へタスクを投げ込むだけでは特定の担当者に負荷が偏り、残業過多と対応遅れが再発します。

そこで本記事では、**Microsoft Fabric 無料試用版（60日間・0円・Mac のブラウザのみ）** を使い、5領域データから抽出した **即日介入可能な優先82アクション（期待救出価値 7,647,322円）** に対し、Power BI 上のボタン1クリックで **「SQL DB 内の残業時間と抱え込み件数を検証し、予測負荷25時間超の担当者への起票をブロックする」** 双方向の業務アプリ基盤（RevOps 基盤）を構築しました。

### 5領域横断で見つかった「過去の死角規模」と「今から救える82件」

過去の累積損失（推計含む）と、今回 `gold_revenue_rescue_actions` キューに載せて即時起票できる金額を明確に分けて整理すると以下の通りです。

| 領域 | OneLake 横断結合テーブル | 単体データでは見えなかった構造原因 | 発覚した過去の損失・埋没規模 | 即時救出キュー計上（全82件） |
| :--- | :--- | :--- | :--- | :--- |
| **① 名寄せと広告監査** | `leads` × `opportunities` × `b2b_orders` × `ad_spend_daily` | 社名表記ゆれ（4,092→1,582社）で商談の32.5%が未紐付け。Meta広告5本は実受注3件の大赤字（2026年2本は受注0円） | 完了済赤字5施策の純損失<br>-3,363,399円 | 赤字5施策の停止・予算再配分（5件）<br>**期待改善額 3,363,399円** |
| **② 人事×72時間の壁** | `employees` × `attendance` × `resignations` × `leads` | IS課4〜5名に展示会流入と退職（課長不在54日）が重なり72h超放置が急増。退職者名義の現役商談・MQLも放置 | 72h超放置1,291件の逸失推計<br>22,693,060円 *(スコア層別)* | 退職放置の交渉中商談1件＋未接触7件＋放置有望MQL上位20件（計28件）<br>**期待受注額 2,216,479円** |
| **③ CS埋没法人需要** | `inquiries.jsonl` × `leads` × `orders` × `customers` | 営業スパム198件を除いたCS票にSFA未連携の法人相談34件が残存（別に会社名領収書を求める隠れ法人会員90名も確認） | 未連携創出商談 613万円<br>隠れ法人累計購入 584万円 | SFA未連携の直接法人相談（34件）<br>**期待受注額 1,445,657円** |
| **④ アプリ `price:null` 復元** | `08_app_logs` × `product_price_history` × `orders` × `customers` | `Android 5.4.0` 決済障害時のカゴ落ち294明細がすべて `price: null`。価格履歴期間結合と `order_id` 逆引きでVIP特定 | カゴ落ち復元総額 762,570円<br>（障害直撃 280,820円・38名） | 決済タイムアウト直撃の上位VIP会員フォロー（15件）<br>**期待防衛価値 621,787円** |
| **合計** | **全5領域 → 12 Delta テーブル** | — | **死角総額 約3,000万円超** | **優先82件 / 7,647,322円** |

---

## 1. アーキテクチャ設計：なぜこのコンポーネント構成にしたか

複数部門の文脈を OneLake で揃える「分析レーン（上段）」と、意思決定を業務トランザクションへ戻す「書き戻しレーン（下段）」をコの字の閉ループで分離しました。

![Microsoft Fabric 双方向 RevOps アーキテクチャ構成図](/images/microsoft-fabric-2026-revenue-rescue/fig02_architecture_closed_loop.jpg)
*上段で5領域データを統合・可視化し、下段の Translytical UDF（残業25hガードレール付き）から Fabric SQL Database へ書き戻して還流する2レーン構成*

- **上段（分析・検知レーン）**: 5領域の CSV / JSONL / JSON を `lh_contoso_revops`（Lakehouse）に格納し、PySpark ノートブックで名寄せ・期間結合を行って Gold Delta マートを作成。コピーなしの **Direct Lake** で Power BI Web レポートへ直結します。
- **下段（業務書き戻し・還流レーン）**: レポート上のボタンから **Translytical Task Flows** で Python の **User Data Functions (`udf_contoso_actions`)** を呼び出し、SQL DB 内の残業負荷検証を通過したチケットだけを **Fabric SQL Database (`sqldb_contoso_ops`)** に `MERGE` 起票します。起票結果は **API for GraphQL**（実測3ms）で外部配信しつつ、SQL 分析エンドポイントの Cross-DB View で分析側へゼロETL還流させています。

### あえて使わなかった機能とその理由

1. **Copilot / LLM（AI関数）を使わず、決定論的な PySpark で組んだ理由**
   Fabric の60日間無料試用版では Copilot や AI Skill が制限されており、依存すると試用版ユーザーが再現できません。また金額監査や社名名寄せでは、実行ごとに結果が揺れる LLM よりも、Unicode NFKC 正規化や価格有効期間の結合で「何回走らせても1円単位で同じ数字が出る」パイプラインにする方が実務に適しています。
2. **Eventstream / KQL（リアルタイム基盤）を入れなかった理由**
   工場センサーの監視なら秒単位のストリーミングが必須ですが、日次広告費や営業リード、勤怠の突合に常時ストリーミングを張るのは容量（CU）コストに対して過剰です。この領域の本当のボトルネックはデータの秒速取り込みではなく「レポートを見た後に誰もチケットを切らないこと」にあるため、Lakehouse と OLTP（Fabric SQL Database）の直結に絞りました。

---

## 2. 実装①：社名表記ゆれの名寄せと「Meta広告 698 CV」の監査

最初に `leads.csv`（10,547件）と `opportunities.csv`（1,602商談）を社名で突合した際、完全一致では 67.48% しかマッチせず、521商談が浮きました。たとえば「株式会社スミレシステムズ」（計17リード・2件受注で128.3万円）は、`株式会社 スミレシステムズ`、`スミレシステムズ 様`、`(株)スミレシステムズ`、`ｽﾐﾚｼｽﾃﾑズ株式会社` など7通りの別名に分裂していました。

そこで Silver 層（`silver_leads_resolved`）にて、`unicodedata.normalize("NFKC", ...)` による半角カナ・全角英数統一と、空白・敬称・前後26種の法人格を反復除去する正規化キーを作成しました。

```python
# scripts/prototype_track_b/fabric_notebook_track_b.py より抜粋
@F.udf(returnType=T.StringType())
def normalize_company_key_udf(raw_name: str) -> str:
    if not raw_name:
        return ""
    s = unicodedata.normalize("NFKC", raw_name).lower()
    s = re.sub(r"\s+", "", s)
    s = re.sub(r"(様|御中|殿|さま)$", "", s)
    changed = True
    while changed:
        changed = False
        for pat in CORP_PATTERNS:  # 株式会社, (株), 医療法人社団 など26種
            s_new = re.sub(pat + "$", "", re.sub("^" + pat, "", s))
            if s_new != s:
                s, changed = s_new, True
    return s.strip("・-ー_ ")
```

これでユニーク社名は **4,092通り → 1,582社** に収束し、商談マスタとの一致率は 100.00%（誤統合ゼロ）になりました（※実運用で旧社名や支店名が混ざる場合は、2段目に法人番号API照合を置き、`@F.pandas_udf` 化で高速化するのが実用的です）。

![Lakehouse SQL分析エンドポイントでのマルチタッチ受注分析結果](/images/microsoft-fabric-2026-revenue-rescue/02_sql_endpoint_multitouch.jpg)
*`lh_contoso_revops` の SQL 分析エンドポイント実行画面。1回接触企業の受注率 3.70% に対し、7回以上接触した企業（728社）は受注率 34.48% で B2B売上の70.3%（2.37億円）を占める*

名寄せ後に広告費（総額 5,207万円・全46施策）から B2B 受注までを繋いだ `gold_campaign_true_roi` を集計すると、媒体管理画面の CV 数（7,052件）と実リード数（6,008件）に 1,044件の乖離がありました。特に Meta広告は管理画面上 **698 CV・見かけCPA 6,129円** と優秀に見えるのに、2年間で428万円を投じて実受注はわずか3件（ROAS 46.38%）でした。

| ワースト順 | 施策ID | キャンペーン名（媒体） | 期間 | 広告費 | 媒体CV | 実受注 | 受注売上 | ROAS | 純損益 |
| :---: | :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | `CP025` | ビジネスSNS広告 LinkedIn 2025-08 | 25/08-09 | ¥1,229,573 | 51件 | 1件 | ¥210,000 | 17.08% | **-¥1,019,573** |
| 2 | `CP022` | SNS広告 Meta 新年度オフィス 2026 | 26/03-04 | ¥888,113 | 158件 | **0件** | **¥0** | 0.00% | **-¥888,113** |
| 3 | `CP023` | SNS広告 Meta 秋の福利厚生見直し 2026 | 26/09-10 | ¥866,962 | 126件 | **0件** | **¥0** | 0.00% | **-¥866,962** |
| 4 | `CP020` | SNS広告 Meta 新年度オフィス | 25/03-04 | ¥887,507 | 142件 | 1件 | ¥390,000 | 43.94% | **-¥497,507** |
| 5 | `CP021` | SNS広告 Meta 秋の福利厚生見直し | 25/09-10 | ¥867,244 | 151件 | 1件 | ¥776,000 | 89.48% | **-¥91,244** |

*(※2026年10月開始の検索広告 `CP017`, `CP018` は商談23件が進行中で検討リードタイム途上のため、停止対象から除外しています)*

完了済み赤字5施策（純損失 -3,363,399円）を停止し、ROAS 707.7% の Google 検索広告などへ再配分するアクションを救出キューの最上位に入れています。

---

## 3. 実装②：人事データと繋いでわかった「72時間の壁」と放置商談

リード獲得から初回接触までの時間別に商談化率を切ると、24時間以内（7,092件）の **17.99%** に対し、72時間超（1,291件）では **6.82%** と約2.6分の1に落ちていました。

なぜ特定月に72時間超の放置が急増したのかを調べるため、`04_hr_attendance`（従業員・日次勤怠・退職）を月次結合（`gold_hr_sla_monthly`）したところ、インサイドセールス課（`D202`）が常時4〜5名体制しかなく、大型展示会の流入月と退職が重なっていたことがわかりました。

- **2025年4月（放置率 38.6%）**：前月平均残業18.9hの直後に春の東京展示会（347件）が流入し、主力IS `E10112` が退職申出
- **2025年10月（放置率 45.4%）**：秋の展示会等で1人あたり月163.4件（通常の2倍超）が殺到
- **2026年7月〜10月（課長不在の54日間）**：夏の展示会直後に IS課長 `E10110` が退職（9/5最終出社）し、10/29の後任入社までマネジメント空白が発生。さらに第一営業課の `E10102` も10/5に退職

月次24ヶ月（`n = 24`）における IS 1人あたりリード数と72時間超放置率の相関係数は `r = +0.8617` です。展示会の商談化率が7.51%と低かったのは名刺の質ではなく、8割のリードが72時間以上寝かされていたためでした。リードスコアを5階層に分けて品質差を統制した反実仮想推計では、過去1,291件の遅れによる期待逸失受注額は 22,693,060円（95%信頼区間：1,171万〜3,252万円）にのぼります。

そして過去だけでなく、退職者IDと現役SFAデータを突合すると **今から救える現役案件** がそのまま残っていました。

1. **退職者名義の交渉中商談**：10月5日に退職した `E10102` 名義のまま、受注確度80%「交渉」ステージの **`OP2609-1491 北斗不動産株式会社`（見積 831,200円 / 期待値 664,960円）** が未引継ぎで残存
2. **退職IS 2名が抱えたままの現役リード 1,432件**：うち即営業連携すべき MQL が276件（スコア70点以上が55件）と、10月末時点の未接触リード7件

ここから交渉中商談1件、未接触7件、放置MQLのうちスコア上位20件を即時救出キューへ投入しています。

---

## 4. 実装③：アンチ結合と有効期間結合で解く「未連携CS票」と「`price: null` の0円誤認」

残る2領域（CS問い合わせ・アプリ操作ログ）は、単一テーブルでは金額や顧客IDが欠損しており、OneLake 上のマスタ結合パターンがそのまま効く箇所です。

### 1. CSテキストとSFAの `LEFT ANTI JOIN` で未連携法人34件を拾う
`inquiries.jsonl`（9,523件・うち未分類1,271件）から外部業者の営業スパム198件（SEO提案・業務提携案内）を除外したうえで、オフィスコーヒー導入や大口記念品注文の相談を抽出し、`leads.source_inquiry_id` と `LEFT ANTI JOIN` をかけました。結果、SFA未登録のまま埋もれていた直接法人案件が **34件**（過去CS経由リード実績から算出した期待受注額 1,445,657円）見つかりました（※これとは別に、個人EC注文で会社名宛インボイス領収書を求める「隠れ法人」会員90名・累計購入584万円も特定できています）。

### 2. 価格改定履歴との期間結合と `order_id` ブリッジで `SUM(price) = 0` を復元する
`08_app_logs`（旧 `v4.9.3` フラットJSONと新 `v5` ネストJSONを統合・重複排除後 134,227件）では、`2026-09-16` リリースの `Android 5.4.0` で決済タイムアウト（`PAYMENT_SDK_TIMEOUT`）が109回発生していました。

ところが、このカゴ落ち142セッションの `add_to_cart` 明細（294行）をそのまま `SUM(price)` すると **`0`** が返ってきます。生ログを確認すると `params.price` が全行 `null` で記録されており、ユーザー識別子も匿名の `member_id_hash` しかありません。そこで OneLake 上の EC マスタと2段階の結合を組みました。

![OneLake 3テーブル結合によるprice:null復元と匿名ハッシュ逆引き](/images/microsoft-fabric-2026-revenue-rescue/fig03_onelake_price_null_join.jpg)
*アプリログ単体では `params.price = null` のため0円に見えるカゴ落ちを、価格改定履歴マスタとの期間結合と過去注文の `order_id` ブリッジで復元・会員特定する流れ*

```python
# scripts/prototype_track_b/fabric_notebook_track_b.py より抜粋
# ① 過去に成功した purchase イベントの order_id と EC注文テーブルを繋いで匿名ハッシュを逆引き
member_bridge_df = (
    unified_events
    .where((F.col("event_name") == "purchase") & F.col("order_id").isNotNull() & F.col("member_id_hash").isNotNull())
    .select("member_id_hash", "order_id")
    .join(orders_df.where(F.col("customer_id").isNotNull()).select("order_id", "customer_id"), on="order_id")
    .select("member_id_hash", F.col("customer_id").alias("bridged_customer_id"))
    .dropDuplicates(["member_id_hash"])
)

# ② 価格改定履歴マスタ (product_price_history) とイベント発生日で有効期間結合 (SCD Type 2)
silver_app_events_df = (
    unified_events
    .join(
        pph_clean,
        on=(
            (F.col("product_id") == F.col("pph_product_id"))
            & (F.col("event_date") >= F.col("valid_from_dt"))
            & (F.col("valid_to_dt").isNull() | (F.col("event_date") < F.col("valid_to_dt")))
        ),
        how="left",
    )
    .join(prod_fallback, on=(F.col("product_id") == F.col("prd_id")), how="left")
    .join(member_bridge_df, on="member_id_hash", how="left")
    .withColumn("effective_price_jpy", F.coalesce("logged_price_jpy", "master_unit_price_jpy", "fallback_price_jpy", F.lit(0)))
    .withColumn("effective_line_amount_jpy", F.col("effective_price_jpy") * F.col("quantity"))
)
```

単価を復元すると、`Android 5.4.0` カゴ落ち総額は **762,570円**（うちタイムアウト直撃で未購入のまま離脱したセッションが **280,820円**）、逆引きできた被害会員38名のうち **30名（79%）がプラチナ・ゴールド会員** でした。このうちタイムアウト直撃かつ累計LTVの高い上位15名を、個別部門の補償スクリプトではなく全社共通の救出キュー `gold_revenue_rescue_actions` に統合しています。

---

## 5. 労務ガードレール付き Translytical UDF による業務書き戻し

全82件（期待救出価値 **7,647,322円**）を集約した `gold_revenue_rescue_actions` では、直近月の勤怠データから在籍中かつ残業が少ない担当者を部門別にラウンドロビンで初期割当しています。

ただし、初期割当が低残業でも「同じ担当者へ1日に何十件も連続でチケットを切る」ことや、「Power BI 側で複数行が選択された状態で数値列が合算されて渡ってくる」リスクがあります。そこで **User Data Functions (`udf_contoso_actions`)** のトランザクション内で、以下の2段ガードレールを実装しました。

1. **単一行選択チェック**：`selectedRowCount != 1` または空キーの場合は起票を拒否（Power BI 側の `SELECTEDVALUE` メジャーと対になる防御）
2. **SQL DB 側での残業台帳＋未完了チケット負荷の合算検証**：引数値をそのまま鵜呑みにせず、`sqldb_contoso_ops` 上の残業台帳（`dbo.employee_overtime_balances`）と、現在その担当者が抱えている未完了チケット件数（`dbo.action_tickets` を `SELECT COUNT(*)` し1件あたり `0.5h` 換算）を合算し、**予測残業負荷が `25.0時間` を超える場合は `UserThrownError` で DB 書き込みをブロック**

![過重労働を防ぐ労務ガードレール付きTranslytical UDF書き戻しフロー](/images/microsoft-fabric-2026-revenue-rescue/fig04_udf_hr_guardrail_flow.jpg)
*Power BI ボタンから呼び出された Python UDF が SQL DB 内の当月残業と未完了チケット件数を検証し、25.0時間超ならロールバックする*

```python
# scripts/prototype_track_b/udf_track_b_writeback.py より抜粋
MAX_MONTHLY_OVERTIME_GUARDRAIL_HOURS = 25.0
ESTIMATED_HOURS_PER_ACTIVE_TICKET = 0.5

@udf.connection(argName="sqlDB", alias="sqldbcontosoops")
@udf.function()
def dispatch_rescue_ticket(
    sqlDB: fn.FabricSqlConnection,
    actionId: str, actionCategory: str, targetId: str, targetName: str,
    urgency: str, expectedRescueValueJpy: int,
    assigneeEmployeeId: str, assigneeName: str, assigneeDepartment: str,
    assigneeOctOtHours: float, actionNote: str = "",
    operatorUpn: str = "revops-lead@contoso-coffee.co.jp",
    selectedRowCount: int = 1,
) -> str:
    if selectedRowCount != 1 or not actionId.strip():
        raise fn.UserThrownError("単一行選択ガード: テーブルから起票対象を1行だけ選択してください。")

    conn = sqlDB.connect()
    cursor = conn.cursor()
    try:
        # 1. SQL DB 側の勤怠残業台帳（同期済みの場合）から権威ある実績残業時間を取得
        cursor.execute(
            "IF OBJECT_ID('dbo.employee_overtime_balances', 'U') IS NOT NULL "
            "SELECT CAST(recorded_ot_hours AS FLOAT) FROM dbo.employee_overtime_balances WHERE employee_id = ? "
            "ELSE SELECT CAST(NULL AS FLOAT);",
            (assigneeEmployeeId,),
        )
        ot_row = cursor.fetchone()
        base_ot = float(ot_row[0]) if (ot_row and ot_row[0] is not None) else float(assigneeOctOtHours)

        # 2. 既にアサイン済みの未完了チケット件数を DB から数え、予測負荷（+0.5h/件）を算出
        cursor.execute(
            "SELECT COUNT(*) FROM dbo.action_tickets "
            "WHERE assignee_employee_id = ? AND action_id <> ? "
            "AND ticket_status IN ('ASSIGNED', 'AD_PAUSE_REQUESTED', 'IN_PROGRESS');",
            (assigneeEmployeeId, actionId),
        )
        active_cnt = int(cursor.fetchone()[0])
        projected_ot = round(base_ot + active_cnt * ESTIMATED_HOURS_PER_ACTIVE_TICKET, 1)

        if projected_ot > MAX_MONTHLY_OVERTIME_GUARDRAIL_HOURS:
            raise fn.UserThrownError(
                f"労務ガードレール警告: 担当者 {assigneeName} ({assigneeEmployeeId}) の予測残業負荷が "
                f"{projected_ot:.1f}h（実績 {base_ot:.1f}h ＋ 未完了 {active_cnt}件×0.5h）となり上限 25.0h を超過しています。"
            )
        # 以下、dbo.action_tickets への MERGE 冪等起票と dbo.action_audit_log 記録
```

### 実機での動作確認（Power BI 起票・労務ブロック・GraphQL 3ms配信）

![Fabric Web上で稼働しているDirect LakeレポートとUDF起票ボタン](/images/microsoft-fabric-2026-revenue-rescue/01_powerbi_translytical_report.png)
*Mac のブラウザ上で構築した Direct Lake レポート `rpt_contoso_revops`（※スクリーンショットは放置MQL上位20件を追加する前の初期78件ビルド時に撮影したもの。公開済みノートブック実行時は82件・7,647,322円が出力されます）*

レポート上で `ACT-0002`（2026年実受注0円の Meta広告 `CP022` 停止依頼、担当：マーケ部 中村湊・残業 `8.3h`）を選択して「救出チケット起票 (UDF)」を押すと、ブラウザ上で UDF が実行されて `sqldb_contoso_ops` にチケットが起票されます。

```json
{
  "ok": true,
  "ticket_id": "TKT-0002-8B1AE5",
  "action_id": "ACT-0002",
  "ticket_status": "AD_PAUSE_REQUESTED",
  "assigned_to": "中村湊 (E10043 / マーケティング部)",
  "expected_rescue_value_jpy": 888113,
  "timestamp_jst": "2026-12-29 16:00:24"
}
```

退職放置商談の `OP2609-1491 北斗不動産株式会社`（期待価値 664,960円）も同様に起票でき、`MERGE` 文のためボタンを2回押しても重複レコードは作られません。一方、上限 `25.0h` を超える条件（`30.0h`）で呼び出すと `status: "BadRequest"`（`errorCode: "UserThrown"`）が返り、DB書き込みがロールバックされることも実機で確認しました。

![Fabric SQL Database に書き戻された救出チケットの実機確認](/images/microsoft-fabric-2026-revenue-rescue/04_sqldb_action_tickets_persisted.png)
*`sqldb_contoso_ops` 上の `dbo.action_tickets` 永続化結果*

さらに `sqldb_contoso_ops` に **API for GraphQL (`gql_contoso_ops`)** を有効化すると、コード記述ゼロでスキーマが公開され、データソース実行時間 **3 ms**（全体 152 ms）でチケットを JSON 取得できました。

![Fabric API for GraphQL による 3ms クエリ応答](/images/microsoft-fabric-2026-revenue-rescue/05_graphql_api_3ms_response.jpg)
*`gql_contoso_ops` でのクエリ応答画面（データソースの実行: 3 ms）*

---

## 6. 実機で踏んだ6つのハマりどころと回避策

Mac のブラウザ＋Fabric 無料試用版（4 CU）で構築するなかで実際に踏んだ罠をまとめます。

### ① Notebook からの公式 ZIP 自動取得で `403 Forbidden`
手動アップロードを省くため Notebook 冒頭で公式データセット ZIP（57MB）を直接取得しようとした際、`urllib.request.urlretrieve` では CDN 側でデフォルト User-Agent が弾かれ `403 Forbidden` になりました。`requests.get(..., headers={"User-Agent": "Mozilla/5.0 ..."}, stream=True)` でストリーム取得し必要な5フォルダだけ展開することで、「ノートブックをインポートして Run all するだけ」の1クリック再現にしています。

### ② Spark のタイムゾーンずれと `TIMESTAMP_NTZ` の非表示問題
CSV のタイムゾーンなし日本時間と、`08_app_logs` の UTC ISO 時刻（`...Z`）を混ぜる際、`TIMESTAMP_NTZ` を使うと SQL 分析エンドポイント側で列が認識されない問題が出ます。今回は `spark.sql.session.timeZone` を `UTC` に固定して CSV 値を無変換保持し、`08_app_logs` のみ `from_utc_timestamp(..., "Asia/Tokyo")` で日本時間へ揃えて標準 `TIMESTAMP` 型で保存しました。

### ③ UDF の接続エイリアスから `_` が自動削除される
SQL Database を `sqldb_contoso_ops` という名前で作り UDF の「接続の管理」から追加すると、発行されるエイリアス名からアンダースコアが自動除去されて **`sqldbcontosoops`** になります。`@udf.connection(alias=...)` には必ず接続パネルのエイリアス列の文字列を指定する必要があります。

![UDF接続管理でアンダースコアが自動除去されたエイリアス](/images/microsoft-fabric-2026-revenue-rescue/03_udf_sqldb_connection_alias.png)
*ソース名 `sqldb_contoso_ops` に対し、エイリアス列は `sqldbcontosoops` になる*

### ④ UDF の引数名は公式仕様で `camelCase` 必須（`_` 不可）
Python の習慣で UDF 引数を `action_id` のように書くとエディタ上で赤波線エラーになり発行できません。Microsoft Learn の Python UDF プログラミングモデルの仕様として「パラメーター名は `camelCase` 必須・アンダースコア不可」と定められているため、`actionId` 等で統一しています。

### ⑤ Mac の Web 編集だけで Translytical ボタンは組めるが「数値列の合算バインド」に注意
Windows 版 Power BI Desktop なしでも、Fabric Web レポート編集の［ボタン］→［アクション］→［種類：データ関数］だけで UDF バインドまで完結できました。
ただし初期設定でテーブルの数値列（残業時間など）をそのままボタン引数に割り当てると、既定で「合計（Sum）」バインドになります（前掲の初期スクショのテーブル最下部に残業時間の合計 `818.10` が出ているのがその典型です）。この状態でユーザーが1行も選択せずにボタンを押すと全行の合計値が UDF に渡ってしまうため、列の既定集計を「集計しない」にしたうえで DAX の `SELECTEDVALUE` メジャー（および UDF 側の単一行チェック＋DB側残業検証）を組み合わせるのが安全です。

### ⑥ SQL Database で `MERGE` したテーブルが Lakehouse ショートカットで選べない理由
`sqldb_contoso_ops.dbo.action_tickets` を Lakehouse 側へ OneLake テーブルショートカットで戻そうとすると、ウィザード上でチェックボックスがグレーアウトして選択できませんでした。

![OneLake ショートカット画面で見える SQL DB ミラー内部の Deletion Vector](/images/microsoft-fabric-2026-revenue-rescue/06_onelake_sqldb_deletion_vector.jpg)
*`MERGE` 実行後の OneLake ミラー内部。`deletion_vector_*.bin` と `_index_bin` が生成されている*

`Fabric SQL Database` で行更新（`MERGE` / `UPDATE`）を行うと OneLake ミラー側に Delta Deletion Vectors が書き出され、現時点の Lakehouse テーブルショートカットがこの機能フラグを持つテーブルの直接マウントを制限しているためです。代わりに `lh_contoso_revops` の **SQL 分析エンドポイント** 左上の **`［＋ ウェアハウス］`** から `sqldb_contoso_ops` を追加し、3部構成名（`sqldb_contoso_ops.dbo.action_tickets`）で Cross-DB View を作ることで、ETL なしで書き戻し結果を還流できました。

---

## 7. 0円環境での再現手順と公開リポジトリ

すべて Microsoft Fabric 無料試用版（60日間）で動作します。PySpark ノートブック、検証用 T-SQL 全文、UDF コード、詳細ランブックは以下のリポジトリにまとめています。

- **GitHub リポジトリ**: https://github.com/toshi8/zenn-microsoft-fabric-2026
  - 1クリック再現ノートブック: [`scripts/prototype_track_b/nb_track_b_revenue_rescue.ipynb`](https://github.com/toshi8/zenn-microsoft-fabric-2026/blob/main/scripts/prototype_track_b/nb_track_b_revenue_rescue.ipynb)
  - 検証 T-SQL & SQL DB DDL: [`scripts/prototype_track_b/sql_track_b_queries.sql`](https://github.com/toshi8/zenn-microsoft-fabric-2026/blob/main/scripts/prototype_track_b/sql_track_b_queries.sql)
  - 労務ガードレール付き UDF: [`scripts/prototype_track_b/udf_track_b_writeback.py`](https://github.com/toshi8/zenn-microsoft-fabric-2026/blob/main/scripts/prototype_track_b/udf_track_b_writeback.py)
  - 詳細構築ランブック: [`docs/phase3-track-b-runbook.md`](https://github.com/toshi8/zenn-microsoft-fabric-2026/blob/main/docs/phase3-track-b-runbook.md)

**最短再現の4ステップ（約20分）**：
1. ワークスペースとスキーマ有効化 Lakehouse `lh_contoso_revops` を作成
2. `nb_track_b_revenue_rescue.ipynb` をインポートし、`lh_contoso_revops` をアタッチして「すべて実行」（公式ZIP取得〜全12テーブル作成まで約3分で自動完走）
3. `sqldb_contoso_ops`（Fabric SQL Database）を作成し、下記折りたたみ内の DDL を実行
4. `udf_contoso_actions` に `sqldb_contoso_ops` を接続（エイリアス `sqldbcontosoops`）して `udf_track_b_writeback.py` を発行し、Direct Lake レポートのボタンへバインド

:::details 付録：Fabric SQL Database 書き戻しテーブル DDL ＆ ゼロETL閉ループ還流 View（クリックで展開）
```sql
/* 1. sqldb_contoso_ops 上で実行する書き戻し先＆残業台帳テーブル DDL */
CREATE TABLE dbo.action_tickets (
    ticket_id                   NVARCHAR(32)   NOT NULL PRIMARY KEY,
    action_id                   NVARCHAR(24)   NOT NULL UNIQUE,
    action_category             NVARCHAR(48)   NOT NULL,
    target_id                   NVARCHAR(48)   NOT NULL,
    target_name                 NVARCHAR(200)  NOT NULL,
    urgency                     NVARCHAR(16)   NOT NULL,
    expected_rescue_value_jpy   BIGINT         NOT NULL,
    assignee_employee_id        NVARCHAR(16)   NOT NULL,
    assignee_name               NVARCHAR(64)   NOT NULL,
    assignee_department         NVARCHAR(64)   NOT NULL,
    assignee_ot_hours_at_assign DECIMAL(5,1)   NOT NULL,
    action_note                 NVARCHAR(500)  NULL,
    ticket_status               NVARCHAR(24)   NOT NULL DEFAULT 'ASSIGNED',
    created_by_upn              NVARCHAR(128)  NOT NULL,
    created_at_jst              DATETIME2(0)   NOT NULL DEFAULT DATEADD(HOUR, 9, SYSUTCDATETIME()),
    updated_at_jst              DATETIME2(0)   NOT NULL DEFAULT DATEADD(HOUR, 9, SYSUTCDATETIME())
);

CREATE TABLE dbo.action_audit_log (
    audit_id      BIGINT IDENTITY(1,1) NOT NULL PRIMARY KEY,
    ticket_id     NVARCHAR(32)   NOT NULL,
    action_id     NVARCHAR(24)   NOT NULL,
    event_type    NVARCHAR(32)   NOT NULL,
    operator_upn  NVARCHAR(128)  NOT NULL,
    payload_json  NVARCHAR(MAX)  NOT NULL,
    logged_at_jst DATETIME2(0)   NOT NULL DEFAULT DATEADD(HOUR, 9, SYSUTCDATETIME())
);

CREATE TABLE dbo.employee_overtime_balances (
    employee_id       NVARCHAR(16) NOT NULL PRIMARY KEY,
    employee_name     NVARCHAR(64) NOT NULL,
    department_name   NVARCHAR(64) NOT NULL,
    year_month        CHAR(7)      NOT NULL,
    recorded_ot_hours DECIMAL(5,1) NOT NULL,
    synced_at_jst     DATETIME2(0) NOT NULL DEFAULT DATEADD(HOUR, 9, SYSUTCDATETIME())
);
GO

/* 2. lh_contoso_revops SQL 分析エンドポイント（+ ウェアハウスで sqldb_contoso_ops 追加後）の閉ループ View */
CREATE OR ALTER VIEW dbo.vw_rescue_actions_closed_loop AS
SELECT
    g.action_id,
    g.priority_rank,
    g.action_category,
    g.target_name,
    g.expected_rescue_value_jpy,
    COALESCE(t.assignee_name, g.recommended_assignee_name)             AS effective_assignee_name,
    COALESCE(t.assignee_ot_hours_at_assign, g.assignee_oct_ot_hours)   AS assignee_ot_hours,
    COALESCE(t.ticket_status, g.ticket_status)                         AS live_ticket_status,
    t.ticket_id                                                        AS persisted_ticket_id,
    t.updated_at_jst                                                   AS last_dispatched_at_jst
FROM dbo.gold_revenue_rescue_actions AS g
LEFT JOIN sqldb_contoso_ops.dbo.action_tickets AS t
    ON g.action_id = t.action_id;
GO
```
:::

:::message
**データセット出典**
本記事で使用しているデータは、コンテスト公式配布データセットに基づいています。
出典：Zenn × Microsoft Fabric 記事投稿コンテスト ダミーデータ（日本マイクロソフト株式会社）, CC BY 4.0
:::

---

## おわりに

5領域のデータを繋いでみて印象に残ったのは、どの部門の数字にも「単体で見ていれば気づかない理由」があったことです。媒体CVだけ見ていれば Meta広告は優秀に見え、アプリログだけ見ていれば `price: null` のカゴ落ちは0円に見え、SFAだけ見ていれば72時間放置の裏の退職と過重労働には目が向きません。

Microsoft Fabric を使って良かったのは、PySpark での名寄せや有効期間結合による単価復元から Direct Lake での可視化、そして **User Data Functions と Fabric SQL Database による「現場の残業負荷まで検証した上でのタスク書き戻し」** までを、外部の接着剤サービスを増やさずに1つのワークスペース内で完結できた点でした。レポートを「眺める画面」から「業務を安全に動かす画面」へ変える構成として、部門間サイロに悩む現場の参考になれば幸いです。
