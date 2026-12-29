"""
Fabric User Data Functions (Python): Track B — Translytical Writeback Engine
Connected Item: Fabric SQL Database `sqldb_contoso_ops` (alias: "sqldbcontosoops")
Invoked From: Power BI Direct Lake Report Button (Translytical Task Flows) or Custom App

Note: Per Microsoft Fabric User Data Functions specification, parameter names MUST use
camelCase and cannot contain underscores.
"""

import datetime
import json
import uuid
import fabric.functions as fn

udf = fn.UserDataFunctions()

MAX_MONTHLY_OVERTIME_GUARDRAIL_HOURS = 25.0
ESTIMATED_HOURS_PER_ACTIVE_TICKET = 0.5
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
    selectedRowCount: int = 1,
) -> str:
    """
    Power BI Translytical Task Flow から呼び出され、リード救出アサインまたは赤字広告停止チケットを
    Fabric SQL Database (`dbo.action_tickets`) へ冪等(MERGE)起票する。

    責務分離と労務ガードレール設計:
    - 月次の確定残業実績 (`assigneeOctOtHours`) は OneLake Gold マート -> Direct Lake (単一行選択) から受け取る。
    - 日中の連続起票によるリアルタイム負荷増分は、Operational DB (`sqldb_contoso_ops.dbo.action_tickets`) 内の
      未完了チケット件数をトランザクション内で `SELECT COUNT(*)` 実測して合算（+0.5h/件）し、
      予測残業負荷が上限 25.0h を超える場合は DB 書き込みをブロックする。
    """
    if selectedRowCount != 1 or not actionId or not actionId.strip():
        raise fn.UserThrownError(
            "単一行選択ガード: テーブルから起票対象のアクションを1行だけ選択してください（SELECTEDVALUE / 単一選択必須）。"
        )
    if actionCategory not in ALLOWED_CATEGORIES:
        raise fn.UserThrownError(
            f"Invalid actionCategory '{actionCategory}'. Allowed: {sorted(ALLOWED_CATEGORIES)}"
        )

    jst_now = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=9)).strftime("%Y-%m-%d %H:%M:%S")
    candidate_ticket_id = f"TKT-{actionId.replace('ACT-', '')}-{uuid.uuid4().hex[:6].upper()}"
    default_status = "AD_PAUSE_REQUESTED" if actionCategory == "AD_BUDGET_STOP_REALLOC" else "ASSIGNED"
    base_ot_hours = round(float(assigneeOctOtHours), 1)

    conn = sqlDB.connect()
    cursor = conn.cursor()
    try:
        # 同一担当者へ既に起票されている未完了チケット件数を SQL DB から実測し、日中負荷増分（+0.5h/件）を加算
        cursor.execute(
            """
            SELECT COUNT(*)
              FROM dbo.action_tickets
             WHERE assignee_employee_id = ?
               AND action_id <> ?
               AND ticket_status IN ('ASSIGNED', 'AD_PAUSE_REQUESTED', 'IN_PROGRESS');
            """,
            (assigneeEmployeeId, actionId),
        )
        open_cnt_row = cursor.fetchone()
        active_open_tickets = int(open_cnt_row[0]) if open_cnt_row else 0
        projected_ot_hours = round(base_ot_hours + active_open_tickets * ESTIMATED_HOURS_PER_ACTIVE_TICKET, 1)

        if projected_ot_hours > MAX_MONTHLY_OVERTIME_GUARDRAIL_HOURS:
            raise fn.UserThrownError(
                f"労務ガードレール警告: 担当者 {assigneeName} ({assigneeEmployeeId}) の予測残業負荷が "
                f"{projected_ot_hours:.1f}h（当月実績 {base_ot_hours:.1f}h ＋ 未完了 {active_open_tickets}件×0.5h）となり、"
                f"上限 {MAX_MONTHLY_OVERTIME_GUARDRAIL_HOURS:.1f}h を超過しています。他の低負荷担当者を選択してください。"
            )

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
                projected_ot_hours,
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
                projected_ot_hours,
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
                "base_ot_hours": base_ot_hours,
                "active_open_tickets": active_open_tickets,
                "projected_ot_hours": projected_ot_hours,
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
            "projected_ot_hours": projected_ot_hours,
            "timestamp_jst": jst_now,
            "message": f"[{default_status}] {targetName} を {assigneeName}（予測負荷 {projected_ot_hours:.1f}h）へ起票しました。",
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
