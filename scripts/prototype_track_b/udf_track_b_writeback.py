"""
Fabric User Data Functions (Python): Track B — Translytical Writeback Engine
Connected Item: Fabric SQL Database `sqldb_contoso_ops` (alias: "sqldbcontosoops")
Invoked From: Power BI Direct Lake Report Button (Translytical Task Flows) or Custom App

Note: Microsoft Fabric User Data Functions require camelCase parameter names (no underscores).
"""

import datetime
import json
import uuid
import fabric.functions as fn

udf = fn.UserDataFunctions()

MAX_MONTHLY_OVERTIME_GUARDRAIL_HOURS = 25.0
ALLOWED_CATEGORIES = {
    "AD_BUDGET_STOP_REALLOC",
    "B2B_ORPHAN_OPPORTUNITY",
    "B2B_SLA_UNCONTACTED_LEAD",
    "B2B_ORPHAN_HOT_MQL",
    "CS_BURIED_B2B_LEAD",
    "B2C_APP_VIP_RECOVERY",
}


@udf.connection(argName="sqlDB", alias="sqldbcontosoops")
@udf.function()
def dispatch_rescue_ticket(
    sqlDB: fn.FabricSqlConnection,
    actionId: str,
    actionCategory: str,
    targetId: str,
    targetName: str,
    urgency: str,
    expectedRescueValueJpy: int,
    assigneeEmployeeId: str,
    assigneeName: str,
    assigneeDepartment: str,
    assigneeOctOtHours: float,
    actionNote: str = "",
    operatorUpn: str = "revops-lead@contoso-coffee.co.jp",
) -> str:
    """
    Power BI Translytical Task Flow から呼び出され、リード救出アサインまたは赤字広告停止チケットを
    Fabric SQL Database (`dbo.action_tickets`) へ冪等(MERGE)起票する。
    """
    if actionCategory not in ALLOWED_CATEGORIES:
        raise fn.UserThrownError(
            f"Invalid actionCategory '{actionCategory}'. Allowed: {sorted(ALLOWED_CATEGORIES)}"
        )
    if assigneeOctOtHours > MAX_MONTHLY_OVERTIME_GUARDRAIL_HOURS:
        raise fn.UserThrownError(
            f"労務ガードレール警告: 担当者 {assigneeName} ({assigneeEmployeeId}) の当月残業時間が "
            f"{assigneeOctOtHours:.1f}h（上限 {MAX_MONTHLY_OVERTIME_GUARDRAIL_HOURS:.1f}h）を超過しています。"
            "他の低負荷担当者を選択してください。"
        )

    jst_now = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=9)).strftime("%Y-%m-%d %H:%M:%S")
    candidate_ticket_id = f"TKT-{actionId.replace('ACT-', '')}-{uuid.uuid4().hex[:6].upper()}"
    default_status = "AD_PAUSE_REQUESTED" if actionCategory == "AD_BUDGET_STOP_REALLOC" else "ASSIGNED"

    conn = sqlDB.connect()
    cursor = conn.cursor()
    try:
        merge_sql = """
        MERGE INTO dbo.action_tickets AS tgt
        USING (SELECT ? AS action_id) AS src
           ON tgt.action_id = src.action_id
        WHEN MATCHED THEN
            UPDATE SET
                assignee_employee_id        = ?,
                assignee_name               = ?,
                assignee_department         = ?,
                assignee_ot_hours_at_assign = ?,
                action_note                 = ?,
                ticket_status               = ?,
                updated_at_jst              = ?
        WHEN NOT MATCHED THEN
            INSERT (
                ticket_id, action_id, action_category, target_id, target_name,
                urgency, expected_rescue_value_jpy, assignee_employee_id, assignee_name,
                assignee_department, assignee_ot_hours_at_assign, action_note,
                ticket_status, created_by_upn, created_at_jst, updated_at_jst
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """
        cursor.execute(
            merge_sql,
            (
                actionId,
                assigneeEmployeeId,
                assigneeName,
                assigneeDepartment,
                round(float(assigneeOctOtHours), 1),
                actionNote,
                default_status,
                jst_now,
                candidate_ticket_id,
                actionId,
                actionCategory,
                targetId,
                targetName,
                urgency,
                int(expectedRescueValueJpy),
                assigneeEmployeeId,
                assigneeName,
                assigneeDepartment,
                round(float(assigneeOctOtHours), 1),
                actionNote,
                default_status,
                operatorUpn,
                jst_now,
                jst_now,
            ),
        )

        # 再アサイン(WHEN MATCHED)時も実テーブル上の既存 ticket_id を正確に監査記録する
        cursor.execute("SELECT ticket_id FROM dbo.action_tickets WHERE action_id = ?;", (actionId,))
        row = cursor.fetchone()
        persisted_ticket_id = row[0] if row else candidate_ticket_id

        audit_payload = json.dumps(
            {
                "action_category": actionCategory,
                "target_id": targetId,
                "expected_rescue_value_jpy": int(expectedRescueValueJpy),
                "assignee_employee_id": assigneeEmployeeId,
                "assignee_oct_ot_hours": round(float(assigneeOctOtHours), 1),
                "status": default_status,
                "note": actionNote,
            },
            ensure_ascii=False,
        )
        cursor.execute(
            """
            INSERT INTO dbo.action_audit_log (ticket_id, action_id, event_type, operator_upn, payload_json, logged_at_jst)
            VALUES (?, ?, 'DISPATCH_UPSERT', ?, ?, ?);
            """,
            (persisted_ticket_id, actionId, operatorUpn, audit_payload, jst_now),
        )
        conn.commit()
    finally:
        cursor.close()
        conn.close()

    return json.dumps(
        {
            "ok": True,
            "ticket_id": persisted_ticket_id,
            "action_id": actionId,
            "ticket_status": default_status,
            "assigned_to": f"{assigneeName} ({assigneeEmployeeId} / {assigneeDepartment})",
            "expected_rescue_value_jpy": int(expectedRescueValueJpy),
            "timestamp_jst": jst_now,
            "message": f"[{default_status}] {targetName} を {assigneeName}（当月残業 {assigneeOctOtHours:.1f}h）へ起票しました。",
        },
        ensure_ascii=False,
    )


@udf.connection(argName="sqlDB", alias="sqldbcontosoops")
@udf.function()
def update_ticket_resolution(
    sqlDB: fn.FabricSqlConnection,
    actionId: str,
    newStatus: str,
    resolutionNote: str = "",
    operatorUpn: str = "sales-rep@contoso-coffee.co.jp",
) -> str:
    """営業・マーケ・EC担当者がチケットの完了（CONTACTED / AD_PAUSED / COUPON_SENT / RESOLVED_WON）を書き戻す。"""
    valid_statuses = {
        "ASSIGNED",
        "AD_PAUSE_REQUESTED",
        "IN_PROGRESS",
        "CONTACTED",
        "AD_PAUSED",
        "COUPON_SENT",
        "RESOLVED_WON",
    }
    if newStatus not in valid_statuses:
        raise fn.UserThrownError(f"Invalid status '{newStatus}'. Must be one of {sorted(valid_statuses)}")

    jst_now = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=9)).strftime("%Y-%m-%d %H:%M:%S")
    conn = sqlDB.connect()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT ticket_id FROM dbo.action_tickets WHERE action_id = ?;", (actionId,))
        row = cursor.fetchone()
        if not row:
            raise fn.UserThrownError(f"対象チケット (actionId='{actionId}') がまだ起票されていません。")
        persisted_ticket_id = row[0]

        cursor.execute(
            """
            UPDATE dbo.action_tickets
               SET ticket_status  = ?,
                   action_note    = COALESCE(NULLIF(?, ''), action_note),
                   updated_at_jst = ?
             WHERE action_id = ?;
            """,
            (newStatus, resolutionNote, jst_now, actionId),
        )
        cursor.execute(
            """
            INSERT INTO dbo.action_audit_log (ticket_id, action_id, event_type, operator_upn, payload_json, logged_at_jst)
            VALUES (?, ?, 'STATUS_UPDATE', ?, ?, ?);
            """,
            (
                persisted_ticket_id,
                actionId,
                operatorUpn,
                json.dumps({"new_status": newStatus, "resolution_note": resolutionNote}, ensure_ascii=False),
                jst_now,
            ),
        )
        conn.commit()
    finally:
        cursor.close()
        conn.close()

    return json.dumps(
        {
            "ok": True,
            "ticket_id": persisted_ticket_id,
            "action_id": actionId,
            "new_status": newStatus,
            "updated_at_jst": jst_now,
        },
        ensure_ascii=False,
    )
