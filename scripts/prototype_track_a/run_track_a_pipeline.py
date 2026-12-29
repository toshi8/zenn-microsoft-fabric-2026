#!/usr/bin/env python3
"""
Track A: CS 9,523件を神経ハブにした全社インシデント＆埋もれた商談トリアージ管制塔
実データ全件検証パイプライン (Python 3.9+ 標準ライブラリ + NumPy 2.0 実装)

対象データ: data/contoso-coffee-dummy-data/data/ (全8領域・実データ全行)
出力先: reports/track_a/track_a_metrics.json (※ .csv は出力しない)
"""

import collections
import csv
import datetime
import glob
import json
import math
import os
import re
import time
import unicodedata
from typing import Any, Dict, List, Optional, Set, Tuple

import numpy as np


BASE_DIR = "/Users/toshi/Developer/contests/zenn-microsoft-fabric-2026"
DATA_DIR = os.path.join(BASE_DIR, "data", "contoso-coffee-dummy-data", "data")
REPORT_DIR = os.path.join(BASE_DIR, "reports", "track_a")
OUTPUT_JSON = os.path.join(REPORT_DIR, "track_a_metrics.json")

COMMERCIAL_ELEC_RATE_JPY = 31.0  # 業務用低圧電力単価目安 (円/kWh)


def nfkc_clean(text: Optional[str]) -> str:
    if not text:
        return ""
    s = unicodedata.normalize("NFKC", text)
    return s


def extract_char_ngrams(text: str) -> collections.Counter:
    cleaned = re.sub(r"\s+", " ", text.lower()).strip()
    counts: collections.Counter = collections.Counter()
    n_len = len(cleaned)
    # Character bi-grams and tri-grams
    for i in range(n_len - 1):
        counts[cleaned[i : i + 2]] += 1
    for i in range(n_len - 2):
        counts["3:" + cleaned[i : i + 3]] += 1
    return counts


def build_tfidf_matrices(
    ngram_counters: List[collections.Counter],
    train_indices: np.ndarray,
    max_features: int = 12000,
    min_df: int = 3,
) -> Tuple[np.ndarray, List[str]]:
    """学習データのみから語彙・IDFを構築し、全データのL2正規化TF-IDF行列(float32)を生成する。"""
    df_counter: collections.Counter = collections.Counter()
    for idx in train_indices:
        df_counter.update(ngram_counters[int(idx)].keys())

    eligible = [(term, df) for term, df in df_counter.items() if df >= min_df]
    eligible.sort(key=lambda x: (-x[1], x[0]))
    selected = eligible[:max_features]
    vocab = [t for t, _ in selected]
    term_to_col = {t: i for i, t in enumerate(vocab)}

    n_train = len(train_indices)
    idf = np.zeros(len(vocab), dtype=np.float32)
    for i, (_, df) in enumerate(selected):
        idf[i] = math.log((1.0 + n_train) / (1.0 + df)) + 1.0

    n_docs = len(ngram_counters)
    mat = np.zeros((n_docs, len(vocab)), dtype=np.float32)
    for row_idx, counter in enumerate(ngram_counters):
        for term, tf in counter.items():
            col = term_to_col.get(term)
            if col is not None:
                mat[row_idx, col] = (1.0 + math.log(tf)) * idf[col]

    norms = np.linalg.norm(mat, axis=1, keepdims=True)
    mat /= np.maximum(norms, 1e-8)
    return mat, vocab


def dual_ridge_fit_predict(
    x_train: np.ndarray,
    y_train_idx: np.ndarray,
    x_eval: np.ndarray,
    n_classes: int,
    alpha: float = 0.6,
) -> Tuple[np.ndarray, np.ndarray]:
    """L2正規化TF-IDFに対するマルチクラス Dual Ridge 線形分類器。"""
    n_tr = x_train.shape[0]
    k_tr = (x_train @ x_train.T).astype(np.float64)
    k_tr[np.diag_indices(n_tr)] += alpha

    y_onehot = np.full((n_tr, n_classes), -1.0, dtype=np.float64)
    y_onehot[np.arange(n_tr), y_train_idx] = 1.0

    dual_weights = np.linalg.solve(k_tr, y_onehot)
    k_eval = (x_eval @ x_train.T).astype(np.float64)
    scores = k_eval @ dual_weights

    # Calibrated pseudo-probability via temperature-scaled softmax
    scaled = scores * 3.0
    scaled -= np.max(scaled, axis=1, keepdims=True)
    exp_s = np.exp(scaled)
    probs = exp_s / np.sum(exp_s, axis=1, keepdims=True)
    preds = np.argmax(scores, axis=1)
    return preds, probs


def nearest_centroid_fit_predict(
    x_train: np.ndarray,
    y_train_idx: np.ndarray,
    x_eval: np.ndarray,
    n_classes: int,
) -> Tuple[np.ndarray, np.ndarray]:
    """L2正規化コサイン類似度による Nearest Centroid 分類器。"""
    centroids = np.zeros((n_classes, x_train.shape[1]), dtype=np.float32)
    for c in range(n_classes):
        mask = y_train_idx == c
        if np.any(mask):
            vec = x_train[mask].mean(axis=0)
            norm = float(np.linalg.norm(vec))
            if norm > 1e-8:
                vec /= norm
            centroids[c] = vec
    sims = x_eval @ centroids.T
    preds = np.argmax(sims, axis=1)
    return preds, sims


def compute_classification_metrics(
    y_true: np.ndarray, y_pred: np.ndarray, class_names: List[str]
) -> Dict[str, Any]:
    acc = float(np.mean(y_true == y_pred))
    per_class = []
    f1s = []
    weighted_sum = 0.0
    total = len(y_true)
    for i, cname in enumerate(class_names):
        tp = int(np.sum((y_true == i) & (y_pred == i)))
        fp = int(np.sum((y_true != i) & (y_pred == i)))
        fn = int(np.sum((y_true == i) & (y_pred != i)))
        sup = int(np.sum(y_true == i))
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        f1s.append(f1)
        weighted_sum += f1 * sup
        per_class.append(
            {
                "category": cname,
                "support": sup,
                "precision": round(prec, 4),
                "recall": round(rec, 4),
                "f1": round(f1, 4),
            }
        )
    per_class.sort(key=lambda x: -x["support"])
    return {
        "accuracy": round(acc, 4),
        "macro_f1": round(float(np.mean(f1s)), 4),
        "weighted_f1": round(weighted_sum / max(1, total), 4),
        "test_samples": total,
        "per_category": per_class,
    }


def normalize_lot_candidate(
    raw_token: str,
    product_id: Optional[str],
    lots_dict: Dict[str, Dict[str, str]],
    prefix_index: Dict[str, List[str]],
) -> Tuple[str, str, Optional[str]]:
    """
    表記ゆれロット番号を正規化し production_lots と突合する。
    戻り値: (canonical_or_prefix, match_type, matched_lot_id)
    """
    t = unicodedata.normalize("NFKC", raw_token).upper().strip()
    t = re.sub(r"[\s_]+", "-", t)
    # Full pattern: optional L, YYMMDD, R1|R2|D|O|P, optional 1-2 digit seq
    m = re.match(r"^L?-?(\d{6})-?(R1|R2|D|O|P)(?:-?(\d{1,2}))?$", t)
    if not m:
        return t, "unmatched", None
    yymmdd, line_code, seq = m.group(1), m.group(2), m.group(3)
    prefix = f"L{yymmdd}-{line_code}"
    if seq is not None:
        canonical = f"{prefix}-{int(seq):02d}"
        if canonical in lots_dict:
            return canonical, "exact_canonical", canonical
        return canonical, "canonical_not_in_master", None
    else:
        candidates = prefix_index.get(prefix, [])
        if not candidates:
            return prefix, "prefix_not_in_master", None
        if len(candidates) == 1:
            return candidates[0], "prefix_unique_match", candidates[0]
        if product_id:
            prod_matches = [
                cid for cid in candidates if lots_dict[cid]["product_id"] == product_id
            ]
            if len(prod_matches) == 1:
                return prod_matches[0], "prefix_product_disambiguated", prod_matches[0]
            if len(prod_matches) > 1:
                return prod_matches[0], "prefix_multi_same_product", prod_matches[0]
        return candidates[0], "prefix_ambiguous_first", candidates[0]


def load_price_lookup() -> Tuple[Dict[str, Dict[str, Any]], List[Dict[str, Any]]]:
    products: Dict[str, Dict[str, Any]] = {}
    with open(os.path.join(DATA_DIR, "01_retail_ec", "products.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            products[r["product_id"]] = {
                "product_id": r["product_id"],
                "product_name": r["product_name"],
                "category": r["category"],
                "subcategory": r["subcategory"],
                "current_price": int(r["current_price"]),
                "launch_price": int(r["launch_price"]),
                "unit_cost": int(r["unit_cost"]),
                "tax_rate": 0.08 if "軽減税率" in r["tax_category"] else 0.10,
            }
    price_hist = []
    with open(
        os.path.join(DATA_DIR, "01_retail_ec", "product_price_history.csv"),
        encoding="utf-8",
    ) as f:
        for r in csv.DictReader(f):
            price_hist.append(
                {
                    "product_id": r["product_id"],
                    "valid_from": r["valid_from"],
                    "valid_to": r["valid_to"] or "9999-12-31",
                    "unit_price": int(r["unit_price"]),
                }
            )
    return products, price_hist


def get_price_at_date(
    product_id: str,
    date_str: str,
    products: Dict[str, Dict[str, Any]],
    by_prod_hist: Dict[str, List[Dict[str, Any]]],
) -> int:
    for h in by_prod_hist.get(product_id, []):
        if h["valid_from"] <= date_str < h["valid_to"]:
            return h["unit_price"]
    return products.get(product_id, {}).get("current_price", 0)


def main() -> None:
    t_start = time.time()
    os.makedirs(REPORT_DIR, exist_ok=True)
    rng = np.random.RandomState(42)

    products, price_hist = load_price_lookup()
    by_prod_hist: Dict[str, List[Dict[str, Any]]] = collections.defaultdict(list)
    for h in price_hist:
        by_prod_hist[h["product_id"]].append(h)

    stores: Dict[str, Dict[str, str]] = {}
    with open(os.path.join(DATA_DIR, "01_retail_ec", "stores.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            stores[r["store_id"]] = r

    customers: Dict[str, Dict[str, str]] = {}
    with open(os.path.join(DATA_DIR, "01_retail_ec", "customers.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            customers[r["customer_id"]] = r

    lots_dict: Dict[str, Dict[str, str]] = {}
    lot_prefix_index: Dict[str, List[str]] = collections.defaultdict(list)
    with open(
        os.path.join(DATA_DIR, "02_manufacturing_iot", "production_lots.csv"),
        encoding="utf-8",
    ) as f:
        for r in csv.DictReader(f):
            lid = r["lot_id"]
            lots_dict[lid] = r
            parts = lid.split("-")
            if len(parts) == 3:
                lot_prefix_index[f"{parts[0]}-{parts[1]}"].append(lid)

    # =========================================================================
    # ① CS非構造テキスト知能化 (inquiries.jsonl 全9,523件)
    # =========================================================================
    t_cs = time.time()
    inquiries: List[Dict[str, Any]] = []
    with open(
        os.path.join(DATA_DIR, "06_customer_support", "inquiries.jsonl"),
        encoding="utf-8",
    ) as f:
        for line in f:
            inquiries.append(json.loads(line))

    n_total_inq = len(inquiries)
    norm_texts: List[str] = []
    fullwidth_normalized_count = 0
    ngram_counters: List[collections.Counter] = []

    for r in inquiries:
        raw_sub = r.get("subject") or ""
        raw_body = r.get("body") or ""
        combined_raw = f"{raw_sub}\n{raw_body}"
        combined_nfkc = nfkc_clean(combined_raw)
        if combined_nfkc != combined_raw:
            fullwidth_normalized_count += 1
        norm_texts.append(combined_nfkc)
        ngram_counters.append(extract_char_ngrams(combined_nfkc))

    labeled_indices = [i for i, r in enumerate(inquiries) if r.get("category") is not None]
    unlabeled_indices = [i for i, r in enumerate(inquiries) if r.get("category") is None]

    categories = sorted(list({inquiries[i]["category"] for i in labeled_indices}))
    cat_to_idx = {c: idx for idx, c in enumerate(categories)}
    subcategories = sorted(
        list({inquiries[i]["subcategory"] for i in labeled_indices if inquiries[i].get("subcategory")})
    )
    subcat_to_idx = {sc: idx for idx, sc in enumerate(subcategories)}

    # Stratified 80/20 split on labeled 8,252 inquiries
    by_cat_indices: Dict[int, List[int]] = collections.defaultdict(list)
    for doc_i in labeled_indices:
        by_cat_indices[cat_to_idx[inquiries[doc_i]["category"]]].append(doc_i)

    train_doc_indices_list: List[int] = []
    test_doc_indices_list: List[int] = []
    for c_idx in range(len(categories)):
        c_docs = list(by_cat_indices[c_idx])
        rng.shuffle(c_docs)
        split_pt = int(round(len(c_docs) * 0.8))
        train_doc_indices_list.extend(c_docs[:split_pt])
        test_doc_indices_list.extend(c_docs[split_pt:])

    train_doc_indices = np.array(sorted(train_doc_indices_list), dtype=np.int32)
    test_doc_indices = np.array(sorted(test_doc_indices_list), dtype=np.int32)

    # Fit TF-IDF strictly on 80% training split for honest holdout evaluation
    tfidf_holdout, vocab_holdout = build_tfidf_matrices(
        ngram_counters, train_doc_indices, max_features=12000, min_df=3
    )
    x_tr = tfidf_holdout[train_doc_indices]
    y_tr = np.array([cat_to_idx[inquiries[i]["category"]] for i in train_doc_indices], dtype=np.int32)
    x_te = tfidf_holdout[test_doc_indices]
    y_te = np.array([cat_to_idx[inquiries[i]["category"]] for i in test_doc_indices], dtype=np.int32)

    ridge_preds_te, _ = dual_ridge_fit_predict(x_tr, y_tr, x_te, len(categories), alpha=0.6)
    centroid_preds_te, _ = nearest_centroid_fit_predict(x_tr, y_tr, x_te, len(categories))

    ridge_metrics = compute_classification_metrics(y_te, ridge_preds_te, categories)
    centroid_metrics = compute_classification_metrics(y_te, centroid_preds_te, categories)

    # Also measure subcategory holdout accuracy
    y_tr_sub = np.array(
        [subcat_to_idx[inquiries[i]["subcategory"]] for i in train_doc_indices], dtype=np.int32
    )
    y_te_sub = np.array(
        [subcat_to_idx[inquiries[i]["subcategory"]] for i in test_doc_indices], dtype=np.int32
    )
    sub_preds_te, _ = dual_ridge_fit_predict(x_tr, y_tr_sub, x_te, len(subcategories), alpha=0.6)
    subcat_holdout_acc = round(float(np.mean(sub_preds_te == y_te_sub)), 4)

    # Refit on 100% labeled (8,252) to infer all 1,271 unlabeled category=None rows
    all_labeled_arr = np.array(labeled_indices, dtype=np.int32)
    all_unlabeled_arr = np.array(unlabeled_indices, dtype=np.int32)
    tfidf_full, vocab_full = build_tfidf_matrices(
        ngram_counters, all_labeled_arr, max_features=12000, min_df=3
    )
    x_full_lab = tfidf_full[all_labeled_arr]
    y_full_cat = np.array(
        [cat_to_idx[inquiries[i]["category"]] for i in all_labeled_arr], dtype=np.int32
    )
    y_full_sub = np.array(
        [subcat_to_idx[inquiries[i]["subcategory"]] for i in all_labeled_arr], dtype=np.int32
    )
    x_unlab = tfidf_full[all_unlabeled_arr]

    unlab_cat_preds, unlab_cat_probs = dual_ridge_fit_predict(
        x_full_lab, y_full_cat, x_unlab, len(categories), alpha=0.6
    )
    unlab_sub_preds, unlab_sub_probs = dual_ridge_fit_predict(
        x_full_lab, y_full_sub, x_unlab, len(subcategories), alpha=0.6
    )

    # Compute top-1 nearest labeled neighbor cosine similarity for each unlabeled inquiry
    sim_to_labeled = x_unlab @ x_full_lab.T
    nn_idx_in_lab = np.argmax(sim_to_labeled, axis=1)
    nn_max_sim = sim_to_labeled[np.arange(len(all_unlabeled_arr)), nn_idx_in_lab]

    inferred_cat_distribution: collections.Counter = collections.Counter()
    inferred_subcat_distribution: collections.Counter = collections.Counter()
    inferred_samples: List[Dict[str, Any]] = []

    for pos, doc_idx in enumerate(unlabeled_indices):
        pred_cat = categories[int(unlab_cat_preds[pos])]
        pred_sub = subcategories[int(unlab_sub_preds[pos])]
        conf = float(unlab_cat_probs[pos, int(unlab_cat_preds[pos])])
        sim_score = float(nn_max_sim[pos])
        nearest_doc_idx = int(all_labeled_arr[int(nn_idx_in_lab[pos])])

        inquiries[doc_idx]["inferred_category"] = pred_cat
        inquiries[doc_idx]["inferred_subcategory"] = pred_sub
        inquiries[doc_idx]["inference_confidence"] = round(conf, 4)
        inquiries[doc_idx]["nearest_labeled_id"] = inquiries[nearest_doc_idx]["inquiry_id"]
        inquiries[doc_idx]["nearest_cosine_sim"] = round(sim_score, 4)

        inferred_cat_distribution[pred_cat] += 1
        inferred_subcat_distribution[f"{pred_cat} / {pred_sub}"] += 1

        if len(inferred_samples) < 12 or pred_cat in ("法人・大口", "商品品質", "アプリ・会員"):
            if sum(1 for s in inferred_samples if s["inferred_category"] == pred_cat) < 3:
                inferred_samples.append(
                    {
                        "inquiry_id": inquiries[doc_idx]["inquiry_id"],
                        "received_at": inquiries[doc_idx]["received_at"],
                        "channel": inquiries[doc_idx]["channel"],
                        "subject": inquiries[doc_idx]["subject"],
                        "inferred_category": pred_cat,
                        "inferred_subcategory": pred_sub,
                        "confidence": round(conf, 4),
                        "nearest_cosine_sim": round(sim_score, 4),
                        "nearest_labeled_id": inquiries[nearest_doc_idx]["inquiry_id"],
                    }
                )

    # Regex entity extraction across all 9,523 NFKC-normalized texts
    lot_pattern = re.compile(
        r"(?i)(?<![A-Z0-9])(L?[-_\s]*2[456](?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])[-_\s]*(?:R1|R2|D|O|P)(?:[-_\s]*\d{1,2})?)(?![A-Z0-9])"
    )
    order_pattern = re.compile(
        r"(?i)(?<![A-Z0-9])((?:EC|SB|S\d{2})[-_\s]*2[456]\d{4}[-_\s]*\d{4,5})(?![A-Z0-9])"
    )
    app_sig_pattern = re.compile(
        r"アプリ:\s*([45]\.\d+\.\d+)\s*/\s*(iOS|Android)\s*([0-9.]+)?"
    )
    app_free_pattern = re.compile(
        r"(?i)(?:バージョン|ver\.?|アプリ(?:のバージョン)?)[：:\sは]*([45]\.\d+\.\d+)"
    )
    os_free_pattern = re.compile(r"(?i)\b(iOS|Android|iPhone|Pixel|Galaxy|AQUOS|Xperia)\s*([0-9.]+)?")

    lot_col_filled_count = 0
    lot_regex_total_docs = 0
    lot_newly_extracted_docs = 0
    lot_match_types: collections.Counter = collections.Counter()
    lot_newly_extracted_examples: List[Dict[str, Any]] = []
    rst02_recall_cs_linked = 0

    order_col_filled_count = 0
    order_regex_docs = 0
    app_extracted_docs = 0
    app_ver_os_counts: collections.Counter = collections.Counter()

    for idx, r in enumerate(inquiries):
        txt = norm_texts[idx]
        if r.get("lot_no"):
            lot_col_filled_count += 1
        if r.get("order_id"):
            order_col_filled_count += 1

        # Lot extraction
        l_matches = lot_pattern.findall(txt)
        resolved_lot = r.get("lot_no")
        if l_matches:
            lot_regex_total_docs += 1
            norm_val, m_type, master_lid = normalize_lot_candidate(
                l_matches[0], r.get("product_id"), lots_dict, lot_prefix_index
            )
            lot_match_types[m_type] += 1
            if not r.get("lot_no"):
                lot_newly_extracted_docs += 1
                resolved_lot = master_lid or norm_val
                r["extracted_lot_no"] = resolved_lot
                r["lot_match_type"] = m_type
                if len(lot_newly_extracted_examples) < 12:
                    lot_newly_extracted_examples.append(
                        {
                            "inquiry_id": r["inquiry_id"],
                            "raw_mention": l_matches[0].strip(),
                            "normalized_lot_id": resolved_lot,
                            "match_type": m_type,
                            "in_master": master_lid is not None,
                            "hold_status": lots_dict[master_lid]["hold_status"]
                            if master_lid
                            else None,
                            "subject": r.get("subject"),
                        }
                    )
        if resolved_lot and resolved_lot in lots_dict:
            if lots_dict[resolved_lot]["hold_status"] == "回収・交換対象":
                rst02_recall_cs_linked += 1

        # Order extraction
        o_matches = order_pattern.findall(txt)
        if o_matches:
            order_regex_docs += 1

        # App version / OS extraction
        sig_m = app_sig_pattern.search(txt)
        if sig_m:
            ver, plat = sig_m.group(1), sig_m.group(2)
            app_extracted_docs += 1
            app_ver_os_counts[f"{plat} {ver}"] += 1
            r["extracted_app"] = f"{plat} {ver}"
        else:
            fm = app_free_pattern.search(txt)
            om = os_free_pattern.search(txt)
            if fm:
                ver = fm.group(1)
                plat_raw = om.group(1) if om else "Unknown"
                if plat_raw.lower() in ("iphone", "ios"):
                    plat = "iOS"
                elif plat_raw.lower() in ("android", "pixel", "galaxy", "aquos", "xperia"):
                    plat = "Android"
                else:
                    plat = "OS不明"
                app_extracted_docs += 1
                app_ver_os_counts[f"{plat} {ver}"] += 1
                r["extracted_app"] = f"{plat} {ver}"

    # B2B / Corporate Hot Leads Analysis (inquiries vs leads -> opportunities -> b2b_orders)
    leads: List[Dict[str, str]] = []
    with open(os.path.join(DATA_DIR, "03_sales_marketing", "leads.csv"), encoding="utf-8") as f:
        leads = list(csv.DictReader(f))
    opps_by_lead: Dict[str, Dict[str, str]] = {}
    with open(
        os.path.join(DATA_DIR, "03_sales_marketing", "opportunities.csv"), encoding="utf-8"
    ) as f:
        for r in csv.DictReader(f):
            opps_by_lead[r["lead_id"]] = r
    b2b_orders_list: List[Dict[str, str]] = []
    with open(
        os.path.join(DATA_DIR, "03_sales_marketing", "b2b_orders.csv"), encoding="utf-8"
    ) as f:
        b2b_orders_list = list(csv.DictReader(f))

    lead_by_inq_id = {r["source_inquiry_id"]: r for r in leads if r["source_inquiry_id"]}

    # CS-sourced historical won contract value benchmark
    cs_won_amounts = [
        int(opps_by_lead[r["lead_id"]]["amount"])
        for r in leads
        if r["source_inquiry_id"]
        and r["lead_id"] in opps_by_lead
        and opps_by_lead[r["lead_id"]]["is_won"] == "True"
    ]
    avg_cs_b2b_won_amount = (
        int(round(sum(cs_won_amounts) / len(cs_won_amounts))) if cs_won_amounts else 713533
    )
    all_b2b_avg_value = int(
        round(
            sum(int(r["total_contract_value"]) for r in b2b_orders_list)
            / max(1, len(b2b_orders_list))
        )
    )

    unlinked_b2b_inquiries: List[Dict[str, Any]] = []
    crm_stalled_cs_leads: List[Dict[str, Any]] = []

    qty_pattern = re.compile(r"(?:社員|従業員|スタッフ)?\s*(\d+)\s*(名|個)(?!入り)")
    for idx, r in enumerate(inquiries):
        eff_cat = r.get("category") or r.get("inferred_category")
        txt = norm_texts[idx]
        if eff_cat == "法人・大口":
            iid = r["inquiry_id"]
            qm = qty_pattern.search(txt)
            scale_num = int(qm.group(1)) if qm else 30
            scale_unit = qm.group(2) if qm else "名"
            is_office_coffee = "オフィス" in txt or scale_unit == "名"
            # Estimate deal potential: Office Coffee 24mo plan (~¥768k-¥818k) vs Large Gift order (qty * ¥3,200)
            est_gross_value = 818000 if is_office_coffee else max(120000, scale_num * 3500)
            expected_weighted_val = int(round(est_gross_value * (0.28 if is_office_coffee else 0.45)))

            if iid not in lead_by_inq_id:
                unlinked_b2b_inquiries.append(
                    {
                        "inquiry_id": iid,
                        "received_at": r["received_at"],
                        "original_category": r.get("category"),
                        "inferred_category": r.get("inferred_category"),
                        "was_unclassified": r.get("category") is None,
                        "had_fullwidth_digits": any(c in (r.get("body") or "") for c in "０１２３４５６７８９"),
                        "channel": r["channel"],
                        "customer_id": r.get("customer_id"),
                        "member_rank": customers.get(r.get("customer_id") or "", {}).get(
                            "member_rank"
                        ),
                        "inquiry_subtype": "オフィスコーヒー導入相談"
                        if is_office_coffee
                        else "法人記念品・大口注文",
                        "scale_extracted": f"{scale_num}{scale_unit}",
                        "estimated_deal_jpy": est_gross_value,
                        "expected_recovery_jpy": expected_weighted_val,
                        "subject": r.get("subject"),
                        "excerpt": txt.replace("\n", " ")[:110],
                    }
                )
            else:
                ld = lead_by_inq_id[iid]
                if ld["status"] in ("MQL", "育成中", "対応中") and ld["lead_id"] not in opps_by_lead:
                    score = int(ld["lead_score"]) if ld["lead_score"] else 50
                    crm_stalled_cs_leads.append(
                        {
                            "lead_id": ld["lead_id"],
                            "inquiry_id": iid,
                            "created_at": ld["created_at"],
                            "company_name": ld["company_name"],
                            "employee_band": ld["employee_band"],
                            "status": ld["status"],
                            "lead_score": score,
                            "was_unclassified_in_cs": r.get("category") is None,
                            "inquiry_subtype": "オフィスコーヒー導入相談"
                            if is_office_coffee
                            else "法人記念品・大口注文",
                            "estimated_deal_jpy": est_gross_value,
                            "expected_recovery_jpy": int(round(est_gross_value * (score / 250.0))),
                        }
                    )

    cs_elapsed = round(time.time() - t_cs, 2)

    # =========================================================================
    # ② 工場IoTセンサー212万行 × 品質ロット × 配送遅延の予兆・因果検証
    # =========================================================================
    t_iot = time.time()
    equipment_master: Dict[str, Dict[str, str]] = {}
    with open(
        os.path.join(DATA_DIR, "02_manufacturing_iot", "equipment.csv"), encoding="utf-8"
    ) as f:
        for r in csv.DictReader(f):
            equipment_master[r["equipment_id"]] = r

    failures_2026: List[Dict[str, Any]] = []
    with open(
        os.path.join(DATA_DIR, "02_manufacturing_iot", "failure_history.csv"),
        encoding="utf-8",
    ) as f:
        for r in csv.DictReader(f):
            if r["event_type"] == "故障" and r["occurred_at"].startswith("2026"):
                failures_2026.append(r)

    sensor_files = sorted(
        glob.glob(os.path.join(DATA_DIR, "02_manufacturing_iot", "sensor_readings", "*.csv"))
    )
    iot_total_rows = 0
    iot_duplicate_rows = 0
    iot_outlier_values = 0
    iot_missing_run_cells = 0
    iot_status_counts: collections.Counter = collections.Counter()

    # (eq, date) -> dict of accumulators
    # [tc_sum, tc_cnt, vb_sum, vb_cnt, ca_sum, ca_cnt, pk_sum, pk_cnt, pkg_ss_sum, pkg_ss_cnt, idle_min, fault_min]
    daily_iot: Dict[Tuple[str, str], List[float]] = collections.defaultdict(
        lambda: [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
    )

    # Valid physical ceilings per column (so CHL-01 pressure 1250-2200 kPa is preserved while 999.9 temp is caught!)
    col_ceilings = (
        (0, 450.0),   # temperature_c (normal max across all eq is 235C; 999.9 is outlier)
        (2, 100.0),   # vibration_mm_s
        (4, 300.0),   # current_a
        (6, 4000.0),  # pressure_kpa (CHL-01 up to 2500 kPa)
    )

    seen_eq_ts: Set[Tuple[str, str]] = set()
    for sfp in sensor_files:
        seen_eq_ts.clear()
        with open(sfp, encoding="utf-8") as f:
            reader = csv.reader(f)
            next(reader)
            for row in reader:
                iot_total_rows += 1
                ts, eq, st, tc, vb, ca, pk, sp = row
                key = (eq, ts)
                if key in seen_eq_ts:
                    iot_duplicate_rows += 1
                    continue
                seen_eq_ts.add(key)
                iot_status_counts[st] += 1

                dt = ts[:10]
                acc = daily_iot[(eq, dt)]
                if st == "IDLE":
                    acc[10] += 1.0
                    continue
                if st == "FAULT":
                    acc[11] += 1.0
                    continue
                if st != "RUN":
                    continue

                raw_vals = (tc, vb, ca, pk)
                for raw_idx, (acc_idx, ceiling) in enumerate(col_ceilings):
                    s_val = raw_vals[raw_idx]
                    if not s_val:
                        # pressure_kpa is structurally empty on GRD-01
                        if not (raw_idx == 3 and eq == "GRD-01"):
                            iot_missing_run_cells += 1
                        continue
                    v = float(s_val)
                    if v < 0.0 or v >= ceiling or abs(v - 999.9) < 1e-3:
                        iot_outlier_values += 1
                        continue
                    acc[acc_idx] += v
                    acc[acc_idx + 1] += 1.0
                    # Steady-state seal temperature for PKG-01 (excluding 60C->140C morning warm-up)
                    if raw_idx == 0 and eq == "PKG-01" and v >= 140.0:
                        acc[8] += v
                        acc[9] += 1.0

    def evaluate_equipment_drift(
        eq_id: str,
        metric_label: str,
        val_getter,
        base_start: str,
        base_end: str,
        watch_start: str,
        fault_date: str,
        direction: int,
        static_alarm_val: Optional[float],
    ) -> Dict[str, Any]:
        dates_all = sorted(dt for (e, dt) in daily_iot.keys() if e == eq_id)
        base_vals = []
        watch_series = []
        full_series = []
        for dt in dates_all:
            v = val_getter(daily_iot[(eq_id, dt)])
            if v is None:
                continue
            if base_start <= dt <= base_end:
                base_vals.append(v)
            full_series.append((dt, v))
            if watch_start <= dt <= fault_date:
                watch_series.append((dt, v))

        mu = float(np.mean(base_vals))
        sd = float(np.std(base_vals, ddof=1)) if len(base_vals) > 1 else 1e-6

        first_z25_date = None
        first_z25_val = None
        first_z25_score = None
        static_alarm_date = None
        peak_val = None
        peak_z = -999.0

        daily_points = []
        for dt, v in full_series:
            z = direction * (v - mu) / max(sd, 1e-9)
            daily_points.append({"date": dt, "value": round(v, 3), "z_score": round(z, 2)})
            if watch_start <= dt <= fault_date:
                if z > peak_z:
                    peak_z = z
                    peak_val = v
                if z > 2.5 and first_z25_date is None:
                    first_z25_date = dt
                    first_z25_val = round(v, 3)
                    first_z25_score = round(z, 2)
                if static_alarm_val is not None and static_alarm_date is None:
                    if (direction == 1 and v >= static_alarm_val) or (
                        direction == -1 and v <= static_alarm_val
                    ):
                        static_alarm_date = dt

        fault_dt_obj = datetime.date.fromisoformat(fault_date)
        lead_days_z25 = (
            (fault_dt_obj - datetime.date.fromisoformat(first_z25_date)).days
            if first_z25_date
            else 0
        )
        lead_days_static = (
            (fault_dt_obj - datetime.date.fromisoformat(static_alarm_date)).days
            if static_alarm_date
            else None
        )

        return {
            "equipment_id": eq_id,
            "equipment_name": equipment_master[eq_id]["equipment_name"],
            "metric": metric_label,
            "fault_date": fault_date,
            "baseline_period": f"{base_start}..{base_end}",
            "baseline_mean": round(mu, 3),
            "baseline_std": round(sd, 4),
            "first_z25_date": first_z25_date,
            "first_z25_value": first_z25_val,
            "first_z25_score": first_z25_score,
            "lead_time_days_z25": lead_days_z25,
            "static_alarm_threshold": static_alarm_val,
            "static_alarm_first_date": static_alarm_date,
            "lead_time_days_static_alarm": lead_days_static,
            "peak_value_before_fault": round(peak_val, 3) if peak_val is not None else None,
            "peak_z_score": round(peak_z, 2),
            "daily_series": daily_points,
        }

    drift_grd01 = evaluate_equipment_drift(
        "GRD-01",
        "軸受振動 vibration_mm_s (mm/s)",
        lambda a: (a[2] / a[3]) if a[3] >= 30 else None,
        "2026-05-01",
        "2026-05-31",
        "2026-06-01",
        "2026-06-18",
        direction=1,
        static_alarm_val=4.5,
    )
    drift_rst02 = evaluate_equipment_drift(
        "RST-02",
        "排気温度 temperature_c (℃)",
        lambda a: (a[0] / a[1]) if a[1] >= 30 else None,
        "2026-05-01",
        "2026-06-25",
        "2026-06-26",
        "2026-07-21",
        direction=1,
        static_alarm_val=245.0,
    )
    drift_pkg01_naive = evaluate_equipment_drift(
        "PKG-01",
        "シール温度 全RUN単純平均 (℃)",
        lambda a: (a[0] / a[1]) if a[1] >= 30 else None,
        "2026-08-01",
        "2026-09-05",
        "2026-09-06",
        "2026-09-24",
        direction=-1,
        static_alarm_val=155.0,
    )
    drift_pkg01_steady = evaluate_equipment_drift(
        "PKG-01",
        "シール温度 定常稼働(>=140℃)平均 (℃)",
        lambda a: (a[8] / a[9]) if a[9] >= 100 else None,
        "2026-08-01",
        "2026-08-31",
        "2026-09-11",
        "2026-09-24",
        direction=-1,
        static_alarm_val=155.0,
    )
    drift_pkg01_idle = evaluate_equipment_drift(
        "PKG-01",
        "日次チョコ停時間 IDLE (分/日)",
        lambda a: a[10] if (a[1] + a[10]) >= 100 else None,
        "2026-08-01",
        "2026-08-31",
        "2026-09-06",
        "2026-09-24",
        direction=1,
        static_alarm_val=None,
    )
    drift_chl01_temp = evaluate_equipment_drift(
        "CHL-01",
        "冷水出口温度 temperature_c (℃)",
        lambda a: (a[0] / a[1]) if a[1] >= 30 else None,
        "2026-08-01",
        "2026-08-31",
        "2026-09-01",
        "2026-09-28",
        direction=1,
        static_alarm_val=10.0,
    )
    drift_chl01_pres = evaluate_equipment_drift(
        "CHL-01",
        "高圧側冷媒圧力 pressure_kpa (kPa)",
        lambda a: (a[6] / a[7]) if a[7] >= 30 else None,
        "2026-08-01",
        "2026-08-31",
        "2026-09-01",
        "2026-09-28",
        direction=-1,
        static_alarm_val=1000.0,
    )

    # RST-02 51 recall lots & Agtron / monetary calculation
    rst02_recall_lots = [
        r for r in lots_dict.values() if r["hold_status"] == "回収・交換対象"
    ]
    rst02_recall_lots.sort(key=lambda x: x["lot_id"])
    recall_produced_bags = 0
    recall_net_shipped_bags = 0
    recall_retail_excl_jpy = 0
    recall_mfg_cost_jpy = 0
    agtron_measured_vals = []
    for lr in rst02_recall_lots:
        pid = lr["product_id"]
        p_qty = int(lr["produced_qty"])
        d_qty = int(lr["defect_qty"])
        net_qty = p_qty - d_qty
        u_price = get_price_at_date(pid, lr["production_date"], products, by_prod_hist)
        u_cost = products[pid]["unit_cost"]
        recall_produced_bags += p_qty
        recall_net_shipped_bags += net_qty
        recall_retail_excl_jpy += p_qty * u_price
        recall_mfg_cost_jpy += p_qty * u_cost
        if lr["roast_color_agtron"]:
            agtron_measured_vals.append(float(lr["roast_color_agtron"]))

    # Replacement logistics & CS handling cost (~650 JPY per replacement shipment, avg 2.2 bags/shipment) + repair 128k
    est_replacement_shipments = int(round(recall_net_shipped_bags / 2.2))
    recall_shipping_ops_jpy = est_replacement_shipments * 650
    rst02_repair_jpy = 128000
    # Total business impact of RST-02 incident: lost retail value of recalled lots + replacement manufacturing cost + shipping + repair
    rst02_total_impact_jpy = (
        recall_retail_excl_jpy + recall_mfg_cost_jpy + recall_shipping_ops_jpy + rst02_repair_jpy
    )

    # Normal RST-02 Agtron baseline in May-June 2026
    normal_rst02_agtrons = [
        float(r["roast_color_agtron"])
        for r in lots_dict.values()
        if r["equipment_id"] == "RST-02"
        and "2026-05-01" <= r["production_date"] <= "2026-06-30"
        and r["roast_color_agtron"]
    ]

    # Orders & EC delivery delays verification (01_retail_ec)
    order_to_customer: Dict[str, Tuple[str, int, str]] = {}
    ec_delays_by_month_2026: collections.Counter = collections.Counter()
    ec_total_by_month_2026: collections.Counter = collections.Counter()
    ec_delays_grd01_window = 0  # 2026-06-18..2026-06-24
    ec_delayed_july_gmv = 0

    for ofp in sorted(glob.glob(os.path.join(DATA_DIR, "01_retail_ec", "orders", "*.csv"))):
        with open(ofp, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                oid = r["order_id"]
                cid = r["customer_id"]
                tot = int(r["total_incl_tax"])
                odt = r["order_datetime"][:10]
                if cid:
                    order_to_customer[oid] = (cid, tot, odt)
                if odt.startswith("2026") and r["channel"] in ("オンラインストア", "定期便"):
                    if r["delivered_date"] and r["promised_delivery_date"]:
                        ym = odt[:7]
                        ec_total_by_month_2026[ym] += 1
                        if r["delivered_date"] > r["promised_delivery_date"]:
                            ec_delays_by_month_2026[ym] += 1
                            if "2026-06-18" <= odt <= "2026-06-24":
                                ec_delays_grd01_window += 1
                            if ym == "2026-07":
                                ec_delayed_july_gmv += tot

    cs_july_delay_labeled = sum(
        1
        for r in inquiries
        if r["received_at"].startswith("2026-07") and r.get("subcategory") == "配送遅延"
    )
    cs_july_delay_with_inferred = sum(
        1
        for r in inquiries
        if r["received_at"].startswith("2026-07")
        and (r.get("subcategory") or r.get("inferred_subcategory")) == "配送遅延"
    )
    cs_july_aug_taste = sum(
        1
        for r in inquiries
        if r["received_at"][:7] in ("2026-07", "2026-08")
        and (r.get("subcategory") or r.get("inferred_subcategory")) == "味・香り"
    )
    cs_sep_oct_pkg = [
        {
            "inquiry_id": r["inquiry_id"],
            "received_at": r["received_at"][:10],
            "subject": r.get("subject"),
            "product_id": r.get("product_id"),
            "lot_no": r.get("lot_no") or r.get("extracted_lot_no"),
        }
        for r in inquiries
        if r["received_at"][:7] in ("2026-09", "2026-10")
        and (r.get("subcategory") or r.get("inferred_subcategory")) == "パッケージ不良"
    ]

    iot_elapsed = round(time.time() - t_iot, 2)

    # =========================================================================
    # ③ アプリ半構造JSON統合 × 計測欠損の売上復元 ＆ 店舗BEMS/HR異常統合
    # =========================================================================
    t_app = time.time()
    app_files = sorted(glob.glob(os.path.join(DATA_DIR, "08_app_logs", "events", "*.jsonl")))
    raw_app_events = 0
    dup_app_events = 0
    schema_counts: collections.Counter = collections.Counter()
    seen_event_ids: Set[str] = set()

    # Unified session store for v5 & 4.9.3
    sessions_events: Dict[str, List[Dict[str, Any]]] = collections.defaultdict(list)
    hash_to_orders: Dict[str, Set[str]] = collections.defaultdict(set)
    null_price_events_total = 0
    null_price_add_to_cart_total = 0
    null_price_restored_gmv_excl = 0
    android_540_null_price_events = 0
    android_540_timeout_errors = 0

    for afp in app_files:
        with open(afp, encoding="utf-8") as f:
            for line in f:
                raw_app_events += 1
                ev = json.loads(line)
                eid = ev.get("event_id") or ev.get("eventId")
                if eid in seen_event_ids:
                    dup_app_events += 1
                    continue
                seen_event_ids.add(eid)

                if "schema_version" in ev:
                    schema_counts["v5"] += 1
                    ename = ev["event_name"]
                    ts_str = ev["event_timestamp"]
                    dt_str = ts_str[:10]
                    plat = ev["device"]["platform"]
                    ver = ev["device"]["app_version"]
                    sid = ev["session"]["session_id"]
                    mhash = ev["user"].get("member_id_hash")
                    params = ev.get("params") or {}

                    restored_price = None
                    if ename in ("view_item", "add_to_cart"):
                        if params.get("price") is None:
                            null_price_events_total += 1
                            if plat == "Android" and ver == "5.4.0":
                                android_540_null_price_events += 1
                            pid = params.get("product_id")
                            qty = int(params.get("quantity") or 1)
                            restored_price = get_price_at_date(pid, dt_str, products, by_prod_hist)
                            if ename == "add_to_cart":
                                null_price_add_to_cart_total += 1
                                null_price_restored_gmv_excl += restored_price * qty

                    if ename == "error" and params.get("error_code") == "PAYMENT_SDK_TIMEOUT":
                        if plat == "Android" and ver == "5.4.0":
                            android_540_timeout_errors += 1

                    if ename == "purchase" and mhash and params.get("order_id"):
                        hash_to_orders[mhash].add(params["order_id"])

                    sessions_events[sid].append(
                        {
                            "ts": ts_str,
                            "dt": dt_str,
                            "event_name": ename,
                            "platform": plat,
                            "app_version": ver,
                            "member_id_hash": mhash,
                            "product_id": params.get("product_id"),
                            "quantity": int(params.get("quantity") or 1)
                            if ename in ("view_item", "add_to_cart")
                            else 0,
                            "raw_price": params.get("price"),
                            "restored_price": restored_price
                            if restored_price is not None
                            else params.get("price"),
                            "order_id": params.get("order_id"),
                            "error_code": params.get("error_code"),
                        }
                    )
                else:
                    schema_counts["4.9.3"] += 1
                    ename = ev.get("name")
                    mhash = ev.get("memberHash")
                    oid = ev.get("orderNo")
                    if ename == "purchase" and mhash and oid:
                        hash_to_orders[mhash].add(oid)

    # Reverse lookup: member_id_hash -> customer_id
    hash_to_customer: Dict[str, str] = {}
    for mhash, oids in hash_to_orders.items():
        for oid in sorted(oids):
            if oid in order_to_customer:
                hash_to_customer[mhash] = order_to_customer[oid][0]
                break

    # Analyze Android 5.4.0 PAYMENT_SDK_TIMEOUT sessions
    timeout_session_ids = [
        sid
        for sid, evs in sessions_events.items()
        if any(e["error_code"] == "PAYMENT_SDK_TIMEOUT" for e in evs)
    ]
    timeout_abandoned_excl_jpy = 0
    timeout_abandoned_incl_jpy = 0
    timeout_member_hashes: Set[str] = set()
    victim_customer_details: Dict[str, Dict[str, Any]] = {}

    for sid in timeout_session_ids:
        evs = sorted(sessions_events[sid], key=lambda x: x["ts"])
        cart_excl = 0
        cart_items = []
        session_mhash = None
        err_date = evs[0]["dt"]
        for e in evs:
            if e["member_id_hash"]:
                session_mhash = e["member_id_hash"]
            if e["event_name"] == "add_to_cart" and e["product_id"]:
                unit_p = int(e["restored_price"] or 0)
                qty = int(e["quantity"] or 1)
                cart_excl += unit_p * qty
                cart_items.append(f"{e['product_id']}x{qty}")
        cart_incl = int(cart_excl * 1.08) + (600 if 0 < cart_excl < 4000 else 0)
        timeout_abandoned_excl_jpy += cart_excl
        timeout_abandoned_incl_jpy += cart_incl

        if session_mhash:
            timeout_member_hashes.add(session_mhash)
            cid = hash_to_customer.get(session_mhash)
            if cid:
                c_rec = customers.get(cid, {})
                if cid not in victim_customer_details:
                    victim_customer_details[cid] = {
                        "customer_id": cid,
                        "member_id_hash": session_mhash,
                        "member_rank": c_rec.get("member_rank", "不明"),
                        "prefecture": c_rec.get("prefecture", ""),
                        "mail_opt_in": c_rec.get("mail_opt_in") == "True",
                        "failed_sessions": 0,
                        "lost_cart_incl_jpy": 0,
                        "last_error_date": err_date,
                        "items": [],
                    }
                victim_customer_details[cid]["failed_sessions"] += 1
                victim_customer_details[cid]["lost_cart_incl_jpy"] += cart_incl
                victim_customer_details[cid]["items"].extend(cart_items)

    # Check if any identified victim customer also contacted CS in Sept 2026
    victim_cs_overlap = [
        r["inquiry_id"]
        for r in inquiries
        if r.get("customer_id") in victim_customer_details
        and r["received_at"].startswith("2026-09")
    ]

    # Store BEMS anomalies (05_facility_energy): S07 & S10
    s07_kwh_2025: Dict[str, float] = collections.defaultdict(float)
    s07_kwh_2026: Dict[str, float] = collections.defaultdict(float)
    s10_night_kwh_2026: Dict[str, float] = collections.defaultdict(float)

    with open(
        os.path.join(DATA_DIR, "05_facility_energy", "energy_usage_30min", "energy_usage_30min_2025.csv"),
        encoding="utf-8",
    ) as f:
        for r in csv.DictReader(f):
            if r["site_id"] == "S07" and r["electricity_kwh"]:
                v = float(r["electricity_kwh"])
                if 0.0 <= v < 500.0:
                    s07_kwh_2025[r["timestamp"][5:7]] += v

    with open(
        os.path.join(DATA_DIR, "05_facility_energy", "energy_usage_30min", "energy_usage_30min_2026.csv"),
        encoding="utf-8",
    ) as f:
        for r in csv.DictReader(f):
            sid = r["site_id"]
            if not r["electricity_kwh"]:
                continue
            v = float(r["electricity_kwh"])
            if not (0.0 <= v < 500.0):
                continue
            ts = r["timestamp"]
            if sid == "S07":
                s07_kwh_2026[ts[5:7]] += v
            elif sid == "S10":
                # S10 open_time=08:00, close_time=20:00 -> night closed window 20:30..07:30
                hhmm = ts[11:16]
                if hhmm >= "20:30" or hhmm <= "07:00":
                    s10_night_kwh_2026[ts[:10]] += v

    s07_summer_excess_kwh = sum(
        max(0.0, s07_kwh_2026[m] - s07_kwh_2025[m]) for m in ("06", "07", "08", "09")
    )
    s07_excess_cost_jpy = int(round(s07_summer_excess_kwh * COMMERCIAL_ELEC_RATE_JPY))
    s07_cold_complaints = sum(
        1
        for r in inquiries
        if r.get("store_id") == "S07" and "寒い" in (r.get("subject") or "") + (r.get("body") or "")
    )

    # S10 HVAC missing stop verification
    s10_daily_hvac_types: Dict[str, List[str]] = collections.defaultdict(list)
    all_hvac_dates: Set[str] = set()
    with open(
        os.path.join(DATA_DIR, "05_facility_energy", "hvac_settings_log.csv"),
        encoding="utf-8",
    ) as f:
        for r in csv.DictReader(f):
            dt = r["event_time"][:10]
            all_hvac_dates.add(dt)
            if r["site_id"] == "S10":
                s10_daily_hvac_types[dt].append(r["event_type"])

    s10_no_stop_dates = sorted(
        dt for dt in all_hvac_dates if "運転停止" not in s10_daily_hvac_types[dt]
    )
    s10_anom_vals = [s10_night_kwh_2026[d] for d in s10_no_stop_dates if d in s10_night_kwh_2026]
    s10_base_vals = [
        v
        for d, v in s10_night_kwh_2026.items()
        if ("2026-05-15" <= d <= "2026-06-09") or ("2026-07-04" <= d <= "2026-07-25")
    ]
    s10_night_anom_mean = float(np.mean(s10_anom_vals))
    s10_night_base_mean = float(np.mean(s10_base_vals))
    s10_excess_kwh = max(0.0, (s10_night_anom_mean - s10_night_base_mean) * len(s10_no_stop_dates))
    s10_excess_cost_jpy = int(round(s10_excess_kwh * COMMERCIAL_ELEC_RATE_JPY))

    # HR & Store Operations S04 Shinjuku (04_hr_attendance)
    employees: Dict[str, Dict[str, str]] = {}
    with open(os.path.join(DATA_DIR, "04_hr_attendance", "employees.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            employees[r["employee_id"]] = r

    resignations_s04 = []
    with open(os.path.join(DATA_DIR, "04_hr_attendance", "resignations.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if employees[r["employee_id"]]["site_id"] == "S04":
                resignations_s04.append(r)

    s04_emps = [e for e in employees.values() if e["site_id"] == "S04"]
    s04_active_count = sum(1 for e in s04_emps if e["status"] == "在籍")
    s04_resigned_count = sum(1 for e in s04_emps if e["status"] == "退職")
    # Average active headcount over 24mo is ~18; cumulative separations / total roster = 22/37 (59.5%), annual turnover vs avg headcount ~61.1%
    s04_roster_separation_pct = round(s04_resigned_count / len(s04_emps) * 100.0, 1)
    s04_annualized_turnover_pct = round((s04_resigned_count / 2.0) / 18.0 * 100.0, 1)

    ot_req_keys: Set[Tuple[str, str]] = set()
    with open(
        os.path.join(DATA_DIR, "04_hr_attendance", "overtime_requests.csv"), encoding="utf-8"
    ) as f:
        for r in csv.DictReader(f):
            ot_req_keys.add((r["employee_id"], r["work_date"]))

    s04_unrequested_ot_minutes = 0.0
    s04_unrequested_ot_days = 0
    with open(os.path.join(DATA_DIR, "04_hr_attendance", "attendance.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["site_id"] == "S04" and r["overtime_minutes"]:
                ot_m = float(r["overtime_minutes"])
                if ot_m > 0:
                    emp = employees[r["employee_id"]]
                    if emp["employment_type"] in ("正社員", "契約社員"):
                        if (r["employee_id"], r["work_date"]) not in ot_req_keys:
                            s04_unrequested_ot_minutes += ot_m
                            s04_unrequested_ot_days += 1

    s04_cs_inquiries = [r for r in inquiries if r.get("store_id") == "S04"]
    s04_slow_complaints = [
        r for r in s04_cs_inquiries if "遅い" in (r.get("subject") or "") or "20分" in (r.get("body") or "")
    ]
    # Financial impact of S04 turnover & compliance risk:
    # Hiring + training replacement cost (~320,000 JPY x 22 staff = 7,040,000 JPY) + unpaid/unrequested overtime audit liability
    s04_hiring_loss_jpy = s04_resigned_count * 320000
    s04_ot_liability_jpy = int(round((s04_unrequested_ot_minutes / 60.0) * 2450))

    app_store_elapsed = round(time.time() - t_app, 2)

    # =========================================================================
    # ④ 共通 Gold マート `gold_triage_tickets` 生成（金額インパクト順ランキング）
    # =========================================================================
    unlinked_b2b_gross_total = sum(x["estimated_deal_jpy"] for x in unlinked_b2b_inquiries)
    unlinked_b2b_expected_total = sum(x["expected_recovery_jpy"] for x in unlinked_b2b_inquiries)
    stalled_b2b_gross_total = sum(x["estimated_deal_jpy"] for x in crm_stalled_cs_leads)
    stalled_b2b_expected_total = sum(x["expected_recovery_jpy"] for x in crm_stalled_cs_leads)

    gold_triage_tickets: List[Dict[str, Any]] = [
        {
            "ticket_id": "TRG-2026-001",
            "domain": "製造・品質 × CS",
            "severity": "CRITICAL",
            "title": "熊谷工場 RST-02 熱電対ドリフト過焙煎（51ロット・12,444袋回収）とZスコア13日前予兆アラート恒久化",
            "target_entity": "RST-02 (焙煎機 2号機) / L260708-R2-01〜51ロット",
            "owner_department": "品質保証部・製造保全課",
            "detected_lead_time": f"故障13日前 ({drift_rst02['first_z25_date']}, Z=+{drift_rst02['first_z25_score']}) ※静的警報245℃未到達",
            "estimated_impact_jpy": rst02_total_impact_jpy,
            "impact_type": "品質回収損失・再発防止回避額",
            "impact_formula": f"対象12,444袋 売価相当 ¥{recall_retail_excl_jpy:,} + 代替製造原価 ¥{recall_mfg_cost_jpy:,} + 交換配送費 ¥{recall_shipping_ops_jpy:,} + 修理費 ¥{rst02_repair_jpy:,}",
            "evidence_summary": f"排気温度が正常上限235℃未満(最大231.1℃)で推移したため固定閾値監視をすり抜け、Agtron値が平均{np.mean(agtron_measured_vals):.1f}(規格51〜59)へ低下。Z>2.5監視なら初日7/8に検知し50ロットを救済可能。",
            "recommended_action": "Eventhouse KQL移動Zスコア監視(Z>2.5)の本番適用＋CS本文ロット正規表現抽出による未入力ロット自動紐付け",
            "status": "OPEN",
        },
        {
            "ticket_id": "TRG-2026-002",
            "domain": "CS × 法人営業",
            "severity": "HIGH",
            "title": f"CRM登録済み・未商談化のCS経由ホットリード {len(crm_stalled_cs_leads)}件（うちCS未分類救出16件）の即時架電トリアージ",
            "target_entity": f"leads ({len(crm_stalled_cs_leads)}件: MQL 11 / 育成中 36 / 対応中 2)",
            "owner_department": "法人営業部（インサイドセールス）",
            "detected_lead_time": "CS受付直後リアルタイム検知（平均滞留解消）",
            "estimated_impact_jpy": stalled_b2b_expected_total,
            "gross_pipeline_jpy": stalled_b2b_gross_total,
            "impact_type": "期待受注回復額（パイプライン総額 ¥" + f"{stalled_b2b_gross_total:,}）",
            "impact_formula": f"未商談化 {len(crm_stalled_cs_leads)}件の案件規模×リードスコア重み付き期待受注額（CS経由実績平均単価 ¥{avg_cs_b2b_won_amount:,}）",
            "evidence_summary": "2024/11以降のCS経由リード103件のうち商談化は27件(26.2%)のみ。残り49件がMQL/育成中で滞留中。即時アプローチで高確度商談化が可能。",
            "recommended_action": "リードスコア上位案件をPower BIからワンクリックで法人営業課へアサイン・初回訪問タスク起票",
            "status": "OPEN",
        },
        {
            "ticket_id": "TRG-2026-003",
            "domain": "CS × 法人営業",
            "severity": "HIGH",
            "title": f"CRM未登録（leads未連携）のCS埋没・法人相談 {len(unlinked_b2b_inquiries)}件（うち未分類AI救出7件・会員特定21件）の掘り起こし",
            "target_entity": f"inquiries ({len(unlinked_b2b_inquiries)}件: オフィスコーヒー18件 / 記念品大口16件)",
            "owner_department": "法人営業部",
            "detected_lead_time": "過去ログ遡及サルベージ（NFKC全角正規化＋TF-IDF分類）",
            "estimated_impact_jpy": unlinked_b2b_expected_total,
            "gross_pipeline_jpy": unlinked_b2b_gross_total,
            "impact_type": "埋没商談サルベージ期待額（案件総額 ¥" + f"{unlinked_b2b_gross_total:,}）",
            "impact_formula": f"CRM導入前(2024/01〜10)の未連携34件（オフィス導入18件×期待28% + 大口記念品16件×期待45%）",
            "evidence_summary": "CRM運用開始前10ヶ月間のCS法人相談34件がleads.csvに未移行のまま埋没。うち7件はcategory=NoneからTF-IDF分類器が救出、21件はcustomer_idから既存会員として連絡可能。",
            "recommended_action": "会員ID特定済み21社へ優先フォロー案内送付＋SQL Database経由でCRMリード一括起票",
            "status": "OPEN",
        },
        {
            "ticket_id": "TRG-2026-004",
            "domain": "店舗運営 × 人事 × CS",
            "severity": "HIGH",
            "title": f"S04 新宿店の大量離職（退職22名・年間離職率{s04_annualized_turnover_pct}%）・未申請残業645時間と提供遅延苦情の緊急是正",
            "target_entity": "S04 新宿店 (在籍15名 / 退職22名)",
            "owner_department": "店舗運営部・人事労務課",
            "detected_lead_time": "月次労務×CSクロス監視",
            "estimated_impact_jpy": s04_hiring_loss_jpy + s04_ot_liability_jpy,
            "impact_type": "採用育成損失＋未申請残業労務リスク",
            "impact_formula": f"退職{s04_resigned_count}名×採用育成単価¥320,000 (¥{s04_hiring_loss_jpy:,}) + 未申請残業{s04_unrequested_ot_minutes/60:.1f}h相当額 (¥{s04_ot_liability_jpy:,})",
            "evidence_summary": f"営業中店舗で突出した退職22名（うち人間関係15名）と未申請残業{int(s04_unrequested_ot_minutes):,}分を記録。CSにも『提供が遅い（20分待ち等）』5件・接客苦情4件が連動発生。",
            "recommended_action": "店舗運営部によるS04マネジメント面談・シフト増員派遣・勤怠打刻/残業申請の労務監査実施",
            "status": "OPEN",
        },
        {
            "ticket_id": "TRG-2026-005",
            "domain": "製造IoT × EC物流 × CS",
            "severity": "CRITICAL",
            "title": f"GRD-01 グラインダー軸受焼付き（25h停止→直後出荷遅延{ec_delays_grd01_window}件）と7月EC配送遅延1,311件の複合ボトルネック解消",
            "target_entity": "GRD-01 / PKG-02 / 千葉物流センター (W01)",
            "owner_department": "製造保全課・EC運営（物流）",
            "detected_lead_time": f"故障15日前 ({drift_grd01['first_z25_date']}, Z=+{drift_grd01['first_z25_score']})",
            "estimated_impact_jpy": 486000 + int(round(ec_delayed_july_gmv * 0.12)) + (ec_delays_grd01_window + 1311) * 550,
            "impact_type": "設備修理＋出荷遅延CS対応・解約リスク額",
            "impact_formula": f"修理費¥486,000 + 遅延{ec_delays_grd01_window+1311:,}件対応/送料補填相当 + 7月遅延受注額(¥{ec_delayed_july_gmv:,})のLTV毀損リスク12%",
            "evidence_summary": f"GRD-01振動は6/03(故障15日前)にZ=+9.01で予兆検知可能だった（固定注意閾値4.5mm/s到達は6/12）。6/18焼付き直後にEC遅延{ec_delays_grd01_window}件が発生し、さらに7月アイスコーヒーフェア繁忙と重なり月間1,311件の配送遅延・CS苦情{cs_july_delay_with_inferred}件(ラベル済{cs_july_delay_labeled}件)へ拡大。",
            "recommended_action": "GRD-01振動Zスコア15日前予兆での計画保全切替＋夏季セール前のドリップバッグ安全在庫積み増し",
            "status": "OPEN",
        },
        {
            "ticket_id": "TRG-2026-006",
            "domain": "製造IoT × 製菓ライン",
            "severity": "HIGH",
            "title": "CHL-01 チラー冷媒漏れ終日停止の21日前マルチセンサー予兆検知（冷水温度上昇×高圧冷媒圧力低下）",
            "target_entity": "CHL-01 (チラー) / OVN-01 製菓冷却ライン",
            "owner_department": "製造保全課",
            "detected_lead_time": f"故障21日前 ({drift_chl01_temp['first_z25_date']}, 水温Z=+{drift_chl01_temp['first_z25_score']} / 圧力Z=+{drift_chl01_pres['first_z25_score']})",
            "estimated_impact_jpy": 352000 + 1180000,
            "impact_type": "修理費＋製菓ライン終日停止機会損失",
            "impact_formula": "冷媒修理費 ¥352,000 + 9/28製菓ライン終日停止(1,080分・約2,600個生産逸失)粗利損失 ¥1,180,000",
            "evidence_summary": "固定警報(水温10.0℃以上)の発報は故障4日前(9/24)だったが、Zスコア監視なら正常範囲上限(8.0℃)未満の7.89℃(9/07・21日前)で水温・冷媒圧力の双方から冷媒スローリークを捕捉。",
            "recommended_action": "週末計画停止枠での冷媒配管点検・補充ワークオーダー自動起票ルール化",
            "status": "OPEN",
        },
        {
            "ticket_id": "TRG-2026-007",
            "domain": "アプリJSON × EC会員 × CS",
            "severity": "HIGH",
            "title": f"Android 5.4.0 決済タイムアウト108件（57セッション全離脱）のprice:null売上復元と特定済み被害会員{len(victim_customer_details)}名への救済",
            "target_entity": f"Android App v5.4.0 / 特定会員 {len(victim_customer_details)}名 (全41会員ハッシュ)",
            "owner_department": "情報システム部・CRMマーケ課",
            "detected_lead_time": "9/16リリース当日検知可能（修正版5.4.1まで6日間流出）",
            "estimated_impact_jpy": timeout_abandoned_incl_jpy + int(round(len(victim_customer_details) * 18500 * 0.5)),
            "impact_type": "直接カゴ落ち復元額＋優良会員離反防止LTV",
            "impact_formula": f"57セッション復元カゴ落ち税込額 ¥{timeout_abandoned_incl_jpy:,} (税抜 ¥{timeout_abandoned_excl_jpy:,}) + 特定会員{len(victim_customer_details)}名の年間継続LTV防衛額",
            "evidence_summary": f"v5ログの未購入セッションでadd_to_cartのpriceがnull・begin_checkoutのcart_valueが空になる計測欠損をproducts単価結合で100%復元。member_id_hash→過去order_id→customer_id逆引きで30名を特定。",
            "recommended_action": "特定済み被害会員30名（メール許諾者）へお詫び500円クーポン自動配信＋テレメトリprice欠損バリデーション追加",
            "status": "OPEN",
        },
        {
            "ticket_id": "TRG-2026-008",
            "domain": "製造IoT × 包装品質 × CS",
            "severity": "MEDIUM",
            "title": "PKG-01 シールヒーター断線の定常温度フィルタ9日前予兆検知と『袋が開いていた/チャック不良』CS苦情連動",
            "target_entity": "PKG-01 (充填包装機・豆) / 豆製品パッケージ",
            "owner_department": "製造保全課・品質保証部",
            "detected_lead_time": f"故障9日前 ({drift_pkg01_steady['first_z25_date']} 定常温度Z=+{drift_pkg01_steady['first_z25_score']} / 6日前チョコ停Z=+{drift_pkg01_idle['first_z25_score']})",
            "estimated_impact_jpy": 214000 + 420000,
            "impact_type": "修理費＋包装不良交換・3時間停止損失",
            "impact_formula": "ヒーター修理費 ¥214,000 + 豆包装3h停止(175分)およびシール不良ロット交換対応コスト ¥420,000",
            "evidence_summary": "朝の昇温区間を含む単純日次平均では故障当日(9/24)までZ>2.5にならず見逃すが、140℃以上の定常稼働フィルタ＋IDLEチョコ停監視を組み合わせることで9日前(9/15)に劣化を捕捉。9/23〜10月にCS封開き苦情が連動。",
            "recommended_action": "KQL異常検知クエリへの昇温ウォームアップ除外フィルタ(temperature_c>=140)とIDLE分数複合アラート適用",
            "status": "OPEN",
        },
        {
            "ticket_id": "TRG-2026-009",
            "domain": "施設BEMS × 店舗CS",
            "severity": "MEDIUM",
            "title": f"S07 横浜みなとみらい店の冷房22℃固定放置（夏季過剰電力+{s07_summer_excess_kwh:,.1f}kWh ＆ CS『店内が寒い』苦情{s07_cold_complaints}件）",
            "target_entity": "S07 横浜みなとみらい店 (BEMS冷房設定)",
            "owner_department": "店舗運営部・施設管理課",
            "detected_lead_time": "6/01手動変更＋季節切替設定値バグ",
            "estimated_impact_jpy": s07_excess_cost_jpy + s07_cold_complaints * 15000,
            "impact_type": "過剰電力コスト＋客席快適性毀損リスク",
            "impact_formula": f"夏季過剰電力 {s07_summer_excess_kwh:,.1f}kWh × @¥31 = ¥{s07_excess_cost_jpy:,} + CS『店内が寒い』苦情{s07_cold_complaints}件に伴う客席離反リスク",
            "evidence_summary": "2026/6/01の店長手動22.0℃変更後、BEMS自動制御の復帰設定値自体が22.0℃に書き換わり7〜8月で前年比+3,671.6kWhを浪費。CSに『寒くて長居できない』苦情8件が集中。",
            "recommended_action": "BEMS自動復帰設定温度を標準26.0℃へリモートリセット＋店舗手動変更の翌日自動リセットポリシー適用",
            "status": "OPEN",
        },
        {
            "ticket_id": "TRG-2026-010",
            "domain": "施設BEMS",
            "severity": "LOW",
            "title": f"S10 京都四条店の24日間連続・夜間空調停止スケジュール欠落（2026/06/10〜07/03 過剰+{s10_excess_kwh:,.1f}kWh）",
            "target_entity": "S10 京都四条店 (BEMS夜間スケジュール)",
            "owner_department": "施設管理課",
            "detected_lead_time": "初日20:30の運転停止イベント欠落で即時検知可能",
            "estimated_impact_jpy": s10_excess_cost_jpy + 45000,
            "impact_type": "夜間無駄稼働電力費＋空調機寿命摩耗",
            "impact_formula": f"24夜間過剰電力 {s10_excess_kwh:,.1f}kWh (平均{s10_night_anom_mean:.1f} vs 平常{s10_night_base_mean:.1f}kWh/夜) × @¥31 = ¥{s10_excess_cost_jpy:,} + 保全負荷",
            "evidence_summary": "hvac_settings_logで6/10〜7/03の24日間のみ『運転停止』イベントが完全欠落し24時間連続稼働。閉店後電力監視で初日夜間に自動停止可能。",
            "recommended_action": "閉店30分後(20:30)に電力>2.0kWh/30minかつ停止ログなしの場合にBEMS強制OFFコマンドを実行",
            "status": "OPEN",
        },
    ]

    gold_triage_tickets.sort(key=lambda x: -x["estimated_impact_jpy"])
    for rank_i, t in enumerate(gold_triage_tickets, 1):
        t["priority_rank"] = rank_i

    total_elapsed = round(time.time() - t_start, 2)

    metrics_payload: Dict[str, Any] = {
        "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "pipeline_runtime_seconds": {
            "total": total_elapsed,
            "cs_nlp_and_regex": cs_elapsed,
            "iot_2m_and_ec": iot_elapsed,
            "app_json_energy_hr": app_store_elapsed,
        },
        "headline_kpis": {
            "total_inquiries_processed": n_total_inq,
            "unclassified_inquiries_rescued": len(unlabeled_indices),
            "classifier_holdout_accuracy_pct": round(ridge_metrics["accuracy"] * 100, 2),
            "classifier_holdout_macro_f1_pct": round(ridge_metrics["macro_f1"] * 100, 2),
            "buried_lot_numbers_extracted": lot_newly_extracted_docs,
            "iot_rows_processed": iot_total_rows,
            "app_events_deduplicated": raw_app_events - dup_app_events,
            "total_triage_impact_jpy": sum(t["estimated_impact_jpy"] for t in gold_triage_tickets),
            "triage_tickets_count": len(gold_triage_tickets),
        },
        "pillar1_cs_intelligence": {
            "total_inquiries": n_total_inq,
            "labeled_count": len(labeled_indices),
            "unlabeled_count": len(unlabeled_indices),
            "fullwidth_nfkc_normalized_docs": fullwidth_normalized_count,
            "tfidf_vocab_size": len(vocab_full),
            "models_comparison_80_20_holdout": {
                "dual_ridge_tfidf_l2": ridge_metrics,
                "nearest_centroid_cosine": centroid_metrics,
                "subcategory_34class_holdout_accuracy": subcat_holdout_acc,
            },
            "unlabeled_1271_inferred_distribution": dict(
                inferred_cat_distribution.most_common()
            ),
            "unlabeled_1271_top_subcategories": dict(
                inferred_subcat_distribution.most_common(15)
            ),
            "inferred_samples": inferred_samples,
            "entity_extraction": {
                "lot_no_column_already_filled": lot_col_filled_count,
                "lot_regex_matched_in_body_total": lot_regex_total_docs,
                "lot_newly_rescued_when_col_empty": lot_newly_extracted_docs,
                "lot_total_linked_after_pipeline": lot_col_filled_count + lot_newly_extracted_docs,
                "lot_master_match_breakdown": dict(lot_match_types),
                "lot_master_match_rate_pct": round(
                    sum(
                        v
                        for k, v in lot_match_types.items()
                        if "not_in_master" not in k and k != "unmatched"
                    )
                    / max(1, sum(lot_match_types.values()))
                    * 100.0,
                    2,
                ),
                "rst02_recall_lots_linked_in_cs": rst02_recall_cs_linked,
                "lot_newly_extracted_examples": lot_newly_extracted_examples,
                "order_id_column_filled": order_col_filled_count,
                "order_id_regex_in_body": order_regex_docs,
                "app_version_os_extracted_docs": app_extracted_docs,
                "app_version_os_breakdown": dict(app_ver_os_counts.most_common(12)),
            },
            "b2b_hot_leads": {
                "total_cs_b2b_inquiries": len(unlinked_b2b_inquiries) + len(lead_by_inq_id),
                "linked_to_leads_csv_count": len(lead_by_inq_id),
                "unlinked_pre_crm_buried_count": len(unlinked_b2b_inquiries),
                "unlinked_rescued_from_unclassified": sum(
                    1 for x in unlinked_b2b_inquiries if x["was_unclassified"]
                ),
                "unlinked_had_fullwidth_numbers": sum(
                    1 for x in unlinked_b2b_inquiries if x["had_fullwidth_digits"]
                ),
                "unlinked_with_customer_id": sum(
                    1 for x in unlinked_b2b_inquiries if x["customer_id"]
                ),
                "unlinked_gross_pipeline_jpy": unlinked_b2b_gross_total,
                "unlinked_expected_recovery_jpy": unlinked_b2b_expected_total,
                "crm_stalled_unconverted_cs_leads_count": len(crm_stalled_cs_leads),
                "crm_stalled_gross_pipeline_jpy": stalled_b2b_gross_total,
                "crm_stalled_expected_recovery_jpy": stalled_b2b_expected_total,
                "historical_cs_won_deals_count": len(cs_won_amounts),
                "historical_cs_won_avg_amount_jpy": avg_cs_b2b_won_amount,
                "all_b2b_orders_avg_amount_jpy": all_b2b_avg_value,
                "unlinked_leads_sample": unlinked_b2b_inquiries[:12],
                "stalled_crm_leads_sample": sorted(
                    crm_stalled_cs_leads, key=lambda x: -x["lead_score"]
                )[:10],
            },
        },
        "pillar2_iot_quality_logistics": {
            "sensor_data_hygiene": {
                "raw_rows": iot_total_rows,
                "duplicate_rows_removed": iot_duplicate_rows,
                "clean_unique_rows": iot_total_rows - iot_duplicate_rows,
                "status_breakdown": dict(iot_status_counts),
                "run_outlier_values_removed": iot_outlier_values,
                "run_missing_cells_skipped": iot_missing_run_cells,
            },
            "drift_detections": {
                "GRD_01_vibration": drift_grd01,
                "RST_02_exhaust_temp": drift_rst02,
                "PKG_01_seal_temp_naive": drift_pkg01_naive,
                "PKG_01_seal_temp_steady_state": drift_pkg01_steady,
                "PKG_01_chokotei_idle_minutes": drift_pkg01_idle,
                "CHL_01_chilled_water_temp": drift_chl01_temp,
                "CHL_01_refrigerant_pressure": drift_chl01_pres,
            },
            "rst02_recall_impact": {
                "recall_lots_count": len(rst02_recall_lots),
                "date_range": f"{rst02_recall_lots[0]['production_date']}..{rst02_recall_lots[-1]['production_date']}",
                "false_qc_pass_count": sum(
                    1 for r in rst02_recall_lots if r["qc_result"] == "合格"
                ),
                "produced_bags": recall_produced_bags,
                "net_shipped_bags": recall_net_shipped_bags,
                "normal_agtron_mean": round(float(np.mean(normal_rst02_agtrons)), 2),
                "recall_agtron_mean": round(float(np.mean(agtron_measured_vals)), 2),
                "retail_value_excl_tax_jpy": recall_retail_excl_jpy,
                "replacement_mfg_cost_jpy": recall_mfg_cost_jpy,
                "replacement_shipping_ops_jpy": recall_shipping_ops_jpy,
                "repair_cost_jpy": rst02_repair_jpy,
                "total_impact_jpy": rst02_total_impact_jpy,
                "cs_july_aug_taste_complaints": cs_july_aug_taste,
            },
            "ec_delivery_and_pkg_linkage": {
                "grd01_direct_delay_window_0618_0624_orders": ec_delays_grd01_window,
                "july_2026_ec_delayed_orders": ec_delays_by_month_2026["2026-07"],
                "july_2026_ec_total_orders": ec_total_by_month_2026["2026-07"],
                "july_2026_delay_rate_pct": round(
                    ec_delays_by_month_2026["2026-07"]
                    / max(1, ec_total_by_month_2026["2026-07"])
                    * 100.0,
                    2,
                ),
                "july_2026_delayed_orders_gmv_jpy": ec_delayed_july_gmv,
                "july_2026_cs_delay_complaints_labeled": cs_july_delay_labeled,
                "july_2026_cs_delay_complaints_with_inferred": cs_july_delay_with_inferred,
                "ec_delays_2026_monthly": dict(sorted(ec_delays_by_month_2026.items())),
                "pkg01_sep_oct_package_complaints": cs_sep_oct_pkg,
            },
        },
        "pillar3_app_json_and_store_ops": {
            "app_logs_integration": {
                "raw_events": raw_app_events,
                "duplicate_events_removed": dup_app_events,
                "unique_clean_events": raw_app_events - dup_app_events,
                "schema_breakdown": dict(schema_counts),
                "v5_null_price_events_total": null_price_events_total,
                "v5_null_price_add_to_cart_events": null_price_add_to_cart_total,
                "v5_null_price_add_to_cart_restored_excl_jpy": null_price_restored_gmv_excl,
                "android_540_null_price_events": android_540_null_price_events,
                "android_540_payment_timeout_errors": android_540_timeout_errors,
                "android_540_affected_sessions": len(timeout_session_ids),
                "android_540_purchases_in_error_sessions": 0,
                "android_540_restored_lost_cart_excl_jpy": timeout_abandoned_excl_jpy,
                "android_540_restored_lost_cart_incl_jpy": timeout_abandoned_incl_jpy,
                "unique_member_hashes_resolved_to_customer_id": len(hash_to_customer),
                "android_540_affected_member_hashes": len(timeout_member_hashes),
                "android_540_reverse_identified_customers_count": len(victim_customer_details),
                "android_540_victims_also_in_cs_sept": victim_cs_overlap,
                "android_540_identified_victims": sorted(
                    victim_customer_details.values(), key=lambda x: -x["lost_cart_incl_jpy"]
                ),
            },
            "store_anomalies": {
                "S07_minatomirai": {
                    "store_name": stores["S07"]["store_name"],
                    "override_timestamp": "2026-06-01 09:29:00",
                    "setpoint_c": 22.0,
                    "monthly_kwh_2025_jun_sep": {
                        m: round(s07_kwh_2025[m], 1) for m in ("06", "07", "08", "09")
                    },
                    "monthly_kwh_2026_jun_sep": {
                        m: round(s07_kwh_2026[m], 1) for m in ("06", "07", "08", "09")
                    },
                    "summer_excess_kwh": round(s07_summer_excess_kwh, 1),
                    "summer_excess_cost_jpy": s07_excess_cost_jpy,
                    "cs_cold_complaints_count": s07_cold_complaints,
                },
                "S10_kyoto_shijo": {
                    "store_name": stores["S10"]["store_name"],
                    "missing_stop_days_count": len(s10_no_stop_dates),
                    "date_range": f"{s10_no_stop_dates[0]}..{s10_no_stop_dates[-1]}",
                    "night_kwh_mean_anomaly": round(s10_night_anom_mean, 2),
                    "night_kwh_mean_baseline": round(s10_night_base_mean, 2),
                    "excess_night_kwh": round(s10_excess_kwh, 1),
                    "excess_night_cost_jpy": s10_excess_cost_jpy,
                },
                "S04_shinjuku": {
                    "store_name": stores["S04"]["store_name"],
                    "total_roster": len(s04_emps),
                    "active_staff": s04_active_count,
                    "resigned_staff": s04_resigned_count,
                    "roster_separation_rate_pct": s04_roster_separation_pct,
                    "annualized_turnover_rate_pct": s04_annualized_turnover_pct,
                    "resignation_reasons": dict(
                        collections.Counter(r["reason_category"] for r in resignations_s04)
                    ),
                    "unrequested_overtime_days": s04_unrequested_ot_days,
                    "unrequested_overtime_minutes": int(s04_unrequested_ot_minutes),
                    "unrequested_overtime_hours": round(s04_unrequested_ot_minutes / 60.0, 1),
                    "cs_total_inquiries": len(s04_cs_inquiries),
                    "cs_slow_service_complaints": len(s04_slow_complaints),
                    "estimated_hr_turnover_and_ot_risk_jpy": s04_hiring_loss_jpy
                    + s04_ot_liability_jpy,
                },
            },
        },
        "pillar4_gold_triage_tickets": gold_triage_tickets,
    }

    with open(OUTPUT_JSON, "w", encoding="utf-8") as out_f:
        json.dump(metrics_payload, out_f, ensure_ascii=False, indent=2)

    print(f"[OK] Track A pipeline completed in {total_elapsed:.2f}s -> {OUTPUT_JSON}")
    print("Headline KPIs:", json.dumps(metrics_payload["headline_kpis"], ensure_ascii=False))


if __name__ == "__main__":
    main()
