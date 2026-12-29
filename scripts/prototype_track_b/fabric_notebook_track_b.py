# Fabric Notebook (PySpark): Track B — B2B x B2C Revenue Rescue Platform
# Lakehouse: lh_contoso_revops (Trial Capacity Compatible — Zero Copilot / AI Function dependency)
# Architecture: Medallion (Files -> Silver Normalized Delta -> Gold Actionable Marts for Direct Lake & GraphQL)

# %% [markdown]
# # Track B: B2B × B2C Revenue Rescue 統合データパイプライン
# - **前提**: Microsoft Fabric 無料試用版（60日間）の Lakehouse (`lh_contoso_revops`) でそのまま実行可能。
# - **タイムゾーン規約**: CSV の日本時間（タイムゾーン表記なし）をズレなく保持するため Spark セッションを `UTC` に固定し、ISO 8601 形式の `08_app_logs` のみ `from_utc_timestamp(..., "Asia/Tokyo")` で JST 値へ統一します（`TIMESTAMP_NTZ` は SQL 分析エンドポイント非表示のため不使用）。

# %%
import os
import re
import requests
import zipfile
import unicodedata
from pyspark.sql import SparkSession, Window
from pyspark.sql import functions as F
from pyspark.sql import types as T

spark = SparkSession.builder.getOrCreate()
spark.conf.set("spark.sql.session.timeZone", "UTC")
print("Session TimeZone:", spark.conf.get("spark.sql.session.timeZone"))

# %% [markdown]
# ## 0. データ自動取得（初回のみ：公式 Contoso Coffee ZIP から Track B 必須5フォルダを OneLake `Files/` へ展開）

# %%
LAKEHOUSE_FILES = "/lakehouse/default/Files"
REQUIRED_FOLDERS = (
    "01_retail_ec/",
    "03_sales_marketing/",
    "04_hr_attendance/",
    "06_customer_support/",
    "08_app_logs/",
)
ZIP_URL = "https://static.zenn.studio/permanent/contest/microsoft-fabric-2026/contoso-coffee-dummy-data.zip"
ZIP_TMP = "/tmp/contoso-coffee-dummy-data.zip"

missing = [d for d in REQUIRED_FOLDERS if not os.path.exists(os.path.join(LAKEHOUSE_FILES, d.rstrip("/")))]
if missing:
    print("Missing folders in OneLake Files:", missing)
    print("Downloading official dataset ZIP (57MB) from Zenn CDN...")
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    with requests.get(ZIP_URL, headers=headers, stream=True, timeout=120) as r:
        r.raise_for_status()
        with open(ZIP_TMP, "wb") as f:
            for chunk in r.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    f.write(chunk)
    prefix = "contoso-coffee-dummy-data/data/"
    extracted = 0
    with zipfile.ZipFile(ZIP_TMP, "r") as zf:
        for info in zf.infolist():
            if info.is_dir() or not info.filename.startswith(prefix):
                continue
            rel = info.filename[len(prefix):]
            if any(rel.startswith(d) for d in REQUIRED_FOLDERS):
                dst = os.path.join(LAKEHOUSE_FILES, rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                with zf.open(info, "r") as src_f, open(dst, "wb") as dst_f:
                    dst_f.write(src_f.read())
                extracted += 1
    os.remove(ZIP_TMP)
    print(f"Auto-extracted {extracted} files into {LAKEHOUSE_FILES}!")
else:
    print("All 5 required folders already exist in OneLake Files. Skipping download.")

# %% [markdown]
# ## 1. Bronze / Raw 読み込み（CSV 群 ＋ Multi-line 安全な JSONL 群）

# %%
campaigns_df = spark.read.option("header", True).option("inferSchema", True).csv("Files/03_sales_marketing/campaigns.csv")
ad_spend_df = spark.read.option("header", True).option("inferSchema", True).csv("Files/03_sales_marketing/ad_spend_daily.csv")
leads_df = spark.read.option("header", True).option("inferSchema", True).csv("Files/03_sales_marketing/leads.csv")
opps_df = spark.read.option("header", True).option("inferSchema", True).csv("Files/03_sales_marketing/opportunities.csv")
b2b_orders_df = spark.read.option("header", True).option("inferSchema", True).csv("Files/03_sales_marketing/b2b_orders.csv")

departments_df = spark.read.option("header", True).option("inferSchema", True).csv("Files/04_hr_attendance/departments.csv")
employees_df = spark.read.option("header", True).option("inferSchema", True).csv("Files/04_hr_attendance/employees.csv")
attendance_df = spark.read.option("header", True).option("inferSchema", True).csv("Files/04_hr_attendance/attendance.csv")
resignations_df = spark.read.option("header", True).option("inferSchema", True).csv("Files/04_hr_attendance/resignations.csv")
training_records_df = spark.read.option("header", True).option("inferSchema", True).csv("Files/04_hr_attendance/training_records.csv")

products_df = spark.read.option("header", True).option("inferSchema", True).csv("Files/01_retail_ec/products.csv")
price_hist_df = spark.read.option("header", True).option("inferSchema", True).csv("Files/01_retail_ec/product_price_history.csv")
customers_df = spark.read.option("header", True).option("inferSchema", True).csv("Files/01_retail_ec/customers.csv")
subscriptions_df = spark.read.option("header", True).option("inferSchema", True).csv("Files/01_retail_ec/subscriptions.csv")
orders_df = spark.read.option("header", True).option("inferSchema", True).csv("Files/01_retail_ec/orders/")

# 改行を含む CS 問い合わせは JSON Lines 版を使用して行崩れを回避
inquiries_df = (
    spark.read.json("Files/06_customer_support/inquiries.jsonl")
    .withColumn("received_at", F.to_timestamp("received_at"))
)

raw_app_df = spark.read.json("Files/08_app_logs/events/")

# SQL Analytics Endpoint / Power BI Direct Lake から参照する基本テーブルを Delta 保存
for tbl_name, df_obj in [
    ("opportunities", opps_df),
    ("b2b_orders", b2b_orders_df),
    ("customers", customers_df),
    ("employees", employees_df),
    ("departments", departments_df),
    ("subscriptions", subscriptions_df),
    ("products", products_df),
]:
    df_obj.write.mode("overwrite").saveAsTable(tbl_name)
print("Saved base dimension/fact Delta tables (7 tables).")

# %% [markdown]
# ## 2. Silver 層①: B2B 会社名表記ゆれ名寄せ（Entity Resolution）
# `青葉ﾒディｶﾙ株式会社` / `（株）青葉メディカル` / `水城システムズ 様` 等の表記ゆれ（4,092通り）を NFKC 正規化＋法人格・敬称除去により **1,582社** へ統合し、`opportunities.account_name` との一致率を **67.48% → 100.00%** に引き上げます。

# %%
CORP_PATTERNS = [
    r"株式会社", r"\(株\)", r"㈱", r"有限会社", r"\(有\)", r"㈲",
    r"合同会社", r"\(同\)", r"合資会社", r"合名会社",
    r"一般社団法人", r"公益社団法人", r"一般財団法人", r"公益財団法人",
    r"医療法人社団", r"医療法人財団", r"医療法人", r"社会福祉法人",
    r"学校法人", r"宗教法人", r"特定非営利活動法人", r"npo法人",
    r"弁護士法人", r"税理士法人", r"監査法人", r"司法書士法人",
    r"行政書士法人", r"社会保険労務士法人",
]


# ※ 全角英数・半角カナを一括統一する Unicode NFKC 正規化（unicodedata.normalize）は
#    Spark SQL 組み込み関数単体では表現できないため Python UDF を使用（数千万行規模では @F.pandas_udf 化で高速化可能）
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
        for pat in CORP_PATTERNS:
            s_new = re.sub("^" + pat, "", s)
            s_new = re.sub(pat + "$", "", s_new)
            if s_new != s:
                s = s_new
                changed = True
    return s.strip("・-ー_ ")


# 商談マスタの正式社名（account_name）を優先辞書として構築
formal_accounts_df = (
    opps_df.select(
        normalize_company_key_udf(F.col("account_name")).alias("company_key"),
        F.col("account_name").alias("formal_account_name"),
    )
    .dropDuplicates(["company_key"])
)

silver_leads_df = (
    leads_df
    .withColumn("created_ts", F.to_timestamp("created_at"))
    .withColumn("first_contact_ts", F.to_timestamp("first_contact_at"))
    .withColumn("company_key", normalize_company_key_udf(F.col("company_name")))
    .withColumn(
        "response_hours",
        F.when(
            F.col("first_contact_ts").isNotNull(),
            (F.unix_timestamp("first_contact_ts") - F.unix_timestamp("created_ts")) / 3600.0,
        ),
    )
    .withColumn(
        "sla_bucket",
        F.when(F.col("first_contact_ts").isNull(), F.lit("uncontacted"))
        .when(F.col("response_hours") < 1.0, F.lit("<1h"))
        .when(F.col("response_hours") < 4.0, F.lit("1-4h"))
        .when(F.col("response_hours") < 24.0, F.lit("4-24h"))
        .when(F.col("response_hours") < 72.0, F.lit("24-72h"))
        .otherwise(F.lit(">72h")),
    )
    .join(formal_accounts_df, on="company_key", how="left")
    .withColumn("canonical_company_name", F.coalesce(F.col("formal_account_name"), F.col("company_name")))
    .drop("formal_account_name")
)

# 企業別マルチタッチ回数・チャネル数を付与
co_touch_win = Window.partitionBy("company_key")
silver_leads_df = (
    silver_leads_df
    .withColumn("company_touch_count", F.count("lead_id").over(co_touch_win))
    .withColumn("touch_seq_in_company", F.row_number().over(co_touch_win.orderBy("created_ts", "lead_id")))
)

assert silver_leads_df.groupBy("lead_id").count().where("count > 1").count() == 0
silver_leads_df.write.mode("overwrite").saveAsTable("silver_leads_resolved")

# %% [markdown]
# ## 3. Silver 層②: アプリ操作ログ v4.9.3 / v5 スキーマ統合・重複排除・`price: null` マスタ復元・会員ID特定
# - `schema_version == "5"`（ネスト構造）と旧 `4.9.3`（フラット構造）を統合し、1,496件の重複 `event_id` を排除（135,723 → 134,227件）。
# - `"Android 15"` 等の OS バージョン混入文字列を先頭トークン（`Android` / `iOS`）へ正規化。
# - `Android 5.4.0` のカゴ落ち明細で 100% `null` になっている `price` を `product_price_history` の期間結合で完全復元。
# - `purchase.order_id` × `orders.customer_id` 経由で匿名 `member_id_hash` から実会員ID（プラチナ/ゴールド会員）を逆引きします。

# %%
v5_events = (
    raw_app_df.where(F.col("schema_version") == "5")
    .select(
        F.col("event_id"),
        F.col("event_name"),
        F.from_utc_timestamp(F.to_timestamp("event_timestamp"), "Asia/Tokyo").alias("event_ts_jst"),
        F.lit("5").alias("schema_version"),
        F.split(F.col("device.platform"), " ").getItem(0).alias("platform"),
        F.col("device.app_version").alias("app_version"),
        F.col("user.anonymous_id").alias("anonymous_id"),
        F.col("user.member_id_hash").alias("member_id_hash"),
        F.col("session.session_id").alias("session_id"),
        F.col("params.product_id").alias("product_id"),
        F.col("params.price").cast("long").alias("logged_price_jpy"),
        F.coalesce(F.col("params.quantity").cast("int"), F.lit(1)).alias("quantity"),
        F.col("params.order_id").alias("order_id"),
        F.col("params.error_code").alias("error_code"),
        F.col("params.coupon_code").alias("coupon_code"),
    )
)

v4_events = (
    raw_app_df.where(F.col("eventId").isNotNull())
    .select(
        F.col("eventId").alias("event_id"),
        F.col("name").alias("event_name"),
        F.from_utc_timestamp(F.expr("timestamp_millis(ts)"), "Asia/Tokyo").alias("event_ts_jst"),
        F.lit("4.9.3").alias("schema_version"),
        F.split(F.col("os"), " ").getItem(0).alias("platform"),
        F.col("appVer").alias("app_version"),
        F.col("uid").alias("anonymous_id"),
        F.col("memberHash").alias("member_id_hash"),
        F.col("sid").alias("session_id"),
        F.col("itemId").alias("product_id"),
        F.col("price").cast("long").alias("logged_price_jpy"),
        F.coalesce(F.col("qty").cast("int"), F.lit(1)).alias("quantity"),
        F.col("orderNo").alias("order_id"),
        F.col("err").alias("error_code"),
        F.col("coupon").alias("coupon_code"),
    )
)

unified_events = (
    v5_events.unionByName(v4_events)
    .dropDuplicates(["event_id"])
    .withColumn("event_date", F.to_date("event_ts_jst"))
)

# 商品価格履歴マスタとの期間結合で price: null を完全復元
pph_clean = (
    price_hist_df
    .select(
        F.col("product_id").alias("pph_product_id"),
        F.to_date("valid_from").alias("valid_from_dt"),
        F.to_date("valid_to").alias("valid_to_dt"),
        F.col("unit_price").cast("long").alias("master_unit_price_jpy"),
    )
)

prod_fallback = products_df.select(
    F.col("product_id").alias("prd_id"),
    F.col("product_name"),
    F.col("current_price").cast("long").alias("fallback_price_jpy"),
)

# member_id_hash -> order_id -> customer_id ブリッジ辞書
member_bridge_df = (
    unified_events
    .where((F.col("event_name") == "purchase") & F.col("order_id").isNotNull() & F.col("member_id_hash").isNotNull())
    .select("member_id_hash", "order_id")
    .join(
        orders_df.where(F.col("customer_id").isNotNull()).select("order_id", "customer_id"),
        on="order_id",
        how="inner",
    )
    .select("member_id_hash", F.col("customer_id").alias("bridged_customer_id"))
    .dropDuplicates(["member_id_hash"])
)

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
    .withColumn(
        "effective_price_jpy",
        F.coalesce(F.col("logged_price_jpy"), F.col("master_unit_price_jpy"), F.col("fallback_price_jpy"), F.lit(0)),
    )
    .withColumn("effective_line_amount_jpy", F.col("effective_price_jpy") * F.col("quantity"))
    .drop("pph_product_id", "valid_from_dt", "valid_to_dt", "prd_id", "fallback_price_jpy")
)

assert silver_app_events_df.groupBy("event_id").count().where("count > 1").count() == 0
silver_app_events_df.write.mode("overwrite").saveAsTable("silver_app_events_keyed")

# %% [markdown]
# ## 4. Gold 層①: `gold_campaign_true_roi`（媒体CVの蜃気楼 vs 真の受注ROAS監査マート）

# %%
spend_agg = (
    ad_spend_df.groupBy("campaign_id")
    .agg(
        F.sum(F.col("cost_jpy").cast("long")).alias("cost_jpy"),
        F.sum(F.col("impressions").cast("long")).alias("impressions"),
        F.sum(F.col("clicks").cast("long")).alias("clicks"),
        F.sum(F.col("platform_conversions").cast("long")).alias("platform_conversions"),
    )
)

lead_opp_won = (
    silver_leads_df
    .join(
        opps_df.select("opportunity_id", "lead_id", F.col("amount").cast("long").alias("opp_amount_jpy"), "is_won"),
        on="lead_id",
        how="left",
    )
    .join(
        b2b_orders_df.select("opportunity_id", F.col("total_contract_value").cast("long").alias("won_value_jpy")),
        on="opportunity_id",
        how="left",
    )
)

cp_funnel_agg = (
    lead_opp_won.where(F.col("campaign_id").isNotNull())
    .groupBy("campaign_id")
    .agg(
        F.count("lead_id").alias("actual_leads"),
        F.sum(F.when(F.col("status") == "対象外", 1).otherwise(0)).alias("disqualified_leads"),
        F.count("opportunity_id").alias("opportunities"),
        F.count("won_value_jpy").alias("won_orders"),
        F.coalesce(F.sum("won_value_jpy"), F.lit(0)).alias("won_revenue_jpy"),
    )
)

gold_campaign_roi_df = (
    campaigns_df
    .join(spend_agg, on="campaign_id", how="left")
    .join(cp_funnel_agg, on="campaign_id", how="left")
    .fillna(0, subset=["cost_jpy", "platform_conversions", "actual_leads", "disqualified_leads", "opportunities", "won_orders", "won_revenue_jpy"])
    .withColumn("phantom_cv_gap", F.when(F.col("platform_conversions") > 0, F.col("platform_conversions") - F.col("actual_leads")).otherwise(F.lit(0)))
    .withColumn("net_value_jpy", F.col("won_revenue_jpy") - F.col("cost_jpy"))
    .withColumn("roas_pct", F.when(F.col("cost_jpy") > 0, F.round(F.col("won_revenue_jpy") * 100.0 / F.col("cost_jpy"), 2)))
)

assert gold_campaign_roi_df.groupBy("campaign_id").count().where("count > 1").count() == 0
gold_campaign_roi_df.write.mode("overwrite").saveAsTable("gold_campaign_true_roi")

# %% [markdown]
# ## 5. Gold 層②: `gold_hr_sla_monthly`（人事稼働・退職ドミノ × 営業72時間SLA崩壊マート）

# %%
d202_monthly_hr = (
    attendance_df
    .join(employees_df.where(F.col("department_id") == "D202").select("employee_id"), on="employee_id", how="inner")
    .withColumn("year_month", F.substring(F.col("work_date").cast("string"), 1, 7))
    .groupBy("year_month")
    .agg(
        F.countDistinct(F.when(F.col("leave_type").isNull(), F.col("employee_id"))).alias("d202_active_reps"),
        F.round(F.sum(F.coalesce(F.col("overtime_minutes").cast("double"), F.lit(0.0))) / 60.0, 1).alias("d202_total_ot_hours"),
    )
    .withColumn("d202_avg_ot_hours", F.round(F.col("d202_total_ot_hours") / F.col("d202_active_reps"), 1))
)

monthly_sla_df = (
    lead_opp_won
    .withColumn("year_month", F.date_format("created_ts", "yyyy-MM"))
    .groupBy("year_month")
    .agg(
        F.count("lead_id").alias("total_leads"),
        F.sum(F.when(F.col("sla_bucket").isin("<1h", "1-4h", "4-24h"), 1).otherwise(0)).alias("le24h_leads"),
        F.sum(F.when(F.col("sla_bucket") == ">72h", 1).otherwise(0)).alias("gt72h_leads"),
        F.count("opportunity_id").alias("opportunities"),
        F.coalesce(F.sum("won_value_jpy"), F.lit(0)).alias("won_revenue_jpy"),
    )
    .withColumn("gt72h_rate_pct", F.round(F.col("gt72h_leads") * 100.0 / F.col("total_leads"), 2))
    .withColumn("opp_rate_pct", F.round(F.col("opportunities") * 100.0 / F.col("total_leads"), 2))
    .join(d202_monthly_hr, on="year_month", how="left")
    .withColumn("leads_per_is_rep", F.round(F.col("total_leads") / F.col("d202_active_reps"), 1))
)

assert monthly_sla_df.groupBy("year_month").count().where("count > 1").count() == 0
monthly_sla_df.write.mode("overwrite").saveAsTable("gold_hr_sla_monthly")

# %% [markdown]
# ## 6. Gold 層③: `gold_revenue_rescue_actions`（CS埋没法人・赤字広告・退職放置案件・アプリVIP統合救出キュー ＆ 低残業担当者オートアサイン）

# %%
# データセット内の最新勤怠年月（Contoso データでは 2026-10）を動的に取得し、在籍中かつ低負荷の担当者を部門別にランク付け
latest_att_ym = (
    attendance_df
    .select(F.max(F.substring(F.col("work_date").cast("string"), 1, 7)).alias("ym"))
    .collect()[0]["ym"]
)
oct_ot_df = (
    attendance_df
    .where(F.substring(F.col("work_date").cast("string"), 1, 7) == F.lit(latest_att_ym))
    .groupBy("employee_id")
    .agg(F.round(F.sum(F.coalesce(F.col("overtime_minutes").cast("double"), F.lit(0.0))) / 60.0, 1).alias("oct_ot_hours"))
)

active_reps_df = (
    employees_df
    .where((F.col("status") == "在籍") & (~F.col("job_title").isin("部長", "課長", "支店長", "営業事務")))
    .join(oct_ot_df, on="employee_id", how="left")
    .fillna(0.0, subset=["oct_ot_hours"])
)

# 基準値: 24h以内接触リード1件あたり平均受注額（¥36,437.79）とCS経由リード1件あたり期待受注額（¥37,554）
le24_rev_per_lead_val = (
    lead_opp_won.where(F.col("sla_bucket").isin("<1h", "1-4h", "4-24h"))
    .agg((F.coalesce(F.sum("won_value_jpy"), F.lit(0)) / F.count("lead_id")).alias("v"))
    .collect()[0]["v"]
)
cs_base_ev_val = (
    lead_opp_won.where(F.col("source_inquiry_id").isNotNull() | (F.col("lead_source") == "問い合わせ（CS経由）"))
    .agg((F.coalesce(F.sum("won_value_jpy"), F.lit(0)) / F.count("lead_id")).alias("v"))
    .collect()[0]["v"]
)

# ① 赤字垂れ流し完了キャンペーン（5件: 2026-10開始分を除く cost > won_revenue）
bleeding_ads_df = (
    gold_campaign_roi_df
    .where((F.col("start_date") < F.lit("2026-10-01")) & (F.col("cost_jpy") > F.col("won_revenue_jpy")))
    .select(
        F.lit("AD_BUDGET_STOP_REALLOC").alias("action_category"),
        F.col("campaign_id").alias("target_id"),
        F.concat(F.col("campaign_name"), F.lit(" ("), F.col("media"), F.lit(")")).alias("target_name"),
        F.when((F.col("won_revenue_jpy") == 0) | ((F.col("cost_jpy") - F.col("won_revenue_jpy")) >= 450000), F.lit("CRITICAL")).otherwise(F.lit("HIGH")).alias("urgency"),
        (F.col("cost_jpy") - F.col("won_revenue_jpy")).cast("long").alias("expected_rescue_value_jpy"),
        F.lit("D105").alias("target_dept_id"),
    )
)

# ② 退職者放置の進行中商談（1件: OP2609-1491 北斗不動産 ¥664,960）
resigned_emp_ids = employees_df.where(F.col("status") == "退職").select(F.col("employee_id").alias("resigned_emp_id"))
orphan_opps_df = (
    opps_df
    .where(F.col("is_won").isNull())
    .join(resigned_emp_ids, on=(F.col("owner_employee_id") == F.col("resigned_emp_id")), how="inner")
    .select(
        F.lit("B2B_ORPHAN_OPPORTUNITY").alias("action_category"),
        F.col("opportunity_id").alias("target_id"),
        F.concat(F.col("account_name"), F.lit("（"), F.col("stage"), F.lit("）")).alias("target_name"),
        F.lit("CRITICAL").alias("urgency"),
        F.round(F.col("amount") * F.col("probability_pct") / 100.0).cast("long").alias("expected_rescue_value_jpy"),
        F.col("branch_department_id").alias("target_dept_id"),
    )
)

# ③ 未接触ホットリード（7件: 72h壁防衛）
uncontacted_leads_df = (
    silver_leads_df
    .where(F.col("sla_bucket") == "uncontacted")
    .select(
        F.lit("B2B_SLA_UNCONTACTED_LEAD").alias("action_category"),
        F.col("lead_id").alias("target_id"),
        F.concat(F.col("canonical_company_name"), F.lit("（未接触・スコア"), F.col("lead_score"), F.lit("）")).alias("target_name"),
        F.when(F.col("lead_score") >= 65, F.lit("CRITICAL")).otherwise(F.lit("HIGH")).alias("urgency"),
        F.round(
            F.lit(float(le24_rev_per_lead_val))
            * F.when(F.col("lead_score") >= 65, F.lit(1.35)).otherwise(F.lit(0.9))
            * F.when(F.col("company_touch_count") >= 4, F.lit(1.2)).otherwise(F.lit(1.0))
        ).cast("long").alias("expected_rescue_value_jpy"),
        F.lit("D202").alias("target_dept_id"),
    )
)

# ④ 退職IS放置ホットMQL上位20件（276件の放置MQLのうちスコア70点以上・直近優先上位20件）
orphan_mql_win = Window.orderBy(
    F.col("lead_score").cast("int").desc(),
    (F.year("created_ts") * 100 + F.month("created_ts")).desc(),
    F.col("created_at").asc(),
    F.col("lead_id").asc(),
)
orphan_hot_mql_df = (
    silver_leads_df
    .where(F.col("status").isin("対応中", "MQL") & (F.col("lead_score").cast("int") >= 70))
    .join(resigned_emp_ids, on=(F.col("owner_employee_id") == F.col("resigned_emp_id")), how="inner")
    .withColumn("_rn", F.row_number().over(orphan_mql_win))
    .where(F.col("_rn") <= 20)
    .select(
        F.lit("B2B_ORPHAN_HOT_MQL").alias("action_category"),
        F.col("lead_id").alias("target_id"),
        F.concat(F.col("canonical_company_name"), F.lit("（放置MQL・スコア"), F.col("lead_score"), F.lit("）")).alias("target_name"),
        F.lit("HIGH").alias("urgency"),
        F.round(
            F.lit(float(le24_rev_per_lead_val))
            * (F.col("lead_score").cast("double") / 60.0)
            * F.when(F.col("company_touch_count") >= 4, F.lit(1.15)).otherwise(F.lit(1.0))
        ).cast("long").alias("expected_rescue_value_jpy"),
        F.lit("D202").alias("target_dept_id"),
    )
)

# ⑤ CS埋没B2B案件（34件: 営業スパム除外 & leads.source_inquiry_id 未連携 & 規模重み付き期待値）
@F.udf(returnType=T.LongType())
def calc_cs_b2b_ev_udf(subj: str, body: str, base_ev: float) -> int:
    txt = unicodedata.normalize("NFKC", f"{subj or ''} {body or ''}")
    m = re.search(r"(\d+)\s*(?:個|セット|箱|名)(?!入)", txt)
    scale_num = int(m.group(1)) if m else 30
    is_machine = ("オフィスコーヒー" in txt) or ("コーヒーマシン" in txt)
    w = (1.18 if is_machine else 0.85) * min(1.5, max(0.8, scale_num / 35.0))
    return int(round(base_ev * w))

linked_inqs = leads_df.where(F.col("source_inquiry_id").isNotNull()).select(F.col("source_inquiry_id").alias("inquiry_id")).distinct()
cs_buried_b2b_df = (
    inquiries_df
    .where(~F.col("subject").isin("業務提携のご案内", "【ご提案】SEO対策で売上アップ"))
    .where(
        (F.col("category") == "法人・大口")
        | F.col("subject").rlike("(オフィスコーヒー|法人での大量注文)")
        | F.col("body").rlike("(オフィスコーヒー|コーヒーマシンを導入|会社の記念品|法人割引や請求書払|記念品として.*法人割引)")
    )
    .join(linked_inqs, on="inquiry_id", how="left_anti")
    .select(
        F.lit("CS_BURIED_B2B_LEAD").alias("action_category"),
        F.col("inquiry_id").alias("target_id"),
        F.concat(F.lit("CS埋没法人案件: "), F.col("subject")).alias("target_name"),
        F.when(F.col("category").isNull() | F.col("body").rlike("(オフィスコーヒー|コーヒーマシン)"), F.lit("HIGH")).otherwise(F.lit("MEDIUM")).alias("urgency"),
        calc_cs_b2b_ev_udf(F.col("subject"), F.col("body"), F.lit(float(cs_base_ev_val))).alias("expected_rescue_value_jpy"),
        F.lit("D202").alias("target_dept_id"),
    )
)

# ⑥ Android 5.4.0 PAYMENT_SDK_TIMEOUT 被害特定VIP上位15名（同一セッション購入成功除外 ＋ 累計LTV防衛シールド込み）
cust_ltv_df = (
    orders_df.where((~F.col("order_status").isin("キャンセル", "返品")) & F.col("customer_id").isNotNull())
    .groupBy("customer_id")
    .agg(F.sum(F.col("subtotal_excl_tax").cast("long")).alias("historical_ltv_jpy"))
)

purchased_sessions_df = silver_app_events_df.where(F.col("event_name") == "purchase").select("session_id").distinct()
timeout_abandoned_sessions = (
    silver_app_events_df
    .where((F.col("platform") == "Android") & (F.col("app_version") == "5.4.0") & (F.col("error_code") == "PAYMENT_SDK_TIMEOUT"))
    .select("session_id").distinct()
    .join(purchased_sessions_df, on="session_id", how="left_anti")
)

vip_rank_win = Window.orderBy(F.col("timeout_lost_cart_jpy").desc(), F.col("historical_ltv_jpy").desc(), F.col("bridged_customer_id").asc())
android_vip_rescue_df = (
    silver_app_events_df
    .where((F.col("event_name") == "add_to_cart") & F.col("bridged_customer_id").isNotNull())
    .join(timeout_abandoned_sessions, on="session_id", how="inner")
    .groupBy("bridged_customer_id")
    .agg(F.sum("effective_line_amount_jpy").cast("long").alias("timeout_lost_cart_jpy"))
    .join(customers_df.select("customer_id", "member_rank"), on=(F.col("bridged_customer_id") == F.col("customer_id")), how="left")
    .join(cust_ltv_df, on=(F.col("bridged_customer_id") == cust_ltv_df["customer_id"]), how="left")
    .fillna(0, subset=["historical_ltv_jpy"])
    .withColumn("_vip_rn", F.row_number().over(vip_rank_win))
    .where(F.col("_vip_rn") <= 15)
    .withColumn(
        "expected_rescue_value_jpy",
        (
            F.col("timeout_lost_cart_jpy")
            + F.round(F.col("historical_ltv_jpy") * F.when(F.col("member_rank").isin("プラチナ", "ゴールド"), F.lit(0.20)).otherwise(F.lit(0.10)))
        ).cast("long"),
    )
    .select(
        F.lit("B2C_APP_VIP_RECOVERY").alias("action_category"),
        F.col("bridged_customer_id").alias("target_id"),
        F.concat(F.lit("Android 5.4.0 決済障害会員 "), F.col("bridged_customer_id"), F.lit("（"), F.coalesce(F.col("member_rank"), F.lit("会員")), F.lit("）")).alias("target_name"),
        F.when(F.col("member_rank").isin("プラチナ", "ゴールド"), F.lit("CRITICAL")).otherwise(F.lit("MEDIUM")).alias("urgency"),
        F.col("expected_rescue_value_jpy"),
        F.lit("D106").alias("target_dept_id"),
    )
)

combined_actions = (
    bleeding_ads_df
    .unionByName(orphan_opps_df)
    .unionByName(uncontacted_leads_df)
    .unionByName(orphan_hot_mql_df)
    .unionByName(cs_buried_b2b_df)
    .unionByName(android_vip_rescue_df)
)

# 部門内の低残業担当者リストとラウンドロビン結合（負荷分散オートアサイン）
rep_rank_win = Window.partitionBy("department_id").orderBy(F.col("oct_ot_hours").asc(), F.col("employee_id").asc())
ranked_pool_df = (
    active_reps_df
    .join(departments_df.select("department_id", "department_name"), on="department_id", how="left")
    .withColumn("rep_slot", F.row_number().over(rep_rank_win) - 1)
    .withColumn("dept_pool_size", F.count("employee_id").over(Window.partitionBy("department_id")))
    .select(
        F.col("department_id").alias("pool_dept_id"),
        F.col("rep_slot"),
        F.col("dept_pool_size"),
        F.col("employee_id").alias("recommended_assignee_id"),
        F.concat(F.col("last_name"), F.col("first_name")).alias("recommended_assignee_name"),
        F.coalesce(F.col("department_name"), F.col("department_id")).alias("recommended_assignee_department"),
        F.col("oct_ot_hours").alias("assignee_oct_ot_hours"),
    )
)

dept_action_win = Window.partitionBy("target_dept_id").orderBy(F.col("expected_rescue_value_jpy").desc(), F.col("target_id").asc())
global_rank_win = Window.orderBy(F.col("expected_rescue_value_jpy").desc(), F.col("target_id").asc())

gold_rescue_df = (
    combined_actions
    .withColumn("dept_seq", F.row_number().over(dept_action_win) - 1)
    .join(
        ranked_pool_df,
        on=(
            (F.col("target_dept_id") == F.col("pool_dept_id"))
            & ((F.col("dept_seq") % F.col("dept_pool_size")) == F.col("rep_slot"))
        ),
        how="left",
    )
    .withColumn("priority_rank", F.row_number().over(global_rank_win))
    .withColumn("action_id", F.format_string("ACT-%04d", F.col("priority_rank")))
    .withColumn("ticket_status", F.lit("READY_FOR_UDF_WRITEBACK"))
    .drop("dept_seq", "pool_dept_id", "rep_slot", "dept_pool_size")
)

# API for GraphQL 公開要件：主キー列の一意性検証
assert gold_rescue_df.groupBy("action_id").count().where("count > 1").count() == 0
gold_rescue_df.write.mode("overwrite").saveAsTable("gold_revenue_rescue_actions")
print("Saved gold_revenue_rescue_actions:", gold_rescue_df.count(), "rows")
