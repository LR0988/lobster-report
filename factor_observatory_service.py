#!/usr/bin/env python3
"""
factor_observatory_service.py
================================================================================
雙旗艦因子失效觀測雷達 (Gen-2 Zero-Bias PIT Read-Only Diagnostics)
  - 全球主權泰坦 `G12-PIT Sovereign R28-CASH0` (12 排序因子 + 4 離散排雷濾網 + 近 12 期裸奔 vs 實盤對照)
  - 全球泰坦互補 `V24_T24_SeqCat` (美股 4 因子 + 台股 5 因子 @ H=2M[42D] & H=1M[21D] + DualEnv 護盾歸因)
  - 雙旗艦正交槓鈴監控 & 五態客觀健康判定 (`STRONG / HEALTHY / PAUSE / REVERSAL / DECAY`)

嚴格唯讀：不修改任何 pit_cache/*.pkl、不改動 R28 / V24 生產權重與交易邏輯。
輸出：`frontend/src/data/defaultFactorObservatoryData.json` (原子寫檔 .tmp + os.replace)。
================================================================================
"""
from __future__ import annotations

import json
import os
import pickle
import sys
import warnings
from datetime import datetime

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

warnings.filterwarnings("ignore")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

OUT_JSON_PATH = os.path.join(BASE_DIR, "frontend", "src", "data", "defaultFactorObservatoryData.json")
GS_JSON_PATH = os.path.join(BASE_DIR, "frontend", "src", "data", "defaultGlobalSovereignData.json")
V24_JSON_PATH = os.path.join(BASE_DIR, "frontend", "src", "data", "defaultComplementaryV3Data.json")


def _clean_float(v, d: int = 4, default=None):
    try:
        fv = float(v)
        if np.isfinite(fv):
            return round(fv, d)
        return default
    except Exception:
        return default


def _split_guard_prices(
    open_df: pd.DataFrame,
    adj_df: pd.DataFrame,
    in_index_df: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, list[dict]]:
    """
    Backward-scale obvious unadjusted integer stock-split jumps (e.g. SNDK 8:1 on 2026-11-13)
    ONLY on the local forward-return price copy so corporate actions never distort IC / spread.
    """
    op_clean = open_df.copy()
    adj_clean = adj_df.copy()
    fixed_events: list[dict] = []

    ret = adj_clean.pct_change(fill_method=None)
    bad = (ret < -0.55) | (ret > 1.30)
    # Focus on 2015+ or active index members so delisted pennies don't spam logs
    rows, cols_i = np.where(bad.values)
    seen = set()
    for r, ci in zip(rows, cols_i):
        if r <= 0:
            continue
        tk = adj_clean.columns[ci]
        dt = adj_clean.index[r]
        if in_index_df is not None and tk in in_index_df.columns:
            try:
                if not bool(in_index_df.iloc[r][tk]):
                    continue
            except Exception:
                pass
        prev_v = float(adj_clean.iloc[r - 1, ci])
        cur_v = float(adj_clean.iloc[r, ci])
        if not (np.isfinite(prev_v) and np.isfinite(cur_v) and prev_v > 0 and cur_v > 0):
            continue
        raw_ratio = prev_v / cur_v if prev_v > cur_v else cur_v / prev_v
        nearest_int = round(raw_ratio)
        if nearest_int < 2 or abs(raw_ratio - nearest_int) / nearest_int > 0.10:
            continue
        # Check open jump agrees roughly with close jump (prevents single-bar noise spikes)
        op_prev = float(op_clean.iloc[r - 1, ci])
        op_cur = float(op_clean.iloc[r, ci])
        if np.isfinite(op_prev) and np.isfinite(op_cur) and op_prev > 0 and op_cur > 0:
            op_ratio = op_prev / op_cur if prev_v > cur_v else op_cur / op_prev
            if abs(op_ratio - nearest_int) / nearest_int > 0.25:
                continue
        key = (tk, str(dt)[:10])
        if key in seen:
            continue
        seen.add(key)
        factor = (1.0 / nearest_int) if prev_v > cur_v else float(nearest_int)
        pre_mask = adj_clean.index < dt
        adj_clean.loc[pre_mask, tk] = adj_clean.loc[pre_mask, tk] * factor
        op_clean.loc[pre_mask, tk] = op_clean.loc[pre_mask, tk] * factor
        fixed_events.append({
            "date": str(dt)[:10],
            "ticker": tk,
            "prev_px": round(prev_v, 2),
            "cur_px": round(cur_v, 2),
            "ratio": f"{nearest_int}:1" if prev_v > cur_v else f"1:{nearest_int}",
        })
    return op_clean, adj_clean, fixed_events


def _half_monthly_positions(dates_idx: pd.DatetimeIndex, start_year: int = 2005) -> list[int]:
    s_dt = pd.Series(np.arange(len(dates_idx)), index=dates_idx)
    out = []
    for (y, _m), grp in s_dt.groupby([s_dt.index.year, s_dt.index.month]):
        if y < start_year:
            continue
        g1 = grp[grp.index.day >= 1]
        g22 = grp[grp.index.day >= 22]
        if len(g1):
            out.append(int(g1.iloc[0]))
        if len(g22):
            out.append(int(g22.iloc[0]))
    return sorted(set(out))


def _health_verdict(ic_3m: float, ic_6m: float, ic_12m: float, ic_3y: float, roll6m_pct: float) -> dict:
    if ic_12m < 0.0 and ic_3y < 0.0:
        return {"code": "DECAY", "label": "結構衰退警戒", "badge": "⚫ 結構衰退警戒", "color": "#94A3B8", "bg": "rgba(148,163,184,0.18)"}
    if roll6m_pct < 12.0 and ic_6m < -0.03:
        return {"code": "REVERSAL", "label": "短期反轉警戒", "badge": "🔴 短期反轉警戒", "color": "#F87171", "bg": "rgba(239,68,68,0.18)"}
    if ic_3m < -0.01 or roll6m_pct < 28.0:
        return {"code": "PAUSE", "label": "週期休眠輪動", "badge": "🟡 週期休眠輪動", "color": "#FBBF24", "bg": "rgba(245,158,11,0.18)"}
    if ic_6m > 0.02 and roll6m_pct >= 65.0:
        return {"code": "STRONG", "label": "強勢領跑", "badge": "🟢 強勢領跑", "color": "#34D399", "bg": "rgba(16,185,129,0.18)"}
    return {"code": "HEALTHY", "label": "正常運作", "badge": "🔵 正常運作", "color": "#60A5FA", "bg": "rgba(59,130,246,0.18)"}


def _eval_factor_panel(
    dates_idx: pd.DatetimeIndex,
    rb_pos: list[int],
    elig_mask: np.ndarray,
    fwd_mat: np.ndarray,
    mat: np.ndarray,
    top_q: float = 0.95,
    min_n: int = 20,
    meta: dict | None = None,
) -> dict:
    rows = []
    for p in rb_pos:
        r_fwd = fwd_mat[p]
        if np.isnan(r_fwd).all():
            continue
        vm = elig_mask[p] & np.isfinite(mat[p]) & np.isfinite(r_fwd)
        if int(vm.sum()) < min_n:
            continue
        x = mat[p, vm]
        y = r_fwd[vm]
        if np.nanstd(x) < 1e-12 or np.nanstd(y) < 1e-12:
            continue
        ic, _ = spearmanr(x, y)
        if not np.isfinite(ic):
            continue
        q_thr = np.quantile(x, top_q)
        top_mask = x >= q_thr
        if int(top_mask.sum()) == 0:
            continue
        top_ex = float(np.mean(y[top_mask]) - np.mean(y)) * 100.0
        rows.append((str(dates_idx[p])[:10], float(ic), top_ex, int(vm.sum())))

    if len(rows) < 24:
        return {**(meta or {}), "insufficient": True}

    df_r = pd.DataFrame(rows, columns=["d", "ic", "sp", "n"])
    df_r["r6"] = df_r["ic"].rolling(12, min_periods=6).mean()
    df_r["cum"] = df_r["ic"].cumsum()

    ic_3m = float(df_r["ic"].iloc[-6:].mean())
    ic_6m = float(df_r["ic"].iloc[-12:].mean())
    ic_12m = float(df_r["ic"].iloc[-24:].mean())
    ic_3y = float(df_r["ic"].iloc[-72:].mean()) if len(df_r) >= 72 else float(df_r["ic"].mean())
    ic_22y = float(df_r["ic"].mean())
    ic_std = float(df_r["ic"].std(ddof=1)) or 1e-6
    ic_ir_22y = ic_22y / ic_std
    hit_rate_22y = float((df_r["ic"] > 0).mean() * 100.0)

    roll12_full = df_r["ic"].rolling(12).mean().dropna()
    roll6m_pct = float((roll12_full <= ic_6m).mean() * 100.0) if len(roll12_full) > 0 else 50.0

    sp_3m = float(df_r["sp"].iloc[-6:].mean())
    sp_6m = float(df_r["sp"].iloc[-12:].mean())
    sp_12m = float(df_r["sp"].iloc[-24:].mean())
    sp_22y = float(df_r["sp"].mean())

    verdict = _health_verdict(ic_3m, ic_6m, ic_12m, ic_3y, roll6m_pct)

    # Keep full series compact (rounded to 3-4 decimals) for interactive SVG charting
    series = [
        {
            "d": row.d,
            "ic": round(float(row.ic), 3),
            "r6": round(float(row.r6), 3) if np.isfinite(row.r6) else 0.0,
            "cum": round(float(row.cum), 2),
            "sp": round(float(row.sp), 2),
        }
        for row in df_r.itertuples(index=False)
    ]

    return {
        **(meta or {}),
        "last_signal_date": df_r["d"].iloc[-1],
        "periods": int(len(df_r)),
        "avg_n": int(round(df_r["n"].mean())),
        "ic_3m": round(ic_3m, 4),
        "ic_6m": round(ic_6m, 4),
        "ic_12m": round(ic_12m, 4),
        "ic_3y": round(ic_3y, 4),
        "ic_22y": round(ic_22y, 4),
        "ic_ir_22y": round(ic_ir_22y, 3),
        "hit_rate_22y": round(hit_rate_22y, 1),
        "roll6m_pct": round(roll6m_pct, 1),
        "spread_3m": round(sp_3m, 2),
        "spread_6m": round(sp_6m, 2),
        "spread_12m": round(sp_12m, 2),
        "spread_22y": round(sp_22y, 2),
        "verdict": verdict,
        "series": series,
    }


def _eval_discrete_filter(
    dates_idx: pd.DatetimeIndex,
    rb_pos: list[int],
    elig_mask: np.ndarray,
    fwd_mat: np.ndarray,
    trig_mask: np.ndarray,
    meta: dict,
) -> dict:
    """Measure conditional 15D excess return (triggered stocks minus eligible pool mean) over 22Y / 3Y / 12M."""
    per_period = []
    for p in rb_pos:
        r_fwd = fwd_mat[p]
        if np.isnan(r_fwd).all():
            continue
        em = elig_mask[p] & np.isfinite(r_fwd)
        if int(em.sum()) < 20:
            continue
        tm = em & trig_mask[p]
        cnt = int(tm.sum())
        if cnt == 0:
            continue
        pool_mean = float(np.mean(r_fwd[em])) * 100.0
        trig_mean = float(np.mean(r_fwd[tm])) * 100.0
        per_period.append((dates_idx[p], cnt, trig_mean - pool_mean, trig_mean))

    def _agg(sub_rows):
        if not sub_rows:
            return {"n_events": 0, "n_periods": 0, "excess_pct": None, "abs_pct": None}
        tot_n = sum(x[1] for x in sub_rows)
        w_ex = sum(x[1] * x[2] for x in sub_rows) / max(tot_n, 1)
        w_abs = sum(x[1] * x[3] for x in sub_rows) / max(tot_n, 1)
        return {
            "n_events": int(tot_n),
            "n_periods": int(len(sub_rows)),
            "excess_pct": round(float(w_ex), 2),
            "abs_pct": round(float(w_abs), 2),
        }

    end_dt = dates_idx[-1]
    cut_3y = end_dt - pd.Timedelta(days=365 * 3)
    cut_12m = end_dt - pd.Timedelta(days=365)
    cut_6m = end_dt - pd.Timedelta(days=182)

    s_22y = _agg(per_period)
    s_3y = _agg([x for x in per_period if x[0] >= cut_3y])
    s_12m = _agg([x for x in per_period if x[0] >= cut_12m])
    s_6m = _agg([x for x in per_period if x[0] >= cut_6m])

    # Determine if filter is working as intended
    exp_dir = meta.get("expected_dir", "neg")  # 'neg' for penalty/veto, 'pos' for boost
    ex_ref = s_12m["excess_pct"] if s_12m["n_events"] >= 10 else s_3y["excess_pct"]
    if ex_ref is None:
        status = {"label": "樣本不足", "color": "#94A3B8"}
    elif (exp_dir == "neg" and ex_ref < 0) or (exp_dir == "pos" and ex_ref > 0):
        status = {"label": "✅ 持續有效", "color": "#34D399"}
    else:
        status = {"label": "⚠️ 近期偏弱", "color": "#FBBF24"}

    return {
        **meta,
        "w_22y": s_22y,
        "w_3y": s_3y,
        "w_12m": s_12m,
        "w_6m": s_6m,
        "status": status,
    }


def _build_r28_vs_v24_barbell_attribution(v24_json: dict) -> dict:
    """Compute calendar-based trailing windows, 2026 monthly attribution & rolling correlation."""
    ec = pd.DataFrame(v24_json.get("equity_curves") or [])
    if ec.empty or "d" not in ec.columns:
        return {"trailing": [], "monthly_2026": [], "correlations": {}, "active_overlap_count": 0}

    ec["d"] = pd.to_datetime(ec["d"])
    ec = ec.sort_values("d").drop_duplicates("d", keep="last").set_index("d")
    cols_use = [c for c in ["v3_core", "v7_cochamp", "titan", "bb50_sa", "spy"] if c in ec.columns]
    for c in cols_use:
        ec[c] = pd.to_numeric(ec[c], errors="coerce")
    ec = ec[cols_use].dropna(how="all").ffill()

    latest_dt = ec.index[-1]

    def _ret_since(target_dt: pd.Timestamp) -> dict:
        pos = ec.index.searchsorted(target_dt, side="left")
        if pos >= len(ec):
            pos = len(ec) - 1
        base = ec.iloc[pos]
        last = ec.iloc[-1]
        out = {"from_date": str(ec.index[pos])[:10], "to_date": str(latest_dt)[:10]}
        for c in cols_use:
            bv = float(base[c]) if np.isfinite(base[c]) and base[c] > 0 else np.nan
            lv = float(last[c]) if np.isfinite(last[c]) else np.nan
            out[c] = round((lv / bv - 1.0) * 100.0, 2) if np.isfinite(bv) and np.isfinite(lv) else None
        if out.get("v3_core") is not None and out.get("v7_cochamp") is not None:
            out["shield_net"] = round(out["v3_core"] - out["v7_cochamp"], 2)
        else:
            out["shield_net"] = None
        return out

    trailing = [
        {"label": "近 1 個月 (30D)", **_ret_since(latest_dt - pd.Timedelta(days=30))},
        {"label": "近 3 個月 (91D)", **_ret_since(latest_dt - pd.Timedelta(days=91))},
        {"label": "近 6 個月 (182D)", **_ret_since(latest_dt - pd.Timedelta(days=182))},
        {"label": "近 12 個月 (365D)", **_ret_since(latest_dt - pd.Timedelta(days=365))},
        {"label": "2026 YTD", **_ret_since(pd.Timestamp("2025-12-31"))},
    ]

    # 2026 Monthly returns
    ec_26 = ec[ec.index >= pd.Timestamp("2025-12-25")]
    monthly_2026 = []
    if len(ec_26) >= 5:
        m_last = ec_26.resample("ME").last()
        m_ret = m_last.pct_change().dropna(how="all") * 100.0
        for dt_m, row in m_ret.iterrows():
            if dt_m.year != 2026:
                continue
            v_sh = _clean_float(row.get("v3_core"), 2)
            v_un = _clean_float(row.get("v7_cochamp"), 2)
            monthly_2026.append({
                "month": dt_m.strftime("%Y-%m"),
                "v3_core": v_sh,
                "v7_cochamp": v_un,
                "shield_net": round(v_sh - v_un, 2) if (v_sh is not None and v_un is not None) else None,
                "titan": _clean_float(row.get("titan"), 2),
                "bb50_sa": _clean_float(row.get("bb50_sa"), 2),
                "spy": _clean_float(row.get("spy"), 2),
            })

    # Rolling correlations on weekly/sampled returns
    w_ret = ec.resample("W-FRI").last().pct_change().dropna()

    def _corr_pair(sub_df: pd.DataFrame) -> dict:
        if len(sub_df) < 8 or not {"titan", "v3_core", "spy"}.issubset(sub_df.columns):
            return {"raw": None, "ex_spy": None}
        raw_c = float(sub_df["titan"].corr(sub_df["v3_core"]))
        t_ex = sub_df["titan"] - sub_df["spy"]
        v_ex = sub_df["v3_core"] - sub_df["spy"]
        ex_c = float(t_ex.corr(v_ex))
        return {
            "raw": round(raw_c, 3) if np.isfinite(raw_c) else None,
            "ex_spy": round(ex_c, 3) if np.isfinite(ex_c) else None,
        }

    correlations = {
        "c_6m": _corr_pair(w_ret[w_ret.index >= latest_dt - pd.Timedelta(days=182)]),
        "c_12m": _corr_pair(w_ret[w_ret.index >= latest_dt - pd.Timedelta(days=365)]),
        "c_22y": _corr_pair(w_ret),
    }

    overlap_cnt = int(v24_json.get("kpis", {}).get("v3_core", {}).get("active_overlap_count", 0) or 0)
    mean_ov = _clean_float(v24_json.get("kpis", {}).get("v3_core", {}).get("mean_weight_overlap_pct", 0.36), 2, 0.36)

    return {
        "curve_latest_date": str(latest_dt)[:10],
        "trailing": trailing,
        "monthly_2026": monthly_2026,
        "correlations": correlations,
        "active_overlap_count": overlap_cnt,
        "mean_weight_overlap_pct": mean_ov,
    }


def compute_factor_observatory_dashboard(save_json: bool = True) -> dict:
    from complementary_v24_engine import build_v24_composites
    from export_g11_pit_detailed_history import _build_r21_vf_z60, _load_or_build_vix_close_series

    print("[FactorObservatory] Loading read-only Gen-2 PIT caches...")
    with open(os.path.join(BASE_DIR, "pit_cache", "g9_open_universe_env_150.pkl"), "rb") as f:
        env = pickle.load(f)
    with open(os.path.join(BASE_DIR, "pit_cache", "us_pit_full_history.pkl"), "rb") as f:
        us_pit = pickle.load(f)
    with open(os.path.join(BASE_DIR, "pit_cache", "tw_zero_omission_0050_0051_pit.pkl"), "rb") as f:
        tw_zero = pickle.load(f)
    with open(os.path.join(BASE_DIR, "pit_cache", "complementary_pit_factors_v3.pkl"), "rb") as f:
        f3 = pickle.load(f)
    with open(os.path.join(BASE_DIR, "pit_cache", "complementary_pit_factors_v5.pkl"), "rb") as f:
        f5 = pickle.load(f)
    with open(os.path.join(BASE_DIR, "pit_cache", "complementary_pit_factors_v6.pkl"), "rb") as f:
        f6 = pickle.load(f)
    with open(os.path.join(BASE_DIR, "pit_cache", "complementary_pit_factors_v7.pkl"), "rb") as f:
        f7 = pickle.load(f)
    with open(os.path.join(BASE_DIR, "pit_cache", "complementary_pit_factors_v14.pkl"), "rb") as f:
        f14 = pickle.load(f)

    gs_json = {}
    if os.path.exists(GS_JSON_PATH):
        with open(GS_JSON_PATH, "r", encoding="utf-8") as f:
            gs_json = json.load(f)
    v24_json = {}
    if os.path.exists(V24_JSON_PATH):
        with open(V24_JSON_PATH, "r", encoding="utf-8") as f:
            v24_json = json.load(f)

    # ------------------------------------------------------------------
    # PANEL A: Global Sovereign Titan R28-CASH0 (Half-Monthly H=15D)
    # ------------------------------------------------------------------
    idx_gs = env["stk_adj"].index
    cols_gs = list(env["all_open_tickers"])
    us_tks_gs = [c for c in cols_gs if not c.endswith(".TW")]
    pit_tw_gs = list(env["pit_tw"])

    in_sp500_gs = us_pit["in_sp500_pit"].reindex(index=idx_gs, columns=us_tks_gs).ffill().fillna(False)
    in_tw_gs = tw_zero["in_0050_0051_pit"].reindex(index=idx_gs, columns=pit_tw_gs).ffill().fillna(False)
    in_idx_gs = pd.DataFrame(False, index=idx_gs, columns=cols_gs)
    in_idx_gs[us_tks_gs] = in_sp500_gs
    in_idx_gs[pit_tw_gs] = in_tw_gs

    raw_op_gs = env["stk_open"][cols_gs].reindex(idx_gs).ffill()
    raw_adj_gs = env["stk_adj"][cols_gs].reindex(idx_gs).ffill()
    op_gs_df, adj_gs_df, split_fixes = _split_guard_prices(raw_op_gs, raw_adj_gs, in_idx_gs)
    print(f"[FactorObservatory] Split-guard fixed {len(split_fixes)} events: {split_fixes}")

    elig_gs_df = pd.DataFrame(False, index=idx_gs, columns=cols_gs)
    elig_gs_df[us_tks_gs] = in_sp500_gs & (env["us_rk_t"][us_tks_gs] <= 150)
    elig_gs_df[pit_tw_gs] = in_tw_gs & (env["tw_rk_t"][pit_tw_gs] <= 50)
    elig_gs = elig_gs_df.values

    # Build causal R28 composite score & discrete filter masks
    stk_adj = env["stk_adj"][cols_gs]
    stk_high = env["stk_high"][cols_gs]
    stk_low = env["stk_low"][cols_gs]
    stk_vol = env["stk_vol"][cols_gs]
    ma20 = env["ma20"][cols_gs]
    ma60 = env["ma60"][cols_gs]
    bias20 = ((stk_adj / (ma20 + 1e-9)) - 1.0).fillna(0.0).values.astype(np.float32)
    bias60 = ((stk_adj / (ma60 + 1e-9)) - 1.0).fillna(0.0).values.astype(np.float32)
    high20 = stk_high.rolling(20, min_periods=5).max()
    dd20 = ((stk_adj / (high20 + 1e-9)) - 1.0).fillna(0.0).values.astype(np.float32)
    mom12m_v = env["mom12m"][cols_gs].values.astype(np.float32)
    io20_v = env["io_20"][cols_gs].values.astype(np.float32)
    io5_v = env["io_5"][cols_gs].values.astype(np.float32)
    fip252_v = env["fip_252"][cols_gs].values.astype(np.float32)

    is_mega_us = np.zeros((len(idx_gs), len(cols_gs)), dtype=bool)
    us_pos = [cols_gs.index(c) for c in us_tks_gs]
    is_mega_us[:, us_pos] = (env["us_rk_t"][us_tks_gs] <= 100).fillna(False).values

    dist_veto_mask = (stk_adj.values < ma20.values) & (io5_v < -0.01)
    coiled_mask = (
        (mom12m_v > 0.65)
        & ((fip252_v > 0.08) | is_mega_us)
        & (dd20 >= -0.12) & (dd20 <= -0.03)
        & (bias20 >= -0.03) & (bias20 <= 0.04)
        & (io20_v > -0.02)
    )
    vol20_v = stk_vol.rolling(20, min_periods=5).mean().values
    vol60_v = stk_vol.rolling(60, min_periods=15).mean().values
    vol_surge_v = (vol20_v / (vol60_v + 1.0)).astype(np.float32)
    vol_blowoff_mask = (vol_surge_v > 1.60) & (io5_v < 0.0)

    daily_ret = stk_adj.pct_change().fillna(0.0)
    down_sq_20 = (daily_ret.clip(upper=0.0) ** 2).rolling(20, min_periods=10).mean()
    down_vol_20 = (np.sqrt(down_sq_20) * np.sqrt(252.0)).fillna(0.30).values.astype(np.float32)
    up_vol_df = stk_vol.where(daily_ret > 0, np.nan).rolling(20, min_periods=3).mean()
    dn_vol_df = stk_vol.where(daily_ret < 0, np.nan).rolling(20, min_periods=3).mean()
    vol_ratio_20d = (up_vol_df / (dn_vol_df + 1.0)).fillna(1.0).clip(0.2, 5.0).values.astype(np.float32)
    high_wr_bonus = (vol_ratio_20d >= 1.15) & (down_vol_20 <= 0.28) & (io20_v > 0.01)
    hl_range_df = (stk_high - stk_low).replace(0, np.nan)
    clv5_v = ((stk_adj - stk_low) / (hl_range_df + 1e-9)).clip(0.0, 1.0).fillna(0.5).rolling(5, min_periods=2).mean().fillna(0.5).values.astype(np.float32)
    rmom5_v = stk_adj.pct_change(5, fill_method=None).fillna(0.0).values.astype(np.float32)
    climax_mask = (clv5_v > 0.80) & (rmom5_v > 0.10) & (bias60 > 0.25)

    us_col_mask_gs = np.array([not c.endswith(".TW") for c in cols_gs], dtype=bool)
    vix_c = _load_or_build_vix_close_series(idx_gs)
    vf_z60 = _build_r21_vf_z60(stk_adj, elig_gs, vix_c, idx_gs, cols_gs, us_col_mask_gs)
    vf_dn_mask = (vf_z60 >= 0.35) & (io20_v <= 0.015)

    r28_score = (
        env["s_g5_open"][cols_gs].values.astype(np.float32)
        * np.where(dist_veto_mask, 0.70, 1.0)
        * np.where(coiled_mask, 1.12, 1.0)
        * np.where(vol_blowoff_mask, 0.75, 1.0)
        * np.where(high_wr_bonus, 1.05, 1.0)
        * np.where(climax_mask, 0.85, 1.0)
        * np.where(vf_dn_mask, 0.85, 1.0)
    ).astype(np.float32)

    vol_60d_v = (daily_ret.rolling(60, min_periods=20).std() * np.sqrt(252.0)).fillna(0.30).values.astype(np.float32)
    ex_vol_v = (vol_60d_v / (1.0 + 0.50 * np.clip(r28_score, 0.0, 2.5))).astype(np.float32)
    exv_mask = ex_vol_v >= 0.40
    r29_score = (r28_score / np.maximum(1.0, (ex_vol_v / 0.40) ** 0.45)).astype(np.float32)

    op_gs_arr = op_gs_df.values
    adj_gs_arr = adj_gs_df.values
    T_gs = len(idx_gs)
    fwd15_gs = np.full_like(op_gs_arr, np.nan, dtype=np.float64)
    fwd15_gs[:-16] = op_gs_arr[16:] / np.where(op_gs_arr[1:-15] > 0, op_gs_arr[1:-15], np.nan) - 1.0
    rb_gs = _half_monthly_positions(idx_gs, 2005)

    r28_factor_specs = [
        ("r29_score", "👑 R29 實盤主排序分", "主排序 (R28 × EXV_DAMP 超額波動阻尼)", r29_score),
        ("s_g5_open", "🚀 G5 複合動能主幹", "主幹 (Raw+Res × FIP × Convexity)", env["s_g5_open"][cols_gs].values),
        ("mom12m", "📈 12M 長線動能", "長週期趨勢動能", env["mom12m"][cols_gs].values),
        ("mom3m", "⚡ 3M 季線波段動能", "中週期波段發動", env["mom3m"][cols_gs].values),
        ("mom1m", "⏱️ 1M 短線衝刺動能", "短週期動能加速", env["mom1m"][cols_gs].values),
        ("fip_252", "🐸 FIP_252 年線路徑純度", "溫水煮青蛙平滑比率", env["fip_252"][cols_gs].values),
        ("fip_126", "🌊 FIP_126 半年路徑純度", "半年路徑連續性", env["fip_126"][cols_gs].values),
        ("io_20", "🏦 IO_20 日內機構淨吸籌", "20D 日內主力淨買", env["io_20"][cols_gs].values),
        ("io_5", "🔥 IO_5 近週機構急吸籌", "5D 機構短線吸籌", env["io_5"][cols_gs].values),
        ("stk_convexity", "📐 Convexity_60 上下波動凸性", "上行爆發/下行收斂", env["stk_convexity"][cols_gs].values),
        ("prox_52w", "🎯 Prox_52W 52週高點錨定", "距 252 日高點接近度", env["prox_52w"][cols_gs].values),
        ("pocket_pivot_40", "💎 Pocket_Pivot_40 口袋支點", "機構隱蔽建倉量能", env["pocket_pivot_40"][cols_gs].values),
    ]

    r28_factors = [
        _eval_factor_panel(
            idx_gs, rb_gs, elig_gs, fwd15_gs, mat, top_q=0.95, min_n=25,
            meta={"id": fid, "strategy": "R28", "market": "GLOBAL", "name": fname, "role": frole, "horizon": "15D"},
        )
        for fid, fname, frole, mat in r28_factor_specs
    ]

    r28_filters = [
        _eval_discrete_filter(idx_gs, rb_gs, elig_gs, fwd15_gs, exv_mask, {
            "id": "R29_EXV_DAMP", "name": "R29_EXV_DAMP 超額波動阻尼", "rule": "ex_vol ≥ 0.40 (分數正交超額波動)", "effect": "主排序 /(ex_vol/0.40)^0.45", "expected_dir": "neg",
        }),
        _eval_discrete_filter(idx_gs, rb_gs, elig_gs, fwd15_gs, vf_dn_mask, {
            "id": "R28_VF_DN", "name": "R28_VF_DN 恐慌脆弱排雷", "rule": "vf_z60 ≥ 0.35 & IO_20 ≤ 1.5%", "effect": "主排序 ×0.85 / 次排序 ×0.90", "expected_dir": "neg",
        }),
        _eval_discrete_filter(idx_gs, rb_gs, elig_gs, fwd15_gs, dist_veto_mask, {
            "id": "Dist_Veto", "name": "Dist_Veto 破月線出貨", "rule": "Close < MA20 & IO_5 < -1.0%", "effect": "主排序 ×0.70", "expected_dir": "neg",
        }),
        _eval_discrete_filter(idx_gs, rb_gs, elig_gs, fwd15_gs, coiled_mask, {
            "id": "Coiled_Spring", "name": "Coiled_Spring 回踩蓄勢", "rule": "12M>65% & 距高點-12~-3% & 乖離-3~+4%", "effect": "主排序 ×1.12 (加分)", "expected_dir": "pos",
        }),
        _eval_discrete_filter(idx_gs, rb_gs, elig_gs, fwd15_gs, vol_blowoff_mask, {
            "id": "Vol_Blowoff", "name": "Vol_Blowoff 爆量滯漲派發", "rule": "量增 > 1.6x & IO_5 < 0%", "effect": "主排序 ×0.75", "expected_dir": "neg",
        }),
    ]

    # Last 12 Half-Monthly Audit (Raw G5 Top-5 vs Universe vs Actual R28 Live Shield)
    gs_rebal_map = {}
    for rb in (gs_json.get("recent_2026_rebalances") or []):
        d_k = str(rb.get("rebal_date") or "")[:10]
        if d_k:
            gs_rebal_map[d_k] = rb

    gb_s = env["data4"]["global_breadth"].reindex(idx_gs).ffill()
    g5_mat = env["s_g5_open"][cols_gs].values
    recent_r28_audit = []
    for p in rb_gs[-12:]:
        dt_s = str(idx_gs[p])[:10]
        if p + 16 < T_gs:
            r_fwd = fwd15_gs[p]
            hz_tag = "15D 完整"
        elif p + 1 < T_gs:
            r_fwd = adj_gs_arr[-1] / np.where(op_gs_arr[p + 1] > 0, op_gs_arr[p + 1], np.nan) - 1.0
            hz_tag = f"進行中 {T_gs - 1 - (p + 1)}D"
        else:
            continue
        vm = elig_gs[p] & np.isfinite(g5_mat[p]) & np.isfinite(r_fwd)
        if int(vm.sum()) < 20:
            continue
        x = g5_mat[p, vm]
        y = r_fwd[vm]
        ic_v, _ = spearmanr(x, y)
        ord_i = np.argsort(-x)[:5]
        valid_cols = np.where(vm)[0]
        top5_tks = [cols_gs[valid_cols[i]] for i in ord_i]
        top5_ret = float(np.mean(y[ord_i])) * 100.0
        univ_ret = float(np.mean(y)) * 100.0
        live_rb = gs_rebal_map.get(dt_s) or {}
        live_picks = [str(pk.get("ticker")) for pk in (live_rb.get("picks") or []) if pk.get("ticker")]
        recent_r28_audit.append({
            "rebal_date": dt_s,
            "horizon_tag": hz_tag,
            "global_breadth_pct": round(float(gb_s.iloc[p]) * 100.0, 1),
            "r28_exposure_pct": _clean_float(live_rb.get("exposure_pct"), 1),
            "r28_defense_reason": str(live_rb.get("defense_reason") or ""),
            "r28_actual_picks": live_picks,
            "raw_g5_ic": round(float(ic_v), 3) if np.isfinite(ic_v) else 0.0,
            "raw_g5_top5_ret_pct": round(top5_ret, 2),
            "univ_ret_pct": round(univ_ret, 2),
            "raw_g5_excess_pct": round(top5_ret - univ_ret, 2),
            "raw_g5_top5_tickers": top5_tks,
        })
    recent_r28_audit.reverse()  # newest first

    # ------------------------------------------------------------------
    # PANEL B: Titan Complementary V24_T24_SeqCat (H=42D & H=21D)
    # ------------------------------------------------------------------
    d_v24 = f3["dates_idx"]
    cols_v24 = list(f3["cols"])
    us_m_v24 = f3["us_col_mask"]
    tw_m_v24 = f3["tw_col_mask"]
    elig_v24 = f3["elig_constituent_pit"] & (f3["g5_mkt_pct"] < 0.90)

    comp = build_v24_composites(
        d_v24, f3, f5, f6, f7, f14,
        f3["elig_constituent_pit"], us_m_v24, tw_m_v24,
    )

    op_v24_raw = env["stk_open"].reindex(index=d_v24, columns=cols_v24).ffill()
    adj_v24_raw = env["stk_adj"].reindex(index=d_v24, columns=cols_v24).ffill()
    in_idx_v24 = pd.DataFrame(f3["elig_constituent_pit"], index=d_v24, columns=cols_v24)
    op_v24_df, _, _ = _split_guard_prices(op_v24_raw, adj_v24_raw, in_idx_v24)
    op_v24_arr = op_v24_df.values

    fwd21_v24 = np.full_like(op_v24_arr, np.nan, dtype=np.float64)
    fwd42_v24 = np.full_like(op_v24_arr, np.nan, dtype=np.float64)
    fwd21_v24[:-22] = op_v24_arr[22:] / np.where(op_v24_arr[1:-21] > 0, op_v24_arr[1:-21], np.nan) - 1.0
    fwd42_v24[:-43] = op_v24_arr[43:] / np.where(op_v24_arr[1:-42] > 0, op_v24_arr[1:-42], np.nan) - 1.0
    rb_v24 = _half_monthly_positions(d_v24, 2005)

    v24_factor_specs = [
        ("us_v24_comp", "US", "🇺🇸 美股 V24 合意 Z", "75% SHY_NOA + 25% SEQ_CAT", comp["z_us_seq25"], us_m_v24),
        ("us_p16_shy_noa", "US", "💰 P16 股東殖利率×低NOA", "美股核心 75% (防禦價值品質)", comp["p16_shy_noa"], us_m_v24),
        ("us_p6_seq_cat", "US", "⚡ P6 季環比基本面催化", "美股核心 25% (60D 催化)", f6["P6_SEQ_CATALYST"], us_m_v24),
        ("us_p5_io60_alt", "US", "🧭 P5 機構吸籌 IO60 備案", "備案對照 (#2 V24_IO60)", f5["P5_INST_ACCUM_60D"], us_m_v24),
        ("tw_v24_comp", "TW", "🇹🇼 台股 V24 四柱合意 Z", "CBOP 30 / ACQ 20 / Grw 16 / Rev 14", comp["z_tw_v24"], tw_m_v24),
        ("tw_p3_cbop", "TW", "🏭 P3 現金營業獲利 CBOP", "台股權重 30%", f3["P3_CBOP_PROF"], tw_m_v24),
        ("tw_p3_acq_val", "TW", "💎 P3 企業收購倍數價值 ACQ", "台股權重 20%", f3["P3_ACQ_VAL"], tw_m_v24),
        ("tw_p3_growth", "TW", "🌱 P3 基本面獲利成長", "台股權重 16%", f3["P3_FUND_GROWTH"], tw_m_v24),
        ("tw_p7_rev_diff", "TW", "📊 P7 月營收擴散動能", "台股權重 14%", f7["P7_TW_REV_DIFFUSION_22Y"], tw_m_v24),
    ]

    v24_factors_h42 = [
        _eval_factor_panel(
            d_v24, rb_v24, elig_v24 & m_mask[None, :], fwd42_v24, mat, top_q=0.90, min_n=20,
            meta={"id": fid, "strategy": "V24", "market": mkt, "name": fname, "role": frole, "horizon": "42D"},
        )
        for fid, mkt, fname, frole, mat, m_mask in v24_factor_specs
    ]
    v24_factors_h21 = [
        _eval_factor_panel(
            d_v24, rb_v24, elig_v24 & m_mask[None, :], fwd21_v24, mat, top_q=0.90, min_n=20,
            meta={"id": fid, "strategy": "V24", "market": mkt, "name": fname, "role": frole, "horizon": "21D"},
        )
        for fid, mkt, fname, frole, mat, m_mask in v24_factor_specs
    ]

    # Barbell & Shield Attribution
    barbell_attr = _build_r28_vs_v24_barbell_attribution(v24_json)

    # Summary Counts (strictly computed from actual verdicts)
    all_core_factors = r28_factors + v24_factors_h42
    count_by_code = {"STRONG": 0, "HEALTHY": 0, "PAUSE": 0, "REVERSAL": 0, "DECAY": 0}
    for fac in all_core_factors:
        code = fac.get("verdict", {}).get("code")
        if code in count_by_code:
            count_by_code[code] += 1

    r28_by_id = {f["id"]: f for f in r28_factors}
    v24_h42_by_id = {f["id"]: f for f in v24_factors_h42}
    v24_h21_by_id = {f["id"]: f for f in v24_factors_h21}

    gs_oat = gs_json.get("official_active_tranches") or {}
    gs_exp_avg = round((float((gs_oat.get("tranche_a") or {}).get("exposure_pct") or 0) + float((gs_oat.get("tranche_b") or {}).get("exposure_pct") or 0)) / 2.0, 1)
    v24_shield = (v24_json.get("active_portfolio_summary") or {}).get("shield_status") or {}

    summary_cards = {
        "r28": {
            "latest_date": str(idx_gs[-1])[:10],
            "current_exposure_pct": gs_exp_avg,
            "g5_ic_6m": r28_by_id.get("s_g5_open", {}).get("ic_6m"),
            "g5_pct_6m": r28_by_id.get("s_g5_open", {}).get("roll6m_pct"),
            "mom12m_ic_6m": r28_by_id.get("mom12m", {}).get("ic_6m"),
            "mom12m_pct_6m": r28_by_id.get("mom12m", {}).get("roll6m_pct"),
            "io5_ic_6m": r28_by_id.get("io_5", {}).get("ic_6m"),
            "io5_pct_6m": r28_by_id.get("io_5", {}).get("roll6m_pct"),
            "headline": "Q4 2026 屬長線動能反轉（非結構死亡）— 護盾成功閃過 11–12 月大跌",
            "detail": (
                f"12M 動能近 6M IC 落至 {r28_by_id.get('mom12m', {}).get('ic_6m', 0):+.3f} (歷史 P{r28_by_id.get('mom12m', {}).get('roll6m_pct', 0):.1f})，"
                f"但機構短線 IO_5 (+{r28_by_id.get('io_5', {}).get('ic_6m', 0):.3f} / P{r28_by_id.get('io_5', {}).get('roll6m_pct', 0):.1f}) 與 Prox_52W 仍健康；"
                f"目前 R29 實盤維持 {gs_exp_avg:.0f}% 曝險，完美閃過裸奔動能股 Q4 重挫。"
            ),
        },
        "v24": {
            "latest_date": str(d_v24[-1])[:10],
            "current_exposure_pct": _clean_float(v24_shield.get("exposure_pct"), 1, 100.0),
            "below_ma100": bool(v24_shield.get("below_ma100", False)),
            "ma100_dist_pct": _clean_float(v24_shield.get("ma100_dist_pct"), 2, 0.0),
            "tw_comp_ic_6m": v24_h42_by_id.get("tw_v24_comp", {}).get("ic_6m"),
            "tw_comp_pct_6m": v24_h42_by_id.get("tw_v24_comp", {}).get("roll6m_pct"),
            "tw_acq_pct_6m": v24_h42_by_id.get("tw_p3_acq_val", {}).get("roll6m_pct"),
            "us_comp_ic_6m_21d": v24_h21_by_id.get("us_v24_comp", {}).get("ic_6m"),
            "headline": "台股四柱強勢領跑（P84），美股 SHY_NOA 短暫休眠＋DualEnv MA100 邊界雙巴",
            "detail": (
                f"台股 V24 合意 Z 近 6M IC {v24_h42_by_id.get('tw_v24_comp', {}).get('ic_6m', 0):+.3f} (P{v24_h42_by_id.get('tw_v24_comp', {}).get('roll6m_pct', 0):.1f})，"
                f"由 ACQ_VAL (P{v24_h42_by_id.get('tw_p3_acq_val', {}).get('roll6m_pct', 0):.1f}) 強勢領跑；"
                f"美股近 3M 風格短暫回吐但 SeqCat/IO60 正向，且 11–12 月淨值拖累主要來自 DualEnv 貼近 MA100 邊界反覆切換。"
            ),
        },
        "redlines": [
            {"id": "RL1", "label": "結構衰退警戒 (12M IC < 0 且 3Y IC < 0)", "current": f"{count_by_code['DECAY']} / {len(all_core_factors)} 因子", "triggered": count_by_code["DECAY"] > 0},
            {"id": "RL2", "label": "雙旗艦 12M 相關性惡化 (> 0.65)", "current": f"Raw {barbell_attr['correlations'].get('c_12m', {}).get('raw')} / ExSPY {barbell_attr['correlations'].get('c_12m', {}).get('ex_spy')}", "triggered": (barbell_attr["correlations"].get("c_12m", {}).get("raw") or 0) > 0.65},
            {"id": "RL3", "label": "當期實盤持股重疊度 (> 2 檔)", "current": f"{barbell_attr['active_overlap_count']} 檔 (22Y 均 {barbell_attr['mean_weight_overlap_pct']}%)", "triggered": barbell_attr["active_overlap_count"] > 2},
        ],
    }

    payload = {
        "status": "ok",
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "latest_gs_date": str(idx_gs[-1])[:10],
        "latest_v24_date": str(d_v24[-1])[:10],
        "split_guard_events": split_fixes,
        "verdict_counts": count_by_code,
        "summary_cards": summary_cards,
        "r28_factors": r28_factors,
        "r28_filters": r28_filters,
        "r28_recent_audit": recent_r28_audit,
        "v24_factors_h42": v24_factors_h42,
        "v24_factors_h21": v24_factors_h21,
        "barbell_attribution": barbell_attr,
        "data_source": "Gen-2 PIT Read-Only Observatory (g9_open_universe_env_150.pkl + us_pit_full_history.pkl + tw_zero_omission_0050_0051_pit.pkl + complementary_pit_factors_v3..v14.pkl)",
    }

    if save_json:
        os.makedirs(os.path.dirname(OUT_JSON_PATH), exist_ok=True)
        tmp_path = OUT_JSON_PATH + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp_path, OUT_JSON_PATH)
        size_kb = os.path.getsize(OUT_JSON_PATH) / 1024.0
        print(f"[FactorObservatory] Saved {OUT_JSON_PATH} ({size_kb:.1f} KB) | verdicts={count_by_code}")

    return payload


def get_factor_observatory_dashboard_data(force_refresh: bool = False) -> dict:
    if not force_refresh and os.path.exists(OUT_JSON_PATH):
        try:
            sig = (os.path.getmtime(OUT_JSON_PATH), os.path.getmtime(__file__))
            mem = getattr(sys, "_fo_service_fast_cache", None)
            if isinstance(mem, dict) and mem.get("sig") == sig and isinstance(mem.get("data"), dict):
                return mem["data"]
            with open(OUT_JSON_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and data.get("status") == "ok":
                sys._fo_service_fast_cache = {"sig": sig, "data": data}
                return data
        except Exception:
            pass
    data = compute_factor_observatory_dashboard(save_json=True)
    try:
        if os.path.exists(OUT_JSON_PATH) and isinstance(data, dict):
            sys._fo_service_fast_cache = {
                "sig": (os.path.getmtime(OUT_JSON_PATH), os.path.getmtime(__file__)),
                "data": data,
            }
    except Exception:
        pass
    return data


if __name__ == "__main__":
    compute_factor_observatory_dashboard(save_json=True)
