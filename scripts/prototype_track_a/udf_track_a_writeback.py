"""
Fabric User Data Functions (UDF): Track A — Power BI Translytical Task Flows 書き戻し関数
接続先: Fabric SQL Database `sqldb_contoso_ops` (`dbo.action_tickets`, `dbo.ticket_audit_log`)

Power BI レポート上のボタンスライサー／テキスト入力から直接呼び出され、
CS・製造保全・法人営業・情報システム・店舗運営の各現場へトリアージチケットを起票・更新する。
※ 無料試用版（F64相当）のコア機能（User Data Functions + Fabric SQL Database）のみで動作。
"""

import datetime
import json
import fabric.functions as fn

udf = fn.UserDataFunctions()

ALLOWED_SEVERITIES = {"CRITICAL", "HIGH", "MEDIUM", "LOW"}
ALLOWED_STATUSES = {"OPEN", "ASSIGNED", "IN_PROGRESS", "RESOLVED"}
ALLOWED_DEPARTMENTS = {
    "品質保証部・製造保全課",
    "製造保全課",
    "製造保全課・EC運営（物流）",
    "製造保全課・品質保証部",
    "法人営業部",
    "法人営業部（インサイドセールス）",
    "情報システム部・CRMマーケ課",
    "店舗運営部・人事労務課",
    "店舗運営部・施設管理課",
    "施設管理課",
}


@udf.connection(argName="sqlDB", alias="sqldb_contoso_ops")
@udf.function()
def dispatch_triage_ticket(
    sqlDB: fn.FabricSqlConnection,
    ticket_id: str,
    owner_department: str,
    assignee_email: str,
    new_status: str,
    action_type: str,
    operator_comment: str,
    estimated_impact_jpy: int,
) -> str:
    """
    Power BI の Translytical Task Flow ボタンから呼び出され、
    トリアージチケットのステータス・担当者・実行アクションを Fabric SQL Database に即時書き戻す。
    Direct Lake + DirectQuery ハイブリッド構成により、書き戻し直後に Power BI 画面が自動更新される。
    """
    clean_ticket_id = (ticket_id or "").strip().upper()
    if not clean_ticket_id.startswith("TRG-"):
        raise fn.UserThrownError(
            "不正なチケットID形式です ('TRG-' で始まるIDを指定してください)。",
            {"ticket_id": ticket_id},
        )

    clean_status = (new_status or "ASSIGNED").strip().upper()
    if clean_status not in ALLOWED_STATUSES:
        raise fn.UserThrownError(
            f"許可されていないステータスです: {clean_status}",
            {"allowed": sorted(ALLOWED_STATUSES)},
        )

    clean_dept = (owner_department or "").strip()
    if clean_dept and clean_dept not in ALLOWED_DEPARTMENTS:
        raise fn.UserThrownError(
            f"未登録の担当部門です: {clean_dept}",
            {"allowed_departments": sorted(ALLOWED_DEPARTMENTS)},
        )

    clean_comment = (operator_comment or "").strip()[:500]
    now_jst = datetime.datetime.now(
        datetime.timezone(datetime.timedelta(hours=9))
    ).strftime("%Y-%m-%d %H:%M:%S")

    conn = sqlDB.connect()
    try:
        cursor = conn.cursor()

        # 1. テーブル未作成時の安全な初期化（初回実行対応）
        cursor.execute(
            """
            IF OBJECT_ID('dbo.action_tickets', 'U') IS NULL
            CREATE TABLE dbo.action_tickets (
                ticket_id            NVARCHAR(32)  NOT NULL PRIMARY KEY,
                owner_department     NVARCHAR(64)  NOT NULL,
                assignee_email       NVARCHAR(128) NULL,
                status               NVARCHAR(24)  NOT NULL,
                action_type          NVARCHAR(64)  NOT NULL,
                operator_comment     NVARCHAR(500) NULL,
                estimated_impact_jpy BIGINT        NOT NULL DEFAULT 0,
                updated_at_jst       DATETIME2     NOT NULL
            );

            IF OBJECT_ID('dbo.ticket_audit_log', 'U') IS NULL
            CREATE TABLE dbo.ticket_audit_log (
                audit_id             BIGINT IDENTITY(1,1) PRIMARY KEY,
                ticket_id            NVARCHAR(32)  NOT NULL,
                action_type          NVARCHAR(64)  NOT NULL,
                new_status           NVARCHAR(24)  NOT NULL,
                assignee_email       NVARCHAR(128) NULL,
                operator_comment     NVARCHAR(500) NULL,
                logged_at_jst        DATETIME2     NOT NULL
            );
            """
        )

        # 2. MERGE (UPSERT) による冪等なチケット更新
        cursor.execute(
            """
            MERGE dbo.action_tickets AS tgt
            USING (SELECT ? AS ticket_id) AS src
            ON tgt.ticket_id = src.ticket_id
            WHEN MATCHED THEN
                UPDATE SET
                    owner_department     = ?,
                    assignee_email       = ?,
                    status               = ?,
                    action_type          = ?,
                    operator_comment     = ?,
                    estimated_impact_jpy = ?,
                    updated_at_jst       = ?
            WHEN NOT MATCHED THEN
                INSERT (
                    ticket_id, owner_department, assignee_email, status,
                    action_type, operator_comment, estimated_impact_jpy, updated_at_jst
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                clean_ticket_id,
                clean_dept,
                assignee_email,
                clean_status,
                action_type,
                clean_comment,
                int(estimated_impact_jpy),
                now_jst,
                clean_ticket_id,
                clean_dept,
                assignee_email,
                clean_status,
                action_type,
                clean_comment,
                int(estimated_impact_jpy),
                now_jst,
            ),
        )

        # 3. 監査証跡ログ追記（誰がいつどの判断で現場へディスパッチしたかを記録）
        cursor.execute(
            """
            INSERT INTO dbo.ticket_audit_log (
                ticket_id, action_type, new_status, assignee_email, operator_comment, logged_at_jst
            )
            VALUES (?, ?, ?, ?, ?, ?);
            """,
            (clean_ticket_id, action_type, clean_status, assignee_email, clean_comment, now_jst),
        )

        conn.commit()
    finally:
        conn.close()

    return json.dumps(
        {
            "ok": True,
            "ticket_id": clean_ticket_id,
            "status": clean_status,
            "owner_department": clean_dept,
            "action_type": action_type,
            "estimated_impact_jpy": int(estimated_impact_jpy),
            "updated_at_jst": now_jst,
            "message": f"{clean_ticket_id} を {clean_dept} へディスパッチしました ({clean_status})",
        },
        ensure_ascii=False,
    )
