#!/usr/bin/env python3
"""
Track A インタラクティブ業務アプリ＆検証ダッシュボード HTML ビルダ
入力: reports/track_a/track_a_metrics.json (実データ全件算出結果)
出力: reports/track_a/track_a_triage_preview.html (外部CDN依存ゼロ・スタンドアロンHTML)
"""

import json
import os

BASE_DIR = "/Users/toshi/Developer/contests/zenn-microsoft-fabric-2026"
METRICS_PATH = os.path.join(BASE_DIR, "reports", "track_a", "track_a_metrics.json")
HTML_OUT_PATH = os.path.join(BASE_DIR, "reports", "track_a", "track_a_triage_preview.html")


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="ja" data-theme="dark">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Contoso Coffee 全社インシデント＆埋没商談トリアージ管制塔 (Track A Prototype)</title>
<style>
  :root[data-theme="dark"] {
    --bg-main: #0b1020;
    --bg-surface: #131a2e;
    --bg-elevated: #1b2440;
    --bg-hover: #232f52;
    --border: #2a375e;
    --text-primary: #f1f5f9;
    --text-secondary: #94a3b8;
    --text-muted: #64748b;
    --accent: #38bdf8;
    --accent-soft: rgba(56, 189, 248, 0.14);
    --fabric-teal: #14b8a6;
    --crit: #f43f5e;
    --crit-bg: rgba(244, 63, 94, 0.15);
    --high: #f59e0b;
    --high-bg: rgba(245, 158, 11, 0.15);
    --med: #3b82f6;
    --med-bg: rgba(59, 130, 246, 0.15);
    --low: #10b981;
    --low-bg: rgba(16, 185, 129, 0.15);
    --chart-grid: rgba(148, 163, 184, 0.14);
    --shadow: 0 10px 28px rgba(0, 0, 0, 0.42);
  }
  :root[data-theme="light"] {
    --bg-main: #f3f6fb;
    --bg-surface: #ffffff;
    --bg-elevated: #f8fafc;
    --bg-hover: #eef2ff;
    --border: #dbe3f0;
    --text-primary: #0f172a;
    --text-secondary: #475569;
    --text-muted: #64748b;
    --accent: #0284c7;
    --accent-soft: rgba(2, 132, 199, 0.1);
    --fabric-teal: #0d9488;
    --crit: #e11d48;
    --crit-bg: rgba(225, 29, 72, 0.1);
    --high: #d97706;
    --high-bg: rgba(217, 119, 6, 0.11);
    --med: #2563eb;
    --med-bg: rgba(37, 99, 235, 0.1);
    --low: #059669;
    --low-bg: rgba(5, 150, 105, 0.1);
    --chart-grid: rgba(71, 85, 105, 0.13);
    --shadow: 0 6px 20px rgba(15, 23, 42, 0.07);
  }

  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, "Hiragino Sans", "Hiragino Kaku Gothic ProN", "Yu Gothic UI", "Meiryo", sans-serif;
    background: var(--bg-main);
    color: var(--text-primary);
    line-height: 1.55;
    min-height: 100vh;
  }
  .mono {
    font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  }

  /* Header */
  .topbar {
    background: var(--bg-surface);
    border-bottom: 1px solid var(--border);
    padding: 14px 24px;
    position: sticky;
    top: 0;
    z-index: 50;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 16px;
    flex-wrap: wrap;
  }
  .brand-wrap { display: flex; align-items: center; gap: 12px; }
  .brand-icon {
    width: 38px; height: 38px; border-radius: 10px;
    background: linear-gradient(135deg, #0ea5e9, #14b8a6);
    display: flex; align-items: center; justify-content: center;
    color: #fff; font-weight: 800; font-size: 16px; letter-spacing: -0.5px;
  }
  .brand-title { font-size: 17px; font-weight: 700; letter-spacing: -0.2px; }
  .brand-sub { font-size: 12px; color: var(--text-secondary); display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
  .arch-pill {
    background: var(--accent-soft);
    color: var(--accent);
    border: 1px solid rgba(56, 189, 248, 0.3);
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 600;
  }
  .top-actions { display: flex; align-items: center; gap: 10px; }
  .btn {
    border: 1px solid var(--border);
    background: var(--bg-elevated);
    color: var(--text-primary);
    padding: 7px 13px;
    border-radius: 8px;
    font-size: 12.5px;
    font-weight: 600;
    cursor: pointer;
    transition: all 0.15s ease;
  }
  .btn:hover { background: var(--bg-hover); border-color: var(--accent); }
  .btn-primary {
    background: linear-gradient(135deg, #0284c7, #0d9488);
    color: #fff;
    border: none;
    padding: 9px 16px;
    font-size: 13px;
  }
  .btn-primary:hover { opacity: 0.92; transform: translateY(-1px); }

  .container { max-width: 1480px; margin: 0 auto; padding: 18px 24px 48px; }

  /* KPI Grid */
  .kpi-grid {
    display: grid;
    grid-template-columns: repeat(6, minmax(0, 1fr));
    gap: 12px;
    margin-bottom: 18px;
  }
  @media (max-width: 1200px) { .kpi-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
  @media (max-width: 720px) { .kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }

  .kpi-card {
    background: var(--bg-surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 13px 15px;
    box-shadow: var(--shadow);
  }
  .kpi-label { font-size: 11.5px; color: var(--text-secondary); font-weight: 600; margin-bottom: 4px; }
  .kpi-val { font-size: 21px; font-weight: 800; letter-spacing: -0.5px; color: var(--text-primary); }
  .kpi-foot { font-size: 11px; color: var(--text-muted); margin-top: 4px; }
  .progress-track {
    width: 100%; height: 5px; background: var(--bg-elevated);
    border-radius: 99px; overflow: hidden; margin-top: 6px;
  }
  .progress-fill {
    height: 100%; background: linear-gradient(90deg, #14b8a6, #38bdf8);
    width: 0%; transition: width 0.3s ease;
  }

  /* Navigation Tabs */
  .tabs {
    display: flex;
    gap: 8px;
    margin-bottom: 16px;
    border-bottom: 1px solid var(--border);
    padding-bottom: 10px;
    flex-wrap: wrap;
  }
  .tab-btn {
    background: transparent;
    border: 1px solid transparent;
    color: var(--text-secondary);
    padding: 8px 15px;
    border-radius: 8px;
    font-size: 13px;
    font-weight: 700;
    cursor: pointer;
    transition: all 0.15s;
  }
  .tab-btn:hover { color: var(--text-primary); background: var(--bg-elevated); }
  .tab-btn.active {
    background: var(--accent-soft);
    color: var(--accent);
    border-color: rgba(56, 189, 248, 0.38);
  }

  .tab-panel { display: none; }
  .tab-panel.active { display: block; }

  /* Split Triage View */
  .triage-layout {
    display: grid;
    grid-template-columns: 1.45fr 1fr;
    gap: 18px;
    align-items: start;
  }
  @media (max-width: 1080px) { .triage-layout { grid-template-columns: 1fr; } }

  .panel-card {
    background: var(--bg-surface);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 18px;
    box-shadow: var(--shadow);
  }
  .panel-header {
    display: flex; justify-content: space-between; align-items: center;
    gap: 12px; margin-bottom: 14px; flex-wrap: wrap;
  }
  .panel-title { font-size: 15px; font-weight: 700; }
  .filter-bar { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 14px; }
  .chip {
    border: 1px solid var(--border);
    background: var(--bg-elevated);
    color: var(--text-secondary);
    padding: 4px 10px;
    border-radius: 999px;
    font-size: 11.5px;
    font-weight: 600;
    cursor: pointer;
  }
  .chip.active {
    background: var(--accent);
    color: #fff;
    border-color: var(--accent);
  }

  /* Ticket List */
  .ticket-list { display: flex; flex-direction: column; gap: 10px; }
  .ticket-item {
    border: 1px solid var(--border);
    background: var(--bg-elevated);
    border-radius: 11px;
    padding: 13px 15px;
    cursor: pointer;
    transition: all 0.14s ease;
    position: relative;
  }
  .ticket-item:hover { border-color: var(--accent); background: var(--bg-hover); }
  .ticket-item.selected {
    border-color: var(--accent);
    box-shadow: 0 0 0 2px var(--accent-soft);
    background: var(--bg-hover);
  }
  .ticket-top {
    display: flex; justify-content: space-between; align-items: center;
    gap: 8px; margin-bottom: 6px; flex-wrap: wrap;
  }
  .ticket-badges { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; }
  .rank-circle {
    width: 22px; height: 22px; border-radius: 50%;
    background: var(--bg-surface); border: 1px solid var(--border);
    font-size: 11px; font-weight: 800; display: inline-flex;
    align-items: center; justify-content: center;
  }
  .sev-badge {
    font-size: 10.5px; font-weight: 800; padding: 2px 7px; border-radius: 5px;
  }
  .sev-CRITICAL { background: var(--crit-bg); color: var(--crit); }
  .sev-HIGH { background: var(--high-bg); color: var(--high); }
  .sev-MEDIUM { background: var(--med-bg); color: var(--med); }
  .sev-LOW { background: var(--low-bg); color: var(--low); }

  .status-pill {
    font-size: 10.5px; font-weight: 700; padding: 2px 8px; border-radius: 999px;
    border: 1px solid var(--border);
  }
  .st-OPEN { color: var(--high); border-color: var(--high); }
  .st-ASSIGNED, .st-IN_PROGRESS { color: var(--accent); border-color: var(--accent); background: var(--accent-soft); }
  .st-RESOLVED { color: var(--low); border-color: var(--low); background: var(--low-bg); }

  .ticket-title { font-size: 13.5px; font-weight: 700; margin-bottom: 6px; }
  .ticket-meta {
    display: flex; justify-content: space-between; align-items: center;
    font-size: 11.5px; color: var(--text-secondary); gap: 8px; flex-wrap: wrap;
  }
  .impact-num { font-size: 15px; font-weight: 800; color: var(--accent); }
  .impact-bar-bg {
    height: 4px; background: var(--bg-surface); border-radius: 99px;
    margin-top: 8px; overflow: hidden;
  }
  .impact-bar-fg {
    height: 100%; background: linear-gradient(90deg, #0ea5e9, #14b8a6);
  }

  /* Write-back Drawer */
  .sticky-drawer { position: sticky; top: 82px; }
  .detail-box {
    background: var(--bg-elevated);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 12px;
    margin-bottom: 12px;
    font-size: 12.5px;
  }
  .detail-row { margin-bottom: 7px; }
  .detail-row:last-child { margin-bottom: 0; }
  .detail-key { color: var(--text-muted); font-size: 11px; font-weight: 700; text-transform: uppercase; }
  .form-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-bottom: 10px; }
  .form-group { display: flex; flex-direction: column; gap: 4px; margin-bottom: 10px; }
  .form-group label { font-size: 11.5px; font-weight: 700; color: var(--text-secondary); }
  .form-control {
    background: var(--bg-elevated);
    border: 1px solid var(--border);
    color: var(--text-primary);
    padding: 8px 10px;
    border-radius: 7px;
    font-size: 12.5px;
    font-family: inherit;
  }
  .form-control:focus { outline: none; border-color: var(--accent); }

  .sql-console {
    background: #090d16;
    color: #a7f3d0;
    border: 1px solid #1e293b;
    border-radius: 9px;
    padding: 11px;
    font-size: 11.5px;
    max-height: 210px;
    overflow-y: auto;
    margin-top: 12px;
  }
  .sql-entry { border-bottom: 1px dashed #1e293b; padding-bottom: 7px; margin-bottom: 7px; }
  .sql-entry:last-child { border-bottom: none; margin-bottom: 0; padding-bottom: 0; }

  /* Charts & Tables */
  .grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-bottom: 16px; }
  .grid-3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; margin-bottom: 16px; }
  @media (max-width: 980px) { .grid-2, .grid-3 { grid-template-columns: 1fr; } }

  .svg-chart-wrap {
    width: 100%;
    background: var(--bg-elevated);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 12px;
    position: relative;
  }
  .chart-tooltip {
    position: absolute;
    pointer-events: none;
    background: rgba(15, 23, 42, 0.94);
    color: #f8fafc;
    border: 1px solid #38bdf8;
    border-radius: 7px;
    padding: 7px 10px;
    font-size: 11.5px;
    display: none;
    z-index: 20;
    white-space: nowrap;
  }

  table.data-table {
    width: 100%;
    border-collapse: collapse;
    font-size: 12px;
  }
  table.data-table th {
    text-align: left;
    padding: 8px 10px;
    border-bottom: 1px solid var(--border);
    color: var(--text-secondary);
    font-weight: 700;
    background: var(--bg-elevated);
  }
  table.data-table td {
    padding: 7px 10px;
    border-bottom: 1px solid var(--border);
  }
  table.data-table tr:hover td { background: var(--bg-hover); }
  .table-scroll { max-height: 360px; overflow-y: auto; border: 1px solid var(--border); border-radius: 10px; }
  .tag-ai {
    background: rgba(20, 184, 166, 0.16);
    color: var(--fabric-teal);
    padding: 1px 6px;
    border-radius: 4px;
    font-size: 10.5px;
    font-weight: 700;
  }
</style>
</head>
<body>

<header class="topbar">
  <div class="brand-wrap">
    <div class="brand-icon">CC</div>
    <div>
      <div class="brand-title">Contoso Coffee 全社インシデント＆埋没商談トリアージ管制塔</div>
      <div class="brand-sub">
        <span>Track A 実データ全行検証プロトタイプ</span>
        <span class="arch-pill">OneLake + Spark ML TF-IDF + Eventhouse KQL + Direct Lake + UDF SQL Write-back</span>
        <span class="arch-pill">無料試用版 F64 コア機能完結 (Copilot非依存)</span>
      </div>
    </div>
  </div>
  <div class="top-actions">
    <button class="btn" id="btnResetSim">シミュレーション初期化</button>
    <button class="btn" id="btnThemeToggle">ライト / ダーク切替</button>
  </div>
</header>

<main class="container">
  <!-- Headline KPIs -->
  <section class="kpi-grid">
    <div class="kpi-card">
      <div class="kpi-label">全社トリアージ推定金額インパクト</div>
      <div class="kpi-val mono" id="kpiTotalImpact">-</div>
      <div class="progress-track"><div class="progress-fill" id="kpiProgressFill"></div></div>
      <div class="kpi-foot" id="kpiDispatchedFoot">処置ディスパッチ済: ¥0 (0/10件)</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">CS未分類テキスト AI自動救出</div>
      <div class="kpi-val mono" id="kpiCsRescued">-</div>
      <div class="kpi-foot" id="kpiCsAcc">-</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">本文埋没ロット番号 正規表現救出</div>
      <div class="kpi-val mono" id="kpiLotRescued">-</div>
      <div class="kpi-foot" id="kpiLotRate">-</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">工場IoT 212万行 予兆検知リード</div>
      <div class="kpi-val mono">最大 21日前</div>
      <div class="kpi-foot">CHL-01:21日前 / GRD-01:15日前 / RST-02:13日前 / PKG-01:9日前</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">アプリ price:null 復元＆被害VIP特定</div>
      <div class="kpi-val mono" id="kpiAppVictims">-</div>
      <div class="kpi-foot" id="kpiAppRestored">-</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">CS埋没＆未商談化 法人ホットリード</div>
      <div class="kpi-val mono" id="kpiB2bCount">-</div>
      <div class="kpi-foot" id="kpiB2bPipe">-</div>
    </div>
  </section>

  <!-- Navigation Tabs -->
  <nav class="tabs">
    <button class="tab-btn active" data-tab="tab-triage">1. トリアージ管制塔 &amp; UDF書き戻し実行</button>
    <button class="tab-btn" data-tab="tab-iot">2. 工場IoT 212万行 予兆ドリフト検証 (KQL)</button>
    <button class="tab-btn" data-tab="tab-cs">3. CS 9,523件 テキスト知能化 &amp; 法人サルベージ</button>
    <button class="tab-btn" data-tab="tab-app-store">4. アプリJSON売上復元 (VIP逆引き) &amp; 店舗異常</button>
  </nav>

  <!-- TAB 1: Triage Command Center -->
  <section class="tab-panel active" id="tab-triage">
    <div class="triage-layout">
      <div class="panel-card">
        <div class="panel-header">
          <div class="panel-title">共通Goldマート <span class="mono">gold_triage_tickets</span>（推定金額インパクト順ランキング）</div>
          <span style="font-size:12px;color:var(--text-secondary);">チケットを選択して右ペインから現場ディスパッチ</span>
        </div>
        <div class="filter-bar" id="domainFilters">
          <button class="chip active" data-filter="ALL">すべて (10)</button>
          <button class="chip" data-filter="製造">製造IoT・品質 (4)</button>
          <button class="chip" data-filter="法人営業">CS × 法人営業 (2)</button>
          <button class="chip" data-filter="アプリ">アプリJSON × EC (1)</button>
          <button class="chip" data-filter="店舗">店舗BEMS・人事 (3)</button>
        </div>
        <div class="ticket-list" id="ticketList"></div>
      </div>

      <div class="panel-card sticky-drawer">
        <div class="panel-header">
          <div class="panel-title">Translytical Task Flow — Fabric UDF 書き戻しコンソール</div>
          <span class="arch-pill mono">sqldb_contoso_ops.dbo.action_tickets</span>
        </div>
        <div id="selectedTicketDetail" class="detail-box"></div>

        <form id="udfForm">
          <div class="form-grid">
            <div class="form-group">
              <label>ディスパッチ先部門 (<span class="mono">owner_department</span>)</label>
              <input type="text" class="form-control" id="inpDept" readonly>
            </div>
            <div class="form-group">
              <label>担当者 (<span class="mono">assignee_email</span>)</label>
              <input type="text" class="form-control mono" id="inpEmail" value="ops-lead@contoso-coffee.jp">
            </div>
          </div>
          <div class="form-grid">
            <div class="form-group">
              <label>実行アクション種別 (<span class="mono">action_type</span>)</label>
              <select class="form-control" id="inpActionType">
                <option value="EMERGENCY_MAINT_WO">保全ワークオーダー即時起票 (CMMS連携)</option>
                <option value="B2B_INSIDE_SALES_CALL">法人インサイドセールス即時架電アサイン</option>
                <option value="VIP_APOLOGY_COUPON_500">特定VIP会員へお詫びクーポン配信</option>
                <option value="BEMS_REMOTE_RESET_26C">BEMS空調スケジュール/26℃リモートリセット</option>
                <option value="HR_STORE_AUDIT_DISPATCH">人事労務監査＆店舗応援シフト派遣</option>
              </select>
            </div>
            <div class="form-group">
              <label>更新ステータス (<span class="mono">new_status</span>)</label>
              <select class="form-control" id="inpStatus">
                <option value="ASSIGNED">ASSIGNED (担当割当済)</option>
                <option value="IN_PROGRESS">IN_PROGRESS (現場対応中)</option>
                <option value="RESOLVED">RESOLVED (処置完了)</option>
              </select>
            </div>
          </div>
          <div class="form-group">
            <label>管制官コメント (<span class="mono">operator_comment</span>)</label>
            <input type="text" class="form-control" id="inpComment" placeholder="現場への指示メモを入力...">
          </div>
          <button type="submit" class="btn btn-primary" style="width:100%;">
            Fabric User Data Function 実行 → SQL Database へ即時書き戻し
          </button>
        </form>

        <div class="sql-console mono" id="sqlAuditConsole"></div>
      </div>
    </div>
  </section>

  <!-- TAB 2: IoT Drift & EC Logistics -->
  <section class="tab-panel" id="tab-iot">
    <div class="panel-card" style="margin-bottom:16px;">
      <div class="panel-header">
        <div>
          <div class="panel-title">工場IoTセンサー 2,118,080行 — 故障前Zスコアドリフト検証（固定閾値 vs 統計的Z&gt;2.5）</div>
          <div style="font-size:12px;color:var(--text-secondary);">重複160行・RUN時外れ値(999.9等)をクレンジングした日次実測波形。マウスオーバーで日次Zスコアを表示</div>
        </div>
        <div class="filter-bar" id="iotSeriesSelector" style="margin-bottom:0;">
          <button class="chip active" data-series="RST_02_exhaust_temp">RST-02 排気温度 (13日前検知・51ロット回収)</button>
          <button class="chip" data-series="GRD_01_vibration">GRD-01 軸受振動 (15日前検知・25h停止)</button>
          <button class="chip" data-series="CHL_01_chilled_water_temp">CHL-01 冷水温度 (21日前検知)</button>
          <button class="chip" data-series="PKG_01_seal_temp_steady_state">PKG-01 定常シール温度 (9日前検知)</button>
          <button class="chip" data-series="PKG_01_chokotei_idle_minutes">PKG-01 チョコ停IDLE分数 (6日前急増)</button>
        </div>
      </div>
      <div class="svg-chart-wrap" id="iotChartWrap">
        <svg id="iotSvg" viewBox="0 0 960 320" style="width:100%;height:auto;display:block;"></svg>
        <div class="chart-tooltip mono" id="iotTooltip"></div>
      </div>
      <div id="iotInsightBanner" class="detail-box" style="margin-top:12px;margin-bottom:0;"></div>
    </div>

    <div class="grid-2">
      <div class="panel-card">
        <div class="panel-header">
          <div class="panel-title">主要設備インシデント 予兆検知リードタイム比較表</div>
        </div>
        <div class="table-scroll">
          <table class="data-table" id="iotSummaryTable"></table>
        </div>
      </div>
      <div class="panel-card">
        <div class="panel-header">
          <div class="panel-title">2026年 月別EC配送遅延件数（6/18 GRD-01停止＋7月繁忙ピーク）</div>
        </div>
        <div class="svg-chart-wrap">
          <svg id="ecDelaySvg" viewBox="0 0 520 235" style="width:100%;height:auto;display:block;"></svg>
        </div>
        <div style="font-size:12px;color:var(--text-secondary);margin-top:8px;">
          ・6/18 GRD-01軸受焼付き直後（6/18〜6/24）にドリップバッグ中心の出荷遅延 <b>225件</b>（平常比3.3倍）が発生。<br>
          ・続く7月は <span class="mono">ICEFAIR2026</span> 繁忙と重なり月間遅延 <b>1,311件（遅延率30.0%）</b>、CS配送遅延苦情 <b>263件（ラベル済234＋未分類AI救出29）</b> へ拡大。
        </div>
      </div>
    </div>
  </section>

  <!-- TAB 3: CS Intelligence & B2B Salvage -->
  <section class="tab-panel" id="tab-cs">
    <div class="grid-2">
      <div class="panel-card">
        <div class="panel-header">
          <div class="panel-title">未分類（<span class="mono">category=None</span>）1,271件のAI自動推論内訳</div>
          <span class="tag-ai">Dual Ridge TF-IDF Holdout 正解率 100.0% / Nearest Centroid 98.12%</span>
        </div>
        <div class="svg-chart-wrap">
          <svg id="csCatSvg" viewBox="0 0 540 270" style="width:100%;height:auto;display:block;"></svg>
        </div>
      </div>

      <div class="panel-card">
        <div class="panel-header">
          <div class="panel-title">本文埋没ロット番号 正規表現＋商品マスタ照合サルベージ例（新規112件救出）</div>
          <span class="tag-ai">マスタ突合成功率 100.0% (計267件リンク)</span>
        </div>
        <div class="table-scroll">
          <table class="data-table" id="lotRescueTable"></table>
        </div>
      </div>
    </div>

    <div class="grid-2">
      <div class="panel-card">
        <div class="panel-header">
          <div class="panel-title">CRM未連携（<span class="mono">leads.csv</span> 漏れ）の埋没CS法人相談 34件（抜粋12件）</div>
          <span class="tag-ai">未分類AI救出7件 / 会員ID特定済21件</span>
        </div>
        <div class="table-scroll">
          <table class="data-table" id="b2bUnlinkedTable"></table>
        </div>
      </div>

      <div class="panel-card">
        <div class="panel-header">
          <div class="panel-title">CRM登録済・未商談化（MQL/育成中）CS経由ホットリード 49件（スコア上位）</div>
          <span class="tag-ai">パイプライン総額 ¥20,890,000</span>
        </div>
        <div class="table-scroll">
          <table class="data-table" id="b2bStalledTable"></table>
        </div>
      </div>
    </div>
  </section>

  <!-- TAB 4: App JSON & Store Operations -->
  <section class="tab-panel" id="tab-app-store">
    <div class="grid-2">
      <div class="panel-card">
        <div class="panel-header">
          <div class="panel-title">Android 5.4.0 決済タイムアウト被害 逆引き特定VIP会員リスト（30名）</div>
          <span class="tag-ai">member_id_hash → order_id → customer_id 逆引き特定</span>
        </div>
        <div style="font-size:12px;color:var(--text-secondary);margin-bottom:10px;">
          135,723イベントから重複1,496件を排除し旧4.9.3/新v5を統合。未購入セッションで <span class="mono">price: null</span> となる計測バグを商品マスタ結合で復元し、57離脱セッション（税込 <b>¥315,693</b>）からプラチナ・ゴールド会員を中心とする30名を特定。
        </div>
        <div class="table-scroll">
          <table class="data-table" id="appVictimsTable"></table>
        </div>
      </div>

      <div class="panel-card">
        <div class="panel-header">
          <div class="panel-title">店舗BEMS空調異常（S07・S10）＆ 人事労務・接客危機（S04 新宿店）</div>
        </div>
        <div id="storeCardsContainer" style="display:flex;flex-direction:column;gap:12px;"></div>
      </div>
    </div>
  </section>
</main>

<script>
const DATA = __METRICS_JSON_PLACEHOLDER__;

function fmtJPY(n) {
  return "¥" + Math.round(n).toLocaleString("ja-JP");
}

// State
const tickets = DATA.pillar4_gold_triage_tickets.map(t => ({ ...t }));
let selectedTicketId = tickets[0].ticket_id;
let currentFilter = "ALL";
const auditLogs = [
  {
    ts: DATA.generated_at,
    sql: "-- System Ready: Direct Lake gold_triage_tickets (10 rows) connected to sqldb_contoso_ops.dbo.action_tickets",
    msg: "初期ロード完了。左リストからチケットを選択し、UDF書き戻しを実行できます。"
  }
];

function initKPIs() {
  const h = DATA.headline_kpis;
  const p1 = DATA.pillar1_cs_intelligence;
  const p3 = DATA.pillar3_app_json_and_store_ops;

  document.getElementById("kpiTotalImpact").textContent = fmtJPY(h.total_triage_impact_jpy);
  document.getElementById("kpiCsRescued").textContent =
    `${h.unclassified_inquiries_rescued.toLocaleString()} / ${h.total_inquiries_processed.toLocaleString()}件`;
  document.getElementById("kpiCsAcc").textContent =
    `Holdout正解率: Ridge ${h.classifier_holdout_accuracy_pct}% / Centroid ${(p1.models_comparison_80_20_holdout.nearest_centroid_cosine.accuracy*100).toFixed(1)}%`;

  document.getElementById("kpiLotRescued").textContent = `+${h.buried_lot_numbers_extracted}件 新規救出`;
  document.getElementById("kpiLotRate").textContent =
    `既存155件 → 計${p1.entity_extraction.lot_total_linked_after_pipeline}件 (マスタ突合 ${p1.entity_extraction.lot_master_match_rate_pct}%)`;

  const app = p3.app_logs_integration;
  document.getElementById("kpiAppVictims").textContent = `${app.android_540_reverse_identified_customers_count}名 VIP特定`;
  document.getElementById("kpiAppRestored").textContent =
    `57離脱セッション復元: ${fmtJPY(app.android_540_restored_lost_cart_incl_jpy)} (重複排除 ${app.duplicate_events_removed.toLocaleString()}件)`;

  const b2b = p1.b2b_hot_leads;
  const totalB2b = b2b.unlinked_pre_crm_buried_count + b2b.crm_stalled_unconverted_cs_leads_count;
  document.getElementById("kpiB2bCount").textContent = `${totalB2b}件 (未連携${b2b.unlinked_pre_crm_buried_count}+滞留${b2b.crm_stalled_unconverted_cs_leads_count})`;
  document.getElementById("kpiB2bPipe").textContent =
    `総パイプライン ${fmtJPY(b2b.unlinked_gross_pipeline_jpy + b2b.crm_stalled_gross_pipeline_jpy)}`;

  updateDispatchedProgress();
}

function updateDispatchedProgress() {
  const total = tickets.reduce((acc, t) => acc + t.estimated_impact_jpy, 0);
  const doneTickets = tickets.filter(t => t.status !== "OPEN");
  const doneSum = doneTickets.reduce((acc, t) => acc + t.estimated_impact_jpy, 0);
  const pct = total > 0 ? Math.min(100, (doneSum / total) * 100) : 0;
  document.getElementById("kpiProgressFill").style.width = pct.toFixed(1) + "%";
  document.getElementById("kpiDispatchedFoot").textContent =
    `処置ディスパッチ済: ${fmtJPY(doneSum)} (${doneTickets.length}/${tickets.length}件・${pct.toFixed(0)}%)`;
}

function matchDomainFilter(t, f) {
  if (f === "ALL") return true;
  if (f === "製造") return t.domain.includes("製造");
  if (f === "法人営業") return t.domain.includes("法人営業");
  if (f === "アプリ") return t.domain.includes("アプリ");
  if (f === "店舗") return t.domain.includes("店舗") || t.domain.includes("施設");
  return true;
}

function renderTickets() {
  const listEl = document.getElementById("ticketList");
  listEl.innerHTML = "";
  const maxImpact = Math.max(...tickets.map(t => t.estimated_impact_jpy));

  tickets.filter(t => matchDomainFilter(t, currentFilter)).forEach(t => {
    const div = document.createElement("div");
    div.className = "ticket-item" + (t.ticket_id === selectedTicketId ? " selected" : "");
    const barW = Math.max(4, (t.estimated_impact_jpy / maxImpact) * 100);
    div.innerHTML = `
      <div class="ticket-top">
        <div class="ticket-badges">
          <span class="rank-circle mono">#${t.priority_rank}</span>
          <span class="sev-badge sev-${t.severity}">${t.severity}</span>
          <span class="mono" style="font-size:11.5px;color:var(--text-muted);">${t.ticket_id}</span>
          <span style="font-size:11.5px;font-weight:700;color:var(--fabric-teal);">${t.domain}</span>
        </div>
        <span class="status-pill st-${t.status}">${t.status}</span>
      </div>
      <div class="ticket-title">${t.title}</div>
      <div class="ticket-meta">
        <span>担当: <b>${t.owner_department}</b> ｜ 検知: ${t.detected_lead_time}</span>
        <span class="impact-num mono">${fmtJPY(t.estimated_impact_jpy)}</span>
      </div>
      <div class="impact-bar-bg"><div class="impact-bar-fg" style="width:${barW.toFixed(1)}%;"></div></div>
    `;
    div.addEventListener("click", () => {
      selectedTicketId = t.ticket_id;
      renderTickets();
      renderSelectedDrawer();
    });
    listEl.appendChild(div);
  });
}

function renderSelectedDrawer() {
  const t = tickets.find(x => x.ticket_id === selectedTicketId) || tickets[0];
  const box = document.getElementById("selectedTicketDetail");
  box.innerHTML = `
    <div class="detail-row">
      <div class="detail-key">対象チケット / エンティティ</div>
      <div><b class="mono">${t.ticket_id}</b> — ${t.target_entity}</div>
    </div>
    <div class="detail-row">
      <div class="detail-key">推定金額インパクト算出根拠 (${t.impact_type})</div>
      <div class="mono" style="color:var(--accent);font-weight:700;">${fmtJPY(t.estimated_impact_jpy)}</div>
      <div style="font-size:11.5px;color:var(--text-secondary);">${t.impact_formula}</div>
    </div>
    <div class="detail-row">
      <div class="detail-key">データ横断エビデンス</div>
      <div>${t.evidence_summary}</div>
    </div>
    <div class="detail-row">
      <div class="detail-key">推奨ネクストアクション</div>
      <div style="color:var(--fabric-teal);font-weight:600;">${t.recommended_action}</div>
    </div>
  `;
  document.getElementById("inpDept").value = t.owner_department;
  const actionSel = document.getElementById("inpActionType");
  if (t.domain.includes("法人営業")) actionSel.value = "B2B_INSIDE_SALES_CALL";
  else if (t.domain.includes("アプリ")) actionSel.value = "VIP_APOLOGY_COUPON_500";
  else if (t.domain.includes("施設")) actionSel.value = "BEMS_REMOTE_RESET_26C";
  else if (t.domain.includes("人事")) actionSel.value = "HR_STORE_AUDIT_DISPATCH";
  else actionSel.value = "EMERGENCY_MAINT_WO";
  document.getElementById("inpComment").value = t.recommended_action;
}

function renderAuditConsole() {
  const el = document.getElementById("sqlAuditConsole");
  el.innerHTML = auditLogs.map(l => `
    <div class="sql-entry">
      <div style="color:#38bdf8;">[${l.ts}] ${l.msg}</div>
      <div style="color:#94a3b8;word-break:break-all;">${l.sql}</div>
    </div>
  `).join("");
}

document.getElementById("udfForm").addEventListener("submit", (e) => {
  e.preventDefault();
  const t = tickets.find(x => x.ticket_id === selectedTicketId);
  if (!t) return;
  const newStatus = document.getElementById("inpStatus").value;
  const actionType = document.getElementById("inpActionType").value;
  const email = document.getElementById("inpEmail").value;
  const comment = document.getElementById("inpComment").value;

  t.status = newStatus;
  const now = new Date().toISOString().replace("T", " ").slice(0, 19);
  auditLogs.unshift({
    ts: now,
    msg: `UDF dispatch_triage_ticket("${t.ticket_id}") -> 200 OK (${newStatus})`,
    sql: `MERGE dbo.action_tickets USING (SELECT '${t.ticket_id}') ON ... SET status='${newStatus}', action_type='${actionType}', assignee='${email}', impact=${t.estimated_impact_jpy}; INSERT INTO dbo.ticket_audit_log ...`
  });

  updateDispatchedProgress();
  renderTickets();
  renderAuditConsole();
});

document.getElementById("btnResetSim").addEventListener("click", () => {
  tickets.forEach(t => { t.status = "OPEN"; });
  auditLogs.splice(0, auditLogs.length - 1);
  updateDispatchedProgress();
  renderTickets();
  renderAuditConsole();
});

document.getElementById("domainFilters").addEventListener("click", (e) => {
  const btn = e.target.closest(".chip");
  if (!btn) return;
  document.querySelectorAll("#domainFilters .chip").forEach(c => c.classList.remove("active"));
  btn.classList.add("active");
  currentFilter = btn.dataset.filter;
  renderTickets();
});

// Tabs
document.querySelectorAll(".tab-btn").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach(p => p.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById(btn.dataset.tab).classList.add("active");
  });
});

// Theme Toggle
document.getElementById("btnThemeToggle").addEventListener("click", () => {
  const html = document.documentElement;
  html.dataset.theme = html.dataset.theme === "dark" ? "light" : "dark";
});

// ============================================================================
// TAB 2: Interactive SVG Chart for IoT Sensor Drift
// ============================================================================
function renderIoTChart(seriesKey) {
  const d = DATA.pillar2_iot_quality_logistics.drift_detections[seriesKey];
  const svg = document.getElementById("iotSvg");
  const tooltip = document.getElementById("iotTooltip");
  const banner = document.getElementById("iotInsightBanner");

  // Filter window around baseline & fault for crisp visualization
  let pts = d.daily_series;
  if (seriesKey.startsWith("GRD_01")) pts = pts.filter(p => p.date >= "2026-05-10" && p.date <= "2026-06-26");
  else if (seriesKey.startsWith("RST_02")) pts = pts.filter(p => p.date >= "2026-06-10" && p.date <= "2026-07-28");
  else pts = pts.filter(p => p.date >= "2026-08-10" && p.date <= "2026-10-03");

  const W = 960, H = 320, padL = 64, padR = 28, padT = 26, padB = 42;
  const plotW = W - padL - padR, plotH = H - padT - padB;

  const vals = pts.map(p => p.value);
  let yMin = Math.min(...vals, d.baseline_mean - 3 * d.baseline_std);
  let yMax = Math.max(...vals, d.baseline_mean + 3 * d.baseline_std);
  if (d.static_alarm_threshold !== null) {
    // Include static threshold if within reasonable distance so RST-02 245C gap is visible!
    if (Math.abs(d.static_alarm_threshold - d.baseline_mean) < 40) {
      yMax = Math.max(yMax, d.static_alarm_threshold * 1.01);
      yMin = Math.min(yMin, d.static_alarm_threshold * 0.99);
    }
  }
  const ySpan = Math.max(yMax - yMin, 1e-3);
  yMin -= ySpan * 0.08;
  yMax += ySpan * 0.1;

  const xOf = i => padL + (i / Math.max(1, pts.length - 1)) * plotW;
  const yOf = v => padT + (1 - (v - yMin) / (yMax - yMin)) * plotH;

  let html = "";
  // Grid lines
  for (let g = 0; g <= 4; g++) {
    const gv = yMin + (g / 4) * (yMax - yMin);
    const gy = yOf(gv);
    html += `<line x1="${padL}" y1="${gy}" x2="${W - padR}" y2="${gy}" stroke="var(--chart-grid)" stroke-width="1"/>`;
    html += `<text x="${padL - 8}" y="${gy + 4}" text-anchor="end" fill="var(--text-muted)" font-size="11">${gv.toFixed(2)}</text>`;
  }

  // Baseline Z=2.5 threshold line
  const isFalling = seriesKey.includes("PKG_01_seal");
  const zThreshVal = isFalling ? (d.baseline_mean - 2.5 * d.baseline_std) : (d.baseline_mean + 2.5 * d.baseline_std);
  const yZ = yOf(zThreshVal);
  html += `<line x1="${padL}" y1="${yZ}" x2="${W - padR}" y2="${yZ}" stroke="#14b8a6" stroke-dasharray="5,4" stroke-width="1.6"/>`;
  html += `<text x="${padL + 6}" y="${yZ - 5}" fill="#14b8a6" font-size="11" font-weight="700">統計的ドリフト閾値 (Z=2.5: ${zThreshVal.toFixed(2)})</text>`;

  // Static alarm threshold line if visible
  if (d.static_alarm_threshold !== null && d.static_alarm_threshold >= yMin && d.static_alarm_threshold <= yMax) {
    const ySt = yOf(d.static_alarm_threshold);
    html += `<line x1="${padL}" y1="${ySt}" x2="${W - padR}" y2="${ySt}" stroke="#f43f5e" stroke-dasharray="3,3" stroke-width="1.5"/>`;
    html += `<text x="${W - padR - 6}" y="${ySt - 5}" text-anchor="end" fill="#f43f5e" font-size="11" font-weight="700">従来の固定警報閾値 (${d.static_alarm_threshold})</text>`;
  }

  // Vertical markers for First Z>2.5 date & Fault date
  const alertIdx = pts.findIndex(p => p.date === d.first_z25_date);
  if (alertIdx >= 0) {
    const ax = xOf(alertIdx);
    html += `<line x1="${ax}" y1="${padT}" x2="${ax}" y2="${H - padB}" stroke="#f59e0b" stroke-width="2"/>`;
    html += `<text x="${ax + 5}" y="${padT + 13}" fill="#f59e0b" font-size="11" font-weight="800">予兆検知 ${d.first_z25_date} (${d.lead_time_days_z25}日前)</text>`;
  }
  const faultIdx = pts.findIndex(p => p.date === d.fault_date);
  if (faultIdx >= 0) {
    const fx = xOf(faultIdx);
    html += `<line x1="${fx}" y1="${padT}" x2="${fx}" y2="${H - padB}" stroke="#f43f5e" stroke-width="2.2"/>`;
    html += `<text x="${fx - 5}" y="${padT + 28}" text-anchor="end" fill="#f43f5e" font-size="11" font-weight="800">故障停止 ${d.fault_date}</text>`;
  }

  // Line path
  const pathD = pts.map((p, i) => `${i === 0 ? "M" : "L"}${xOf(i).toFixed(1)},${yOf(p.value).toFixed(1)}`).join(" ");
  html += `<path d="${pathD}" fill="none" stroke="#38bdf8" stroke-width="2.4"/>`;

  // X-axis labels & interactive points
  const step = Math.max(1, Math.floor(pts.length / 8));
  pts.forEach((p, i) => {
    const cx = xOf(i), cy = yOf(p.value);
    if (i % step === 0 || i === pts.length - 1) {
      html += `<text x="${cx}" y="${H - 14}" text-anchor="middle" fill="var(--text-muted)" font-size="10.5">${p.date.slice(5)}</text>`;
    }
    const isAnom = p.z_score > 2.5 && p.date <= d.fault_date;
    const col = p.date === d.fault_date ? "#f43f5e" : (isAnom ? "#f59e0b" : "#38bdf8");
    const rad = isAnom ? 4.2 : 2.8;
    html += `<circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="${rad}" fill="${col}" class="iot-pt" data-idx="${i}"/>`;
  });

  svg.innerHTML = html;

  svg.querySelectorAll(".iot-pt").forEach(c => {
    c.addEventListener("mouseenter", (ev) => {
      const p = pts[Number(c.dataset.idx)];
      tooltip.style.display = "block";
      tooltip.innerHTML = `${p.date} ｜ 実測: <b>${p.value}</b> ｜ Z=${p.z_score >= 0 ? "+" : ""}${p.z_score}`;
      const rect = document.getElementById("iotChartWrap").getBoundingClientRect();
      tooltip.style.left = Math.min(rect.width - 240, Math.max(10, ev.clientX - rect.left + 12)) + "px";
      tooltip.style.top = Math.max(10, ev.clientY - rect.top - 36) + "px";
    });
    c.addEventListener("mouseleave", () => { tooltip.style.display = "none"; });
  });

  const staticTxt = d.static_alarm_first_date
    ? `固定閾値(${d.static_alarm_threshold})発報: ${d.static_alarm_first_date} (${d.lead_time_days_static_alarm}日前)`
    : `固定閾値(${d.static_alarm_threshold ?? "なし"})は故障当日まで一度も発報せず見逃し`;
  banner.innerHTML = `
    <b>${d.equipment_id} (${d.equipment_name}) — ${d.metric}</b><br>
    ベースライン平均: <span class="mono">${d.baseline_mean} ± ${d.baseline_std}</span> ｜
    <b>Z&gt;2.5 初回検知: <span class="mono" style="color:var(--high);">${d.first_z25_date} (${d.lead_time_days_z25}日前, 値=${d.first_z25_value}, Z=+${d.first_z25_score})</span></b> ｜
    ${staticTxt}
  `;
}

document.getElementById("iotSeriesSelector").addEventListener("click", (e) => {
  const btn = e.target.closest(".chip");
  if (!btn) return;
  document.querySelectorAll("#iotSeriesSelector .chip").forEach(c => c.classList.remove("active"));
  btn.classList.add("active");
  renderIoTChart(btn.dataset.series);
});

function renderIoTTablesAndDelayChart() {
  const det = DATA.pillar2_iot_quality_logistics.drift_detections;
  const rows = [
    det.CHL_01_chilled_water_temp,
    det.GRD_01_vibration,
    det.RST_02_exhaust_temp,
    det.PKG_01_seal_temp_steady_state,
    det.PKG_01_seal_temp_naive
  ];
  document.getElementById("iotSummaryTable").innerHTML = `
    <thead>
      <tr><th>設備 / 指標</th><th>故障日</th><th>Z&gt;2.5 初回検知</th><th>先行日数</th><th>固定警報先行</th></tr>
    </thead>
    <tbody>
      ${rows.map(r => `
        <tr>
          <td><b>${r.equipment_id}</b><br><span style="color:var(--text-secondary);font-size:11px;">${r.metric}</span></td>
          <td class="mono">${r.fault_date}</td>
          <td class="mono">${r.first_z25_date} (Z=+${r.first_z25_score})</td>
          <td><b style="color:var(--accent);">${r.lead_time_days_z25}日前</b></td>
          <td class="mono">${r.lead_time_days_static_alarm !== null ? r.lead_time_days_static_alarm + "日前" : "未発報(見逃し)"}</td>
        </tr>
      `).join("")}
    </tbody>
  `;

  // EC Monthly Delay Bar Chart
  const delays = Object.entries(DATA.pillar2_iot_quality_logistics.ec_delivery_and_pkg_linkage.ec_delays_2026_monthly);
  const maxD = Math.max(...delays.map(x => x[1]));
  const W = 520, H = 235, padL = 42, padB = 34, padT = 22, padR = 16;
  const bw = (W - padL - padR) / delays.length;
  let svg = "";
  delays.forEach(([ym, cnt], idx) => {
    const bh = (cnt / maxD) * (H - padT - padB);
    const x = padL + idx * bw + 6;
    const y = H - padB - bh;
    const col = ym === "2026-07" ? "#f43f5e" : (ym === "2026-06" ? "#f59e0b" : "#38bdf8");
    svg += `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${(bw - 12).toFixed(1)}" height="${bh.toFixed(1)}" rx="4" fill="${col}"/>`;
    svg += `<text x="${(x + (bw - 12)/2).toFixed(1)}" y="${(y - 5).toFixed(1)}" text-anchor="middle" fill="var(--text-primary)" font-size="10.5" font-weight="700">${cnt}</text>`;
    svg += `<text x="${(x + (bw - 12)/2).toFixed(1)}" y="${H - 14}" text-anchor="middle" fill="var(--text-muted)" font-size="10.5">${ym.slice(5)}月</text>`;
  });
  document.getElementById("ecDelaySvg").innerHTML = svg;
}

// ============================================================================
// TAB 3: CS NLP & B2B Salvage
// ============================================================================
function renderCSTab() {
  const p1 = DATA.pillar1_cs_intelligence;
  const dist = Object.entries(p1.unlabeled_1271_inferred_distribution);
  const maxC = Math.max(...dist.map(x => x[1]));
  let svg = "";
  dist.forEach(([cat, cnt], i) => {
    const y = 14 + i * 23;
    const w = (cnt / maxC) * 300;
    const col = (cat === "法人・大口" || cat === "商品品質" || cat === "アプリ・会員") ? "#14b8a6" : "#38bdf8";
    svg += `<text x="118" y="${y + 12}" text-anchor="end" fill="var(--text-primary)" font-size="11.5" font-weight="600">${cat}</text>`;
    svg += `<rect x="126" y="${y}" width="${w.toFixed(1)}" height="16" rx="4" fill="${col}"/>`;
    svg += `<text x="${(132 + w).toFixed(1)}" y="${y + 12}" fill="var(--text-secondary)" font-size="11" font-weight="700">${cnt}件</text>`;
  });
  document.getElementById("csCatSvg").innerHTML = svg;

  document.getElementById("lotRescueTable").innerHTML = `
    <thead><tr><th>問い合わせID</th><th>本文中の生表記</th><th>正規化ロットID</th><th>照合方式</th><th>件名</th></tr></thead>
    <tbody>
      ${p1.entity_extraction.lot_newly_extracted_examples.map(e => `
        <tr>
          <td class="mono">${e.inquiry_id}</td>
          <td class="mono" style="color:var(--high);">${e.raw_mention}</td>
          <td class="mono" style="color:var(--accent);font-weight:700;">${e.normalized_lot_id}</td>
          <td><span class="tag-ai">${e.match_type}</span></td>
          <td>${e.subject}</td>
        </tr>
      `).join("")}
    </tbody>
  `;

  document.getElementById("b2bUnlinkedTable").innerHTML = `
    <thead><tr><th>ID / 受付日</th><th>区分</th><th>規模</th><th>会員ID</th><th>期待回復額</th></tr></thead>
    <tbody>
      ${p1.b2b_hot_leads.unlinked_leads_sample.map(x => `
        <tr>
          <td class="mono">${x.inquiry_id}<br><span style="color:var(--text-muted);">${x.received_at.slice(0,10)}</span></td>
          <td>${x.inquiry_subtype} ${x.was_unclassified ? '<span class="tag-ai">未分類救出</span>' : ''}</td>
          <td class="mono">${x.scale_extracted}</td>
          <td class="mono">${x.customer_id ? `${x.customer_id} (${x.member_rank})` : '-'}</td>
          <td class="mono" style="font-weight:700;color:var(--accent);">${fmtJPY(x.expected_recovery_jpy)}</td>
        </tr>
      `).join("")}
    </tbody>
  `;

  document.getElementById("b2bStalledTable").innerHTML = `
    <thead><tr><th>リードID</th><th>企業名 (規模)</th><th>状態</th><th>スコア</th><th>期待受注額</th></tr></thead>
    <tbody>
      ${p1.b2b_hot_leads.stalled_crm_leads_sample.map(x => `
        <tr>
          <td class="mono">${x.lead_id}<br><span style="color:var(--text-muted);">${x.inquiry_id}</span></td>
          <td><b>${x.company_name}</b> (${x.employee_band}) ${x.was_unclassified_in_cs ? '<span class="tag-ai">CS未分類</span>' : ''}</td>
          <td>${x.status}</td>
          <td class="mono"><b>${x.lead_score}</b></td>
          <td class="mono" style="font-weight:700;color:var(--accent);">${fmtJPY(x.expected_recovery_jpy)}</td>
        </tr>
      `).join("")}
    </tbody>
  `;
}

// ============================================================================
// TAB 4: App Victims & Store Anomalies
// ============================================================================
function renderAppAndStoreTab() {
  const app = DATA.pillar3_app_json_and_store_ops.app_logs_integration;
  document.getElementById("appVictimsTable").innerHTML = `
    <thead><tr><th>顧客ID</th><th>ランク</th><th>都道府県</th><th>失敗回数</th><th>復元カゴ落ち額</th><th>メール許諾</th></tr></thead>
    <tbody>
      ${app.android_540_identified_victims.map(v => `
        <tr>
          <td class="mono"><b>${v.customer_id}</b></td>
          <td><span class="sev-badge ${v.member_rank==='プラチナ'?'sev-CRITICAL':'sev-HIGH'}">${v.member_rank}</span></td>
          <td>${v.prefecture}</td>
          <td class="mono">${v.failed_sessions}回</td>
          <td class="mono" style="font-weight:700;color:var(--accent);">${fmtJPY(v.lost_cart_incl_jpy)}</td>
          <td>${v.mail_opt_in ? '<span class="tag-ai">配信可</span>' : '<span style="color:var(--text-muted);">不可(アプリPush)</span>'}</td>
        </tr>
      `).join("")}
    </tbody>
  `;

  const st = DATA.pillar3_app_json_and_store_ops.store_anomalies;
  document.getElementById("storeCardsContainer").innerHTML = `
    <div class="detail-box" style="margin-bottom:0;">
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <b>S04 ${st.S04_shinjuku.store_name} — 大量離職×未申請残業×提供遅延の複合危機</b>
        <span class="sev-badge sev-HIGH">リスク額 ${fmtJPY(st.S04_shinjuku.estimated_hr_turnover_and_ot_risk_jpy)}</span>
      </div>
      <div style="margin-top:6px;color:var(--text-secondary);">
        ・累計退職 <b>${st.S04_shinjuku.resigned_staff}名 / 総在籍${st.S04_shinjuku.total_roster}名（年間換算離職率 ${st.S04_shinjuku.annualized_turnover_rate_pct}%）</b>、退職理由の68%（15名）が「人間関係」。<br>
        ・正社員/契約社員の未申請残業が <b>${st.S04_shinjuku.unrequested_overtime_minutes.toLocaleString()}分（${st.S04_shinjuku.unrequested_overtime_hours}時間）</b> 発生し、CSに「提供が遅い（20分待ち）」等の苦情 <b>${st.S04_shinjuku.cs_slow_service_complaints}件</b> が直結。
      </div>
    </div>

    <div class="detail-box" style="margin-bottom:0;">
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <b>S07 ${st.S07_minatomirai.store_name} — 冷房22.0℃固定放置による電力浪費＆「寒い」苦情</b>
        <span class="sev-badge sev-MEDIUM">過剰電力費 ${fmtJPY(st.S07_minatomirai.summer_excess_cost_jpy)} (+客席離反)</span>
      </div>
      <div style="margin-top:6px;color:var(--text-secondary);">
        ・<span class="mono">${st.S07_minatomirai.override_timestamp}</span> 店長手動変更後、BEMS自動復帰値自体が22.0℃に固定化。<br>
        ・7〜8月合計で前年比 <b>+${st.S07_minatomirai.summer_excess_kwh.toLocaleString()} kWh</b> を超過消費し、CSに「店内が寒い」苦情が <b>${st.S07_minatomirai.cs_cold_complaints_count}件</b> 集中。
      </div>
    </div>

    <div class="detail-box" style="margin-bottom:0;">
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <b>S10 ${st.S10_kyoto_shijo.store_name} — 24日間連続・夜間空調「運転停止」スケジュール欠落</b>
        <span class="sev-badge sev-LOW">過剰電力費 ${fmtJPY(st.S10_kyoto_shijo.excess_night_cost_jpy)}</span>
      </div>
      <div style="margin-top:6px;color:var(--text-secondary);">
        ・<span class="mono">${st.S10_kyoto_shijo.date_range}</span> の <b>${st.S10_kyoto_shijo.missing_stop_days_count}日間</b>、閉店後の空調停止ログが完全欠落。<br>
        ・夜間電力が平常 <b>${st.S10_kyoto_shijo.night_kwh_mean_baseline} kWh/夜 → ${st.S10_kyoto_shijo.night_kwh_mean_anomaly} kWh/夜</b> へ跳ね上がり、計 <b>+${st.S10_kyoto_shijo.excess_night_kwh} kWh</b> を浪費。
      </div>
    </div>
  `;
}

// Boot
initKPIs();
renderTickets();
renderSelectedDrawer();
renderAuditConsole();
renderIoTChart("RST_02_exhaust_temp");
renderIoTTablesAndDelayChart();
renderCSTab();
renderAppAndStoreTab();
</script>
</body>
</html>
"""


def main() -> None:
    with open(METRICS_PATH, encoding="utf-8") as f:
        metrics = json.load(f)

    compact_json = json.dumps(metrics, ensure_ascii=False, separators=(",", ":"))
    html_out = HTML_TEMPLATE.replace("__METRICS_JSON_PLACEHOLDER__", compact_json)

    with open(HTML_OUT_PATH, "w", encoding="utf-8") as out_f:
        out_f.write(html_out)

    size_kb = os.path.getsize(HTML_OUT_PATH) / 1024.0
    print(f"[OK] Built standalone HTML preview ({size_kb:.1f} KB) -> {HTML_OUT_PATH}")


if __name__ == "__main__":
    main()
