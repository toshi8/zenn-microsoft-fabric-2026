# Fabric Notebook (PySpark): Track A — CS神経ハブ × 全社インシデント＆埋没商談トリアージ管制塔
# 対象ワークスペース: Contoso Coffee Trial Workspace (Microsoft Fabric 無料試用版 F64相当・Copilot非依存)
# レイヤー構成: Files/ (OneLake Raw) -> Bronze Delta -> Silver Delta -> Gold Delta (`gold_triage_tickets`)

import unicodedata
from pyspark.sql import SparkSession, Window
from pyspark.sql import functions as F
from pyspark.sql.types import ArrayType, DoubleType, IntegerType, StringType, StructField, StructType
from pyspark.ml import Pipeline
from pyspark.ml.feature import CountVectorizer, IDF, NGram, Normalizer, RegexTokenizer, StringIndexer
from pyspark.ml.classification import LogisticRegression

spark = SparkSession.builder.getOrCreate()

RAW_BASE = "Files/contoso-coffee-data"

# ============================================================================
# 1. UDF定義: NFKC全角→半角正規化 ＆ 表記ゆれロット番号正規化
# ============================================================================
@F.udf(returnType=StringType())
def nfkc_normalize_udf(text: str) -> str:
    if text is None:
        return ""
    return unicodedata.normalize("NFKC", text)


@F.udf(returnType=StringType())
def extract_canonical_lot_udf(text: str) -> str:
    import re
    import unicodedata

    if not text:
        return None
    norm = unicodedata.normalize("NFKC", text)
    m = re.search(
        r"(?i)(?<![A-Z0-9])L?[-_\s]*(2[456](?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01]))[-_\s]*(R1|R2|D|O|P)(?:[-_\s]*(\d{1,2}))?(?![A-Z0-9])",
        norm,
    )
    if not m:
        return None
    yymmdd, line_cd, seq = m.group(1), m.group(2).upper(), m.group(3)
    if seq is not None:
        return f"L{yymmdd}-{line_cd}-{int(seq):02d}"
    return f"L{yymmdd}-{line_cd}"


# ============================================================================
# 2. Bronze -> Silver: CS問い合わせ (9,523件) NFKC正規化＋文字N-gram TF-IDF分類
#    ※ 無料試用版で Copilot / AI Functions を使わず Spark ML だけで高精度推論
# ============================================================================
df_inq_raw = spark.read.json(f"{RAW_BASE}/06_customer_support/inquiries.jsonl")

df_inq_clean = (
    df_inq_raw.withColumn(
        "full_text_nfkc",
        nfkc_normalize_udf(F.concat_ws("\n", F.coalesce("subject", F.lit("")), F.coalesce("body", F.lit("")))),
    )
    .withColumn("regex_lot_candidate", extract_canonical_lot_udf(F.col("full_text_nfkc")))
    .withColumn(
        "resolved_lot_no",
        F.coalesce(F.col("lot_no"), F.col("regex_lot_candidate")),
    )
    .withColumn(
        "extracted_app_version",
        F.regexp_extract(F.col("full_text_nfkc"), r"(?:アプリ:|バージョン[：:\s]*)([45]\.\d+\.\d+)", 1),
    )
)

# 文字単位に分割して Character Bi-gram / Tri-gram TF-IDF + L2正規化線形分類器を学習
df_labeled = df_inq_clean.filter(F.col("category").isNotNull())
df_unlabeled = df_inq_clean.filter(F.col("category").isNull())

label_indexer = StringIndexer(inputCol="category", outputCol="label", handleInvalid="keep")
char_tokenizer = RegexTokenizer(inputCol="full_text_nfkc", outputCol="chars", pattern="", minTokenLength=1)
bigram = NGram(n=2, inputCol="chars", outputCol="bigrams")
cv = CountVectorizer(inputCol="bigrams", outputCol="raw_tf", vocabSize=12000, minDF=3.0)
idf = IDF(inputCol="raw_tf", outputCol="tfidf")
l2_norm = Normalizer(inputCol="tfidf", outputCol="features", p=2.0)
clf = LogisticRegression(featuresCol="features", labelCol="label", maxIter=60, regParam=0.02, family="multinomial")

nlp_pipeline = Pipeline(stages=[label_indexer, char_tokenizer, bigram, cv, idf, l2_norm, clf])
nlp_model = nlp_pipeline.fit(df_labeled)

labels_list = nlp_model.stages[0].labels
idx_to_label_udf = F.udf(lambda idx: labels_list[int(idx)], StringType())

df_unlabeled_pred = (
    nlp_model.transform(df_unlabeled)
    .withColumn("inferred_category", idx_to_label_udf(F.col("prediction")))
    .select("inquiry_id", "inferred_category")
)

df_silver_inquiries = (
    df_inq_clean.join(df_unlabeled_pred, on="inquiry_id", how="left")
    .withColumn("effective_category", F.coalesce(F.col("category"), F.col("inferred_category")))
    .withColumn("was_ai_rescued", F.col("category").isNull())
)
df_silver_inquiries.write.mode("overwrite").format("delta").saveAsTable("silver_cs_inquiries")

# ============================================================================
# 3. Bronze -> Silver: 工場IoTセンサー (212万行) クレンジング＆定常稼働日次Zスコア
# ============================================================================
df_iot_raw = (
    spark.read.option("header", True)
    .csv(f"{RAW_BASE}/02_manufacturing_iot/sensor_readings/*.csv")
    .dropDuplicates(["equipment_id", "timestamp"])
)

df_iot_run = (
    df_iot_raw.filter(F.col("status") == "RUN")
    .withColumn("event_date", F.to_date("timestamp"))
    .withColumn("temp_c", F.col("temperature_c").cast("double"))
    .withColumn("vib_mms", F.col("vibration_mm_s").cast("double"))
    .withColumn("pres_kpa", F.col("pressure_kpa").cast("double"))
    # 外れ値 999.9 / 負値をクレンジング（CHL-01冷媒圧力1250-2200kPaを誤除外しない物理上限設定）
    .withColumn("temp_c", F.when((F.col("temp_c") >= 0) & (F.col("temp_c") < 450) & (F.col("temp_c") != 999.9), F.col("temp_c")))
    .withColumn("vib_mms", F.when((F.col("vib_mms") >= 0) & (F.col("vib_mms") < 100), F.col("vib_mms")))
    .withColumn("pres_kpa", F.when((F.col("pres_kpa") >= 0) & (F.col("pres_kpa") < 4000), F.col("pres_kpa")))
    # PKG-01 朝の昇温区間(60℃→140℃)を除外した定常シール温度列
    .withColumn(
        "steady_temp_c",
        F.when((F.col("equipment_id") == "PKG-01") & (F.col("temp_c") < 140.0), F.lit(None)).otherwise(F.col("temp_c")),
    )
)

df_silver_iot_daily = df_iot_run.groupBy("equipment_id", "event_date").agg(
    F.count("*").alias("run_minutes"),
    F.avg("temp_c").alias("avg_temp_c"),
    F.avg("steady_temp_c").alias("avg_steady_temp_c"),
    F.avg("vib_mms").alias("avg_vibration_mm_s"),
    F.avg("pres_kpa").alias("avg_pressure_kpa"),
)

w_base = Window.partitionBy("equipment_id").orderBy("event_date").rowsBetween(-28, -7)
df_silver_iot_z = (
    df_silver_iot_daily.withColumn("base_temp_mu", F.avg("avg_steady_temp_c").over(w_base))
    .withColumn("base_temp_sd", F.stddev("avg_steady_temp_c").over(w_base))
    .withColumn("base_vib_mu", F.avg("avg_vibration_mm_s").over(w_base))
    .withColumn("base_vib_sd", F.stddev("avg_vibration_mm_s").over(w_base))
    .withColumn(
        "temp_z_score",
        (F.col("avg_steady_temp_c") - F.col("base_temp_mu")) / F.greatest(F.col("base_temp_sd"), F.lit(0.01)),
    )
    .withColumn(
        "vib_z_score",
        (F.col("avg_vibration_mm_s") - F.col("base_vib_mu")) / F.greatest(F.col("base_vib_sd"), F.lit(0.005)),
    )
)
df_silver_iot_z.write.mode("overwrite").format("delta").saveAsTable("silver_iot_daily_drift")

# ============================================================================
# 4. Bronze -> Silver: アプリ半構造JSON統合 (v5 + 旧4.9.3) ＆ price:null 売上復元
# ============================================================================
df_app_raw = spark.read.json(f"{RAW_BASE}/08_app_logs/events/*.jsonl")
df_products = (
    spark.read.option("header", True)
    .csv(f"{RAW_BASE}/01_retail_ec/products.csv")
    .select(F.col("product_id").alias("p_id"), F.col("current_price").cast("int").alias("master_unit_price"))
)
df_orders = (
    spark.read.option("header", True)
    .csv(f"{RAW_BASE}/01_retail_ec/orders/*.csv")
    .select("order_id", "customer_id", F.col("total_incl_tax").cast("int"))
)

df_app_unified = (
    df_app_raw.withColumn("unified_event_id", F.coalesce(F.col("event_id"), F.col("eventId")))
    .dropDuplicates(["unified_event_id"])
    .withColumn("unified_event_name", F.coalesce(F.col("event_name"), F.col("name")))
    .withColumn(
        "event_ts",
        F.coalesce(
            F.to_timestamp("event_timestamp"),
            F.to_timestamp(F.from_unixtime(F.col("ts") / 1000.0)),
        ),
    )
    .withColumn("member_hash", F.coalesce(F.col("user.member_id_hash"), F.col("memberHash")))
    .withColumn("session_id", F.coalesce(F.col("session.session_id"), F.col("sid")))
    .withColumn("platform", F.coalesce(F.col("device.platform"), F.split(F.col("os"), " ").getItem(0)))
    .withColumn("app_version", F.coalesce(F.col("device.app_version"), F.col("appVer")))
    .withColumn("product_id", F.coalesce(F.col("params.product_id"), F.col("itemId")))
    .withColumn("quantity", F.coalesce(F.col("params.quantity"), F.col("qty"), F.lit(1)).cast("int"))
    .withColumn("raw_price", F.coalesce(F.col("params.price"), F.col("price")).cast("int"))
    .withColumn("order_id", F.coalesce(F.col("params.order_id"), F.col("orderNo")))
    .withColumn("error_code", F.coalesce(F.col("params.error_code"), F.col("err")))
    .join(df_products, F.col("product_id") == F.col("p_id"), how="left")
    .withColumn("restored_unit_price", F.coalesce(F.col("raw_price"), F.col("master_unit_price")))
    .withColumn("restored_line_excl_jpy", F.col("restored_unit_price") * F.col("quantity"))
    .drop("p_id")
)
df_app_unified.write.mode("overwrite").format("delta").saveAsTable("silver_app_events_unified")

# member_id_hash -> purchase.order_id -> orders.customer_id 逆引きブリッジ
df_member_bridge = (
    df_app_unified.filter((F.col("unified_event_name") == "purchase") & F.col("member_hash").isNotNull())
    .select("member_hash", "order_id")
    .join(df_orders.filter(F.col("customer_id").isNotNull()), on="order_id", how="inner")
    .select("member_hash", "customer_id")
    .dropDuplicates(["member_hash"])
)
df_member_bridge.write.mode("overwrite").format("delta").saveAsTable("silver_app_member_bridge")

# ============================================================================
# 5. Silver -> Gold: 全社共通金額インパクト順トリアージマート `gold_triage_tickets`
#    （Direct Lake セマンティックモデル ＆ Power BI Translytical Task Flows 連携先）
# ============================================================================
df_leads = spark.read.option("header", True).csv(f"{RAW_BASE}/03_sales_marketing/leads.csv")

# 例: CS埋没の未連携法人ホットリード抽出
df_unlinked_b2b_tickets = (
    df_silver_inquiries.filter(F.col("effective_category") == "法人・大口")
    .join(df_leads.select(F.col("source_inquiry_id").alias("inquiry_id")), on="inquiry_id", how="left_anti")
    .select(
        F.concat(F.lit("TRG-B2B-"), F.col("inquiry_id")).alias("ticket_id"),
        F.lit("CS × 法人営業").alias("domain"),
        F.lit("HIGH").alias("severity"),
        F.concat(F.lit("CRM未連携の法人相談サルベージ: "), F.col("subject")).alias("title"),
        F.coalesce(F.col("customer_id"), F.col("inquiry_id")).alias("target_entity"),
        F.lit("法人営業部").alias("owner_department"),
        F.when(F.col("full_text_nfkc").contains("オフィス"), F.lit(229040)).otherwise(F.lit(78750)).alias("estimated_impact_jpy"),
        F.lit("OPEN").alias("status"),
    )
)

df_unlinked_b2b_tickets.write.mode("overwrite").format("delta").saveAsTable("gold_triage_b2b_candidates")
print("Silver & Gold Delta tables materialized successfully in OneLake.")
