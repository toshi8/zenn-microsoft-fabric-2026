/* ============================================================================
 * Track B: B2B x B2C Revenue Rescue Platform — T-SQL Analytics & DDL Suite
 * Target 1: Fabric Lakehouse SQL Analytics Endpoint / Data Warehouse (lh_contoso_revops)
 * Target 2: Fabric SQL Database (sqldb_contoso_ops) for Translytical UDF Writeback
 * ============================================================================ */

/* ----------------------------------------------------------------------------
 * PART 1: API for GraphQL / Direct Lake 用 主キー制約 DDL (SQL Analytics Endpoint)
 * ※ Fabric Lakehouse / Warehouse の制約仕様に従い NONCLUSTERED + NOT ENFORCED を付与
 * ---------------------------------------------------------------------------- */
ALTER TABLE dbo.gold_revenue_rescue_actions
    ADD CONSTRAINT pk_gold_revenue_rescue_actions PRIMARY KEY NONCLUSTERED (action_id) NOT ENFORCED;

ALTER TABLE dbo.gold_campaign_true_roi
    ADD CONSTRAINT pk_gold_campaign_true_roi PRIMARY KEY NONCLUSTERED (campaign_id) NOT ENFORCED;

ALTER TABLE dbo.gold_hr_sla_monthly
    ADD CONSTRAINT pk_gold_hr_sla_monthly PRIMARY KEY NONCLUSTERED (year_month) NOT ENFORCED;

ALTER TABLE dbo.silver_leads_resolved
    ADD CONSTRAINT pk_silver_leads_resolved PRIMARY KEY NONCLUSTERED (lead_id) NOT ENFORCED;

ALTER TABLE dbo.silver_app_events_keyed
    ADD CONSTRAINT pk_silver_app_events_keyed PRIMARY KEY NONCLUSTERED (event_id) NOT ENFORCED;
GO


/* ----------------------------------------------------------------------------
 * PART 2-A: 名寄せ後のマルチタッチ企業転換リフト分析クエリ
 * （4,092表記 → 1,582社統合後：シングルタッチ vs マルチタッチ企業の商談化率・受注率比較）
 * ---------------------------------------------------------------------------- */
WITH company_funnel AS (
    SELECT
        l.company_key,
        MAX(l.canonical_company_name)                         AS canonical_company_name,
        COUNT(DISTINCT l.lead_id)                             AS touch_count,
        COUNT(DISTINCT l.lead_source)                         AS distinct_channels,
        COUNT(DISTINCT o.opportunity_id)                      AS opp_count,
        COUNT(DISTINCT bo.b2b_order_id)                       AS won_count,
        COALESCE(SUM(bo.total_contract_value), 0)             AS total_won_jpy
    FROM dbo.silver_leads_resolved AS l
    LEFT JOIN dbo.opportunities AS o
        ON l.lead_id = o.lead_id
    LEFT JOIN dbo.b2b_orders AS bo
        ON o.opportunity_id = bo.opportunity_id
    GROUP BY l.company_key
)
SELECT
    CASE
        WHEN touch_count = 1 THEN N'1_シングルタッチ(1回)'
        WHEN touch_count BETWEEN 2 AND 3 THEN N'2_マルチタッチ(2-3回)'
        WHEN touch_count BETWEEN 4 AND 6 THEN N'3_マルチタッチ(4-6回)'
        ELSE N'4_高頻度マルチタッチ(7回以上)'
    END                                                       AS touch_cohort,
    COUNT(*)                                                  AS companies,
    SUM(touch_count)                                          AS total_leads,
    CAST(100.0 * SUM(CASE WHEN opp_count > 0 THEN 1 ELSE 0 END) / COUNT(*) AS DECIMAL(5,2)) AS company_opp_rate_pct,
    CAST(100.0 * SUM(CASE WHEN won_count > 0 THEN 1 ELSE 0 END) / COUNT(*) AS DECIMAL(5,2)) AS company_won_rate_pct,
    SUM(won_count)                                            AS won_orders,
    SUM(total_won_jpy)                                        AS total_won_revenue_jpy
FROM company_funnel
GROUP BY
    CASE
        WHEN touch_count = 1 THEN N'1_シングルタッチ(1回)'
        WHEN touch_count BETWEEN 2 AND 3 THEN N'2_マルチタッチ(2-3回)'
        WHEN touch_count BETWEEN 4 AND 6 THEN N'3_マルチタッチ(4-6回)'
        ELSE N'4_高頻度マルチタッチ(7回以上)'
    END
ORDER BY touch_cohort;
GO


/* ----------------------------------------------------------------------------
 * PART 2-B: 媒体管理画面CVの蜃気楼 vs 真の受注ROAS・赤字垂れ流しキャンペーン監査
 * （2026-10開始の進行中検索広告を除外し、完了済みキャンペーンの純損失額ランキングを算出）
 * ---------------------------------------------------------------------------- */
SELECT
    c.campaign_id,
    c.campaign_name,
    c.channel,
    c.media,
    c.start_date,
    c.end_date,
    c.cost_jpy,
    c.platform_conversions,
    c.actual_leads,
    c.phantom_cv_gap,
    c.disqualified_leads,
    c.opportunities,
    c.won_orders,
    c.won_revenue_jpy,
    c.net_value_jpy,
    c.roas_pct,
    CASE
        WHEN c.start_date >= '2026-10-01' THEN N'進行中（リードタイム途上）'
        WHEN c.cost_jpy > 0 AND c.won_revenue_jpy = 0 THEN N'即時停止（実受注0円）'
        WHEN c.cost_jpy > c.won_revenue_jpy THEN N'赤字垂れ流し（ROAS < 100%）'
        ELSE N'黒字稼働'
    END AS audit_status
FROM dbo.gold_campaign_true_roi AS c
ORDER BY
    CASE WHEN c.start_date >= '2026-10-01' THEN 1 ELSE 0 END ASC,
    c.net_value_jpy ASC;
GO


/* ----------------------------------------------------------------------------
 * PART 2-C: 人事退職・稼働 × 営業SLA「72時間の壁」スコア層別・逸失受注額推計
 * （リードスコア5階層でリード品質交絡を統制した厳密反実仮想推計）
 * ---------------------------------------------------------------------------- */
WITH lead_outcomes AS (
    SELECT
        l.lead_id,
        l.sla_bucket,
        CASE
            WHEN l.lead_score >= 80 THEN N'Tier1_80_100'
            WHEN l.lead_score >= 65 THEN N'Tier2_65_79'
            WHEN l.lead_score >= 50 THEN N'Tier3_50_64'
            WHEN l.lead_score >= 35 THEN N'Tier4_35_49'
            ELSE N'Tier5_00_34'
        END AS score_tier,
        CASE WHEN o.opportunity_id IS NOT NULL THEN 1.0 ELSE 0.0 END AS is_opp,
        CAST(
            COALESCE(bo.total_contract_value, 0)
            + CASE WHEN o.is_won IS NULL AND o.opportunity_id IS NOT NULL
                   THEN (o.amount * o.probability_pct / 100.0) ELSE 0 END
            AS FLOAT
        ) AS realized_or_expected_jpy
    FROM dbo.silver_leads_resolved AS l
    LEFT JOIN dbo.opportunities AS o ON l.lead_id = o.lead_id
    LEFT JOIN dbo.b2b_orders AS bo ON o.opportunity_id = bo.opportunity_id
    WHERE l.sla_bucket <> 'uncontacted'
),
tier_benchmarks AS (
    SELECT
        score_tier,
        SUM(CASE WHEN sla_bucket IN ('<1h', '1-4h', '4-24h') THEN 1 ELSE 0 END) AS le24_leads,
        AVG(CASE WHEN sla_bucket IN ('<1h', '1-4h', '4-24h') THEN is_opp END)   AS le24_opp_rate,
        AVG(CASE WHEN sla_bucket IN ('<1h', '1-4h', '4-24h') THEN realized_or_expected_jpy END) AS le24_rev_per_lead,
        SUM(CASE WHEN sla_bucket = '>72h' THEN 1 ELSE 0 END)                    AS gt72_leads,
        AVG(CASE WHEN sla_bucket = '>72h' THEN is_opp END)                      AS gt72_opp_rate,
        AVG(CASE WHEN sla_bucket = '>72h' THEN realized_or_expected_jpy END)    AS gt72_rev_per_lead,
        SUM(CASE WHEN sla_bucket = '>72h' THEN realized_or_expected_jpy ELSE 0 END) AS gt72_actual_rev
    FROM lead_outcomes
    GROUP BY score_tier
)
SELECT
    score_tier,
    gt72_leads,
    le24_leads,
    CAST(100.0 * gt72_opp_rate AS DECIMAL(5,2))     AS gt72_opp_rate_pct,
    CAST(100.0 * le24_opp_rate AS DECIMAL(5,2))     AS le24_opp_rate_pct,
    CAST(ROUND(gt72_leads * (le24_opp_rate - gt72_opp_rate), 1) AS DECIMAL(8,1)) AS expected_lost_opps,
    CAST(ROUND(gt72_leads * le24_rev_per_lead - gt72_actual_rev, 0) AS BIGINT)   AS expected_lost_revenue_jpy
FROM tier_benchmarks
ORDER BY score_tier;
GO


/* ----------------------------------------------------------------------------
 * PART 2-D: Android 5.4.0 `PAYMENT_SDK_TIMEOUT` × `price: null` マスタ復元・VIP被害会員抽出
 * ---------------------------------------------------------------------------- */
WITH timeout_sessions AS (
    SELECT DISTINCT session_id
    FROM dbo.silver_app_events_keyed
    WHERE platform = 'Android'
      AND app_version = '5.4.0'
      AND error_code = 'PAYMENT_SDK_TIMEOUT'
),
purchased_sessions AS (
    SELECT DISTINCT session_id
    FROM dbo.silver_app_events_keyed
    WHERE event_name = 'purchase'
)
SELECT
    e.bridged_customer_id                                     AS customer_id,
    c.member_rank,
    c.prefecture,
    COUNT(DISTINCT e.session_id)                              AS failed_checkout_sessions,
    SUM(COALESCE(e.logged_price_jpy, 0) * e.quantity)         AS naive_logged_cart_jpy,
    SUM(e.effective_line_amount_jpy)                          AS master_restored_cart_jpy
FROM dbo.silver_app_events_keyed AS e
INNER JOIN timeout_sessions AS ts ON e.session_id = ts.session_id
LEFT JOIN purchased_sessions AS ps ON e.session_id = ps.session_id
LEFT JOIN dbo.customers AS c ON e.bridged_customer_id = c.customer_id
WHERE ps.session_id IS NULL
  AND e.event_name = 'add_to_cart'
  AND e.bridged_customer_id IS NOT NULL
GROUP BY e.bridged_customer_id, c.member_rank, c.prefecture
ORDER BY master_restored_cart_jpy DESC;
GO


/* ----------------------------------------------------------------------------
 * PART 3: Fabric SQL Database (`sqldb_contoso_ops`) 用 オペレーショナル書き戻しテーブル DDL
 * Power BI Translytical Task Flows + User Data Functions から 1クリック起票される実務DB
 * ---------------------------------------------------------------------------- */
IF OBJECT_ID('dbo.action_tickets', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.action_tickets (
        ticket_id                 NVARCHAR(32)   NOT NULL PRIMARY KEY,
        action_id                 NVARCHAR(24)   NOT NULL UNIQUE,
        action_category           NVARCHAR(48)   NOT NULL,
        target_id                 NVARCHAR(48)   NOT NULL,
        target_name               NVARCHAR(200)  NOT NULL,
        urgency                   NVARCHAR(16)   NOT NULL,
        expected_rescue_value_jpy BIGINT         NOT NULL,
        assignee_employee_id      NVARCHAR(16)   NOT NULL,
        assignee_name             NVARCHAR(64)   NOT NULL,
        assignee_department       NVARCHAR(64)   NOT NULL,
        assignee_ot_hours_at_assign DECIMAL(5,1) NOT NULL,
        action_note               NVARCHAR(500)  NULL,
        ticket_status             NVARCHAR(24)   NOT NULL DEFAULT 'ASSIGNED',
        created_by_upn            NVARCHAR(128)  NOT NULL,
        created_at_jst            DATETIME2(0)   NOT NULL DEFAULT DATEADD(HOUR, 9, SYSUTCDATETIME()),
        updated_at_jst            DATETIME2(0)   NOT NULL DEFAULT DATEADD(HOUR, 9, SYSUTCDATETIME())
    );
END;
GO

IF OBJECT_ID('dbo.action_audit_log', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.action_audit_log (
        audit_id                  BIGINT IDENTITY(1,1) NOT NULL PRIMARY KEY,
        ticket_id                 NVARCHAR(32)   NOT NULL,
        action_id                 NVARCHAR(24)   NOT NULL,
        event_type                NVARCHAR(32)   NOT NULL,
        operator_upn              NVARCHAR(128)  NOT NULL,
        payload_json              NVARCHAR(MAX)  NOT NULL,
        logged_at_jst             DATETIME2(0)   NOT NULL DEFAULT DATEADD(HOUR, 9, SYSUTCDATETIME())
    );
END;
GO

/* 労務ガードレール用：人事勤怠マスタから同期される当月残業時間台帳テーブル
 * クライアント引数だけに依存せず、UDF トランザクション内でサーバーサイド参照するために使用する */
IF OBJECT_ID('dbo.employee_overtime_balances', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.employee_overtime_balances (
        employee_id               NVARCHAR(16)   NOT NULL PRIMARY KEY,
        employee_name             NVARCHAR(64)   NOT NULL,
        department_name           NVARCHAR(64)   NOT NULL,
        year_month                CHAR(7)        NOT NULL,
        recorded_ot_hours         DECIMAL(5,1)   NOT NULL,
        synced_at_jst             DATETIME2(0)   NOT NULL DEFAULT DATEADD(HOUR, 9, SYSUTCDATETIME())
    );
END;
GO


/* ----------------------------------------------------------------------------
 * PART 4: OneLake ゼロETL 双方向閉ループ還流 View (`lh_contoso_revops` SQL 分析エンドポイント)
 * 前提: `lh_contoso_revops` の SQL 分析エンドポイント左上の `[+ ウェアハウス]` から
 *       同一ワークスペース内の `sqldb_contoso_ops` を追加して 3部構成名で参照する。
 *       （※ `sqldb_contoso_ops` で MERGE/UPDATE を実行すると OneLake ミラーに
 *          Delta Deletion Vector が生成され Lakehouse テーブルショートカットでは選択不可となるため、
 *          SQL 分析エンドポイントの Cross-Database View が標準ベストプラクティス）
 * 効果: UDF / GraphQL で書き戻したステータス・実担当者・起票時刻が ETL なしで即時還流する！
 * ---------------------------------------------------------------------------- */
CREATE OR ALTER VIEW dbo.vw_rescue_actions_closed_loop AS
SELECT
    g.action_id,
    g.priority_rank,
    g.action_category,
    g.target_id,
    g.target_name,
    g.urgency,
    g.expected_rescue_value_jpy,
    COALESCE(t.assignee_employee_id, g.recommended_assignee_id)          AS effective_assignee_id,
    COALESCE(t.assignee_name, g.recommended_assignee_name)               AS effective_assignee_name,
    COALESCE(t.assignee_department, g.recommended_assignee_department)   AS effective_assignee_department,
    COALESCE(t.assignee_ot_hours_at_assign, g.assignee_oct_ot_hours)     AS assignee_ot_hours,
    COALESCE(t.ticket_status, g.ticket_status)                           AS live_ticket_status,
    t.ticket_id                                                          AS persisted_ticket_id,
    t.action_note,
    t.updated_at_jst                                                     AS last_dispatched_at_jst
FROM dbo.gold_revenue_rescue_actions AS g
LEFT JOIN sqldb_contoso_ops.dbo.action_tickets AS t
    ON g.action_id = t.action_id;
GO
