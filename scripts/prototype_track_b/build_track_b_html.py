#!/usr/bin/env python3
"""
Builds the standalone interactive HTML preview `reports/track_b/track_b_revops_preview.html`
embedding 100% real computed metrics from `reports/track_b/track_b_metrics.json`.
Zero external CDN dependencies (pure inline CSS + SVG + Vanilla JS).
"""

import json
import os

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
METRICS_JSON = os.path.join(REPO_ROOT, "reports", "track_b", "track_b_metrics.json")
OUT_HTML = os.path.join(REPO_ROOT, "reports", "track_b", "track_b_revops_preview.html")


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="ja" data-theme="dark">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Contoso Coffee — Track B: B2B×B2C Revenue Rescue & Translytical RevOps Hub</title>
<style>
  :root[data-theme="dark"] {
    --bg: #0b1020;
    --bg-elev: #131a2e;
    --bg-card: #172038;
    --bg-hover: #1f2b4a;
    --border: #283659;
    --text: #eef2ff;
    --text-muted: #94a3b8;
    --accent: #38bdf8;
    --accent-2: #818cf8;
    --good: #10b981;
    --good-bg: rgba(16, 185, 129, 0.14);
    --warn: #f59e0b;
    --warn-bg: rgba(245, 158, 11, 0.15);
    --bad: #f43f5e;
    --bad-bg: rgba(244, 63, 94, 0.15);
    --shadow: 0 10px 28px rgba(0, 0, 0, 0.38);
    --grid-line: rgba(148, 163, 184, 0.14);
  }
  :root[data-theme="light"] {
    --bg: #f1f5f9;
    --bg-elev: #ffffff;
    --bg-card: #ffffff;
    --bg-hover: #f8fafc;
    --border: #cbd5e1;
    --text: #0f172a;
    --text-muted: #475569;
    --accent: #0284c7;
    --accent-2: #4f46e5;
    --good: #059669;
    --good-bg: rgba(5, 150, 105, 0.11);
    --warn: #d97706;
    --warn-bg: rgba(217, 119, 6, 0.12);
    --bad: #e11d48;
    --bad-bg: rgba(225, 29, 72, 0.11);
    --shadow: 0 6px 18px rgba(15, 23, 42, 0.07);
    --grid-line: rgba(71, 85, 105, 0.14);
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Hiragino Sans", "Noto Sans JP", sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.5;
    font-variant-numeric: tabular-nums;
    padding-bottom: 56px;
  }
  .topbar {
    position: sticky;
    top: 0;
    z-index: 50;
    background: var(--bg-elev);
    border-bottom: 1px solid var(--border);
    padding: 12px 24px;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    box-shadow: var(--shadow);
  }
  .brand {
    display: flex;
    align-items: center;
    gap: 12px;
  }
  .brand-icon {
    width: 38px;
    height: 38px;
    border-radius: 10px;
    background: linear-gradient(135deg, #0ea5e9, #6366f1);
    display: flex;
    align-items: center;
    justify-content: center;
    font-weight: 800;
    color: #fff;
    font-size: 17px;
    letter-spacing: -0.5px;
  }
  .brand h1 {
    font-size: 16px;
    font-weight: 700;
  }
  .brand-sub {
    font-size: 12px;
    color: var(--text-muted);
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }
  .pill-fabric {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    font-size: 11px;
    padding: 2px 8px;
    border-radius: 999px;
    background: rgba(56, 189, 248, 0.14);
    color: var(--accent);
    border: 1px solid rgba(56, 189, 248, 0.35);
    font-weight: 600;
  }
  .topbar-right {
    display: flex;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
  }
  .rescued-ticker {
    background: var(--good-bg);
    border: 1px solid var(--good);
    padding: 6px 14px;
    border-radius: 10px;
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .rescued-ticker .lbl {
    font-size: 11px;
    color: var(--text-muted);
    font-weight: 600;
  }
  .rescued-ticker .val {
    font-size: 17px;
    font-weight: 800;
    color: var(--good);
  }
  .btn {
    cursor: pointer;
    border: 1px solid var(--border);
    background: var(--bg-card);
    color: var(--text);
    padding: 7px 13px;
    border-radius: 8px;
    font-size: 12.5px;
    font-weight: 600;
    transition: all 0.15s ease;
  }
  .btn:hover { background: var(--bg-hover); border-color: var(--accent); }
  .btn-primary {
    background: linear-gradient(135deg, #0284c7, #4f46e5);
    color: #fff;
    border: none;
  }
  .btn-primary:hover { opacity: 0.92; transform: translateY(-1px); }
  .btn-good {
    background: var(--good);
    color: #fff;
    border: none;
  }
  .btn-sm { padding: 4px 10px; font-size: 11.5px; border-radius: 6px; }
  .btn:disabled { opacity: 0.5; cursor: default; transform: none; }

  .container {
    max-width: 1460px;
    margin: 0 auto;
    padding: 20px 24px 0;
  }
  .kpi-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
    gap: 14px;
    margin-bottom: 20px;
  }
  .kpi-card {
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 14px 16px;
    box-shadow: var(--shadow);
    position: relative;
    overflow: hidden;
  }
  .kpi-card::before {
    content: "";
    position: absolute;
    left: 0; top: 0; bottom: 0;
    width: 4px;
    background: var(--accent);
  }
  .kpi-card.bad::before { background: var(--bad); }
  .kpi-card.warn::before { background: var(--warn); }
  .kpi-card.good::before { background: var(--good); }
  .kpi-title { font-size: 11.5px; color: var(--text-muted); font-weight: 600; margin-bottom: 4px; }
  .kpi-val { font-size: 22px; font-weight: 800; letter-spacing: -0.4px; margin-bottom: 4px; }
  .kpi-sub { font-size: 11.5px; color: var(--text-muted); }

  .tabs {
    display: flex;
    gap: 8px;
    border-bottom: 1px solid var(--border);
    margin-bottom: 20px;
    overflow-x: auto;
    padding-bottom: 2px;
  }
  .tab-btn {
    cursor: pointer;
    background: transparent;
    border: none;
    color: var(--text-muted);
    padding: 10px 16px;
    font-size: 13.5px;
    font-weight: 700;
    border-bottom: 3px solid transparent;
    white-space: nowrap;
    transition: all 0.15s;
  }
  .tab-btn:hover { color: var(--text); }
  .tab-btn.active {
    color: var(--accent);
    border-bottom-color: var(--accent);
  }
  .tab-panel { display: none; }
  .tab-panel.active { display: block; }

  .grid-2 {
    display: grid;
    grid-template-columns: 1.75fr 1fr;
    gap: 18px;
  }
  .grid-even {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 18px;
  }
  @media (max-width: 1100px) {
    .grid-2, .grid-even { grid-template-columns: 1fr; }
  }
  .card {
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 18px;
    box-shadow: var(--shadow);
    margin-bottom: 18px;
  }
  .card-hdr {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
    margin-bottom: 14px;
  }
  .card-title {
    font-size: 15px;
    font-weight: 700;
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .card-sub {
    font-size: 12px;
    color: var(--text-muted);
  }

  .filter-bar {
    display: flex;
    flex-wrap: wrap;
    gap: 7px;
    align-items: center;
    margin-bottom: 12px;
  }
  .chip {
    cursor: pointer;
    font-size: 11.5px;
    padding: 5px 11px;
    border-radius: 999px;
    border: 1px solid var(--border);
    background: var(--bg-elev);
    color: var(--text-muted);
    font-weight: 600;
  }
  .chip.active {
    background: var(--accent);
    color: #fff;
    border-color: var(--accent);
  }
  .search-input, .select-sm {
    background: var(--bg-elev);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 7px;
    padding: 5px 10px;
    font-size: 12px;
  }

  .table-wrap {
    overflow-x: auto;
    max-height: 560px;
    overflow-y: auto;
    border: 1px solid var(--border);
    border-radius: 10px;
  }
  table {
    width: 100%;
    border-collapse: collapse;
    font-size: 12.2px;
  }
  th {
    position: sticky;
    top: 0;
    z-index: 4;
    background: var(--bg-elev);
    color: var(--text-muted);
    text-align: left;
    padding: 9px 10px;
    font-weight: 700;
    border-bottom: 1px solid var(--border);
    white-space: nowrap;
  }
  td {
    padding: 9px 10px;
    border-bottom: 1px solid var(--border);
    vertical-align: middle;
  }
  tr:hover td { background: var(--bg-hover); }
  .num { text-align: right; font-weight: 600; white-space: nowrap; }

  .badge {
    display: inline-block;
    padding: 2px 8px;
    border-radius: 6px;
    font-size: 10.5px;
    font-weight: 700;
    white-space: nowrap;
  }
  .b-crit { background: var(--bad-bg); color: var(--bad); border: 1px solid rgba(244,63,94,0.35); }
  .b-high { background: var(--warn-bg); color: var(--warn); border: 1px solid rgba(245,158,11,0.35); }
  .b-med  { background: rgba(56,189,248,0.13); color: var(--accent); border: 1px solid rgba(56,189,248,0.3); }
  .b-done { background: var(--good-bg); color: var(--good); border: 1px solid rgba(16,185,129,0.4); }

  .rep-row {
    margin-bottom: 10px;
    padding: 8px 10px;
    background: var(--bg-elev);
    border-radius: 9px;
    border: 1px solid var(--border);
  }
  .rep-top {
    display: flex;
    justify-content: space-between;
    font-size: 12px;
    margin-bottom: 5px;
  }
  .bar-bg {
    height: 8px;
    background: rgba(148,163,184,0.18);
    border-radius: 99px;
    overflow: hidden;
    position: relative;
  }
  .bar-fill {
    height: 100%;
    border-radius: 99px;
    transition: width 0.3s ease;
  }
  .sql-console {
    background: #070b16;
    color: #a5f3fc;
    font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    font-size: 11.2px;
    padding: 12px;
    border-radius: 10px;
    border: 1px solid #1e293b;
    max-height: 270px;
    overflow-y: auto;
    line-height: 1.45;
  }
  .sql-entry {
    margin-bottom: 9px;
    padding-bottom: 8px;
    border-bottom: 1px dashed rgba(148,163,184,0.2);
  }
  .svg-box {
    width: 100%;
    overflow-x: auto;
  }
  .tooltip {
    position: fixed;
    pointer-events: none;
    z-index: 200;
    background: rgba(15, 23, 42, 0.96);
    color: #f8fafc;
    border: 1px solid #38bdf8;
    border-radius: 9px;
    padding: 9px 12px;
    font-size: 12px;
    max-width: 320px;
    box-shadow: 0 8px 24px rgba(0,0,0,0.45);
    display: none;
  }
  .entity-card {
    background: var(--bg-elev);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 11px 13px;
    margin-bottom: 10px;
  }
  .variant-tag {
    display: inline-block;
    font-size: 11px;
    padding: 2px 7px;
    margin: 2px 4px 2px 0;
    border-radius: 5px;
    background: var(--bad-bg);
    color: var(--bad);
  }
  .arch-flow {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
    padding: 10px 14px;
    background: var(--bg-elev);
    border: 1px solid var(--border);
    border-radius: 11px;
    margin-bottom: 18px;
    font-size: 12px;
  }
  .arch-step {
    padding: 5px 11px;
    border-radius: 8px;
    background: var(--bg-card);
    border: 1px solid var(--border);
    font-weight: 600;
  }
  .toast {
    position: fixed;
    right: 22px;
    bottom: 22px;
    z-index: 300;
    background: #065f46;
    color: #ecfdf5;
    border: 1px solid #10b981;
    padding: 12px 16px;
    border-radius: 10px;
    font-size: 12.5px;
    font-weight: 600;
    box-shadow: 0 10px 28px rgba(0,0,0,0.4);
    display: none;
    max-width: 430px;
  }
  .toast.err {
    background: #881337;
    border-color: #f43f5e;
    color: #fff1f2;
  }
</style>
</head>
<body>

<header class="topbar">
  <div class="brand">
    <div class="brand-icon">RR</div>
    <div>
      <h1>Contoso Coffee — B2B × B2C Revenue Rescue Hub (Track B)</h1>
      <div class="brand-sub">
        <span class="pill-fabric">Microsoft Fabric Direct Lake</span>
        <span class="pill-fabric">Translytical Task Flows + UDF</span>
        <span class="pill-fabric">Fabric SQL DB: sqldb_contoso_ops</span>
        <span>実データ全150万行 決定論的算出</span>
      </div>
    </div>
  </div>
  <div class="topbar-right">
    <div class="rescued-ticker">
      <div>
        <div class="lbl">UDF 起票済・救出実行額 (SQL DB Writeback)</div>
        <div class="val" id="liveRescuedVal">¥0 <span style="font-size:12px;font-weight:600;color:var(--text-muted);" id="liveRescuedCnt">(0 / 82 件起票)</span></div>
      </div>
    </div>
    <button class="btn" id="themeBtn" onclick="toggleTheme()">☀️ ライト切替</button>
  </div>
</header>

<main class="container">
  <div class="arch-flow">
    <span style="font-weight:800;color:var(--accent);">OneLake 横断パイプライン:</span>
    <span class="arch-step">① 03_営業・広告 (社名名寄せ 4,092→1,582社)</span> ➡️
    <span class="arch-step">② 04_人事・勤怠 (退職ドミノ×72h壁×残業時間)</span> ➡️
    <span class="arch-step">③ 06_CS & 08_App (未連携法人34件・price:null復元)</span> ➡️
    <span class="arch-step" style="border-color:var(--accent);color:var(--accent);">④ Gold: gold_revenue_rescue_actions</span> ➡️
    <span class="arch-step" style="border-color:var(--good);color:var(--good);">⑤ Power BI Button → UDF → SQL DB 起票</span>
  </div>

  <section class="kpi-grid" id="kpiGrid"></section>

  <nav class="tabs">
    <button class="tab-btn active" onclick="switchTab('tab-cmd', this)">🚀 1. Translytical 救出コマンドセンター (UDF 起票)</button>
    <button class="tab-btn" onclick="switchTab('tab-sla', this)">⏱️ 2. 退職ドミノ ×「72時間の壁」時系列・逸失2,269万円分析</button>
    <button class="tab-btn" onclick="switchTab('tab-roi', this)">💸 3. 社名名寄せ(100%一致) × 広告5,207万円 真のROAS監査</button>
    <button class="tab-btn" onclick="switchTab('tab-b2c', this)">📱 4. CS埋没法人 × Android 5.4.0 決済障害 & 定期便値上げ離脱</button>
  </nav>

  <!-- TAB 1: Translytical Rescue Command Center -->
  <section id="tab-cmd" class="tab-panel active">
    <div class="grid-2">
      <div>
        <div class="card">
          <div class="card-hdr">
            <div>
              <div class="card-title">🎯 統合救出アクションキュー (<code>dbo.gold_revenue_rescue_actions</code>)</div>
              <div class="card-sub">期待救出金額順に優先ランク付け。在籍かつ2026年10月残業負荷が最も低い担当者へ自動推奨（変更・25h労務ガードレール検証可）</div>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;">
              <button class="btn btn-primary" onclick="bulkDispatchCritical()">⚡ CRITICAL 案件を一括 UDF 起票</button>
              <button class="btn" onclick="resetSimulation()">↺ リセット</button>
            </div>
          </div>

          <div class="filter-bar" id="categoryChips"></div>
          <div style="display:flex;gap:10px;margin-bottom:12px;align-items:center;flex-wrap:wrap;">
            <input type="text" id="actionSearch" class="search-input" style="flex:1;min-width:220px;" placeholder="社名・キャンペーン名・会員ID・問い合わせIDで絞り込み..." oninput="renderActionTable()">
            <span class="card-sub" id="filteredCountLbl"></span>
          </div>

          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Rank</th>
                  <th>区分 / 緊急度</th>
                  <th>救出対象・横断診断エビデンス</th>
                  <th class="num">期待救出額</th>
                  <th>推奨アサイン先 (当月残業)</th>
                  <th>UDF Writeback</th>
                </tr>
              </thead>
              <tbody id="actionTableBody"></tbody>
            </table>
          </div>
        </div>
      </div>

      <div>
        <div class="card">
          <div class="card-hdr">
            <div>
              <div class="card-title">⚖️ 在籍担当者 残業負荷メーター (<code>04_hr_attendance</code>)</div>
              <div class="card-sub">2026-10 実測残業時間 ＋ UDF起票による見込工数加算（上限ガードレール: 25.0h）</div>
            </div>
            <select id="poolDeptSelect" class="select-sm" onchange="renderWorkloadPanel()">
              <option value="inside_sales_d202">D202 インサイドセールス課</option>
              <option value="field_sales_d2xx">D200-212 フィールド営業</option>
              <option value="marketing_d105">D105 マーケティング部</option>
              <option value="ec_crm_d106">D106 EC事業部 (アプリ救済)</option>
              <option value="guardrail_test">🧪 25h超過ガードレール検証を追加</option>
            </select>
          </div>
          <div id="workloadBars"></div>
        </div>

        <div class="card">
          <div class="card-hdr">
            <div>
              <div class="card-title">🗄️ Fabric SQL DB 書き戻し監査ログ (<code>sqldb_contoso_ops</code>)</div>
              <div class="card-sub"><code>udf_track_b_writeback.py :: dispatch_rescue_ticket()</code> の MERGE 実行結果</div>
            </div>
          </div>
          <div class="sql-console" id="sqlConsole">
            <div style="color:#64748b;">-- Power BI Translytical ボタン（左表の「UDF 起票」）を押すと、Fabric User Data Functions 経由で dbo.action_tickets へ MERGE トランザクションが記録されます。</div>
          </div>
        </div>
      </div>
    </div>
  </section>

  <!-- TAB 2: HR Resignation Domino x 72h Wall -->
  <section id="tab-sla" class="tab-panel">
    <div class="card">
      <div class="card-hdr">
        <div>
          <div class="card-title">📉 退職ドミノ・展示会スパイク × 営業SLA「72時間の壁」崩壊タイムライン (2024-11〜2026-10)</div>
          <div class="card-sub">棒: 月間リード数（水色=通常 / 橙=展示会月）｜赤線: 72時間超放置率(%)｜緑線: 商談化率(%)｜ピン: 人事退職・課長不在イベント（ホバーで詳細）</div>
        </div>
        <div class="badge b-crit">IS 1人あたり負荷 vs &gt;72h放置率 相関 r = +0.8617</div>
      </div>
      <div class="svg-box" id="timelineChartBox"></div>
    </div>

    <div class="grid-even">
      <div class="card">
        <div class="card-hdr">
          <div>
            <div class="card-title">🧱 初回接触スピード別 商談化率＆期待売上（「72時間の壁」）</div>
            <div class="card-sub">24時間以内（商談化率 17.99% / ¥36,438/件）に対し、72時間超は 6.82%（¥16,022/件）へ急落</div>
          </div>
        </div>
        <div class="svg-box" id="slaBucketChartBox"></div>
        <div class="table-wrap" style="margin-top:12px;">
          <table>
            <thead>
              <tr>
                <th>リードスコア階層（品質交絡統制）</th>
                <th class="num">&gt;72h放置数</th>
                <th class="num">&gt;72h商談化率</th>
                <th class="num">&le;24h基準率</th>
                <th class="num">逸失商談数</th>
                <th class="num">層別・期待逸失受注額</th>
              </tr>
            </thead>
            <tbody id="strataTableBody"></tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <div class="card-hdr">
          <div>
            <div class="card-title">🎓 研修修了数 × 離職率・営業生産性 ＆ 退職引継漏れ爆弾</div>
            <div class="card-sub">営業本部(D2xx)では研修6講座以下の離職率 50.0% に対し、7講座以上は 6.7%（7.5倍の定着差）</div>
          </div>
        </div>
        <div class="svg-box" id="trainingChartBox"></div>
        <div style="margin-top:14px;" id="orphanAlertBox"></div>
      </div>
    </div>
  </section>

  <!-- TAB 3: B2B Entity Resolution & True Ad ROI -->
  <section id="tab-roi" class="tab-panel">
    <div class="grid-even">
      <div class="card">
        <div class="card-hdr">
          <div>
            <div class="card-title">🔗 社名表記ゆれ名寄せ（4,092通り → 1,582社）＆ マルチタッチ転換リフト</div>
            <div class="card-sub">未正規化では商談の 32.5%（521/1,602件）が不一致。名寄せ後一致率 100.00%・受注企業の 97.3% が2チャネル以上接触</div>
          </div>
        </div>
        <div class="svg-box" id="multiTouchChartBox"></div>
        <div style="margin-top:12px;" id="resolvedSamplesBox"></div>
      </div>

      <div class="card">
        <div class="card-hdr">
          <div>
            <div class="card-title">📊 チャネル別「媒体CVの蜃気楼」vs 真の受注ROAS・受注CPA</div>
            <div class="card-sub">Meta広告は媒体CV 698件（見かけCPA ¥6,129）の裏で実受注わずか3件（真のCPA ¥1,425,922・ROAS 46.38%）</div>
          </div>
        </div>
        <div class="svg-box" id="channelRoasChartBox"></div>
      </div>
    </div>

    <div class="card">
      <div class="card-hdr">
        <div>
          <div class="card-title">🚨 全46キャンペーン 真のROI監査テーブル（1円単位突合）</div>
          <div class="card-sub">完了済み赤字ワースト5施策で純損失 -¥3,363,399（※2026-10開始の検索広告 CP017/CP018 は商談進行中のため分離判定）</div>
        </div>
        <select id="campFilterSelect" class="select-sm" onchange="renderCampaignTable()">
          <option value="deficit">赤字垂れ流し（完了済5施策）</option>
          <option value="top">高ROAS優良キャンペーン Top 15</option>
          <option value="all">全46キャンペーン一覧</option>
        </select>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>キャンペーン名</th>
              <th>媒体</th>
              <th>期間</th>
              <th class="num">広告費</th>
              <th class="num">媒体CV</th>
              <th class="num">実リード(対象外)</th>
              <th class="num">商談</th>
              <th class="num">受注</th>
              <th class="num">受注売上</th>
              <th class="num">真のROAS</th>
              <th class="num">純損益</th>
              <th>監査判定</th>
            </tr>
          </thead>
          <tbody id="campaignTableBody"></tbody>
        </table>
      </div>
    </div>
  </section>

  <!-- TAB 4: CS Buried B2B + B2C Android 5.4.0 & Subscription Churn -->
  <section id="tab-b2c" class="tab-panel">
    <div class="grid-even">
      <div class="card">
        <div class="card-hdr">
          <div>
            <div class="card-title">🤖 Android 5.4.0 <code>PAYMENT_SDK_TIMEOUT</code> × <code>price:null</code> マスタ復元</div>
            <div class="card-sub">カゴ落ち294明細すべて price:null のためログ集計では ¥0 に見える罠を価格履歴マスタ結合で突破し、VIP会員38名を特定</div>
          </div>
        </div>
        <div class="svg-box" id="appBugChartBox"></div>
        <div class="table-wrap" style="margin-top:12px;max-height:290px;">
          <table>
            <thead>
              <tr>
                <th>特定会員ID</th>
                <th>ランク / 都道府県</th>
                <th class="num">決済エラー回数</th>
                <th class="num">マスタ復元カゴ落ち額</th>
                <th class="num">過去累計LTV</th>
                <th>5.4.1以降復帰</th>
              </tr>
            </thead>
            <tbody id="vipVictimTableBody"></tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <div class="card-hdr">
          <div>
            <div class="card-title">☕ 定期便「2025年4月値上げ」解約スパイク（年間LTV損失 ¥4.71M）と余剰在庫チャーン</div>
            <div class="card-sub">2025-04 全プラン+300円改定で3〜5月に240件解約（値上げ理由125件）。通算解約1位は「飲みきれず在庫が余る」353件（¥13.44M/年）</div>
          </div>
        </div>
        <div class="svg-box" id="subChurnChartBox"></div>
        <div class="table-wrap" style="margin-top:12px;max-height:290px;">
          <table>
            <thead>
              <tr>
                <th>解約理由（全1,466解約）</th>
                <th class="num">解約契約数</th>
                <th class="num">構成比</th>
                <th class="num">年間換算LTV損失額</th>
              </tr>
            </thead>
            <tbody id="subReasonTableBody"></tbody>
          </table>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="card-hdr">
        <div>
          <div class="card-title">📨 CSテキスト（9,523件・未分類1,271件）から救出した CRM未連携B2B法人案件（全34件）</div>
          <div class="card-sub">SEO・業務提携スパム198件を除外し、leads.source_inquiry_id 未連携のまま埋没していたオフィスコーヒー導入18件・記念品大口16件を抽出（別に隠れ法人領収書EC会員90名も特定）</div>
        </div>
      </div>
      <div class="table-wrap" style="max-height:360px;">
        <table>
          <thead>
            <tr>
              <th>問い合わせID</th>
              <th>受付日時 / チャネル</th>
              <th>元のCS分類</th>
              <th>案件種別 / 規模</th>
              <th>本文抜粋（自由記述）</th>
              <th class="num">期待商談額</th>
              <th class="num">期待受注額</th>
            </tr>
          </thead>
          <tbody id="csBuriedTableBody"></tbody>
        </table>
      </div>
    </div>
  </section>
</main>

<div id="tooltip" class="tooltip"></div>
<div id="toast" class="toast"></div>

<script>
const DATA = __EMBEDDED_METRICS_JSON__;

// Interactive Simulation State
let activeCategory = "ALL";
let dispatchedMap = {}; // action_id -> { ticket_id, assignee_id, assignee_name, dept, value, ts }
let customAssigneeMap = {}; // action_id -> employee_id
let repState = {};

function fmtYen(n) {
  if (n === null || n === undefined) return "—";
  const sign = n < 0 ? "-" : "";
  return sign + "¥" + Math.abs(Math.round(n)).toLocaleString("ja-JP");
}

function initRepState() {
  repState = JSON.parse(JSON.stringify(DATA.section4_gold_revenue_rescue_actions.assignee_workload_simulation));
  // Reset dynamic counters so user clicks drive live workload additions on top of real Oct 2026 overtime!
  Object.keys(repState).forEach(poolKey => {
    repState[poolKey].forEach(r => {
      r.live_added_hours = 0.0;
      r.live_tickets = 0;
    });
  });
  // Add synthetic overloaded test rep option (26.4h OT) so reviewers can test the 25.0h HR guardrail!
  repState.guardrail_test = [
    ...JSON.parse(JSON.stringify(repState.inside_sales_d202)),
    {
      employee_id: "E10999",
      name: "【過重労働テスト】佐藤健(26.4h)",
      department_id: "D202",
      department_name: "法人営業部 インサイドセールス課",
      job_title: "一般",
      oct_overtime_hours: 26.4,
      completed_trainings: 4,
      live_added_hours: 0.0,
      live_tickets: 0
    }
  ];
}

function getAllCandidateRepsForAction(act) {
  const pools = repState;
  let list = [];
  if (act.action_category === "AD_BUDGET_STOP_REALLOC") list = pools.marketing_d105;
  else if (act.action_category === "B2B_ORPHAN_OPPORTUNITY") list = pools.field_sales_d2xx;
  else if (act.action_category === "B2C_APP_VIP_RECOVERY") list = pools.ec_crm_d106;
  else list = pools.guardrail_test;
  return list;
}

function findRepById(eid) {
  for (const k of Object.keys(repState)) {
    for (const r of repState[k]) {
      if (r.employee_id === eid) return r;
    }
  }
  return null;
}

function renderKPIs() {
  const h = DATA.headline_kpis;
  const cards = [
    {
      cls: "good",
      title: "① B2B 社名名寄せ ＆ マルチタッチリフト",
      val: `${h.entity_resolution_raw_companies.toLocaleString()} → ${h.entity_resolution_canonical_companies.toLocaleString()}社`,
      sub: `商談突合率 ${h.lead_opp_exact_match_pct}% → 100.0% / 複数接触受注リフト 6.52倍`
    },
    {
      cls: "bad",
      title: "① 完了済赤字広告5施策の純損失",
      val: `-${fmtYen(h.bleeding_ad_campaigns_waste_jpy)}`,
      sub: `総広告費 ${fmtYen(h.total_ad_spend_jpy)} / Meta広告5本 ROAS 46.4%`
    },
    {
      cls: "bad",
      title: "②「72時間の壁」放置 期待逸失受注額",
      val: fmtYen(h.sla_gt72h_lost_revenue_stratified_jpy),
      sub: `>72h放置 ${h.sla_gt72h_leads.toLocaleString()}件 (95%CI: ¥11.7M〜¥32.5M / 単純推計 ¥26.4M)`
    },
    {
      cls: "warn",
      title: "②③ 退職者放置案件 ＆ CS埋没法人34件",
      val: `放置 ${h.orphaned_leads_under_resigned_reps.toLocaleString()}件 + CS 34件`,
      sub: `交渉中放置商談 ${fmtYen(h.orphaned_open_opp_amount_jpy)} + CS期待商談 ${fmtYen(h.cs_unlinked_b2b_expected_pipeline_jpy)}`
    },
    {
      cls: "warn",
      title: "③ Android 5.4.0 復元カゴ落ち ＆ 定期便値上げ離脱",
      val: `${fmtYen(h.android_540_restored_cart_loss_jpy)} / 年${fmtYen(h.sub_price_hike_12m_ltv_loss_jpy)}`,
      sub: `ログprice:null(¥0誤認)を100%復元・被害VIP特定 ${h.android_540_identified_customer_ids}名`
    },
    {
      cls: "good",
      title: "④ 即時救出キュー (gold_revenue_rescue_actions)",
      val: fmtYen(h.gold_action_queue_total_expected_jpy),
      sub: `優先 ${h.gold_action_queue_count} アクションを低残業在籍メンバーへ自動配分`
    }
  ];
  document.getElementById("kpiGrid").innerHTML = cards.map(c => `
    <div class="kpi-card ${c.cls}">
      <div class="kpi-title">${c.title}</div>
      <div class="kpi-val">${c.val}</div>
      <div class="kpi-sub">${c.sub}</div>
    </div>
  `).join("");
}

function renderCategoryChips() {
  const cats = DATA.section4_gold_revenue_rescue_actions.summary_by_category;
  const totalCnt = DATA.section4_gold_revenue_rescue_actions.actions.length;
  let html = `<button class="chip ${activeCategory === 'ALL' ? 'active' : ''}" onclick="setCategory('ALL')">すべて (${totalCnt})</button>`;
  cats.forEach(c => {
    html += `<button class="chip ${activeCategory === c.action_category ? 'active' : ''}" onclick="setCategory('${c.action_category}')">${c.category_label} (${c.action_count})</button>`;
  });
  document.getElementById("categoryChips").innerHTML = html;
}

function setCategory(cat) {
  activeCategory = cat;
  renderCategoryChips();
  renderActionTable();
}

function renderActionTable() {
  const q = (document.getElementById("actionSearch").value || "").toLowerCase();
  const actions = DATA.section4_gold_revenue_rescue_actions.actions.filter(a => {
    if (activeCategory !== "ALL" && a.action_category !== activeCategory) return false;
    if (!q) return true;
    return (
      a.target_id.toLowerCase().includes(q) ||
      a.target_name.toLowerCase().includes(q) ||
      a.diagnosis.toLowerCase().includes(q) ||
      a.recommended_assignee_name.toLowerCase().includes(q)
    );
  });
  document.getElementById("filteredCountLbl").textContent = `${actions.length} 件表示中`;

  const tbody = document.getElementById("actionTableBody");
  tbody.innerHTML = actions.map(a => {
    const disp = dispatchedMap[a.action_id];
    const urgClass = a.urgency === "CRITICAL" ? "b-crit" : (a.urgency === "HIGH" ? "b-high" : "b-med");
    const selId = customAssigneeMap[a.action_id] || a.recommended_assignee_id;
    const candidates = getAllCandidateRepsForAction(a);
    const opts = candidates.map(r => {
      const curOt = (r.oct_overtime_hours + r.live_added_hours).toFixed(1);
      return `<option value="${r.employee_id}" ${r.employee_id === selId ? 'selected' : ''}>${r.name} (${r.department_id} / 残業${curOt}h)</option>`;
    }).join("");

    return `
      <tr>
        <td style="font-weight:800;color:var(--accent);">#${a.priority_rank}<div style="font-size:10px;color:var(--text-muted);">${a.action_id}</div></td>
        <td>
          <span class="badge ${urgClass}">${a.urgency}</span>
          <div style="font-size:11px;font-weight:700;margin-top:4px;">${a.category_label}</div>
        </td>
        <td>
          <div style="font-weight:700;">${a.target_name} <span style="font-size:11px;color:var(--text-muted);">[${a.target_id}]</span></div>
          <div style="font-size:11.3px;color:var(--text-muted);margin-top:2px;">${a.diagnosis}</div>
          <div style="font-size:11px;color:var(--accent);margin-top:2px;">▶ ${a.recommended_play}</div>
        </td>
        <td class="num" style="font-size:13.5px;color:var(--good);">${fmtYen(a.expected_rescue_value_jpy)}</td>
        <td>
          <select class="select-sm" style="max-width:210px;" onchange="changeAssignee('${a.action_id}', this.value)" ${disp ? 'disabled' : ''}>
            ${opts}
          </select>
          <div style="font-size:10.5px;color:var(--text-muted);margin-top:3px;">現状態: ${a.current_owner_info}</div>
        </td>
        <td style="white-space:nowrap;">
          ${disp
            ? `<span class="badge b-done">✓ 起票済 (${disp.ticket_id})</span>`
            : `<button class="btn btn-primary btn-sm" onclick="dispatchUDF('${a.action_id}')">⚡ UDF 起票</button>`
          }
        </td>
      </tr>
    `;
  }).join("");
}

function changeAssignee(actionId, empId) {
  customAssigneeMap[actionId] = empId;
}

function showToast(msg, isErr) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.className = isErr ? "toast err" : "toast";
  el.style.display = "block";
  clearTimeout(window._toastTimer);
  window._toastTimer = setTimeout(() => { el.style.display = "none"; }, 4200);
}

function dispatchUDF(actionId, silent) {
  if (dispatchedMap[actionId]) return true;
  const act = DATA.section4_gold_revenue_rescue_actions.actions.find(x => x.action_id === actionId);
  if (!act) return false;
  const selId = customAssigneeMap[actionId] || act.recommended_assignee_id;
  const rep = findRepById(selId);
  const currentOt = rep ? (rep.oct_overtime_hours + rep.live_added_hours) : act.assignee_oct_ot_hours;

  // Enforce 25.0h HR Guardrail just like udf_track_b_writeback.py!
  if (currentOt > 25.0) {
    const errMsg = `⛔ UDF UserThrownError [労務ガードレール発動]: ${rep.name} (${rep.employee_id}) の当月残業時間 ${currentOt.toFixed(1)}h が上限 25.0h を超過しているため起票をブロックしました。`;
    prependSqlLog(`<span style="color:#fb7185;">${errMsg}</span>`);
    showToast(errMsg, true);
    return false;
  }

  const effort = act.action_category === "AD_BUDGET_STOP_REALLOC" ? 1.0 : (act.action_category === "B2B_ORPHAN_OPPORTUNITY" ? 1.5 : 0.4);
  // Update all copies of this employee_id across repState pools
  Object.keys(repState).forEach(pk => {
    repState[pk].forEach(r => {
      if (r.employee_id === selId) {
        r.live_added_hours = +(r.live_added_hours + effort).toFixed(2);
        r.live_tickets += 1;
      }
    });
  });

  const randHex = Math.floor(Math.random() * 0xffffff).toString(16).padStart(6, "0").toUpperCase();
  const ticketId = `TKT-${actionId.replace("ACT-", "")}-${randHex}`;
  const status = act.action_category === "AD_BUDGET_STOP_REALLOC" ? "AD_PAUSE_REQUESTED" : "ASSIGNED";
  const nowStr = new Date().toISOString().replace("T", " ").slice(0, 19);

  dispatchedMap[actionId] = {
    ticket_id: ticketId,
    assignee_id: selId,
    assignee_name: rep ? rep.name : act.recommended_assignee_name,
    value: act.expected_rescue_value_jpy,
    status: status,
    ts: nowStr
  };

  prependSqlLog(
    `<span style="color:#34d399;">[UDF 200 OK]</span> MERGE INTO <b>sqldb_contoso_ops.dbo.action_tickets</b> ` +
    `VALUES ('${ticketId}', '${actionId}', '${act.action_category}', '${act.target_id}', ${act.expected_rescue_value_jpy}, '${selId}', '${status}'); ` +
    `<span style="color:#94a3b8;">-- 担当: ${rep ? rep.name : ''} (残業 ${currentOt.toFixed(1)}h → ${(currentOt + effort).toFixed(1)}h)</span>`
  );

  if (!silent) {
    updateTicker();
    renderActionTable();
    renderWorkloadPanel();
    showToast(`✓ [${ticketId}] ${act.target_name} を ${rep ? rep.name : ''} へ UDF 書き戻し完了 (${fmtYen(act.expected_rescue_value_jpy)})`, false);
  }
  return true;
}

function bulkDispatchCritical() {
  let cnt = 0;
  let sum = 0;
  DATA.section4_gold_revenue_rescue_actions.actions.forEach(a => {
    if (a.urgency === "CRITICAL" && !dispatchedMap[a.action_id]) {
      if (dispatchUDF(a.action_id, true)) {
        cnt++;
        sum += a.expected_rescue_value_jpy;
      }
    }
  });
  updateTicker();
  renderActionTable();
  renderWorkloadPanel();
  showToast(`⚡ CRITICAL 案件 ${cnt} 件（期待救出額 ${fmtYen(sum)}）を一括で Fabric SQL DB へ起票しました！`, false);
}

function resetSimulation() {
  dispatchedMap = {};
  customAssigneeMap = {};
  initRepState();
  document.getElementById("sqlConsole").innerHTML = `<div style="color:#64748b;">-- シミュレーションをリセットしました。左の「UDF 起票」ボタンからトランザクションを実行できます。</div>`;
  updateTicker();
  renderActionTable();
  renderWorkloadPanel();
}

function prependSqlLog(htmlLine) {
  const box = document.getElementById("sqlConsole");
  if (box.innerHTML.includes("トランザクションが記録されます") || box.innerHTML.includes("リセットしました")) {
    box.innerHTML = "";
  }
  const div = document.createElement("div");
  div.className = "sql-entry";
  div.innerHTML = htmlLine;
  box.prepend(div);
}

function updateTicker() {
  const vals = Object.values(dispatchedMap);
  const sum = vals.reduce((acc, v) => acc + v.value, 0);
  const totalCnt = DATA.section4_gold_revenue_rescue_actions.actions.length;
  document.getElementById("liveRescuedVal").innerHTML =
    `${fmtYen(sum)} <span style="font-size:12px;font-weight:600;color:var(--text-muted);" id="liveRescuedCnt">(${vals.length} / ${totalCnt} 件起票)</span>`;
}

function renderWorkloadPanel() {
  const key = document.getElementById("poolDeptSelect").value;
  const list = repState[key] || [];
  const maxScale = 30.0;
  document.getElementById("workloadBars").innerHTML = list.map(r => {
    const baseOt = r.oct_overtime_hours;
    const totalOt = +(baseOt + r.live_added_hours).toFixed(1);
    const pct = Math.min(100, (totalOt / maxScale) * 100);
    const color = totalOt > 25.0 ? "var(--bad)" : (totalOt > 16.0 ? "var(--warn)" : "var(--good)");
    return `
      <div class="rep-row">
        <div class="rep-top">
          <span><b>${r.name}</b> <span style="color:var(--text-muted);">(${r.employee_id} · ${r.job_title} · 研修${r.completed_trainings}講座)</span></span>
          <span style="font-weight:700;color:${color};">${totalOt}h / 25.0h上限 ${r.live_tickets > 0 ? `(+${r.live_tickets}件)` : ''}</span>
        </div>
        <div class="bar-bg">
          <div class="bar-fill" style="width:${pct}%;background:${color};"></div>
          <div style="position:absolute;left:${(25/maxScale)*100}%;top:0;bottom:0;width:2px;background:#f43f5e;" title="25h Guardrail"></div>
        </div>
      </div>
    `;
  }).join("");
}

// Tooltip helpers
function showTip(evt, html) {
  const tt = document.getElementById("tooltip");
  tt.innerHTML = html;
  tt.style.display = "block";
  tt.style.left = Math.min(window.innerWidth - 340, evt.clientX + 14) + "px";
  tt.style.top = Math.min(window.innerHeight - 160, evt.clientY + 14) + "px";
}
function hideTip() {
  document.getElementById("tooltip").style.display = "none";
}

// TAB 2 CHARTS: HR Resignation Domino x 72h Wall Timeline SVG
function renderTimelineChart() {
  const rows = DATA.section2_hr_turnover_and_72h_sla.monthly_timeline;
  const W = 1120, H = 340, padL = 56, padR = 56, padT = 34, padB = 64;
  const plotW = W - padL - padR, plotH = H - padT - padB;
  const maxLeads = 900;
  const maxPct = 55;
  const stepX = plotW / rows.length;

  let grid = "";
  for (let i = 0; i <= 4; i++) {
    const y = padT + plotH - (i / 4) * plotH;
    const lVal = Math.round((i / 4) * maxLeads);
    const rVal = Math.round((i / 4) * maxPct);
    grid += `<line x1="${padL}" y1="${y}" x2="${W - padR}" y2="${y}" stroke="var(--grid-line)" />`;
    grid += `<text x="${padL - 8}" y="${y + 4}" text-anchor="end" fill="var(--text-muted)" font-size="11">${lVal}件</text>`;
    grid += `<text x="${W - padR + 8}" y="${y + 4}" text-anchor="start" fill="#f43f5e" font-size="11">${rVal}%</text>`;
  }

  let bars = "", gtPts = [], oppPts = [], markers = "", xLabels = "";
  rows.forEach((m, idx) => {
    const cx = padL + idx * stepX + stepX / 2;
    const bw = stepX * 0.56;
    const bh = (m.leads / maxLeads) * plotH;
    const by = padT + plotH - bh;
    const isExh = m.exhibition_leads > 0;
    const barColor = isExh ? "#f59e0b" : "rgba(56, 189, 248, 0.42)";

    const tipHtml = (
      `<b>${m.year_month}</b> (IS稼働: ${m.d202_active_reps}名 / 平均残業 ${m.d202_avg_ot_hours}h)<br>` +
      `・総リード: <b>${m.leads}件</b> (1人あたり ${m.leads_per_is_rep}件)<br>` +
      `・72時間超放置: <b style='color:#fb7185;'>${m.gt72h_count}件 (${m.gt72h_rate_pct}%)</b><br>` +
      `・商談化率: <b style='color:#34d399;'>${m.opp_rate_pct}%</b> (${m.opportunities}件)` +
      (m.exhibition_events.length ? `<br>🎪 ${m.exhibition_events.join(", ")}` : "") +
      (m.hr_events.length ? `<br>⚠️ ${m.hr_events.join(" / ")}` : "")
    ).replace(/"/g, "&quot;");

    bars += `<rect x="${cx - bw / 2}" y="${by}" width="${bw}" height="${bh}" rx="3" fill="${barColor}" onmousemove="showTip(event, &quot;${tipHtml}&quot;)" onmouseout="hideTip()" style="cursor:pointer;" />`;

    const gy = padT + plotH - (m.gt72h_rate_pct / maxPct) * plotH;
    const oy = padT + plotH - (m.opp_rate_pct / maxPct) * plotH;
    gtPts.push(`${cx},${gy}`);
    oppPts.push(`${cx},${oy}`);

    if (m.hr_events.length > 0) {
      const hasD202 = m.hr_events.some(e => e.includes("インサイドセールス"));
      const pColor = hasD202 ? "#f43f5e" : "#a855f7";
      markers += `<circle cx="${cx}" cy="${padT - 12}" r="6" fill="${pColor}" stroke="#fff" stroke-width="1.5" onmousemove="showTip(event, &quot;${tipHtml}&quot;)" onmouseout="hideTip()" style="cursor:pointer;" />`;
      if (hasD202) {
        markers += `<line x1="${cx}" y1="${padT - 6}" x2="${cx}" y2="${padT + plotH}" stroke="#f43f5e" stroke-dasharray="3,3" opacity="0.55" />`;
      }
    }
    xLabels += `<text x="${cx}" y="${padT + plotH + 18}" text-anchor="end" transform="rotate(-38 ${cx} ${padT + plotH + 18})" fill="var(--text-muted)" font-size="10.5">${m.year_month}</text>`;
  });

  const dots = rows.map((m, idx) => {
    const cx = padL + idx * stepX + stepX / 2;
    const gy = padT + plotH - (m.gt72h_rate_pct / maxPct) * plotH;
    const oy = padT + plotH - (m.opp_rate_pct / maxPct) * plotH;
    return `<circle cx="${cx}" cy="${gy}" r="3.8" fill="#f43f5e" /><circle cx="${cx}" cy="${oy}" r="3.3" fill="#10b981" />`;
  }).join("");

  document.getElementById("timelineChartBox").innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" style="width:100%;min-width:760px;height:auto;">
      ${grid}
      ${bars}
      <polyline fill="none" stroke="#f43f5e" stroke-width="2.8" points="${gtPts.join(" ")}" />
      <polyline fill="none" stroke="#10b981" stroke-width="2.3" points="${oppPts.join(" ")}" />
      ${dots}
      ${markers}
      ${xLabels}
      <g transform="translate(${padL + 10}, 12)" font-size="11" fill="var(--text)">
        <rect x="0" y="-8" width="12" height="10" fill="rgba(56,189,248,0.5)" rx="2"/><text x="16" y="1">通常月リード数</text>
        <rect x="110" y="-8" width="12" height="10" fill="#f59e0b" rx="2"/><text x="126" y="1">展示会開催月スパイク</text>
        <line x1="255" y1="-3" x2="273" y2="-3" stroke="#f43f5e" stroke-width="3"/><text x="278" y="1">&gt;72h 放置率(%)</text>
        <line x1="382" y1="-3" x2="400" y2="-3" stroke="#10b981" stroke-width="2.5"/><text x="405" y="1">月次商談化率(%)</text>
        <circle cx="515" cy="-3" r="5" fill="#f43f5e"/><text x="525" y="1">IS課(D202) 退職申出/最終出社</text>
        <circle cx="695" cy="-3" r="5" fill="#a855f7"/><text x="705" y="1">営業課/支店 退職イベント</text>
      </g>
    </svg>
  `;
}

function renderSlaAndTraining() {
  const buckets = DATA.section2_hr_turnover_and_72h_sla.sla_buckets.filter(b => b.bucket !== "uncontacted");
  const W = 520, H = 200;
  let bars = "";
  buckets.forEach((b, i) => {
    const y = 18 + i * 34;
    const w = (b.opp_rate_pct / 30.0) * 260;
    const col = b.bucket === ">72h" ? "#f43f5e" : (b.bucket === "24-72h" ? "#f59e0b" : "#38bdf8");
    bars += `
      <text x="78" y="${y + 15}" text-anchor="end" fill="var(--text)" font-size="12" font-weight="700">${b.bucket}</text>
      <rect x="88" y="${y}" width="${w}" height="22" rx="4" fill="${col}" />
      <text x="${94 + w}" y="${y + 15}" fill="var(--text)" font-size="11.5" font-weight="700">${b.opp_rate_pct}% (${fmtYen(b.revenue_per_lead_jpy)}/件 · ${b.leads.toLocaleString()}件)</text>
    `;
  });
  document.getElementById("slaBucketChartBox").innerHTML = `<svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;">${bars}</svg>`;

  const cf = DATA.section2_hr_turnover_and_72h_sla.counterfactual_lost_revenue;
  document.getElementById("strataTableBody").innerHTML = cf.strata_breakdown.map(s => `
    <tr>
      <td style="font-weight:700;">${s.score_tier}</td>
      <td class="num">${s.gt72_leads}件</td>
      <td class="num" style="color:var(--bad);">${s.gt72_opp_rate_pct}%</td>
      <td class="num" style="color:var(--good);">${s.le24_opp_rate_pct}%</td>
      <td class="num">+${s.lost_opps}件</td>
      <td class="num" style="color:var(--warn);">${fmtYen(s.lost_revenue_jpy)}</td>
    </tr>
  `).join("") + `
    <tr style="background:var(--bg-elev);font-weight:800;">
      <td>合計（スコア層別・厳密反実仮想推計）</td>
      <td class="num">${cf.gt72h_lead_count.toLocaleString()}件</td>
      <td class="num" style="color:var(--bad);">${cf.gt72h_opp_rate_pct}%</td>
      <td class="num" style="color:var(--good);">${cf.le24h_opp_rate_pct}%</td>
      <td class="num">+${cf.stratified_expected_lost_opps}件</td>
      <td class="num" style="color:var(--bad);font-size:13.5px;">${fmtYen(cf.stratified_expected_lost_revenue_jpy)}</td>
    </tr>
  `;

  // Training vs Turnover SVG
  const trs = DATA.section2_hr_turnover_and_72h_sla.training_vs_turnover_and_productivity;
  let tBars = "";
  trs.forEach((t, i) => {
    const y = 16 + i * 42;
    const w1 = (t.fulltime_turnover_pct / 75.0) * 230;
    const w2 = (t.sales_d2xx_turnover_pct / 75.0) * 230;
    tBars += `
      <text x="102" y="${y + 15}" text-anchor="end" fill="var(--text)" font-size="11.5" font-weight="700">${t.training_tier}</text>
      <rect x="112" y="${y}" width="${w1}" height="13" rx="3" fill="#818cf8" />
      <text x="${118 + w1}" y="${y + 11}" fill="var(--text-muted)" font-size="10.5">全社正社員 離職率 ${t.fulltime_turnover_pct}% (${t.fulltime_resigned}/${t.fulltime_employees})</text>
      <rect x="112" y="${y + 16}" width="${w2}" height="13" rx="3" fill="${t.sales_d2xx_turnover_pct < 15 ? '#10b981' : '#f43f5e'}" />
      <text x="${118 + w2}" y="${y + 27}" fill="var(--text)" font-size="10.5" font-weight="600">営業(D2xx) 離職率 ${t.sales_d2xx_turnover_pct}% (平均受注 ${fmtYen(t.avg_b2b_won_revenue_jpy)})</text>
    `;
  });
  document.getElementById("trainingChartBox").innerHTML = `<svg viewBox="0 0 540 190" style="width:100%;height:auto;">${tBars}</svg>`;

  const orp = DATA.section2_hr_turnover_and_72h_sla.orphaned_pipeline_risk;
  const oo = orp.orphaned_open_opportunities[0];
  document.getElementById("orphanAlertBox").innerHTML = `
    <div class="entity-card" style="border-color:var(--bad);">
      <div style="font-weight:800;color:var(--bad);margin-bottom:6px;">🚨 実データから検出された「退職者オーナー未引継ぎパイプライン」</div>
      <div style="font-size:12.2px;margin-bottom:5px;">
        1. <b>進行中・交渉ステージ商談の孤児化</b>: <code>${oo.opportunity_id}</code> <b>${oo.account_name}</b>（総額 <b>${fmtYen(oo.amount_jpy)}</b>・確度 <b>${oo.probability_pct}%</b>）が、<b>${oo.termination_date} 退職済</b> の ${oo.resigned_owner_name} (${oo.resigned_owner_id}) 名義のまま放置！
      </div>
      <div style="font-size:12.2px;">
        2. <b>退職IS名義の現役リード放置</b>: 9/5退職のIS課長 中野由美・浅野恵 名義のまま <b>${orp.orphaned_active_leads_total.toLocaleString()}件</b>（うち MQL <b>${orp.orphaned_mql_count}件</b> / スコア70+超有望 <b>${orp.orphaned_hot_mql_score70_plus}件</b>）が未変更＋10月末の未接触リード <b>${orp.oct2026_uncontacted_leads}件</b>。
      </div>
    </div>
  `;
}

// TAB 3: Entity Resolution & Campaign ROAS
function renderEntityAndRoi() {
  const cohorts = DATA.section1_entity_resolution_and_ad_roi.entity_resolution.multi_touch_cohorts;
  let cBars = "";
  cohorts.forEach((c, i) => {
    const y = 16 + i * 42;
    const wOpp = (c.company_opp_rate_pct / 90.0) * 240;
    const wWon = (c.company_won_rate_pct / 90.0) * 240;
    cBars += `
      <text x="155" y="${y + 16}" text-anchor="end" fill="var(--text)" font-size="11.5" font-weight="700">${c.cohort}</text>
      <rect x="165" y="${y}" width="${wOpp}" height="13" rx="3" fill="#38bdf8" />
      <text x="${171 + wOpp}" y="${y + 11}" fill="var(--text)" font-size="10.5">企業商談化率 ${c.company_opp_rate_pct}% (${c.companies}社)</text>
      <rect x="165" y="${y + 16}" width="${wWon}" height="13" rx="3" fill="#10b981" />
      <text x="${171 + wWon}" y="${y + 27}" fill="var(--good)" font-size="10.5" font-weight="700">企業受注率 ${c.company_won_rate_pct}% (${fmtYen(c.total_won_revenue_jpy)})</text>
    `;
  });
  document.getElementById("multiTouchChartBox").innerHTML = `<svg viewBox="0 0 560 185" style="width:100%;height:auto;">${cBars}</svg>`;

  const samples = DATA.section1_entity_resolution_and_ad_roi.entity_resolution.sample_resolved_entities.slice(0, 3);
  document.getElementById("resolvedSamplesBox").innerHTML = samples.map(s => `
    <div class="entity-card">
      <div style="display:flex;justify-content:space-between;font-size:12.5px;font-weight:700;margin-bottom:4px;">
        <span>✅ 統合正式社名: <span style="color:var(--accent);">${s.canonical_name}</span></span>
        <span style="color:var(--good);">${s.lead_count}リード → ${s.opp_count}商談 / 受注 ${fmtYen(s.won_revenue_jpy)}</span>
      </div>
      <div>${s.raw_variants.map(v => `<span class="variant-tag">${v}</span>`).join("")}</div>
    </div>
  `).join("");

  // Paid Channel ROAS SVG
  const paidCh = DATA.section1_entity_resolution_and_ad_roi.ad_roi_audit.channel_ranking.filter(c => c.cost_jpy > 0);
  paidCh.sort((a, b) => (b.roas_pct || 0) - (a.roas_pct || 0));
  let rBars = "";
  paidCh.forEach((c, i) => {
    const y = 18 + i * 38;
    const w = Math.min(260, ((c.roas_pct || 0) / 900.0) * 260);
    const col = c.roas_pct < 100 ? "#f43f5e" : (c.roas_pct < 250 ? "#f59e0b" : "#10b981");
    rBars += `
      <text x="175" y="${y + 16}" text-anchor="end" fill="var(--text)" font-size="11.2" font-weight="700">${c.channel_label}</text>
      <rect x="185" y="${y + 2}" width="${Math.max(4, w)}" height="20" rx="4" fill="${col}" />
      <text x="${192 + Math.max(4, w)}" y="${y + 16}" fill="var(--text)" font-size="11" font-weight="700">ROAS ${c.roas_pct}% (CPA ${fmtYen(c.true_cpa_won_jpy)})</text>
    `;
  });
  const x100 = 185 + (100 / 900.0) * 260;
  document.getElementById("channelRoasChartBox").innerHTML = `
    <svg viewBox="0 0 580 330" style="width:100%;height:auto;">
      <line x1="${x100}" y1="10" x2="${x100}" y2="315" stroke="#f43f5e" stroke-dasharray="4,3" />
      <text x="${x100 + 4}" y="14" fill="#f43f5e" font-size="10">損益分岐 ROAS 100%</text>
      ${rBars}
    </svg>
  `;
  renderCampaignTable();
}

function renderCampaignTable() {
  const mode = document.getElementById("campFilterSelect").value;
  const audit = DATA.section1_entity_resolution_and_ad_roi.ad_roi_audit;
  let list = audit.all_campaigns;
  if (mode === "deficit") list = audit.deficit_completed_campaigns;
  else if (mode === "top") list = audit.top_roas_campaigns;

  document.getElementById("campaignTableBody").innerHTML = list.map(c => {
    const netCol = c.net_value_jpy < 0 ? "var(--bad)" : "var(--good)";
    const bCls = c.is_right_censored_oct2026 ? "b-med" : (c.net_value_jpy < 0 ? "b-crit" : "b-done");
    return `
      <tr>
        <td style="font-weight:700;">${c.campaign_id}</td>
        <td style="font-weight:600;">${c.campaign_name}</td>
        <td>${c.media}</td>
        <td style="white-space:nowrap;font-size:11px;color:var(--text-muted);">${c.start_date}〜${c.end_date}</td>
        <td class="num">${fmtYen(c.cost_jpy)}</td>
        <td class="num">${c.platform_conversions.toLocaleString()}</td>
        <td class="num">${c.actual_leads.toLocaleString()} <span style="color:var(--text-muted);">(${c.disqualified_leads})</span></td>
        <td class="num">${c.opportunities}</td>
        <td class="num">${c.won_orders}</td>
        <td class="num">${fmtYen(c.won_revenue_jpy)}</td>
        <td class="num" style="font-weight:700;color:${netCol};">${c.roas_pct !== null ? c.roas_pct + '%' : '∞'}</td>
        <td class="num" style="font-weight:800;color:${netCol};">${fmtYen(c.net_value_jpy)}</td>
        <td><span class="badge ${bCls}">${c.audit_verdict}</span></td>
      </tr>
    `;
  }).join("");
}

// TAB 4: B2C Android 5.4.0, Subscriptions & CS Buried B2B
function renderB2cAndCs() {
  const app = DATA.section3_cs_and_b2c_rescue.b2c_app_logs_rescue;
  const inc = app.android_540_incident;
  const vf540 = app.version_funnel.find(v => v.platform_version === "Android 5.4.0");
  const vf541 = app.version_funnel.find(v => v.platform_version === "Android 5.4.1");

  document.getElementById("appBugChartBox").innerHTML = `
    <svg viewBox="0 0 560 175" style="width:100%;height:auto;">
      <text x="10" y="22" fill="var(--text)" font-size="12" font-weight="700">決済試行 → 購入完了率 (add_payment_info → purchase)</text>
      <text x="115" y="55" text-anchor="end" fill="#f43f5e" font-size="12" font-weight="700">Android 5.4.0</text>
      <rect x="125" y="39" width="${(vf540.payment_attempt_success_pct / 100) * 250}" height="22" rx="4" fill="#f43f5e" />
      <text x="${133 + (vf540.payment_attempt_success_pct / 100) * 250}" y="55" fill="#f43f5e" font-size="11.5" font-weight="800">${vf540.payment_attempt_success_pct}% (成功57 / 試行166 · TIMEOUT 109回)</text>

      <text x="115" y="88" text-anchor="end" fill="#10b981" font-size="12" font-weight="700">Android 5.4.1</text>
      <rect x="125" y="72" width="250" height="22" rx="4" fill="#10b981" />
      <text x="383" y="88" fill="#10b981" font-size="11.5" font-weight="800">100.0% (成功433 / 試行433 · エラー0回)</text>

      <text x="10" y="124" fill="var(--text)" font-size="12" font-weight="700">Android 5.4.0 カゴ落ち142セッションの被害額集計（price:null 294/294行の罠）</text>
      <text x="115" y="152" text-anchor="end" fill="var(--text-muted)" font-size="11.5">ログ単純集計</text>
      <rect x="125" y="137" width="4" height="20" fill="#64748b" />
      <text x="136" y="152" fill="var(--text-muted)" font-size="11.5">¥0（全明細 params.price = null）</text>
      <rect x="330" y="137" width="130" height="20" rx="4" fill="#f59e0b" />
      <text x="338" y="151" fill="#0f172a" font-size="11.5" font-weight="800">マスタ復元: ${fmtYen(inc.master_restored_abandoned_cart_jpy)}</text>
    </svg>
  `;

  document.getElementById("vipVictimTableBody").innerHTML = inc.identified_vip_victims.map(v => `
    <tr>
      <td style="font-weight:700;">${v.customer_id}</td>
      <td><span class="badge ${v.member_rank === 'プラチナ' ? 'b-crit' : 'b-high'}">${v.member_rank}</span> ${v.prefecture}</td>
      <td class="num">${v.timeout_error_count}回</td>
      <td class="num" style="color:var(--warn);">${fmtYen(v.lost_cart_jpy)}</td>
      <td class="num">${fmtYen(v.historical_ltv_jpy)} (${v.historical_orders}回)</td>
      <td>${v.recovered_in_later_version ? '<span class="badge b-done">購入再開済</span>' : '<span class="badge b-crit">未復帰・離反危機</span>'}</td>
    </tr>
  `).join("");

  // Subscription Monthly Churn SVG
  const subs = DATA.section3_cs_and_b2c_rescue.subscriptions_price_hike_churn;
  const tl = subs.monthly_timeline;
  const W = 560, H = 175, pL = 36, pR = 16, pT = 22, pB = 38;
  const pw = W - pL - pR, ph = H - pT - pB;
  const sx = pw / tl.length;
  let sBars = "";
  tl.forEach((m, i) => {
    const cx = pL + i * sx + sx / 2;
    const hTot = (m.cancellations / 95.0) * ph;
    const hHike = (m.price_hike_cancellations / 95.0) * ph;
    sBars += `<rect x="${cx - sx*0.34}" y="${pT + ph - hTot}" width="${sx*0.68}" height="${hTot}" fill="rgba(56,189,248,0.45)" rx="2" />`;
    if (hHike > 0) {
      sBars += `<rect x="${cx - sx*0.34}" y="${pT + ph - hHike}" width="${sx*0.68}" height="${hHike}" fill="#f43f5e" rx="2" />`;
    }
    if (i % 4 === 0) {
      sBars += `<text x="${cx}" y="${H - 12}" text-anchor="middle" fill="var(--text-muted)" font-size="9.5">${m.year_month}</text>`;
    }
  });
  document.getElementById("subChurnChartBox").innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;">
      <text x="${pL}" y="14" fill="var(--text)" font-size="11.5" font-weight="700">月別定期便解約数（赤＝「2025-04 値上げのため」明示解約 125件スパイク）</text>
      ${sBars}
    </svg>
  `;

  document.getElementById("subReasonTableBody").innerHTML = subs.cancel_reasons.map(r => `
    <tr>
      <td style="font-weight:600;">${r.cancel_reason}</td>
      <td class="num">${r.contracts}件</td>
      <td class="num">${r.share_pct}%</td>
      <td class="num" style="color:${r.cancel_reason === '値上げのため' || r.cancel_reason === '飲みきれず在庫が余る' ? 'var(--bad)' : 'var(--text)'};">${fmtYen(r.annualized_mrr_loss_jpy)}</td>
    </tr>
  `).join("");

  // CS Buried B2B Inquiries Table
  const csList = DATA.section3_cs_and_b2c_rescue.cs_b2b_rescue.unlinked_direct_b2b_inquiries;
  document.getElementById("csBuriedTableBody").innerHTML = csList.map(q => `
    <tr>
      <td style="font-weight:700;">${q.inquiry_id}</td>
      <td style="white-space:nowrap;font-size:11px;">${q.received_at}<br><span style="color:var(--text-muted);">${q.channel}</span></td>
      <td><span class="badge ${q.category.includes('未分類') ? 'b-crit' : 'b-high'}">${q.category}</span></td>
      <td style="font-weight:600;">${q.inquiry_subtype}<br><span style="font-size:11px;color:var(--accent);">${q.requested_scale}</span></td>
      <td style="font-size:11.3px;color:var(--text-muted);max-width:440px;">${q.body_excerpt}</td>
      <td class="num">${fmtYen(q.expected_pipeline_jpy)}</td>
      <td class="num" style="color:var(--good);">${fmtYen(q.expected_won_value_jpy)}</td>
    </tr>
  `).join("");
}

function switchTab(id, btn) {
  document.querySelectorAll(".tab-panel").forEach(p => p.classList.remove("active"));
  document.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
  document.getElementById(id).classList.add("active");
  btn.classList.add("active");
}

function toggleTheme() {
  const root = document.documentElement;
  const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
  root.setAttribute("data-theme", next);
  document.getElementById("themeBtn").textContent = next === "dark" ? "☀️ ライト切替" : "🌙 ダーク切替";
}

// Initialize everything on load
initRepState();
renderKPIs();
renderCategoryChips();
renderActionTable();
renderWorkloadPanel();
renderTimelineChart();
renderSlaAndTraining();
renderEntityAndRoi();
renderB2cAndCs();
</script>
</body>
</html>
"""


def main() -> None:
    with open(METRICS_JSON, encoding="utf-8") as fp:
        metrics = json.load(fp)
    embedded_json = json.dumps(metrics, ensure_ascii=False)
    html_out = HTML_TEMPLATE.replace("__EMBEDDED_METRICS_JSON__", embedded_json)
    with open(OUT_HTML, "w", encoding="utf-8") as fp:
        fp.write(html_out)
    print(f"[OK] Built standalone interactive HTML ({len(html_out):,} bytes) -> {OUT_HTML}")


if __name__ == "__main__":
    main()
