-- Microsoft Fabric SQL Database (sqldb_contoso_ops) 共通書き戻しスキーマ
-- Track A（全社インシデント＆トリアージ管制塔）/ Track B（B2B×B2C 売上救出 RevOps）の両方で共通利用可能

CREATE TABLE dbo.action_tickets (
    ticket_id          NVARCHAR(64)   NOT NULL PRIMARY KEY,
    track_domain       NVARCHAR(32)   NOT NULL, -- 'FACTORY_IOT', 'APP_SRE', 'B2B_SALES', 'STORE_OPS', 'AD_BUDGET'
    source_entity_id   NVARCHAR(64)   NOT NULL, -- inquiry_id, lead_id, equipment_id, campaign_id, session_id 等
    target_site_or_ver NVARCHAR(64)   NULL,     -- store_id (S07), equipment_id (CHL-01), app_version (Android 5.4.0) 等
    severity           NVARCHAR(16)   NOT NULL, -- 'CRITICAL', 'HIGH', 'MEDIUM', 'LOW'
    estimated_jpy      BIGINT         NOT NULL, -- 推定損失回避額 または 期待救出売上額（円）
    title              NVARCHAR(200)  NOT NULL,
    evidence_summary   NVARCHAR(1000) NULL,
    recommended_action NVARCHAR(500)  NOT NULL,
    assigned_to        NVARCHAR(64)   NULL,     -- 担当部署または従業員ID (例: 'D202 / E10113')
    status             NVARCHAR(32)   NOT NULL DEFAULT 'OPEN', -- 'OPEN', 'IN_PROGRESS', 'RESOLVED'
    operator_comment   NVARCHAR(500)  NULL,
    created_at         DATETIME2      NOT NULL DEFAULT SYSUTCDATETIME(),
    updated_at         DATETIME2      NOT NULL DEFAULT SYSUTCDATETIME()
);

-- 疎通確認用テストレコード
INSERT INTO dbo.action_tickets (
    ticket_id, track_domain, source_entity_id, target_site_or_ver,
    severity, estimated_jpy, title, evidence_summary,
    recommended_action, assigned_to, status, operator_comment
)
VALUES (
    'TKT-SMOKE-001', 'B2B_SALES', 'INQ20240112-004', 'H01',
    'HIGH', 818000, N'CS未連携の法人オフィスコーヒー導入相談（社員30名）の救出',
    N'CS問い合わせ本文より法人導入ニーズを検出（leads.source_inquiry_id 未紐付）',
    N'インサイドセールス課（D202）へ即時リード起票・架電アサイン',
    'D202', 'OPEN', N'スモークテスト初期投入'
);

SELECT * FROM dbo.action_tickets;
