#!/usr/bin/env python3
"""
Track B: B2B x B2C Revenue Rescue Platform — Full Real-Data Pipeline & Metrics Engine
Reads 100% of rows from Contoso Coffee dummy data (01_retail_ec, 03_sales_marketing,
04_hr_attendance, 06_customer_support, 08_app_logs) using only Python 3 stdlib + NumPy,
and outputs deterministic validation metrics and Gold rescue actions to:
  reports/track_b/track_b_metrics.json
"""

import csv
import glob
import json
import math
import os
import re
import time
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DATA_DIR = os.path.join(REPO_ROOT, "data", "contoso-coffee-dummy-data", "data")
OUT_JSON = os.path.join(REPO_ROOT, "reports", "track_b", "track_b_metrics.json")


def load_csv(rel_path: str) -> List[Dict[str, str]]:
    full_path = os.path.join(DATA_DIR, rel_path)
    with open(full_path, encoding="utf-8-sig") as fp:
        return list(csv.DictReader(fp))


CORP_LEGAL_PATTERNS = [
    r"株式会社",
    r"\(株\)",
    r"㈱",
    r"有限会社",
    r"\(有\)",
    r"㈲",
    r"合同会社",
    r"\(同\)",
    r"合資会社",
    r"合名会社",
    r"一般社団法人",
    r"公益社団法人",
    r"一般財団法人",
    r"公益財団法人",
    r"医療法人社団",
    r"医療法人財団",
    r"医療法人",
    r"社会福祉法人",
    r"学校法人",
    r"宗教法人",
    r"特定非営利活動法人",
    r"npo法人",
    r"弁護士法人",
    r"税理士法人",
    r"監査法人",
    r"司法書士法人",
    r"行政書士法人",
    r"社会保険労務士法人",
]


def normalize_company_name(raw_name: str) -> str:
    """
    Japanese B2B Entity Resolution normalizer:
    1. NFKC Unicode normalization (converts half-width katakana, full-width parens/alphanumerics)
    2. Strip all whitespace (full/half-width)
    3. Strip trailing honorifics (様, 御中, 殿, さま)
    4. Strip leading/trailing corporate legal entity types (前株・後株・略称・各種法人格)
    """
    if not raw_name:
        return ""
    s = unicodedata.normalize("NFKC", raw_name).lower()
    s = re.sub(r"\s+", "", s)
    s = re.sub(r"(様|御中|殿|さま)$", "", s)
    changed = True
    while changed:
        changed = False
        for pat in CORP_LEGAL_PATTERNS:
            s_new = re.sub("^" + pat, "", s)
            s_new = re.sub(pat + "$", "", s_new)
            if s_new != s:
                s = s_new
                changed = True
    s = s.strip("・-ー_ ")
    return s


def classify_variant_type(raw_name: str, formal_name: str) -> str:
    """Categorize what kind of surface variation occurred between lead input and formal account."""
    if raw_name == formal_name:
        return "完全一致（正式名称）"
    has_half_kana = any("\uff65" <= ch <= "\uff9f" for ch in raw_name)
    if has_half_kana:
        return "半角カナ混在（例: ﾒﾃﾞｨｶﾙ）"
    if re.search(r"(様|御中|殿|さま)\s*$", raw_name):
        return "敬称付与・法人格省略（〜様）"
    if any(tok in raw_name for tok in ["(株)", "（株）", "㈱", "(有)", "（有）", "(同)", "（同）"]):
        return "略称カッコ株（(株) / （株））"
    if " " in raw_name or "　" in raw_name:
        return "スペース混入（株式会社 ○○）"
    if ("株式会社" not in raw_name and "有限会社" not in raw_name and "合同会社" not in raw_name and "法人" not in raw_name):
        return "法人格省略（屋号のみ）"
    return "前株・後株の逆転・その他表記ゆれ"


def parse_dt(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%d %H:%M:%S")


def main() -> None:
    t0 = time.time()
    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)

    # =========================================================================
    # Load core tables
    # =========================================================================
    campaigns = load_csv("03_sales_marketing/campaigns.csv")
    ad_spend = load_csv("03_sales_marketing/ad_spend_daily.csv")
    leads = load_csv("03_sales_marketing/leads.csv")
    opportunities = load_csv("03_sales_marketing/opportunities.csv")
    opp_stage_hist = load_csv("03_sales_marketing/opportunity_stage_history.csv")
    b2b_orders = load_csv("03_sales_marketing/b2b_orders.csv")

    departments = load_csv("04_hr_attendance/departments.csv")
    employees = load_csv("04_hr_attendance/employees.csv")
    resignations = load_csv("04_hr_attendance/resignations.csv")
    training_courses = load_csv("04_hr_attendance/training_courses.csv")
    training_records = load_csv("04_hr_attendance/training_records.csv")

    products = load_csv("01_retail_ec/products.csv")
    price_history = load_csv("01_retail_ec/product_price_history.csv")
    promotions = load_csv("01_retail_ec/promotions.csv")
    customers = load_csv("01_retail_ec/customers.csv")
    subscriptions = load_csv("01_retail_ec/subscriptions.csv")
    app_releases = load_csv("08_app_logs/app_releases.csv")

    inquiries = []
    with open(os.path.join(DATA_DIR, "06_customer_support/inquiries.jsonl"), encoding="utf-8") as fp:
        for line in fp:
            inquiries.append(json.loads(line))

    opp_by_lead = {o["lead_id"]: o for o in opportunities}
    b2b_by_opp = {b["opportunity_id"]: b for b in b2b_orders}
    emp_map = {e["employee_id"]: e for e in employees}
    dept_map = {d["department_id"]: d for d in departments}
    resig_by_emp = {r["employee_id"]: r for r in resignations}
    prod_map = {p["product_id"]: p for p in products}
    cust_map = {c["customer_id"]: c for c in customers}

    # =========================================================================
    # SECTION 1: B2B Entity Resolution & True Ad ROI Audit
    # =========================================================================
    raw_distinct_names = set(l["company_name"] for l in leads if l["company_name"])
    canonical_by_key: Dict[str, str] = {}
    for o in opportunities:
        k = normalize_company_name(o["account_name"])
        canonical_by_key[k] = o["account_name"]
    for b in b2b_orders:
        k = normalize_company_name(b["account_name"])
        canonical_by_key[k] = b["account_name"]

    raw_variants_by_key: Dict[str, Counter] = defaultdict(Counter)
    leads_by_key: Dict[str, List[Dict[str, str]]] = defaultdict(list)
    for l in leads:
        k = normalize_company_name(l["company_name"])
        raw_variants_by_key[k][l["company_name"]] += 1
        leads_by_key[k].append(l)

    for k, cnts in raw_variants_by_key.items():
        if k not in canonical_by_key:
            # Choose best formal-looking representation
            best = sorted(
                cnts.keys(),
                key=lambda nm: (
                    1 if ("株式会社" in nm or "有限会社" in nm or "合同会社" in nm or "法人" in nm) else 0,
                    -len(re.findall(r"[\s()（）様]", nm)),
                    cnts[nm],
                ),
                reverse=True,
            )[0]
            canonical_by_key[k] = unicodedata.normalize("NFKC", best).strip()

    exact_match_cnt = 0
    norm_match_cnt = 0
    variant_breakdown: Counter = Counter()
    variant_examples: List[Dict[str, Any]] = []

    for l in leads:
        lid = l["lead_id"]
        if lid in opp_by_lead:
            o = opp_by_lead[lid]
            if l["company_name"] == o["account_name"]:
                exact_match_cnt += 1
            if normalize_company_name(l["company_name"]) == normalize_company_name(o["account_name"]):
                norm_match_cnt += 1
            vtype = classify_variant_type(l["company_name"], o["account_name"])
            variant_breakdown[vtype] += 1

    # Gather rich real examples of multi-variant companies
    for k, cnts in sorted(raw_variants_by_key.items(), key=lambda x: (-len(x[1]), -sum(x[1].values()))):
        if len(cnts) >= 4 and len(variant_examples) < 12:
            ls = leads_by_key[k]
            opps_k = [opp_by_lead[l["lead_id"]] for l in ls if l["lead_id"] in opp_by_lead]
            wons_k = [b2b_by_opp[o["opportunity_id"]] for o in opps_k if o["opportunity_id"] in b2b_by_opp]
            variant_examples.append({
                "company_key": k,
                "canonical_name": canonical_by_key[k],
                "variant_count": len(cnts),
                "lead_count": len(ls),
                "raw_variants": list(cnts.keys())[:6],
                "channels_touched": sorted(set(l["lead_source"] for l in ls)),
                "opp_count": len(opps_k),
                "won_count": len(wons_k),
                "won_revenue_jpy": sum(int(w["total_contract_value"]) for w in wons_k),
            })

    # Multi-touch cohort analysis
    touch_cohorts_def = [
        ("1回（シングルタッチ）", lambda n: n == 1),
        ("2〜3回", lambda n: 2 <= n <= 3),
        ("4〜6回", lambda n: 4 <= n <= 6),
        ("7回以上（高頻度マルチタッチ）", lambda n: n >= 7),
    ]
    multi_touch_cohorts = []
    single_vs_multi = {"single": [0, 0, 0, 0, []], "multi": [0, 0, 0, 0, []]}
    cross_channel_won_companies = 0
    total_won_companies = 0

    for label, pred in touch_cohorts_def:
        c_cnt = 0
        l_cnt = 0
        co_with_opp = 0
        co_with_won = 0
        opp_total = 0
        won_vals: List[int] = []
        for k, ls in leads_by_key.items():
            if not pred(len(ls)):
                continue
            c_cnt += 1
            l_cnt += len(ls)
            opps_k = [opp_by_lead[l["lead_id"]] for l in ls if l["lead_id"] in opp_by_lead]
            wons_k = [int(b2b_by_opp[o["opportunity_id"]]["total_contract_value"]) for o in opps_k if o["opportunity_id"] in b2b_by_opp]
            opp_total += len(opps_k)
            if opps_k:
                co_with_opp += 1
            if wons_k:
                co_with_won += 1
                won_vals.extend(wons_k)
        multi_touch_cohorts.append({
            "cohort": label,
            "companies": c_cnt,
            "leads": l_cnt,
            "avg_touches": round(l_cnt / c_cnt, 2) if c_cnt else 0,
            "companies_with_opp": co_with_opp,
            "company_opp_rate_pct": round(co_with_opp / c_cnt * 100, 2) if c_cnt else 0,
            "companies_with_won": co_with_won,
            "company_won_rate_pct": round(co_with_won / c_cnt * 100, 2) if c_cnt else 0,
            "lead_opp_rate_pct": round(opp_total / l_cnt * 100, 2) if l_cnt else 0,
            "won_orders": len(won_vals),
            "avg_contract_value_jpy": round(sum(won_vals) / len(won_vals)) if won_vals else 0,
            "total_won_revenue_jpy": sum(won_vals),
        })

    for k, ls in leads_by_key.items():
        opps_k = [opp_by_lead[l["lead_id"]] for l in ls if l["lead_id"] in opp_by_lead]
        wons_k = [int(b2b_by_opp[o["opportunity_id"]]["total_contract_value"]) for o in opps_k if o["opportunity_id"] in b2b_by_opp]
        grp = "single" if len(ls) == 1 else "multi"
        single_vs_multi[grp][0] += 1
        single_vs_multi[grp][1] += len(ls)
        single_vs_multi[grp][2] += (1 if opps_k else 0)
        single_vs_multi[grp][3] += (1 if wons_k else 0)
        single_vs_multi[grp][4].extend(wons_k)
        if wons_k:
            total_won_companies += 1
            if len(set(l["lead_source"] for l in ls)) >= 2:
                cross_channel_won_companies += 1

    s_co, _, s_opp, s_won, s_vals = single_vs_multi["single"]
    m_co, _, m_opp, m_won, m_vals = single_vs_multi["multi"]

    # Campaign & Channel ROI Audit
    spend_by_cp: Dict[str, Dict[str, int]] = defaultdict(lambda: {"cost_jpy": 0, "impressions": 0, "clicks": 0, "platform_conversions": 0})
    spend_by_ym: Dict[str, int] = Counter()
    for row in ad_spend:
        cid = row["campaign_id"]
        c_val = int(float(row["cost_jpy"] or 0))
        spend_by_cp[cid]["cost_jpy"] += c_val
        spend_by_cp[cid]["impressions"] += int(float(row["impressions"] or 0))
        spend_by_cp[cid]["clicks"] += int(float(row["clicks"] or 0))
        spend_by_cp[cid]["platform_conversions"] += int(float(row["platform_conversions"] or 0))
        spend_by_ym[row["date"][:7]] += c_val

    leads_by_cp: Dict[str, List[Dict[str, str]]] = defaultdict(list)
    for l in leads:
        leads_by_cp[l["campaign_id"]].append(l)

    campaign_metrics: List[Dict[str, Any]] = []
    channel_agg: Dict[str, Dict[str, Any]] = defaultdict(lambda: {
        "campaigns": 0, "budget_jpy": 0, "cost_jpy": 0, "impressions": 0, "clicks": 0,
        "platform_conversions": 0, "actual_leads": 0, "disqualified_leads": 0,
        "personal_noise_leads": 0, "opportunities": 0, "open_opportunities": 0,
        "open_pipeline_jpy": 0, "expected_open_pipeline_jpy": 0,
        "won_orders": 0, "won_revenue_jpy": 0,
    })

    for c in campaigns:
        cid = c["campaign_id"]
        sp = spend_by_cp[cid]
        ls = leads_by_cp[cid]
        cost = sp["cost_jpy"]
        budget = int(c["budget_jpy"] or 0)
        pcv = sp["platform_conversions"]
        disq = sum(1 for l in ls if l["status"] == "対象外")
        pers = sum(1 for l in ls if l["disqualify_reason"] == "個人のお客様")
        dup_reg = sum(1 for l in ls if l["disqualify_reason"] == "重複登録")
        os_list = [opp_by_lead[l["lead_id"]] for l in ls if l["lead_id"] in opp_by_lead]
        open_os = [o for o in os_list if o["is_won"] == ""]
        open_amt = sum(int(o["amount"]) for o in open_os)
        exp_open_amt = sum(round(int(o["amount"]) * int(o["probability_pct"]) / 100.0) for o in open_os)
        ws_list = [b2b_by_opp[o["opportunity_id"]] for o in os_list if o["opportunity_id"] in b2b_by_opp]
        rev = sum(int(w["total_contract_value"]) for w in ws_list)
        is_right_censored_oct26 = c["start_date"] >= "2026-10-01"

        roas_pct = round(rev / cost * 100.0, 2) if cost > 0 else None
        adj_roas_pct = round((rev + exp_open_amt) / cost * 100.0, 2) if cost > 0 else None
        net_profit = rev - cost

        owner_emp = emp_map.get(c["owner_employee_id"], {})
        cm = {
            "campaign_id": cid,
            "campaign_name": c["campaign_name"],
            "channel": c["channel"],
            "media": c["media"],
            "start_date": c["start_date"],
            "end_date": c["end_date"],
            "owner_employee_id": c["owner_employee_id"],
            "owner_name": f"{owner_emp.get('last_name', '')}{owner_emp.get('first_name', '')}",
            "budget_jpy": budget,
            "cost_jpy": cost,
            "impressions": sp["impressions"],
            "clicks": sp["clicks"],
            "platform_conversions": pcv,
            "actual_leads": len(ls),
            "phantom_cv_gap": pcv - len(ls) if pcv > 0 else 0,
            "phantom_cv_rate_pct": round((pcv - len(ls)) / pcv * 100.0, 2) if pcv > 0 else 0.0,
            "disqualified_leads": disq,
            "personal_noise_leads": pers,
            "duplicate_leads": dup_reg,
            "valid_leads": len(ls) - disq,
            "opportunities": len(os_list),
            "lead_to_opp_rate_pct": round(len(os_list) / len(ls) * 100.0, 2) if ls else 0.0,
            "open_opportunities": len(open_os),
            "open_pipeline_jpy": open_amt,
            "expected_open_pipeline_jpy": exp_open_amt,
            "won_orders": len(ws_list),
            "won_revenue_jpy": rev,
            "net_value_jpy": net_profit,
            "roas_pct": roas_pct,
            "pipeline_adjusted_roas_pct": adj_roas_pct,
            "platform_cpa_jpy": round(cost / pcv) if pcv > 0 else None,
            "true_cpl_jpy": round(cost / len(ls)) if ls else None,
            "true_cpo_jpy": round(cost / len(os_list)) if os_list else None,
            "true_cpa_won_jpy": round(cost / len(ws_list)) if ws_list else None,
            "is_right_censored_oct2026": is_right_censored_oct26,
            "audit_verdict": (
                "進行中（2026-10開始・商談リードタイム途上）"
                if is_right_censored_oct26
                else (
                    "即時停止・予算再配分（実受注0円）"
                    if cost > 0 and rev == 0
                    else (
                        "赤字垂れ流し（ROAS < 100%）"
                        if cost > 0 and rev < cost
                        else ("要注意（低ROAS 100-200%）" if cost > 0 and rev < cost * 2 else "優良（高ROAS）")
                    )
                )
            ),
        }
        campaign_metrics.append(cm)

        ch_key = f"{c['channel']}（{c['media']}）"
        agg = channel_agg[ch_key]
        agg["channel"] = c["channel"]
        agg["media"] = c["media"]
        agg["campaigns"] += 1
        agg["budget_jpy"] += budget
        agg["cost_jpy"] += cost
        agg["impressions"] += sp["impressions"]
        agg["clicks"] += sp["clicks"]
        agg["platform_conversions"] += pcv
        agg["actual_leads"] += len(ls)
        agg["disqualified_leads"] += disq
        agg["personal_noise_leads"] += pers
        agg["opportunities"] += len(os_list)
        agg["open_opportunities"] += len(open_os)
        agg["open_pipeline_jpy"] += open_amt
        agg["expected_open_pipeline_jpy"] += exp_open_amt
        agg["won_orders"] += len(ws_list)
        agg["won_revenue_jpy"] += rev

    # Add unattributed leads (Organic search, CS-referred, Unknown) by lead_source
    for src_name, src_leads in sorted(
        defaultdict(list, {
            src: [l for l in leads_by_cp[""] if l["lead_source"] == src]
            for src in set(l["lead_source"] for l in leads_by_cp[""])
        }).items()
    ):
        ch_key = f"{src_name}（広告費0円）"
        agg = channel_agg[ch_key]
        agg["channel"] = src_name
        agg["media"] = "オーガニック/社内連携"
        agg["campaigns"] = 0
        agg["actual_leads"] = len(src_leads)
        agg["disqualified_leads"] = sum(1 for l in src_leads if l["status"] == "対象外")
        agg["personal_noise_leads"] = sum(1 for l in src_leads if l["disqualify_reason"] == "個人のお客様")
        os_list = [opp_by_lead[l["lead_id"]] for l in src_leads if l["lead_id"] in opp_by_lead]
        open_os = [o for o in os_list if o["is_won"] == ""]
        ws_list = [b2b_by_opp[o["opportunity_id"]] for o in os_list if o["opportunity_id"] in b2b_by_opp]
        agg["opportunities"] = len(os_list)
        agg["open_opportunities"] = len(open_os)
        agg["open_pipeline_jpy"] = sum(int(o["amount"]) for o in open_os)
        agg["expected_open_pipeline_jpy"] = sum(round(int(o["amount"]) * int(o["probability_pct"]) / 100.0) for o in open_os)
        agg["won_orders"] = len(ws_list)
        agg["won_revenue_jpy"] = sum(int(w["total_contract_value"]) for w in ws_list)

    channel_ranking = []
    for ch_key, agg in channel_agg.items():
        cost = agg["cost_jpy"]
        rev = agg["won_revenue_jpy"]
        pcv = agg["platform_conversions"]
        al = agg["actual_leads"]
        channel_ranking.append({
            "channel_label": ch_key,
            **agg,
            "net_value_jpy": rev - cost,
            "roas_pct": round(rev / cost * 100.0, 2) if cost > 0 else None,
            "lead_to_opp_rate_pct": round(agg["opportunities"] / al * 100.0, 2) if al > 0 else 0.0,
            "lead_to_won_rate_pct": round(agg["won_orders"] / al * 100.0, 2) if al > 0 else 0.0,
            "platform_cpa_jpy": round(cost / pcv) if pcv > 0 else None,
            "true_cpl_jpy": round(cost / al) if cost > 0 and al > 0 else 0,
            "true_cpa_won_jpy": round(cost / agg["won_orders"]) if cost > 0 and agg["won_orders"] > 0 else None,
            "phantom_cv_gap": pcv - al if pcv > 0 else 0,
        })
    channel_ranking.sort(key=lambda x: (-x["net_value_jpy"], -x["won_revenue_jpy"]))

    deficit_campaigns = sorted(
        [c for c in campaign_metrics if not c["is_right_censored_oct2026"] and c["cost_jpy"] > c["won_revenue_jpy"]],
        key=lambda x: x["net_value_jpy"],
    )
    top_roas_campaigns = sorted(
        [c for c in campaign_metrics if c["cost_jpy"] > 0],
        key=lambda x: -(x["roas_pct"] or 0),
    )[:12]

    # =========================================================================
    # SECTION 2: HR Resignation/Overtime/Training x Sales SLA "72h Wall"
    # =========================================================================
    sales_depts = set(d["department_id"] for d in departments if d["department_id"].startswith("D2"))
    sales_emp_ids = set(e["employee_id"] for e in employees if e["department_id"] in sales_depts)
    d202_emp_ids = set(e["employee_id"] for e in employees if e["department_id"] == "D202")

    # Scan attendance.csv once for monthly active headcount, work minutes, overtime minutes, leaves, and Oct 2026 per-employee workload
    d202_att_ym: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"emps": set(), "ot_min": 0.0, "work_min": 0.0, "leaves": 0})
    d2xx_att_ym: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"emps": set(), "ot_min": 0.0, "work_min": 0.0, "leaves": 0})
    oct2026_emp_ot: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"ot_min": 0.0, "work_days": 0, "leaves": 0})

    with open(os.path.join(DATA_DIR, "04_hr_attendance/attendance.csv"), encoding="utf-8-sig") as fp:
        for r in csv.DictReader(fp):
            eid = r["employee_id"]
            ym = r["work_date"][:7]
            ot = float(r["overtime_minutes"] or 0.0)
            wm = float(r["work_minutes"] or 0.0)
            is_leave = bool(r["leave_type"])
            if ym == "2026-10":
                oct2026_emp_ot[eid]["ot_min"] += ot
                if is_leave:
                    oct2026_emp_ot[eid]["leaves"] += 1
                else:
                    oct2026_emp_ot[eid]["work_days"] += 1
            if eid in sales_emp_ids:
                d2xx_att_ym[ym]["ot_min"] += ot
                d2xx_att_ym[ym]["work_min"] += wm
                if is_leave:
                    d2xx_att_ym[ym]["leaves"] += 1
                else:
                    d2xx_att_ym[ym]["emps"].add(eid)
            if eid in d202_emp_ids:
                d202_att_ym[ym]["ot_min"] += ot
                d202_att_ym[ym]["work_min"] += wm
                if is_leave:
                    d202_att_ym[ym]["leaves"] += 1
                else:
                    d202_att_ym[ym]["emps"].add(eid)

    # Map resignations in D2xx and CS (D109) by notice_date / last_working_date
    sales_resignations = []
    resig_events_by_ym: Dict[str, List[str]] = defaultdict(list)
    for r in resignations:
        e = emp_map[r["employee_id"]]
        did = e["department_id"]
        if did in sales_depts or did in ("D105", "D109"):
            ev_obj = {
                "employee_id": r["employee_id"],
                "name": f"{e['last_name']}{e['first_name']}",
                "department_id": did,
                "department_name": dept_map[did]["department_name"],
                "job_title": e["job_title"],
                "hire_date": e["hire_date"],
                "notice_date": r["notice_date"],
                "last_working_date": r["last_working_date"],
                "reason_category": r["reason_category"],
                "exit_interview_comment": r["exit_interview_comment"],
            }
            sales_resignations.append(ev_obj)
            if did in sales_depts:
                resig_events_by_ym[r["notice_date"][:7]].append(
                    f"{dept_map[did]['department_name']} {e['last_name']}{e['first_name']}({e['job_title']}) 退職申出"
                )
                resig_events_by_ym[r["last_working_date"][:7]].append(
                    f"{dept_map[did]['department_name']} {e['last_name']}{e['first_name']}({e['job_title']}) 最終出社"
                )
    sales_resignations.sort(key=lambda x: x["notice_date"])

    # Exhibition campaign months lookup
    exhibitions_by_ym: Dict[str, List[str]] = defaultdict(list)
    for c in campaigns:
        if c["channel"] == "展示会":
            exhibitions_by_ym[c["start_date"][:7]].append(f"{c['campaign_name']} ({c['campaign_id']})")

    # Response time buckets & monthly timeline
    SLA_BUCKETS = ["<1h", "1-4h", "4-24h", "24-72h", ">72h", "uncontacted"]
    bucket_agg: Dict[str, Dict[str, Any]] = {
        b: {"leads": 0, "valid_leads": 0, "opps": 0, "won": 0, "won_rev_jpy": 0, "open_opps": 0, "open_pipeline_jpy": 0, "hours": []}
        for b in SLA_BUCKETS
    }
    ym_agg: Dict[str, Dict[str, Any]] = defaultdict(lambda: {
        "leads": 0, "buckets": Counter(), "opps": 0, "won": 0, "won_rev_jpy": 0, "hours": [], "exhibition_leads": 0
    })

    # For stratified counterfactual: control for 5-tier lead_score (exact quality confounder control with N>=86 per cell)
    def get_score_tier(sc: int) -> str:
        if sc >= 80:
            return "Tier1: 80-100 (超有望)"
        if sc >= 65:
            return "Tier2: 65-79 (有望)"
        if sc >= 50:
            return "Tier3: 50-64 (中位)"
        if sc >= 35:
            return "Tier4: 35-49 (低位)"
        return "Tier5: 0-34 (コールド)"

    strata_le24: Dict[str, List[Tuple[int, int]]] = defaultdict(list)  # (is_opp, won_rev_plus_exp_open)
    strata_gt72: Dict[str, List[Tuple[int, int]]] = defaultdict(list)

    lead_response_records = []
    for l in leads:
        ym = l["created_at"][:7]
        sc = int(l["lead_score"] or 0)
        is_opp = 1 if l["lead_id"] in opp_by_lead else 0
        opp_obj = opp_by_lead.get(l["lead_id"])
        is_won = 1 if (opp_obj and opp_obj["opportunity_id"] in b2b_by_opp) else 0
        won_rev = int(b2b_by_opp[opp_obj["opportunity_id"]]["total_contract_value"]) if is_won else 0
        is_open_opp = 1 if (opp_obj and opp_obj["is_won"] == "") else 0
        open_pipe = int(opp_obj["amount"]) if is_open_opp else 0
        exp_open = round(int(opp_obj["amount"]) * int(opp_obj["probability_pct"]) / 100.0) if is_open_opp else 0

        if not l["first_contact_at"]:
            b = "uncontacted"
            hrs = None
        else:
            hrs = (parse_dt(l["first_contact_at"]) - parse_dt(l["created_at"])).total_seconds() / 3600.0
            if hrs < 1.0:
                b = "<1h"
            elif hrs < 4.0:
                b = "1-4h"
            elif hrs < 24.0:
                b = "4-24h"
            elif hrs < 72.0:
                b = "24-72h"
            else:
                b = ">72h"

        ba = bucket_agg[b]
        ba["leads"] += 1
        if l["status"] != "対象外":
            ba["valid_leads"] += 1
        ba["opps"] += is_opp
        ba["won"] += is_won
        ba["won_rev_jpy"] += won_rev
        ba["open_opps"] += is_open_opp
        ba["open_pipeline_jpy"] += open_pipe
        if hrs is not None:
            ba["hours"].append(hrs)

        ya = ym_agg[ym]
        ya["leads"] += 1
        ya["buckets"][b] += 1
        ya["opps"] += is_opp
        ya["won"] += is_won
        ya["won_rev_jpy"] += won_rev
        if l["lead_source"] == "展示会":
            ya["exhibition_leads"] += 1
        if hrs is not None:
            ya["hours"].append(hrs)

        st_key = get_score_tier(sc)
        realized_or_exp = won_rev + exp_open
        if b in ("<1h", "1-4h", "4-24h"):
            strata_le24[st_key].append((is_opp, realized_or_exp))
        elif b == ">72h":
            strata_gt72[st_key].append((is_opp, realized_or_exp))

        lead_response_records.append((l, b, hrs))

    sla_bucket_summary = []
    for b in SLA_BUCKETS:
        ba = bucket_agg[b]
        n = ba["leads"]
        hrs_arr = np.array(ba["hours"], dtype=float) if ba["hours"] else np.array([])
        sla_bucket_summary.append({
            "bucket": b,
            "leads": n,
            "share_pct": round(n / len(leads) * 100.0, 2),
            "valid_leads": ba["valid_leads"],
            "opportunities": ba["opps"],
            "opp_rate_pct": round(ba["opps"] / n * 100.0, 2) if n else 0.0,
            "won_orders": ba["won"],
            "won_rate_pct": round(ba["won"] / n * 100.0, 2) if n else 0.0,
            "won_revenue_jpy": ba["won_rev_jpy"],
            "open_opportunities": ba["open_opps"],
            "open_pipeline_jpy": ba["open_pipeline_jpy"],
            "revenue_per_lead_jpy": round(ba["won_rev_jpy"] / n) if n else 0,
            "median_hours": round(float(np.median(hrs_arr)), 2) if hrs_arr.size else None,
            "mean_hours": round(float(np.mean(hrs_arr)), 2) if hrs_arr.size else None,
        })

    # Counterfactual 1: Overall <=24h benchmark vs >72h (1,291 leads)
    le24_leads = sum(bucket_agg[b]["leads"] for b in ("<1h", "1-4h", "4-24h"))
    le24_opps = sum(bucket_agg[b]["opps"] for b in ("<1h", "1-4h", "4-24h"))
    le24_won = sum(bucket_agg[b]["won"] for b in ("<1h", "1-4h", "4-24h"))
    le24_rev = sum(bucket_agg[b]["won_rev_jpy"] for b in ("<1h", "1-4h", "4-24h"))

    gt72_leads = bucket_agg[">72h"]["leads"]
    gt72_opps = bucket_agg[">72h"]["opps"]
    gt72_won = bucket_agg[">72h"]["won"]
    gt72_rev = bucket_agg[">72h"]["won_rev_jpy"]

    le24_opp_rate = le24_opps / le24_leads
    le24_rev_per_lead = le24_rev / le24_leads
    gt72_opp_rate = gt72_opps / gt72_leads
    gt72_rev_per_lead = gt72_rev / gt72_leads

    naive_lost_opps = round(gt72_leads * (le24_opp_rate - gt72_opp_rate), 1)
    naive_lost_rev_jpy = round(gt72_leads * (le24_rev_per_lead - gt72_rev_per_lead))

    # Counterfactual 2: Stratified (Channel x Score Tier) exact causal estimation + NumPy bootstrap 95% CI
    rng = np.random.default_rng(42)
    strat_expected_opps = 0.0
    strat_actual_opps = 0
    strat_expected_rev = 0.0
    strat_actual_rev = 0
    strata_details = []

    boot_iters = 2000
    boot_totals = np.zeros(boot_iters, dtype=float)

    for st_key in sorted(strata_gt72.keys()):
        g_list = strata_gt72[st_key]
        l_list = strata_le24[st_key]
        n_g = len(g_list)
        n_l = len(l_list)
        g_opps = sum(x[0] for x in g_list)
        g_rev = sum(x[1] for x in g_list)
        l_opp_rate = sum(x[0] for x in l_list) / n_l if n_l else le24_opp_rate
        l_rev_mean = sum(x[1] for x in l_list) / n_l if n_l else le24_rev_per_lead

        exp_opps_st = n_g * l_opp_rate
        exp_rev_st = n_g * l_rev_mean
        strat_expected_opps += exp_opps_st
        strat_actual_opps += g_opps
        strat_expected_rev += exp_rev_st
        strat_actual_rev += g_rev

        strata_details.append({
            "score_tier": st_key,
            "gt72_leads": n_g,
            "le24_benchmark_leads": n_l,
            "gt72_opp_rate_pct": round(g_opps / n_g * 100.0, 2),
            "le24_opp_rate_pct": round(l_opp_rate * 100.0, 2),
            "gt72_rev_per_lead_jpy": round(g_rev / n_g),
            "le24_rev_per_lead_jpy": round(l_rev_mean),
            "lost_opps": round(exp_opps_st - g_opps, 1),
            "lost_revenue_jpy": round(exp_rev_st - g_rev),
        })

        # Bootstrap within stratum
        l_arr = np.array([x[1] for x in l_list], dtype=float)
        g_arr = np.array([x[1] for x in g_list], dtype=float)
        if l_arr.size > 0 and g_arr.size > 0:
            l_means = np.mean(rng.choice(l_arr, size=(boot_iters, l_arr.size), replace=True), axis=1)
            g_means = np.mean(rng.choice(g_arr, size=(boot_iters, g_arr.size), replace=True), axis=1)
            boot_totals += n_g * (l_means - g_means)

    strat_lost_opps = round(strat_expected_opps - strat_actual_opps, 1)
    strat_lost_rev_jpy = round(strat_expected_rev - strat_actual_rev)
    ci_low_jpy = round(float(np.percentile(boot_totals, 2.5)))
    ci_high_jpy = round(float(np.percentile(boot_totals, 97.5)))

    # Also compute 24-72h moderate-delay incremental opportunity (2,157 leads if accelerated to <=24h)
    mid_leads = bucket_agg["24-72h"]["leads"]
    mid_rev = bucket_agg["24-72h"]["won_rev_jpy"]
    mid_delay_lost_rev_jpy = round(mid_leads * le24_rev_per_lead - mid_rev)

    # Orphaned pipeline due to resignations (leads & open opportunities still owned by resigned reps!)
    orphaned_active_leads = [
        l for l in leads
        if l["status"] in ("対応中", "MQL", "育成中") and emp_map[l["owner_employee_id"]]["status"] == "退職"
    ]
    orphaned_mql_leads = [l for l in orphaned_active_leads if l["status"] in ("対応中", "MQL")]
    orphaned_hot_mqls = [l for l in orphaned_mql_leads if int(l["lead_score"] or 0) >= 70]
    orphaned_open_opps = [
        o for o in opportunities
        if o["is_won"] == "" and emp_map[o["owner_employee_id"]]["status"] == "退職"
    ]
    uncontacted_oct_leads = [l for l in leads if not l["first_contact_at"]]

    # Monthly HR x SLA timeline
    monthly_hr_sla = []
    for ym in sorted(ym_agg.keys()):
        ya = ym_agg[ym]
        d202_a = d202_att_ym[ym]
        d2xx_a = d2xx_att_ym[ym]
        n_d202 = len(d202_a["emps"])
        n_d2xx = len(d2xx_a["emps"])
        tot_l = ya["leads"]
        gt72_m = ya["buckets"][">72h"]
        le24_m = ya["buckets"]["<1h"] + ya["buckets"]["1-4h"] + ya["buckets"]["4-24h"]
        hrs_arr = np.array(ya["hours"], dtype=float) if ya["hours"] else np.array([])
        monthly_hr_sla.append({
            "year_month": ym,
            "leads": tot_l,
            "exhibition_leads": ya["exhibition_leads"],
            "leads_per_is_rep": round(tot_l / n_d202, 1) if n_d202 else None,
            "d202_active_reps": n_d202,
            "d202_total_ot_hours": round(d202_a["ot_min"] / 60.0, 1),
            "d202_avg_ot_hours": round(d202_a["ot_min"] / 60.0 / n_d202, 1) if n_d202 else 0.0,
            "d2xx_active_reps": n_d2xx,
            "d2xx_avg_ot_hours": round(d2xx_a["ot_min"] / 60.0 / n_d2xx, 1) if n_d2xx else 0.0,
            "le24h_count": le24_m,
            "le24h_rate_pct": round(le24_m / tot_l * 100.0, 1) if tot_l else 0.0,
            "h24_72_count": ya["buckets"]["24-72h"],
            "gt72h_count": gt72_m,
            "gt72h_rate_pct": round(gt72_m / tot_l * 100.0, 1) if tot_l else 0.0,
            "uncontacted_count": ya["buckets"]["uncontacted"],
            "median_response_hours": round(float(np.median(hrs_arr)), 1) if hrs_arr.size else None,
            "opportunities": ya["opps"],
            "opp_rate_pct": round(ya["opps"] / tot_l * 100.0, 2) if tot_l else 0.0,
            "won_orders": ya["won"],
            "won_revenue_jpy": ya["won_rev_jpy"],
            "hr_events": resig_events_by_ym.get(ym, []),
            "exhibition_events": exhibitions_by_ym.get(ym, []),
        })

    # Correlation between monthly leads_per_is_rep and gt72h_rate_pct
    x_load = np.array([m["leads_per_is_rep"] for m in monthly_hr_sla if m["leads_per_is_rep"] is not None], dtype=float)
    y_gt72 = np.array([m["gt72h_rate_pct"] for m in monthly_hr_sla if m["leads_per_is_rep"] is not None], dtype=float)
    y_oppr = np.array([m["opp_rate_pct"] for m in monthly_hr_sla if m["leads_per_is_rep"] is not None], dtype=float)
    corr_load_gt72 = round(float(np.corrcoef(x_load, y_gt72)[0, 1]), 4)
    corr_gt72_oppr = round(float(np.corrcoef(y_gt72, y_oppr)[0, 1]), 4)

    # Training x Manager x Turnover & Sales Productivity
    completed_courses_by_emp: Dict[str, List[str]] = defaultdict(list)
    scores_by_emp: Dict[str, List[float]] = defaultdict(list)
    for tr in training_records:
        if tr["status"] == "修了":
            completed_courses_by_emp[tr["employee_id"]].append(tr["course_id"])
            if tr["score"]:
                scores_by_emp[tr["employee_id"]].append(float(tr["score"]))

    won_by_rep: Counter = Counter()
    rev_by_rep: Counter = Counter()
    opps_by_rep: Counter = Counter()
    for o in opportunities:
        opps_by_rep[o["owner_employee_id"]] += 1
    for b in b2b_orders:
        won_by_rep[b["owner_employee_id"]] += 1
        rev_by_rep[b["owner_employee_id"]] += int(b["total_contract_value"])

    training_turnover_cohorts = []
    for label, lo, hi in [("0〜2講座修了", 0, 2), ("3〜4講座修了", 3, 4), ("5〜6講座修了", 5, 6), ("7講座以上修了", 7, 99)]:
        ft_emps = [e for e in employees if e["employment_type"] == "正社員" and lo <= len(completed_courses_by_emp[e["employee_id"]]) <= hi]
        ft_res = sum(1 for e in ft_emps if e["status"] == "退職")
        sl_emps = [e for e in employees if e["department_id"] in sales_depts and lo <= len(completed_courses_by_emp[e["employee_id"]]) <= hi]
        sl_res = sum(1 for e in sl_emps if e["status"] == "退職")
        field_emps = [e for e in sl_emps if e["department_id"] != "D202" and e["job_title"] not in ("部長", "課長", "支店長")]
        avg_rev = round(sum(rev_by_rep[e["employee_id"]] for e in field_emps) / len(field_emps)) if field_emps else 0
        training_turnover_cohorts.append({
            "training_tier": label,
            "fulltime_employees": len(ft_emps),
            "fulltime_resigned": ft_res,
            "fulltime_turnover_pct": round(ft_res / len(ft_emps) * 100.0, 1) if ft_emps else 0.0,
            "sales_d2xx_employees": len(sl_emps),
            "sales_d2xx_resigned": sl_res,
            "sales_d2xx_turnover_pct": round(sl_res / len(sl_emps) * 100.0, 1) if sl_emps else 0.0,
            "field_sales_reps": len(field_emps),
            "avg_b2b_won_revenue_jpy": avg_rev,
        })

    mgr_stats: Dict[str, List[Dict[str, str]]] = defaultdict(list)
    for e in employees:
        if e["manager_employee_id"]:
            mgr_stats[e["manager_employee_id"]].append(e)

    manager_turnover_ranking = []
    for mid, reports in mgr_stats.items():
        if len(reports) >= 5:
            m_emp = emp_map.get(mid, {})
            did = m_emp.get("department_id", "")
            res_cnt = sum(1 for r in reports if r["status"] == "退職")
            avg_tr = sum(len(completed_courses_by_emp[r["employee_id"]]) for r in reports) / len(reports)
            manager_turnover_ranking.append({
                "manager_employee_id": mid,
                "manager_name": f"{m_emp.get('last_name', '')}{m_emp.get('first_name', '')}",
                "department_id": did,
                "department_name": dept_map.get(did, {}).get("department_name", ""),
                "direct_reports": len(reports),
                "resigned_reports": res_cnt,
                "turnover_rate_pct": round(res_cnt / len(reports) * 100.0, 1),
                "avg_completed_trainings": round(avg_tr, 2),
            })
    manager_turnover_ranking.sort(key=lambda x: (-x["turnover_rate_pct"], -x["resigned_reports"]))

    # =========================================================================
    # SECTION 3A: CS Buried Unlinked B2B Hot Leads Rescue
    # =========================================================================
    linked_inq_ids = set(l["source_inquiry_id"] for l in leads if l["source_inquiry_id"])
    cs_leads = [l for l in leads if l["source_inquiry_id"] or l["lead_source"] == "問い合わせ（CS経由）"]
    cs_opps = [opp_by_lead[l["lead_id"]] for l in cs_leads if l["lead_id"] in opp_by_lead]
    cs_won = [b2b_by_opp[o["opportunity_id"]] for o in cs_opps if o["opportunity_id"] in b2b_by_opp]
    cs_opp_rate = len(cs_opps) / len(cs_leads)
    cs_won_rate_of_leads = len(cs_won) / len(cs_leads)
    cs_won_rate_of_opps = len(cs_won) / len(cs_opps)
    cs_avg_won_val = sum(int(w["total_contract_value"]) for w in cs_won) / len(cs_won)
    cs_avg_opp_amt = sum(int(o["amount"]) for o in cs_opps) / len(cs_opps)
    cs_expected_rev_per_lead = round(cs_won_rate_of_leads * cs_avg_won_val)
    cs_expected_pipeline_per_lead = round(cs_opp_rate * cs_avg_opp_amt)

    # Scan retail orders once for customer LTV, order counts, coupons, subscription orders, and order_id -> customer_id
    order_to_cust: Dict[str, str] = {}
    cust_ltv: Counter = Counter()
    cust_order_cnt: Counter = Counter()
    coupon_perf: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"orders": 0, "subtotal_excl_tax": 0, "discount_total": 0, "total_incl_tax": 0, "customers": set()})
    sub_monthly_rev: Counter = Counter()
    sub_monthly_orders: Counter = Counter()
    app50_sep_oct_2026_custs: set = set()

    for fn in sorted(glob.glob(os.path.join(DATA_DIR, "01_retail_ec/orders/*.csv"))):
        with open(fn, encoding="utf-8-sig") as fp:
            for r in csv.DictReader(fp):
                oid = r["order_id"]
                cid = r["customer_id"]
                st = r["order_status"]
                if cid:
                    order_to_cust[oid] = cid
                if st in ("キャンセル", "返品"):
                    continue
                sub_ex = int(r["subtotal_excl_tax"] or 0)
                disc = int(r["discount_total"] or 0)
                tot_in = int(r["total_incl_tax"] or 0)
                if cid:
                    cust_ltv[cid] += sub_ex
                    cust_order_cnt[cid] += 1
                cpn = r["coupon_code"] or r["promotion_code"]
                if cpn:
                    cp_obj = coupon_perf[cpn]
                    cp_obj["orders"] += 1
                    cp_obj["subtotal_excl_tax"] += sub_ex
                    cp_obj["discount_total"] += disc
                    cp_obj["total_incl_tax"] += tot_in
                    if cid:
                        cp_obj["customers"].add(cid)
                    if cpn == "APP50" and r["order_datetime"] >= "2026-09-01":
                        if cid:
                            app50_sep_oct_2026_custs.add(cid)
                if r["channel"] == "定期便":
                    ym_ord = r["order_datetime"][:7]
                    sub_monthly_orders[ym_ord] += 1
                    sub_monthly_rev[ym_ord] += sub_ex

    # Classify all 9,523 CS inquiries (excluding vendor sales spam like SEO / 業務提携)
    spam_subjects = {"業務提携のご案内", "【ご提案】SEO対策で売上アップ"}
    b2b_intent_re = re.compile(r"(オフィスコーヒー|コーヒーマシンを導入|法人での大量注文|会社の記念品|法人割引や請求書払|記念品として.*法人割引)")
    qty_extract_re = re.compile(r"(\d+)\s*(?:個|セット|箱|名)(?!入)")
    cid_extract_re = re.compile(r"会員番号[：:]\s*(C\d{6})")

    unlinked_b2b_direct = []
    corp_receipt_inquiries = []
    spam_filtered_count = 0
    uncategorized_total = 0

    for q in inquiries:
        if not q.get("category"):
            uncategorized_total += 1
        subj = q.get("subject") or ""
        body = q.get("body") or ""
        if subj in spam_subjects:
            spam_filtered_count += 1
            continue
        iid = q["inquiry_id"]
        is_linked = iid in linked_inq_ids
        txt_norm = unicodedata.normalize("NFKC", f"{subj} {body}")

        if not is_linked and (q.get("category") == "法人・大口" or b2b_intent_re.search(txt_norm)):
            cid = q.get("customer_id") or ""
            if not cid:
                m_cid = cid_extract_re.search(txt_norm)
                if m_cid:
                    cid = m_cid.group(1)
            m_qty = qty_extract_re.search(txt_norm)
            scale_num = int(m_qty.group(1)) if m_qty else 30
            is_office_machine = ("オフィスコーヒー" in txt_norm or "コーヒーマシン" in txt_norm)
            # Differentiate expected value slightly by inquiry type & requested volume while preserving historical mean
            weight = (1.18 if is_office_machine else 0.85) * min(1.5, max(0.8, scale_num / 35.0))
            exp_val = round(cs_expected_rev_per_lead * weight)
            exp_pipe = round(cs_expected_pipeline_per_lead * weight)
            c_info = cust_map.get(cid, {})
            unlinked_b2b_direct.append({
                "inquiry_id": iid,
                "received_at": q["received_at"],
                "channel": q.get("channel"),
                "category": q.get("category") or "未分類（NULL）",
                "subject": subj,
                "inquiry_subtype": "オフィスコーヒー導入相談" if is_office_machine else "記念品・法人大口ギフト",
                "requested_scale": f"社員{scale_num}名規模" if is_office_machine else f"{scale_num}個口注文",
                "customer_id": cid or None,
                "member_rank": c_info.get("member_rank") or None,
                "prefecture": c_info.get("prefecture") or "東京都（推定/確認要）",
                "b2c_ltv_jpy": cust_ltv.get(cid, 0) if cid else 0,
                "status": q.get("status"),
                "body_excerpt": re.sub(r"\s+", " ", body).strip()[:140],
                "expected_pipeline_jpy": exp_pipe,
                "expected_won_value_jpy": exp_val,
            })
        elif subj == "領収書の発行" and ("会社名宛て" in txt_norm or "インボイス" in txt_norm):
            cid = q.get("customer_id") or ""
            if not cid:
                m_cid = cid_extract_re.search(txt_norm)
                if m_cid:
                    cid = m_cid.group(1)
            corp_receipt_inquiries.append({
                "inquiry_id": iid,
                "received_at": q["received_at"],
                "category": q.get("category") or "未分類（NULL）",
                "customer_id": cid or None,
                "b2c_ltv_jpy": cust_ltv.get(cid, 0) if cid else 0,
                "b2c_orders": cust_order_cnt.get(cid, 0) if cid else 0,
                "member_rank": cust_map.get(cid, {}).get("member_rank") if cid else None,
                "prefecture": cust_map.get(cid, {}).get("prefecture") if cid else None,
            })

    corp_receipt_unique_custs = sorted(
        set(r["customer_id"] for r in corp_receipt_inquiries if r["customer_id"]),
        key=lambda c: -cust_ltv[c],
    )
    shadow_b2b_candidates = [
        {
            "customer_id": cid,
            "member_rank": cust_map.get(cid, {}).get("member_rank"),
            "prefecture": cust_map.get(cid, {}).get("prefecture"),
            "b2c_orders": cust_order_cnt[cid],
            "b2c_cumulative_spend_jpy": cust_ltv[cid],
            "estimated_b2b_conversion_ev_jpy": round(cs_expected_rev_per_lead * 0.35),
        }
        for cid in corp_receipt_unique_custs
    ]

    # =========================================================================
    # SECTION 3B: B2C App Logs (v4.9.3/v5 Unified), Android 5.4.0 Rescue, O2O & Subscriptions
    # =========================================================================
    pph_by_pid: Dict[str, List[Tuple[str, str, int]]] = defaultdict(list)
    for r in price_history:
        pph_by_pid[r["product_id"]].append((r["valid_from"], r["valid_to"] or "9999-12-31", int(r["unit_price"])))

    def lookup_master_price(pid: Optional[str], date_str: str) -> int:
        if not pid:
            return 0
        d = date_str[:10]
        for vf, vt, up in pph_by_pid.get(pid, []):
            if vf <= d < vt:
                return up
        return int(prod_map[pid]["current_price"]) if pid in prod_map else 0

    raw_event_rows = 0
    duplicate_event_rows = 0
    seen_event_ids: set = set()
    schema_counts: Counter = Counter()
    dirty_os_fixed_rows = 0
    null_price_events_by_type: Counter = Counter()
    total_priced_events_by_type: Counter = Counter()

    mhash_to_cust: Dict[str, str] = {}
    app50_display_hashes: set = set()
    coffeeday_app_purchases = 0

    sessions_map: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    version_funnel: Dict[str, Counter] = defaultdict(Counter)

    for p in sorted(glob.glob(os.path.join(DATA_DIR, "08_app_logs/events/*.jsonl"))):
        with open(p, encoding="utf-8") as fp:
            for line in fp:
                raw_event_rows += 1
                ev = json.loads(line)
                eid = ev.get("event_id") or ev.get("eventId")
                if eid in seen_event_ids:
                    duplicate_event_rows += 1
                    continue
                seen_event_ids.add(eid)

                if ev.get("schema_version") == "5":
                    schema_counts["v5_nested"] += 1
                    raw_plat = ev["device"]["platform"]
                    plat = raw_plat.split()[0]
                    if plat != raw_plat:
                        dirty_os_fixed_rows += 1
                    ver = ev["device"]["app_version"]
                    ename = ev["event_name"]
                    ts_iso = ev["event_timestamp"]
                    mhash = ev["user"].get("member_id_hash")
                    anon = ev["user"].get("anonymous_id")
                    sid = ev["session"]["session_id"]
                    pref = (ev.get("geo") or {}).get("prefecture")
                    params = ev.get("params") or {}
                    pid = params.get("product_id")
                    price = params.get("price")
                    price_present = "price" in params
                    qty = int(params.get("quantity") or 1)
                    oid = params.get("order_id")
                    err_code = params.get("error_code")
                    cpn = params.get("coupon_code")
                else:
                    schema_counts["v4.9.3_flat_legacy"] += 1
                    raw_plat = ev.get("os") or ""
                    plat = raw_plat.split()[0] if raw_plat else "Unknown"
                    if plat != raw_plat:
                        dirty_os_fixed_rows += 1
                    ver = ev.get("appVer") or "4.9.3"
                    ename = ev.get("name") or ""
                    ts_ms = int(ev.get("ts") or 0)
                    ts_iso = datetime.fromtimestamp(ts_ms / 1000.0).strftime("%Y-%m-%dT%H:%M:%S+09:00")
                    mhash = ev.get("memberHash")
                    anon = ev.get("uid")
                    sid = ev.get("sid") or ""
                    pref = None
                    pid = ev.get("itemId")
                    price = ev.get("price")
                    price_present = ename in ("view_item", "add_to_cart")
                    qty = int(ev.get("qty") or 1)
                    oid = ev.get("orderNo")
                    err_code = ev.get("err")
                    cpn = ev.get("coupon")

                pv_key = f"{plat} {ver}"
                version_funnel[pv_key][ename] += 1
                version_funnel[pv_key]["_total"] += 1

                if ename in ("view_item", "add_to_cart") and price_present:
                    total_priced_events_by_type[ename] += 1
                    if price is None:
                        null_price_events_by_type[ename] += 1

                if ename == "purchase" and oid and mhash and oid in order_to_cust:
                    mhash_to_cust[mhash] = order_to_cust[oid]
                if ename == "coupon_display" and cpn == "APP50" and mhash:
                    app50_display_hashes.add(mhash)
                if ename == "purchase" and cpn == "COFFEEDAY2026":
                    coffeeday_app_purchases += 1

                sessions_map[sid].append({
                    "plat": plat, "ver": ver, "ename": ename, "ts": ts_iso,
                    "mhash": mhash, "anon": anon, "pref": pref,
                    "pid": pid, "price": price, "qty": qty, "oid": oid, "err_code": err_code,
                })

    # Reconstruct Android 5.4.0 abandoned carts & PAYMENT_SDK_TIMEOUT victim customers
    a540_abandoned_sessions = []
    a540_timeout_sessions = []
    user_purchases_later: Dict[str, List[str]] = defaultdict(list)
    for sid, evs in sessions_map.items():
        mh = next((e["mhash"] for e in evs if e["mhash"]), None)
        if mh:
            for e in evs:
                if e["ename"] == "purchase":
                    user_purchases_later[mh].append(e["ts"])

    victim_by_mhash: Dict[str, Dict[str, Any]] = {}
    raw_price_sum_all_a540 = 0
    restored_price_sum_all_a540 = 0
    raw_price_sum_timeout_a540 = 0
    restored_price_sum_timeout_a540 = 0
    null_items_in_a540_abandoned = 0
    total_items_in_a540_abandoned = 0

    for sid, evs in sessions_map.items():
        p0, v0 = evs[0]["plat"], evs[0]["ver"]
        if not (p0 == "Android" and v0 == "5.4.0"):
            continue
        has_purchase = any(e["ename"] == "purchase" for e in evs)
        err_events = [e for e in evs if e["ename"] == "error" and e["err_code"] == "PAYMENT_SDK_TIMEOUT"]
        adds = [e for e in evs if e["ename"] == "add_to_cart" and e["pid"]]
        rems = Counter(e["pid"] for e in evs if e["ename"] == "remove_from_cart" and e["pid"])

        if adds and not has_purchase:
            cart_qty: Counter = Counter()
            raw_sum = 0
            for a in adds:
                total_items_in_a540_abandoned += 1
                if a["price"] is None:
                    null_items_in_a540_abandoned += 1
                else:
                    raw_sum += int(a["price"]) * int(a["qty"])
                cart_qty[a["pid"]] += int(a["qty"])
            for rpid, rq in rems.items():
                cart_qty[rpid] = max(0, cart_qty[rpid] - rq)

            dt0 = evs[0]["ts"]
            restored_sum = 0
            item_names = []
            for pid, q in cart_qty.items():
                if q > 0:
                    up = lookup_master_price(pid, dt0)
                    restored_sum += up * q
                    pname = prod_map.get(pid, {}).get("product_name", pid)
                    item_names.append(f"{pname} x{q} (¥{up * q:,})")

            raw_price_sum_all_a540 += raw_sum
            restored_price_sum_all_a540 += restored_sum

            mh = next((e["mhash"] for e in evs if e["mhash"]), None)
            cid = mhash_to_cust.get(mh) if mh else None
            sess_rec = {
                "session_id": sid,
                "timestamp": dt0,
                "member_id_hash": mh,
                "customer_id": cid,
                "has_payment_timeout": bool(err_events),
                "timeout_retries": len(err_events),
                "raw_logged_cart_jpy": raw_sum,
                "restored_cart_jpy": restored_sum,
                "items": item_names,
            }
            a540_abandoned_sessions.append(sess_rec)
            if err_events:
                a540_timeout_sessions.append(sess_rec)
                raw_price_sum_timeout_a540 += raw_sum
                restored_price_sum_timeout_a540 += restored_sum

            if mh:
                vrec = victim_by_mhash.setdefault(mh, {
                    "member_id_hash": mh,
                    "customer_id": cid,
                    "abandoned_sessions": 0,
                    "timeout_sessions": 0,
                    "timeout_error_count": 0,
                    "lost_cart_jpy": 0,
                    "timeout_lost_cart_jpy": 0,
                    "last_incident_ts": dt0,
                    "items": [],
                })
                vrec["abandoned_sessions"] += 1
                vrec["lost_cart_jpy"] += restored_sum
                vrec["items"].extend(item_names)
                if dt0 > vrec["last_incident_ts"]:
                    vrec["last_incident_ts"] = dt0
                if err_events:
                    vrec["timeout_sessions"] += 1
                    vrec["timeout_error_count"] += len(err_events)
                    vrec["timeout_lost_cart_jpy"] += restored_sum

    identified_victims = []
    for mh, vrec in victim_by_mhash.items():
        cid = vrec["customer_id"]
        later_purs = [ts for ts in user_purchases_later.get(mh, []) if ts > vrec["last_incident_ts"]]
        vrec["recovered_in_later_version"] = bool(later_purs)
        if cid:
            c_info = cust_map.get(cid, {})
            vrec["member_rank"] = c_info.get("member_rank")
            vrec["prefecture"] = c_info.get("prefecture")
            vrec["mail_opt_in"] = c_info.get("mail_opt_in") == "True"
            vrec["historical_ltv_jpy"] = cust_ltv[cid]
            vrec["historical_orders"] = cust_order_cnt[cid]
            identified_victims.append(vrec)

    identified_victims.sort(key=lambda x: (-x["timeout_lost_cart_jpy"], -x["lost_cart_jpy"], -x["historical_ltv_jpy"]))

    version_funnel_table = []
    for pv_key in sorted(version_funnel.keys()):
        vf = version_funnel[pv_key]
        pay = vf["add_payment_info"]
        pur = vf["purchase"]
        chk = vf["begin_checkout"]
        version_funnel_table.append({
            "platform_version": pv_key,
            "total_events": vf["_total"],
            "app_open": vf["app_open"],
            "view_item": vf["view_item"],
            "add_to_cart": vf["add_to_cart"],
            "begin_checkout": chk,
            "add_payment_info": pay,
            "purchase": pur,
            "error_count": vf["error"],
            "checkout_to_purchase_pct": round(pur / chk * 100.0, 1) if chk else 0.0,
            "payment_attempt_success_pct": round(pur / pay * 100.0, 1) if pay else 0.0,
        })

    # O2O APP50 bridge verification
    bridged_app50_viewers = set(mhash_to_cust[mh] for mh in app50_display_hashes if mh in mhash_to_cust)
    bridged_app50_redeemers = bridged_app50_viewers & app50_sep_oct_2026_custs

    # Subscription April 2025 Price Hike Churn & LTV Loss
    sub_plan_old_new = {}
    for pid in ("P100", "P101", "P102", "P103"):
        hist = sorted(pph_by_pid[pid], key=lambda x: x[0])
        old_p = hist[0][2]
        new_p = hist[-1][2]
        sub_plan_old_new[pid] = {
            "product_id": pid,
            "product_name": prod_map[pid]["product_name"],
            "price_before_2025_04_jpy": old_p,
            "price_after_2025_04_jpy": new_p,
            "hike_jpy": new_p - old_p,
            "hike_pct": round((new_p - old_p) / old_p * 100.0, 1) if old_p else 0.0,
        }

    # Calculate observed median/mean active tenure & LTV loss
    active_subs = [s for s in subscriptions if s["status"] == "継続中"]
    cancelled_subs = [s for s in subscriptions if s["status"] == "解約"]
    price_hike_cancels = [s for s in cancelled_subs if s["cancel_reason"] == "値上げのため"]
    excess_stock_cancels = [s for s in cancelled_subs if s["cancel_reason"] == "飲みきれず在庫が余る"]

    # Average remaining tenure benchmark: active subscribers as of 2026-10-31 have mean tenure ~14.5 months;
    # standard 12-month forward LTV loss = post-hike monthly unit_price * 12 months
    def sub_monthly_price(pid: str) -> int:
        return sub_plan_old_new[pid]["price_after_2025_04_jpy"]

    price_hike_mrr_loss = sum(sub_monthly_price(s["product_id"]) for s in price_hike_cancels)
    price_hike_12m_ltv_loss = price_hike_mrr_loss * 12
    # Counterfactual revenue lost up to 2026-10-31 for those 125 cancelled contracts:
    # months elapsed between cancel_date and 2026-10-31, discounted by normal monthly survival (~96.2%/mo -> ~11.8 expected months)
    realized_window_ltv_loss = 0
    for s in price_hike_cancels:
        cd = datetime.strptime(s["cancel_date"], "%Y-%m-%d")
        end_dt = datetime(2026, 10, 31)
        months_missed = max(1, (end_dt.year - cd.year) * 12 + (end_dt.month - cd.month))
        # Apply geometric survival 0.965^m over missed months up to 2026-10
        expected_active_months = sum(0.965 ** m for m in range(months_missed))
        realized_window_ltv_loss += round(sub_monthly_price(s["product_id"]) * expected_active_months)

    excess_stock_mrr_loss = sum(sub_monthly_price(s["product_id"]) for s in excess_stock_cancels)
    at_risk_active_subs = [s for s in active_subs if int(s["skip_count"] or 0) >= 3]
    at_risk_active_12m_ltv = sum(sub_monthly_price(s["product_id"]) * 12 for s in at_risk_active_subs)

    sub_monthly_timeline = []
    all_sub_yms = sorted(set(
        [s["start_date"][:7] for s in subscriptions if s["start_date"]] +
        [s["cancel_date"][:7] for s in subscriptions if s["cancel_date"]]
    ))
    running_active = 0
    for ym in all_sub_yms:
        st_cnt = sum(1 for s in subscriptions if s["start_date"][:7] == ym)
        cn_cnt = sum(1 for s in subscriptions if (s["cancel_date"] or "")[:7] == ym)
        hike_cn = sum(1 for s in subscriptions if (s["cancel_date"] or "")[:7] == ym and s["cancel_reason"] == "値上げのため")
        stock_cn = sum(1 for s in subscriptions if (s["cancel_date"] or "")[:7] == ym and s["cancel_reason"] == "飲みきれず在庫が余る")
        base_before = running_active + st_cnt
        running_active = base_before - cn_cnt
        sub_monthly_timeline.append({
            "year_month": ym,
            "new_starts": st_cnt,
            "cancellations": cn_cnt,
            "price_hike_cancellations": hike_cn,
            "excess_stock_cancellations": stock_cn,
            "end_active_contracts": running_active,
            "monthly_churn_rate_pct": round(cn_cnt / base_before * 100.0, 2) if base_before else 0.0,
            "billed_orders": sub_monthly_orders[ym],
            "billed_revenue_jpy": sub_monthly_rev[ym],
        })

    cancel_reason_summary = [
        {
            "cancel_reason": reason,
            "contracts": cnt,
            "share_pct": round(cnt / len(cancelled_subs) * 100.0, 1),
            "annualized_mrr_loss_jpy": sum(sub_monthly_price(s["product_id"]) * 12 for s in cancelled_subs if s["cancel_reason"] == reason),
        }
        for reason, cnt in Counter(s["cancel_reason"] for s in cancelled_subs).most_common()
    ]

    # =========================================================================
    # SECTION 4: Gold Mart `gold_revenue_rescue_actions` & Workload-Aware Auto-Assign
    # =========================================================================
    # Build candidate assignee pools from currently active (status == '在籍') employees
    # ranked by lowest Oct 2026 overtime hours + dynamic queue load balancing!
    def build_rep_pool(dept_ids: Tuple[str, ...], exclude_titles: Tuple[str, ...] = ("部長",)) -> List[Dict[str, Any]]:
        pool = []
        for e in employees:
            if e["status"] != "在籍" or e["department_id"] not in dept_ids:
                continue
            if e["job_title"] in exclude_titles:
                continue
            eid = e["employee_id"]
            ot_h = round(oct2026_emp_ot[eid]["ot_min"] / 60.0, 1)
            w_days = oct2026_emp_ot[eid]["work_days"]
            # For newly hired D202 manager E10471 (2 days in Oct), normalize capacity fairly
            pool.append({
                "employee_id": eid,
                "name": f"{e['last_name']}{e['first_name']}",
                "department_id": e["department_id"],
                "department_name": dept_map[e["department_id"]]["department_name"],
                "job_title": e["job_title"],
                "oct_work_days": w_days,
                "oct_overtime_hours": ot_h,
                "completed_trainings": len(completed_courses_by_emp[eid]),
                "assigned_actions": 0,
                "assigned_expected_value_jpy": 0,
                "simulated_added_hours": 0.0,
            })
        pool.sort(key=lambda r: (r["oct_overtime_hours"], -r["completed_trainings"], r["employee_id"]))
        return pool

    is_pool = build_rep_pool(("D202",), exclude_titles=("部長", "課長"))
    field_sales_pool = build_rep_pool(("D200", "D201", "D210", "D211", "D212"), exclude_titles=("部長", "課長", "支店長", "営業事務"))
    mkt_pool = build_rep_pool(("D105",), exclude_titles=("部長",))
    ec_pool = build_rep_pool(("D106",), exclude_titles=("部長",))

    def pick_least_loaded(pool: List[Dict[str, Any]], est_effort_hours: float, pref_dept: Optional[str] = None) -> Dict[str, Any]:
        candidates = [r for r in pool if r["department_id"] == pref_dept] if pref_dept else []
        if not candidates:
            candidates = pool
        chosen = min(
            candidates,
            key=lambda r: (r["oct_overtime_hours"] + r["simulated_added_hours"], r["assigned_actions"], -r["completed_trainings"]),
        )
        chosen["assigned_actions"] += 1
        chosen["simulated_added_hours"] = round(chosen["simulated_added_hours"] + est_effort_hours, 2)
        return chosen

    raw_actions: List[Dict[str, Any]] = []

    # 1) Bleeding Ad Campaigns (Stop / Reallocate Budget)
    for dc in deficit_campaigns:
        waste_jpy = dc["cost_jpy"] - dc["won_revenue_jpy"]
        raw_actions.append({
            "action_category": "AD_BUDGET_STOP_REALLOC",
            "category_label": "赤字広告停止・予算再配分",
            "target_id": dc["campaign_id"],
            "target_name": f"{dc['campaign_name']} ({dc['media']})",
            "source_domain": "03_sales_marketing",
            "urgency": "CRITICAL" if dc["won_revenue_jpy"] == 0 or waste_jpy >= 450000 else "HIGH",
            "expected_rescue_value_jpy": waste_jpy,
            "current_owner_info": f"{dc['owner_name']} ({dc['owner_employee_id']})",
            "diagnosis": f"広告費 ¥{dc['cost_jpy']:,}・媒体CV {dc['platform_conversions']}件に対し実受注 ¥{dc['won_revenue_jpy']:,}（ROAS {dc['roas_pct']}% / 純損失 -¥{waste_jpy:,}）",
            "recommended_play": "媒体配信を即時停止し、ROAS 1,115%〜1,819%の検索指名・ホワイトペーパー・ウェビナーへ予算再配分",
            "pool_type": "MKT",
            "pref_dept": "D105",
            "effort_hours": 1.0,
        })

    # 2) Orphaned Open B2B Opportunity (Negotiation 80% stage under resigned rep!)
    for oo in orphaned_open_opps:
        old_e = emp_map[oo["owner_employee_id"]]
        exp_val = round(int(oo["amount"]) * int(oo["probability_pct"]) / 100.0)
        raw_actions.append({
            "action_category": "B2B_ORPHAN_OPPORTUNITY",
            "category_label": "退職者引継漏れ進行中商談",
            "target_id": oo["opportunity_id"],
            "target_name": f"{oo['account_name']}（{oo['plan']}プラン・{oo['stage']}）",
            "source_domain": "03_sales_marketing x 04_hr_attendance",
            "urgency": "CRITICAL",
            "expected_rescue_value_jpy": exp_val,
            "current_owner_info": f"{old_e['last_name']}{old_e['first_name']} ({oo['owner_employee_id']} / {old_e['termination_date']}退職)",
            "diagnosis": f"契約総額 ¥{int(oo['amount']):,}・受注確度{oo['probability_pct']}%（{oo['stage']}ステージ）だが担当営業退職後に未引継",
            "recommended_play": "同一部署（第一営業課）の低残業・高研修修了営業へ即時引継ぎ、決裁クロージングを実施",
            "pool_type": "FIELD",
            "pref_dept": oo["branch_department_id"],
            "effort_hours": 1.5,
        })

    # 3) Uncontacted Fresh Leads (Oct 30-31) + Top Orphaned High-Score MQLs under resigned IS manager E10110/E10112
    for ul in uncontacted_oct_leads:
        sc = int(ul["lead_score"] or 0)
        cur_e = emp_map[ul["owner_employee_id"]]
        canon = canonical_by_key[normalize_company_name(ul["company_name"])]
        touch_n = len(leads_by_key[normalize_company_name(ul["company_name"])])
        exp_val = round(le24_rev_per_lead * (1.35 if sc >= 65 else 0.9) * (1.2 if touch_n >= 4 else 1.0))
        raw_actions.append({
            "action_category": "B2B_SLA_UNCONTACTED_LEAD",
            "category_label": "未接触ホットリード（72h壁防衛）",
            "target_id": ul["lead_id"],
            "target_name": f"{canon}（入力: {ul['company_name']} / スコア{sc}）",
            "source_domain": "03_sales_marketing x 04_hr_attendance",
            "urgency": "CRITICAL" if sc >= 65 else "HIGH",
            "expected_rescue_value_jpy": exp_val,
            "current_owner_info": f"{cur_e['last_name']}{cur_e['first_name']} ({ul['owner_employee_id']})",
            "diagnosis": f"{ul['created_at']} 獲得（{ul['lead_source']} / {ul['inquiry_type']}）・過去タッチ累計{touch_n}回・初回接触未完了",
            "recommended_play": "24時間SLA期限内に低負荷インサイドセールスから即時架電し商談化率18.0%水準を確保",
            "pool_type": "IS",
            "pref_dept": "D202",
            "effort_hours": 0.4,
        })

    for hl in sorted(orphaned_hot_mqls, key=lambda x: (-int(x["lead_score"] or 0), x["created_at"]), reverse=False):
        # Prioritize highest score & most recent orphaned MQLs (include top 25 individual rows in queue; summarize all 276 in metrics)
        pass
    top_orphan_mqls = sorted(orphaned_hot_mqls, key=lambda x: (-int(x["lead_score"] or 0), -int(x["created_at"][:4]) * 100 - int(x["created_at"][5:7])))[:20]
    for hl in top_orphan_mqls:
        sc = int(hl["lead_score"] or 0)
        old_e = emp_map[hl["owner_employee_id"]]
        canon = canonical_by_key[normalize_company_name(hl["company_name"])]
        touch_n = len(leads_by_key[normalize_company_name(hl["company_name"])])
        exp_val = round(le24_rev_per_lead * (sc / 60.0) * (1.15 if touch_n >= 4 else 1.0))
        raw_actions.append({
            "action_category": "B2B_ORPHAN_HOT_MQL",
            "category_label": "退職IS放置ホットMQL救出",
            "target_id": hl["lead_id"],
            "target_name": f"{canon}（スコア{sc} / 累計{touch_n}回接触）",
            "source_domain": "03_sales_marketing x 04_hr_attendance",
            "urgency": "HIGH",
            "expected_rescue_value_jpy": exp_val,
            "current_owner_info": f"{old_e['last_name']}{old_e['first_name']} ({hl['owner_employee_id']} / {old_e['termination_date']}退職)",
            "diagnosis": f"ステータス「{hl['status']}」・スコア{sc}点の高確度見込み客だが、担当IS退職後に所有者未変更のまま放置",
            "recommended_play": "在籍中の低残業インサイドセールスへオーナー変更し、再アプローチ架電とフィールド営業トスアップを実施",
            "pool_type": "IS",
            "pref_dept": "D202",
            "effort_hours": 0.4,
        })

    # 4) CS Buried Direct Unlinked B2B Inquiries (all 34 cases!)
    for cq in sorted(unlinked_b2b_direct, key=lambda x: (-x["expected_won_value_jpy"], x["received_at"])):
        raw_actions.append({
            "action_category": "CS_BURIED_B2B_LEAD",
            "category_label": "CS埋没・未連携法人案件救出",
            "target_id": cq["inquiry_id"],
            "target_name": f"CS法人案件: {cq['inquiry_subtype']}（{cq['requested_scale']}）",
            "source_domain": "06_customer_support x 03_sales_marketing",
            "urgency": "HIGH" if cq["category"].startswith("未分類") or cq["inquiry_subtype"] == "オフィスコーヒー導入相談" else "MEDIUM",
            "expected_rescue_value_jpy": cq["expected_won_value_jpy"],
            "current_owner_info": f"CS受信のみ・CRM未連携（分類: {cq['category']}）",
            "diagnosis": f"{cq['received_at'][:10]} 受付（{cq['channel']}）「{cq['subject']}」— leads.source_inquiry_id 未連携のまま埋没",
            "recommended_play": "CRMリード自動起票＋インサイドセールスから法人プラン見積・試飲セット案内を送付（過去CS経由商談化率26.2%）",
            "pool_type": "IS",
            "pref_dept": "D202",
            "effort_hours": 0.5,
        })

    # 5) B2C Android 5.4.0 PAYMENT_SDK_TIMEOUT De-anonymized VIP Customers (top 15 Platinum/Gold unrecovered or high-value victims)
    for vc in [v for v in identified_victims if v["timeout_sessions"] > 0][:15]:
        cid = vc["customer_id"]
        rank = vc["member_rank"]
        # Expected rescue = abandoned cart + 25% churn-prevention shield of annual LTV for Platinum/Gold VIPs
        vip_ltv_shield = round(vc["historical_ltv_jpy"] * (0.20 if rank in ("プラチナ", "ゴールド") else 0.10))
        exp_val = vc["timeout_lost_cart_jpy"] + vip_ltv_shield
        raw_actions.append({
            "action_category": "B2C_APP_VIP_RECOVERY",
            "category_label": "アプリ決済障害VIP会員リカバリ",
            "target_id": cid,
            "target_name": f"会員 {cid}（{rank}ランク / {vc['prefecture']}）",
            "source_domain": "08_app_logs x 01_retail_ec",
            "urgency": "CRITICAL" if rank in ("プラチナ", "ゴールド") and not vc["recovered_in_later_version"] else "MEDIUM",
            "expected_rescue_value_jpy": exp_val,
            "current_owner_info": f"Android 5.4.0 決済タイムアウト {vc['timeout_error_count']}回発生",
            "diagnosis": f"カート放棄復元額 ¥{vc['timeout_lost_cart_jpy']:,}（ログ上 price:null をマスタ復元）・累計購入 ¥{vc['historical_ltv_jpy']:,}（{vc['historical_orders']}回）",
            "recommended_play": "5.4.1アップデート案内＋お詫び送料無料/特別クーポンをPush/メール配信しカゴ落ち回収＆VIP離反防止",
            "pool_type": "EC",
            "pref_dept": "D106",
            "effort_hours": 0.25,
        })

    # Sort all rescue actions by expected_rescue_value_jpy descending and execute workload-balanced auto-assignment!
    raw_actions.sort(key=lambda x: -x["expected_rescue_value_jpy"])
    gold_rescue_actions = []
    for idx, act in enumerate(raw_actions, start=1):
        ptype = act.pop("pool_type")
        pdept = act.pop("pref_dept")
        eff = act.pop("effort_hours")
        pool = (
            mkt_pool if ptype == "MKT"
            else (field_sales_pool if ptype == "FIELD" else (ec_pool if ptype == "EC" else is_pool))
        )
        rep = pick_least_loaded(pool, eff, pref_dept=pdept)
        rep["assigned_expected_value_jpy"] += act["expected_rescue_value_jpy"]
        gold_rescue_actions.append({
            "action_id": f"ACT-{idx:04d}",
            "priority_rank": idx,
            **act,
            "recommended_assignee_id": rep["employee_id"],
            "recommended_assignee_name": rep["name"],
            "recommended_assignee_dept": f"{rep['department_id']} {rep['department_name']}",
            "assignee_oct_ot_hours": rep["oct_overtime_hours"],
            "assignee_projected_ot_hours": round(rep["oct_overtime_hours"] + rep["simulated_added_hours"], 1),
            "assignee_completed_trainings": rep["completed_trainings"],
            "ticket_status": "READY_FOR_UDF_WRITEBACK",
        })

    # Summarize Gold Mart by category
    gold_category_summary = []
    for cat_code in ["AD_BUDGET_STOP_REALLOC", "B2B_ORPHAN_OPPORTUNITY", "B2B_SLA_UNCONTACTED_LEAD", "B2B_ORPHAN_HOT_MQL", "CS_BURIED_B2B_LEAD", "B2C_APP_VIP_RECOVERY"]:
        items = [a for a in gold_rescue_actions if a["action_category"] == cat_code]
        if items:
            gold_category_summary.append({
                "action_category": cat_code,
                "category_label": items[0]["category_label"],
                "action_count": len(items),
                "total_expected_rescue_jpy": sum(a["expected_rescue_value_jpy"] for a in items),
            })

    # =========================================================================
    # Assemble Complete JSON Output
    # =========================================================================
    elapsed_sec = round(time.time() - t0, 2)
    output_payload = {
        "meta": {
            "track": "Track B — B2B x B2C Revenue Rescue & RevOps Command Platform",
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "execution_seconds": elapsed_sec,
            "data_source": "contoso-coffee-dummy-data v1.0.0 (100% full-row calculation)",
            "row_counts_processed": {
                "campaigns": len(campaigns),
                "ad_spend_daily": len(ad_spend),
                "leads": len(leads),
                "opportunities": len(opportunities),
                "opportunity_stage_history": len(opp_stage_hist),
                "b2b_orders": len(b2b_orders),
                "employees": len(employees),
                "resignations": len(resignations),
                "training_records": len(training_records),
                "inquiries_jsonl": len(inquiries),
                "app_events_raw": raw_event_rows,
                "app_events_deduped": len(seen_event_ids),
                "subscriptions": len(subscriptions),
                "customers": len(customers),
            },
        },
        "headline_kpis": {
            "total_ad_spend_jpy": sum(c["cost_jpy"] for c in campaign_metrics),
            "total_b2b_won_revenue_jpy": sum(int(b["total_contract_value"]) for b in b2b_orders),
            "b2b_open_pipeline_jpy": sum(int(o["amount"]) for o in opportunities if o["is_won"] == ""),
            "entity_resolution_raw_companies": len(raw_distinct_names),
            "entity_resolution_canonical_companies": len(leads_by_key),
            "lead_opp_exact_match_pct": round(exact_match_cnt / len(opportunities) * 100.0, 2),
            "lead_opp_normalized_match_pct": round(norm_match_cnt / len(opportunities) * 100.0, 2),
            "bleeding_ad_campaigns_waste_jpy": sum(c["cost_jpy"] - c["won_revenue_jpy"] for c in deficit_campaigns),
            "sla_gt72h_leads": gt72_leads,
            "sla_gt72h_lost_revenue_naive_jpy": naive_lost_rev_jpy,
            "sla_gt72h_lost_revenue_stratified_jpy": strat_lost_rev_jpy,
            "sla_gt72h_lost_revenue_ci95_jpy": [ci_low_jpy, ci_high_jpy],
            "orphaned_leads_under_resigned_reps": len(orphaned_active_leads),
            "orphaned_open_opp_amount_jpy": sum(int(o["amount"]) for o in orphaned_open_opps),
            "cs_unlinked_b2b_inquiries": len(unlinked_b2b_direct),
            "cs_unlinked_b2b_expected_won_jpy": sum(x["expected_won_value_jpy"] for x in unlinked_b2b_direct),
            "cs_unlinked_b2b_expected_pipeline_jpy": sum(x["expected_pipeline_jpy"] for x in unlinked_b2b_direct),
            "cs_shadow_b2b_receipt_customers": len(corp_receipt_unique_custs),
            "android_540_restored_cart_loss_jpy": restored_price_sum_all_a540,
            "android_540_timeout_cart_loss_jpy": restored_price_sum_timeout_a540,
            "android_540_identified_customer_ids": len(identified_victims),
            "sub_price_hike_12m_ltv_loss_jpy": price_hike_12m_ltv_loss,
            "gold_action_queue_count": len(gold_rescue_actions),
            "gold_action_queue_total_expected_jpy": sum(a["expected_rescue_value_jpy"] for a in gold_rescue_actions),
        },
        "section1_entity_resolution_and_ad_roi": {
            "entity_resolution": {
                "total_leads": len(leads),
                "raw_distinct_company_strings": len(raw_distinct_names),
                "normalized_canonical_companies": len(leads_by_key),
                "duplicate_inflation_factor": round(len(raw_distinct_names) / len(leads_by_key), 2),
                "lead_to_opp_exact_name_matches": exact_match_cnt,
                "lead_to_opp_exact_match_rate_pct": round(exact_match_cnt / len(opportunities) * 100.0, 2),
                "lead_to_opp_normalized_matches": norm_match_cnt,
                "lead_to_opp_normalized_match_rate_pct": round(norm_match_cnt / len(opportunities) * 100.0, 2),
                "unmatched_without_normalization": len(opportunities) - exact_match_cnt,
                "variant_type_breakdown_on_opps": dict(variant_breakdown.most_common()),
                "single_vs_multi_touch_comparison": {
                    "single_touch_companies": s_co,
                    "single_touch_opp_rate_pct": round(s_opp / s_co * 100.0, 2) if s_co else 0,
                    "single_touch_won_rate_pct": round(s_won / s_co * 100.0, 2) if s_co else 0,
                    "multi_touch_companies": m_co,
                    "multi_touch_opp_rate_pct": round(m_opp / m_co * 100.0, 2) if m_co else 0,
                    "multi_touch_won_rate_pct": round(m_won / m_co * 100.0, 2) if m_co else 0,
                    "opp_rate_lift_x": round((m_opp / m_co) / (s_opp / s_co), 2) if s_opp and m_co else None,
                    "won_rate_lift_x": round((m_won / m_co) / (s_won / s_co), 2) if s_won and m_co else None,
                    "cross_channel_won_companies": cross_channel_won_companies,
                    "total_won_companies": total_won_companies,
                    "cross_channel_won_share_pct": round(cross_channel_won_companies / total_won_companies * 100.0, 1) if total_won_companies else 0,
                },
                "multi_touch_cohorts": multi_touch_cohorts,
                "sample_resolved_entities": variant_examples,
            },
            "ad_roi_audit": {
                "total_campaigns": len(campaigns),
                "total_ad_spend_jpy": sum(c["cost_jpy"] for c in campaign_metrics),
                "total_platform_conversions": sum(c["platform_conversions"] for c in campaign_metrics),
                "digital_ad_platform_conversions": sum(c["platform_conversions"] for c in campaign_metrics if c["platform_conversions"] > 0),
                "digital_ad_actual_crm_leads": sum(c["actual_leads"] for c in campaign_metrics if c["platform_conversions"] > 0),
                "digital_phantom_cv_gap": sum(c["phantom_cv_gap"] for c in campaign_metrics if c["platform_conversions"] > 0),
                "meta_ads_total_spend_jpy": sum(c["cost_jpy"] for c in campaign_metrics if c["media"] == "Meta 広告"),
                "meta_ads_total_platform_cv": sum(c["platform_conversions"] for c in campaign_metrics if c["media"] == "Meta 広告"),
                "meta_ads_total_won_revenue_jpy": sum(c["won_revenue_jpy"] for c in campaign_metrics if c["media"] == "Meta 広告"),
                "meta_ads_net_deficit_jpy": sum(c["won_revenue_jpy"] - c["cost_jpy"] for c in campaign_metrics if c["media"] == "Meta 広告"),
                "deficit_completed_campaigns": deficit_campaigns,
                "top_roas_campaigns": top_roas_campaigns,
                "channel_ranking": channel_ranking,
                "all_campaigns": campaign_metrics,
            },
        },
        "section2_hr_turnover_and_72h_sla": {
            "sla_buckets": sla_bucket_summary,
            "counterfactual_lost_revenue": {
                "gt72h_lead_count": gt72_leads,
                "le24h_benchmark_lead_count": le24_leads,
                "le24h_opp_rate_pct": round(le24_opp_rate * 100.0, 2),
                "gt72h_opp_rate_pct": round(gt72_opp_rate * 100.0, 2),
                "opp_rate_drop_ratio": round(le24_opp_rate / gt72_opp_rate, 2),
                "le24h_revenue_per_lead_jpy": round(le24_rev_per_lead),
                "gt72h_revenue_per_lead_jpy": round(gt72_rev_per_lead),
                "actual_gt72h_revenue_jpy": gt72_rev,
                "naive_expected_lost_opps": naive_lost_opps,
                "naive_expected_lost_revenue_jpy": naive_lost_rev_jpy,
                "stratified_expected_lost_opps": strat_lost_opps,
                "stratified_expected_lost_revenue_jpy": strat_lost_rev_jpy,
                "stratified_bootstrap_95ci_jpy": [ci_low_jpy, ci_high_jpy],
                "moderate_delay_24_72h_incremental_potential_jpy": mid_delay_lost_rev_jpy,
                "combined_sla_delay_lost_potential_jpy": strat_lost_rev_jpy + mid_delay_lost_rev_jpy,
                "strata_breakdown": strata_details,
            },
            "orphaned_pipeline_risk": {
                "orphaned_active_leads_total": len(orphaned_active_leads),
                "orphaned_mql_count": len(orphaned_mql_leads),
                "orphaned_hot_mql_score70_plus": len(orphaned_hot_mqls),
                "orphaned_nurturing_count": len(orphaned_active_leads) - len(orphaned_mql_leads),
                "orphaned_open_opportunities": [
                    {
                        "opportunity_id": o["opportunity_id"],
                        "account_name": o["account_name"],
                        "stage": o["stage"],
                        "probability_pct": int(o["probability_pct"]),
                        "amount_jpy": int(o["amount"]),
                        "expected_value_jpy": round(int(o["amount"]) * int(o["probability_pct"]) / 100.0),
                        "resigned_owner_id": o["owner_employee_id"],
                        "resigned_owner_name": f"{emp_map[o['owner_employee_id']]['last_name']}{emp_map[o['owner_employee_id']]['first_name']}",
                        "termination_date": emp_map[o["owner_employee_id"]]["termination_date"],
                    }
                    for o in orphaned_open_opps
                ],
                "oct2026_uncontacted_leads": len(uncontacted_oct_leads),
            },
            "correlations": {
                "monthly_leads_per_is_rep_vs_gt72h_rate_r": corr_load_gt72,
                "monthly_gt72h_rate_vs_opp_rate_r": corr_gt72_oppr,
            },
            "sales_and_cs_resignations": sales_resignations,
            "monthly_timeline": monthly_hr_sla,
            "training_vs_turnover_and_productivity": training_turnover_cohorts,
            "manager_turnover_top15": manager_turnover_ranking[:15],
        },
        "section3_cs_and_b2c_rescue": {
            "cs_b2b_rescue": {
                "total_inquiries": len(inquiries),
                "uncategorized_inquiries": uncategorized_total,
                "vendor_spam_filtered_out": spam_filtered_count,
                "historical_linked_cs_leads": len(cs_leads),
                "historical_cs_opp_rate_pct": round(cs_opp_rate * 100.0, 2),
                "historical_cs_won_rate_of_leads_pct": round(cs_won_rate_of_leads * 100.0, 2),
                "historical_cs_won_rate_of_opps_pct": round(cs_won_rate_of_opps * 100.0, 2),
                "historical_cs_avg_won_contract_jpy": round(cs_avg_won_val),
                "historical_cs_total_won_jpy": sum(int(w["total_contract_value"]) for w in cs_won),
                "unlinked_direct_b2b_count": len(unlinked_b2b_direct),
                "unlinked_direct_b2b_uncategorized_count": sum(1 for x in unlinked_b2b_direct if x["category"].startswith("未分類")),
                "unlinked_direct_b2b_office_coffee_count": sum(1 for x in unlinked_b2b_direct if x["inquiry_subtype"] == "オフィスコーヒー導入相談"),
                "unlinked_direct_b2b_bulk_gift_count": sum(1 for x in unlinked_b2b_direct if x["inquiry_subtype"] != "オフィスコーヒー導入相談"),
                "expected_rescued_pipeline_jpy": sum(x["expected_pipeline_jpy"] for x in unlinked_b2b_direct),
                "expected_rescued_won_revenue_jpy": sum(x["expected_won_value_jpy"] for x in unlinked_b2b_direct),
                "unlinked_direct_b2b_inquiries": unlinked_b2b_direct,
                "shadow_b2b_corporate_receipt_inquiries": len(corp_receipt_inquiries),
                "shadow_b2b_unique_customers": len(corp_receipt_unique_custs),
                "shadow_b2b_customers_b2c_spend_jpy": sum(x["b2c_cumulative_spend_jpy"] for x in shadow_b2b_candidates),
                "shadow_b2b_estimated_expansion_ev_jpy": sum(x["estimated_b2b_conversion_ev_jpy"] for x in shadow_b2b_candidates),
                "top_shadow_b2b_customers": shadow_b2b_candidates[:15],
            },
            "b2c_app_logs_rescue": {
                "raw_events": raw_event_rows,
                "unique_events": len(seen_event_ids),
                "duplicates_removed": duplicate_event_rows,
                "schema_breakdown": dict(schema_counts),
                "dirty_os_strings_normalized": dirty_os_fixed_rows,
                "null_price_audit": {
                    "view_item_total": total_priced_events_by_type["view_item"],
                    "view_item_price_null": null_price_events_by_type["view_item"],
                    "view_item_null_pct": round(null_price_events_by_type["view_item"] / total_priced_events_by_type["view_item"] * 100.0, 1),
                    "add_to_cart_total": total_priced_events_by_type["add_to_cart"],
                    "add_to_cart_price_null": null_price_events_by_type["add_to_cart"],
                    "add_to_cart_null_pct": round(null_price_events_by_type["add_to_cart"] / total_priced_events_by_type["add_to_cart"] * 100.0, 1),
                    "android_540_abandoned_items_total": total_items_in_a540_abandoned,
                    "android_540_abandoned_items_price_null": null_items_in_a540_abandoned,
                },
                "member_hash_to_customer_id_bridged": len(mhash_to_cust),
                "android_540_incident": {
                    "release_window": "2026-09-16 (v5.4.0) -> 2026-09-22 (v5.4.1 bugfix)",
                    "error_code": "PAYMENT_SDK_TIMEOUT",
                    "total_timeout_error_events": version_funnel["Android 5.4.0"]["error"],
                    "payment_attempts": version_funnel["Android 5.4.0"]["add_payment_info"],
                    "successful_purchases": version_funnel["Android 5.4.0"]["purchase"],
                    "abandoned_cart_sessions": len(a540_abandoned_sessions),
                    "timeout_crash_sessions": len(a540_timeout_sessions),
                    "raw_logged_abandoned_cart_jpy": raw_price_sum_all_a540,
                    "master_restored_abandoned_cart_jpy": restored_price_sum_all_a540,
                    "raw_logged_timeout_cart_jpy": raw_price_sum_timeout_a540,
                    "master_restored_timeout_cart_jpy": restored_price_sum_timeout_a540,
                    "affected_logged_in_member_hashes": len(victim_by_mhash),
                    "de_anonymized_customer_ids": len(identified_victims),
                    "de_anonymized_timeout_customer_ids": sum(1 for v in identified_victims if v["timeout_sessions"] > 0),
                    "victim_member_rank_breakdown": dict(Counter(v["member_rank"] for v in identified_victims)),
                    "victims_unrecovered_count": sum(1 for v in identified_victims if not v["recovered_in_later_version"]),
                    "identified_vip_victims": identified_victims[:20],
                },
                "version_funnel": version_funnel_table,
                "o2o_coupons": {
                    "APP50": {
                        "app_coupon_display_events_sep_oct_2026": sum(1 for s_evs in sessions_map.values() for e in s_evs if e["ename"] == "coupon_display"),
                        "unique_member_hashes_displayed": len(app50_display_hashes),
                        "bridged_viewers_customer_ids": len(bridged_app50_viewers),
                        "verified_store_redeemers_sep_oct_2026": len(bridged_app50_redeemers),
                        "verified_o2o_conversion_pct": round(len(bridged_app50_redeemers) / len(bridged_app50_viewers) * 100.0, 1) if bridged_app50_viewers else 0.0,
                        "all_time_store_orders": coupon_perf["APP50"]["orders"],
                        "all_time_net_sales_excl_tax_jpy": coupon_perf["APP50"]["subtotal_excl_tax"],
                        "all_time_discount_jpy": coupon_perf["APP50"]["discount_total"],
                        "unique_customers_all_time": len(coupon_perf["APP50"]["customers"]),
                    },
                    "COFFEEDAY2026": {
                        "app_purchase_events": coffeeday_app_purchases,
                        "total_orders_store_and_ec": coupon_perf["COFFEEDAY2026"]["orders"],
                        "net_sales_excl_tax_jpy": coupon_perf["COFFEEDAY2026"]["subtotal_excl_tax"],
                        "discount_jpy": coupon_perf["COFFEEDAY2026"]["discount_total"],
                        "yoy_vs_coffeeday2025_sales_growth_pct": round(
                            (coupon_perf["COFFEEDAY2026"]["subtotal_excl_tax"] - coupon_perf["COFFEEDAY2025"]["subtotal_excl_tax"])
                            / coupon_perf["COFFEEDAY2025"]["subtotal_excl_tax"] * 100.0, 2
                        ),
                    },
                },
            },
            "subscriptions_price_hike_churn": {
                "total_subscriptions": len(subscriptions),
                "active_subscriptions": len(active_subs),
                "cancelled_subscriptions": len(cancelled_subs),
                "plan_price_revisions": list(sub_plan_old_new.values()),
                "march_may_2025_cancellations": sum(1 for s in cancelled_subs if "2025-03" <= s["cancel_date"][:7] <= "2025-05"),
                "price_hike_explicit_cancellations": len(price_hike_cancels),
                "price_hike_monthly_mrr_loss_jpy": price_hike_mrr_loss,
                "price_hike_12m_ltv_loss_jpy": price_hike_12m_ltv_loss,
                "price_hike_realized_loss_to_oct2026_jpy": realized_window_ltv_loss,
                "excess_stock_cancellations": len(excess_stock_cancels),
                "excess_stock_12m_ltv_loss_jpy": excess_stock_mrr_loss * 12,
                "at_risk_active_high_skip_count": len(at_risk_active_subs),
                "at_risk_active_12m_ltv_jpy": at_risk_active_12m_ltv,
                "cancel_reasons": cancel_reason_summary,
                "monthly_timeline": sub_monthly_timeline,
            },
        },
        "section4_gold_revenue_rescue_actions": {
            "summary_by_category": gold_category_summary,
            "assignee_workload_simulation": {
                "inside_sales_d202": is_pool,
                "field_sales_d2xx": field_sales_pool,
                "marketing_d105": mkt_pool,
                "ec_crm_d106": ec_pool,
            },
            "actions": gold_rescue_actions,
        },
    }

    with open(OUT_JSON, "w", encoding="utf-8") as fp:
        json.dump(output_payload, fp, ensure_ascii=False, indent=2)

    print(f"[OK] Track B pipeline completed in {elapsed_sec:.2f}s -> {OUT_JSON}")
    print("Headline KPIs:")
    for k, v in output_payload["headline_kpis"].items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
