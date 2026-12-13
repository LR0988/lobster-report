#!/usr/bin/env python3
"""
rnd_complementary_v16_benchmark.py
================================================================================
Round 16 Organ-Transplant Breakthrough (`V16`):
Verified Compounder TW Core × Healthy-22Y US Non-Momentum Organs × Bounded
Water-Fill Caps × `dd252` Asymmetric Endogenous Shield (`<= 15` DOF)

Directly resolves ALL remaining Round-15 Critic objections:
  1. Organ-Transplant Dual-Market Core (stops throwing away compounding pillars!):
     - TW keeps `Ctrl_HomogV12` compounding skeleton (`CBOP 30%, ACQ_VAL 20%,
       FUND_GROWTH 16%, TW_REV_DIFFUSION 14%, OP_LEV 14%, rev21 6%`), with
       `NoRev21` ablation across all 4 anchors.
     - US replaces dead `P3_CBOP (t=-0.36)` / `ACQ_VAL` with Gate-0A proven organs:
       `P16_US_SHY_NOA_SAFE22Y` (35%, pre-2009 uses low-semivol healthy dividends,
       zero 2008 distressed-bank yield trap!) + `P16_US_CANNIBAL_NOFIP` (25%,
       strips `z_fip` momentum; pre-2009 uses `IO60 + z_flow`) + `OP_LEV` (15%)
       + `FUND_GROWTH` (10%) + `0.5*rev21 + 0.5*QUAL_PULLBACK` (15%).
  2. Adds `Gate 0A-Top10%` (right-tail `Top-10% minus Market` 4A excess return)
     to distinguish Top-5 compounders from Q1-collapse mine-avoidance factors.
  3. Bounded Water-Filling Projection (`_project_bounded_waterfill`) with
     `entry_stock_cap=0.24, entry_sector_cap=0.33, max_single_tr=0.28` + ZERO
     post-cap normalization bounce (restores `1/sv` risk-budget separation!).
  4. `apply_v16_endogenous_shield`: Adds `dd252 <= -0.10 & below_ma100 -> w_floor`
     (locks 2008 slow bear without V-turn whipsaw) + asymmetric debounce (`0D`
     risk-down / `5D` consecutive confirmation risk-up) + tests `PureEndo (No VIX)`
     vs `ExtremeVIX35` across `BIL` & `DEF2`.
  5. Primary selection strictly on `Ex-2026` (anti-2026-inflation gate) + Full
     `F1–F10`, `B1~B5`, inline `2018-12-31` poisoning (`0.00e+00`) & Tier-2 frontier.
================================================================================
"""
from __future__ import annotations

import json
import os
import pickle
import sqlite3
import sys
import time
import warnings
from datetime import datetime

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from run_loops6_to_10_pit_deep_dive import prepare_clean_1725_pit_env
from build_and_test_zero_omission_0050_0051 import build_zero_omission_tw_0050_0051_pit
from pit_integrity_gatekeeper import assert_post_backtest_trade_and_equity_integrity
from build_complementary_pit_factors import (
    build_all_complementary_factors,
    compute_within_market_rank_z,
    weighted_composite_nan_safe,
)
from build_complementary_pit_factors_v3 import build_all_complementary_factors_v3
from build_complementary_pit_factors_v5 import build_all_complementary_factors_v5
from build_complementary_pit_factors_v6 import build_all_complementary_factors_v6
from build_complementary_pit_factors_v7 import build_all_complementary_factors_v7
from build_complementary_pit_factors_v9 import build_all_complementary_factors_v9
from build_complementary_pit_factors_v14 import build_all_complementary_factors_v14
from benchmark_complementary_pit_strategies import (
    build_shared_market_infra,
    calc_window_metrics,
    combine_barbell_sleeves,
    run_titan_r26_gold_variants,
)
from rnd_complementary_v3_benchmark import build_daily_weights_from_records_v3, make_elig_v3
from rnd_complementary_v5_benchmark import eval_candidate_v5, print_row_v5
from rnd_complementary_v6_benchmark import _calc_split_spread_stats
from rnd_complementary_v13_benchmark import _anchor_dates, _project_hard_caps, build_reserve_series
from rnd_complementary_v14_benchmark import _pairwise_corr_and_mom_corr
from rnd_complementary_v15_benchmark import (
    _reinvest_tranche_cash,
    apply_v15_financed_calm_voltarget,
)

DB_PATH = os.path.join(ROOT_DIR, "tw_stock.db")
OUT_V16_JSON = os.path.join(ROOT_DIR, "complementary_pit_v16_results.json")


def build_v16_derived_us_factors(
    dates_idx: pd.DatetimeIndex,
    f3: dict,
    f5: dict,
    f6: dict,
    f14: dict,
    elig_pit: np.ndarray,
    us_m: np.ndarray,
    tw_m: np.ndarray,
    cutoff_poison_ts: pd.Timestamp | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Build clean 22Y continuous derived US factors from already-audited Gen-2 matrices:
      1. `P16_US_SHY_NOA_SAFE22Y`: `P14_US_SEC_SHY_NOA` (`>= 2009-07-01`);
         `2005–2009-06` fallback = `0.50*RankZ(-semivol) + 0.50*RankZ(div_yield_healthy)`
         where `div_yield_healthy` masks `semivol_pct > 0.60` (eliminates 2008 distressed banks!).
      2. `P16_US_CANNIBAL_NOFIP`: strips `z_fip` momentum (`0.35*buyback + 0.35*OCF/EV + 0.30*PEAD`),
         `2005–2009-06` fallback = `0.60*IO60 + 0.40*z_flow` (completely distinct from SHY_NOA fallback).
    """
    sv = np.asarray(f3["semivol_mat"], dtype=np.float64).copy()
    sv_pct = np.asarray(f3["semivol_pct"], dtype=np.float64).copy()
    div = np.asarray(f3["div_yield_mat"], dtype=np.float64).copy()
    bback = np.asarray(f3["buyback_yield_mat"], dtype=np.float64).copy()
    ocf_ev = np.asarray(f6["P6_OCF_EV"], dtype=np.float64).copy()
    z_pead = np.asarray(f3["z_pead"], dtype=np.float64).copy()
    io60 = np.asarray(f5["P5_INST_ACCUM_60D"], dtype=np.float64).copy()
    z_flow = np.asarray(f3["z_flow"], dtype=np.float64).copy()
    shy_noa_14 = np.asarray(f14["P14_US_SEC_SHY_NOA"], dtype=np.float64).copy()

    if cutoff_poison_ts is not None:
        fut = dates_idx > cutoff_poison_ts
        for arr in (sv, sv_pct, div, bback, ocf_ev, z_pead, io60, z_flow, shy_noa_14):
            arr[fut] = 9.9e12

    is_xbrl_era = (dates_idx >= pd.Timestamp("2009-07-01"))[:, None]
    div_healthy = np.where((sv_pct <= 0.60) & np.isfinite(div), div, 0.0)
    z_div_h = compute_within_market_rank_z(div_healthy, elig_pit, us_m, tw_m)
    z_low_sv = compute_within_market_rank_z(-sv, elig_pit, us_m, tw_m)
    shy_pre = weighted_composite_nan_safe([(z_low_sv, 0.50), (z_div_h, 0.50)], min_avail=1)
    shy_comb = np.where(is_xbrl_era, shy_noa_14, shy_pre)
    p16_shy_noa_22y = compute_within_market_rank_z(shy_comb, elig_pit, us_m, tw_m).astype(np.float32)

    z_bback = compute_within_market_rank_z(bback, elig_pit, us_m, tw_m)
    can_xbrl = weighted_composite_nan_safe([(z_bback, 0.35), (ocf_ev, 0.35), (z_pead, 0.30)], min_avail=2)
    can_pre = weighted_composite_nan_safe([(io60, 0.60), (z_flow, 0.40)], min_avail=1)
    can_comb = np.where(is_xbrl_era, np.where(np.isfinite(can_xbrl), can_xbrl, can_pre), can_pre)
    p16_cannibal_nofip = compute_within_market_rank_z(can_comb, elig_pit, us_m, tw_m).astype(np.float32)

    return p16_shy_noa_22y, p16_cannibal_nofip


def _calc_top10pct_excess_4a(
    score_mat: np.ndarray,
    elig_entry: np.ndarray,
    mkt_mask: np.ndarray,
    anchors: dict[int, pd.DatetimeIndex],
    both_open: pd.DatetimeIndex,
    dt_to_pos: dict,
    px_open: np.ndarray,
) -> dict[str, float]:
    """Compute 4-Anchor mean 63D `Top-10% minus Market Equal-Weight` excess return (`Ex-2026`, `G1`, `G2`, `t`)."""
    t_vals, m_rets, g1_rets, g2_rets = [], [], [], []
    for d in (1, 10, 15, 22):
        mdates = list(anchors[d])
        per_a = []
        for i in range(0, len(mdates) - 3, 3):
            td = mdates[i]
            if td < pd.Timestamp("2005-06-01") or td > pd.Timestamp("2025-12-31"):
                continue
            fi, fo = both_open[both_open > td], both_open[both_open > mdates[i + 3]]
            if len(fi) == 0 or len(fo) == 0:
                continue
            tp, ip, op = dt_to_pos[td], dt_to_pos[fi[0]], dt_to_pos[fo[0]]
            el = elig_entry[tp] & mkt_mask & np.isfinite(score_mat[tp]) & (px_open[ip] > 0) & (px_open[op] > 0)
            cand = np.where(el)[0]
            if len(cand) < 20:
                continue
            rets = (px_open[op, cand] / px_open[ip, cand]) - 1.0
            k_top = max(3, int(round(0.10 * len(cand))))
            top_idx = np.argsort(-score_mat[tp, cand], kind="mergesort")[:k_top]
            ex = float(np.mean(rets[top_idx]) - np.mean(rets)) * 100.0
            per_a.append(ex)
            (g1_rets if td <= pd.Timestamp("2015-12-31") else g2_rets).append(ex)
        if per_a:
            arr_a = np.array(per_a, dtype=np.float64)
            m_rets.append(float(np.mean(arr_a)))
            t_vals.append(float(np.mean(arr_a) / max(np.std(arr_a, ddof=1) / np.sqrt(len(arr_a)), 1e-9)))
    return {
        "top10_ex_4a_pct": round(float(np.mean(m_rets)), 2) if m_rets else 0.0,
        "top10_ex_4a_t": round(float(np.mean(t_vals)), 2) if t_vals else 0.0,
        "top10_ex_g1_pct": round(float(np.mean(g1_rets)), 2) if g1_rets else 0.0,
        "top10_ex_g2_pct": round(float(np.mean(g2_rets)), 2) if g2_rets else 0.0,
    }


def _project_bounded_waterfill(
    chosen: list[int],
    raw_w: np.ndarray,
    sector_ids: np.ndarray,
    w_other_stk: dict[int, float],
    w_other_sec: dict[int, float],
    f_a: float,
    entry_stock_cap: float = 0.24,
    entry_sector_cap: float = 0.33,
    max_single_tr: float = 0.28,
) -> tuple[np.ndarray, float]:
    """
    Zero-Bounce Bounded Water-Filling Projection:
      - Caps each stock at `u_j = min(max_single_tr, max(0, (entry_stock_cap - w_other_j)/f_a))`
      - Caps each sector sum at `U_s = max(0, (entry_sector_cap - W_other_s)/f_a)`
      - NEVER divides by `w.sum()` after capping! If all remaining candidates hit `u_j` or `U_s`,
        breaks cleanly and leaves the unallocatable slack in tranche cash (zero normalization bounce!).
    Returns `(weights_vector, cash_residual_fraction)`.
    """
    k = len(chosen)
    if k == 0:
        return np.zeros(0, dtype=np.float64), 1.0
    rw = np.maximum(np.asarray(raw_w, dtype=np.float64), 1e-8)
    w = rw / rw.sum()

    u_stk = np.array([
        min(max_single_tr, max(0.0, (entry_stock_cap - w_other_stk.get(ci, 0.0)) / f_a))
        for ci in chosen
    ], dtype=np.float64)
    secs = np.array([int(sector_ids[ci]) for ci in chosen], dtype=np.int32)
    uniq_secs = list(set(secs.tolist()))
    u_sec = {s: max(0.0, (entry_sector_cap - w_other_sec.get(s, 0.0)) / f_a) for s in uniq_secs}

    locked = np.zeros(k, dtype=bool)
    for _ in range(25):
        excess = 0.0
        # 1. Sector cap clamp
        for s in uniq_secs:
            sm = (secs == s)
            ss = float(w[sm].sum())
            if ss > u_sec[s] + 1e-7:
                excess += (ss - u_sec[s])
                w[sm] *= (u_sec[s] / ss) if ss > 0 else 0.0
                locked[sm] = True
        # 2. Stock cap clamp
        over = w > u_stk + 1e-7
        if np.any(over):
            excess += float(np.sum(w[over] - u_stk[over]))
            w[over] = u_stk[over]
            locked[over] = True

        rem = 1.0 - float(w.sum())
        if rem <= 1e-6:
            break

        # Find strictly free stocks with BOTH stock & sector headroom
        sec_cur = {s: float(w[secs == s].sum()) for s in uniq_secs}
        free_idx = [
            j for j in range(k)
            if (not locked[j]) and (w[j] < u_stk[j] - 1e-6) and (sec_cur[int(secs[j])] < u_sec[int(secs[j])] - 1e-6)
        ]
        if not free_idx:
            break

        f_arr = np.array(free_idx, dtype=np.int32)
        f_prop = rw[f_arr] / float(np.sum(rw[f_arr]))
        added = 0.0
        for loc_p, j in enumerate(free_idx):
            s = int(secs[j])
            room_stk = max(0.0, u_stk[j] - w[j])
            room_sec = max(0.0, u_sec[s] - sec_cur[s])
            step = min(rem * f_prop[loc_p], room_stk, room_sec)
            if step > 1e-7:
                w[j] += step
                sec_cur[s] += step
                added += step
                if w[j] >= u_stk[j] - 1e-6:
                    locked[j] = True
        if added <= 1e-7:
            break

    w = np.minimum(w, u_stk)
    # Safe tiny precision clip only if sum > 1.0
    if float(w.sum()) > 1.0 + 1e-6:
        w *= 1.0 / float(w.sum())
    cash_res = max(0.0, 1.0 - float(w.sum()))
    return w, cash_res


def run_gate0_v16(
    infra: dict,
    f1: dict,
    f3: dict,
    f5: dict,
    f6: dict,
    f7: dict,
    f9: dict,
    f14: dict,
    p16_shy_noa: np.ndarray,
    p16_cannibal_nofip: np.ndarray,
    elig_entry: np.ndarray,
) -> tuple[dict, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Gate 0A (Q5-Q1 + Top-10% Right-Tail Compounder 4A Check) & Gate 0B on Organ-Transplant V16.
    Returns `(gate0_rep, sc_v16_withrev, sc_v16_norev, z_us_wrev, z_tw_wrev, z_us_nrev, z_tw_nrev)`.
    """
    print("\n🔎 [Gate 0A + Top-10%] V16 Organ-Transplant Screen (`Q5-Q1` & `Top-10% minus Mkt` | 4-Anchor Ex-2026):")
    both_open = infra["both_open_dates"]
    px_open = infra["px_open_arr"]
    dt_to_pos = infra["dt_to_pos"]
    us_m, tw_m, elig_pit = f3["us_col_mask"], f3["tw_col_mask"], f3["elig_constituent_pit"]
    mom_mat = f1["mom_12_1_z"]
    anchors = {d: _anchor_dates(both_open, d) for d in (1, 10, 15, 22)}

    us_pool = {
        "P16_US_SHY_NOA_SAFE22Y": p16_shy_noa,
        "P16_US_CANNIBAL_NOFIP": p16_cannibal_nofip,
        "P9_OP_LEV_22Y": f9["P9_OP_LEV_22Y"],
        "P3_FUND_GROWTH": f3["P3_FUND_GROWTH"],
        "P14_US_QUAL_PULLBACK": f14["P14_US_QUAL_PULLBACK"],
        "z_rev_21d": f5["z_rev_21d"],
        "Ctrl_US_P3_CBOP": f3["P3_CBOP_PROF"],
    }
    tw_pool = {
        "P3_CBOP_PROF": f3["P3_CBOP_PROF"],
        "P3_ACQ_VAL": f3["P3_ACQ_VAL"],
        "P3_FUND_GROWTH": f3["P3_FUND_GROWTH"],
        "P7_TW_REV_DIFFUSION_22Y": f7["P7_TW_REV_DIFFUSION_22Y"],
        "P9_OP_LEV_22Y": f9["P9_OP_LEV_22Y"],
        "z_rev_21d": f5["z_rev_21d"],
    }

    def _eval_full(sigs: dict, m_mask: np.ndarray, title: str) -> dict:
        mom_c, _ = _pairwise_corr_and_mom_corr(sigs, elig_entry, m_mask, mom_mat, anchors[22], dt_to_pos)
        out = {}
        print(f"\n  --- {title} ---")
        for k, mat in sigs.items():
            per_a = {f"D{da:02d}": _calc_split_spread_stats(mat, elig_entry, m_mask, list(anchors[da]), both_open, dt_to_pos, px_open, 3) for da in (1, 10, 15, 22)}
            m4 = round(float(np.mean([per_a[f"D{d:02d}"].get("ex26_mean_pct", 0.0) for d in (1, 10, 15, 22)])), 2)
            t4 = round(float(np.mean([per_a[f"D{d:02d}"].get("nw_t", 0.0) for d in (1, 10, 15, 22)])), 2)
            g1 = round(float(np.mean([per_a[f"D{d:02d}"].get("g1_05_15_pct", 0.0) for d in (1, 10, 15, 22)])), 2)
            g2 = round(float(np.mean([per_a[f"D{d:02d}"].get("g2_16_25_pct", 0.0) for d in (1, 10, 15, 22)])), 2)
            t10 = _calc_top10pct_excess_4a(mat, elig_entry, m_mask, anchors, both_open, dt_to_pos, px_open)
            mc = mom_c.get(k, 0.0)
            out[k] = {"q5q1_4a": m4, "q5q1_t": t4, "g1": g1, "g2": g2, "rho_mom": mc, **t10}
            print(
                f"    • {k:24s} | Q5-Q1={m4:+5.2f}%(t={t4:+5.2f}) | Top10-Mkt={t10['top10_ex_4a_pct']:+5.2f}%(t={t10['top10_ex_4a_t']:+5.2f}, "
                f"G1={t10['top10_ex_g1_pct']:+5.2f}%/G2={t10['top10_ex_g2_pct']:+5.2f}%) | rho_mom={mc:+5.3f}"
            )
        return out

    us_tbl = _eval_full(us_pool, us_m, "US S&P 500 PIT (Organ Transplant)")
    tw_tbl = _eval_full(tw_pool, tw_m, "TW 0050∪0051 PIT (Compounder Skeleton)")

    # Build V16 US & TW Composites (WithRev21 vs NoRev21), each re-standardized to N(0,1) within market!
    us_rev_mix = weighted_composite_nan_safe([(f5["z_rev_21d"], 0.50), (f14["P14_US_QUAL_PULLBACK"], 0.50)], min_avail=1)
    z_us_wrev = compute_within_market_rank_z(
        weighted_composite_nan_safe([
            (p16_shy_noa, 0.35), (p16_cannibal_nofip, 0.25), (f9["P9_OP_LEV_22Y"], 0.15),
            (f3["P3_FUND_GROWTH"], 0.10), (us_rev_mix, 0.15),
        ], min_avail=1),
        elig_pit, us_m, tw_m,
    ).astype(np.float32)

    z_us_nrev = compute_within_market_rank_z(
        weighted_composite_nan_safe([
            (p16_shy_noa, 0.38), (p16_cannibal_nofip, 0.27), (f9["P9_OP_LEV_22Y"], 0.15),
            (f3["P3_FUND_GROWTH"], 0.10), (f14["P14_US_QUAL_PULLBACK"], 0.10),
        ], min_avail=1),
        elig_pit, us_m, tw_m,
    ).astype(np.float32)

    z_tw_wrev = compute_within_market_rank_z(
        weighted_composite_nan_safe([
            (f3["P3_CBOP_PROF"], 0.30), (f3["P3_ACQ_VAL"], 0.20), (f3["P3_FUND_GROWTH"], 0.16),
            (f7["P7_TW_REV_DIFFUSION_22Y"], 0.14), (f9["P9_OP_LEV_22Y"], 0.14), (f5["z_rev_21d"], 0.06),
        ], min_avail=2),
        elig_pit, us_m, tw_m,
    ).astype(np.float32)

    z_tw_nrev = compute_within_market_rank_z(
        weighted_composite_nan_safe([
            (f3["P3_CBOP_PROF"], 0.32), (f3["P3_ACQ_VAL"], 0.21), (f3["P3_FUND_GROWTH"], 0.17),
            (f7["P7_TW_REV_DIFFUSION_22Y"], 0.15), (f9["P9_OP_LEV_22Y"], 0.15),
        ], min_avail=2),
        elig_pit, us_m, tw_m,
    ).astype(np.float32)

    sc_v12_homog = weighted_composite_nan_safe([
        (f3["P3_CBOP_PROF"], 0.30), (f3["P3_ACQ_VAL"], 0.20), (f3["P3_FUND_GROWTH"], 0.16),
        (f7["P7_GLOBAL_REV_CAT_22Y"], 0.14), (f9["P9_OP_LEV_22Y"], 0.14), (f5["z_rev_21d"], 0.06),
    ], min_avail=2)

    sc_v16_wrev = np.where(us_m[None, :], z_us_wrev, z_tw_wrev).astype(np.float32)
    sc_v16_nrev = np.where(us_m[None, :], z_us_nrev, z_tw_nrev).astype(np.float32)

    print("\n  📌 Composite 4-Anchor (`Q5-Q1` + `Top-10% minus Mkt` + `rho_mom`):")
    comp_rep = {}
    for cn, cm, mm in [
        ("V16_US_WithRev21", z_us_wrev, us_m),
        ("V16_US_NoRev21", z_us_nrev, us_m),
        ("Ctrl_V12_US", sc_v12_homog, us_m),
        ("V16_TW_WithRev21", z_tw_wrev, tw_m),
        ("V16_TW_NoRev21", z_tw_nrev, tw_m),
        ("Ctrl_V12_TW", sc_v12_homog, tw_m),
    ]:
        s4 = [_calc_split_spread_stats(cm, elig_entry, mm, list(anchors[d]), both_open, dt_to_pos, px_open, 3) for d in (1, 10, 15, 22)]
        m4 = round(float(np.mean([x.get("ex26_mean_pct", 0.0) for x in s4])), 2)
        t4 = round(float(np.mean([x.get("nw_t", 0.0) for x in s4])), 2)
        t10 = _calc_top10pct_excess_4a(cm, elig_entry, mm, anchors, both_open, dt_to_pos, px_open)
        mc, _ = _pairwise_corr_and_mom_corr({cn: cm}, elig_entry, mm, mom_mat, anchors[22], dt_to_pos)
        comp_rep[cn] = {"q5q1_4a": m4, "q5q1_t": t4, "rho_mom": mc[cn], **t10}
        print(
            f"    {cn:20s}: Q5-Q1={m4:+5.2f}%(t={t4:+5.2f}) | Top10-Mkt={t10['top10_ex_4a_pct']:+5.2f}%(t={t10['top10_ex_4a_t']:+5.2f}, "
            f"G1={t10['top10_ex_g1_pct']:+5.2f}%/G2={t10['top10_ex_g2_pct']:+5.2f}%) | rho_mom={mc[cn]:+5.3f}"
        )

    return {"us_pool": us_tbl, "tw_pool": tw_tbl, "composites": comp_rep}, sc_v16_wrev, sc_v16_nrev, z_us_wrev, z_tw_wrev, z_us_nrev, z_tw_nrev


def sim_v16_clean_engine(
    infra: dict,
    f3: dict,
    f7: dict,
    sector_ids: np.ndarray,
    score_mat: np.ndarray,
    elig_entry: np.ndarray,
    elig_hold: np.ndarray | None = None,
    day_targets: tuple[int, ...] = (1, 22),
    top_n: int = 5,
    us_quota_ratio: float = 0.40,
    max_per_sector_cnt: int = 2,
    hold_buffer_mult: float = 2.0,
    drift_tol: float = 0.05,
    lam_us: float = 0.0,
    lam_tw: float = 0.0,
    risk_gamma: float = 1.0,
    entry_stock_cap: float = 0.24,
    entry_sector_cap: float = 0.33,
    hard_stock_cap: float = 0.265,
    hard_sector_cap: float = 0.355,
    sub_corridor: float = 0.40,
    tx_mult: float = 1.0,
    start_date: str = "2005-01-03",
    exclude_cols: set[int] | None = None,
    env: dict | None = None,
    in_0050_0051_pit: pd.DataFrame | None = None,
    audit_gatekeeper: bool = False,
) -> tuple[pd.Series, list[dict], np.ndarray, dict]:
    """
    Round 16 Bounded Water-Filling Clean Engine:
      - Exact `_project_bounded_waterfill` (ZERO post-cap `/= sum()` bounce!)
      - Restores `entry_stock_cap=0.24` (`1/sv` differentiation vs EqualWeight)
      - Same-rebalance-day portfolio-wide trim of BOTH stock `> 0.265` and sector `> 0.355`
        plus instant sibling reinvestment
    """
    idx = infra["dates_idx"]
    dt_to_pos = infra["dt_to_pos"]
    cols = infra["cols"]
    n_dates, n_cols = len(idx), len(cols)
    both_open_dates = infra["both_open_dates"]
    px_adj_arr = infra["px_adj_arr"]
    px_open_arr = infra["px_open_arr"]
    stk_vol_arr = infra["stk_vol_arr"]
    last_valid_pos_arr = infra["last_valid_pos_arr"]
    fee_buy_arr = infra["fee_buy_arr"] * tx_mult
    fee_sell_arr = infra["fee_sell_arr"] * tx_mult
    cash_ret_arr = infra["bil_r1d_arr"]

    semivol_mat = f7["P7_MKT_NORM_SEMIVOL"]
    us_col_mask = f3["us_col_mask"]
    tw_col_mask = f3["tw_col_mask"]
    el_h_mat = elig_hold if elig_hold is not None else elig_entry

    ex_col_mask = np.ones(n_cols, dtype=bool)
    if exclude_cols:
        for eci in exclude_cols:
            if 0 <= eci < n_cols:
                ex_col_mask[eci] = False

    def _can_trade(pos: int, ci: int) -> bool:
        return (
            0 <= pos < n_dates
            and not np.isnan(px_open_arr[pos, ci])
            and px_open_arr[pos, ci] > 0
            and stk_vol_arr[pos, ci] > 0
        )

    def _first_tradable(start_pos: int, ci: int) -> int:
        lv = int(last_valid_pos_arr[ci])
        end_search = min(n_dates - 1, lv if lv >= 0 else n_dates - 1)
        for pp in range(max(0, start_pos), end_search + 1):
            if _can_trade(pp, ci):
                return pp
        return max(0, min(n_dates - 1, lv if lv >= 0 else start_pos))

    ym_groups = both_open_dates.to_series().groupby([both_open_dates.year, both_open_dates.month])
    last_ym = (int(both_open_dates[-1].year), int(both_open_dates[-1].month))

    sub_accts = []
    nt = len(day_targets)
    for tidx, dtarg in enumerate(day_targets):
        rds = []
        for (y, m), grp in ym_groups:
            sub = grp[grp.dt.day >= int(dtarg)]
            if len(sub) > 0:
                rds.append(sub.iloc[0])
            elif (y, m) < last_ym:
                rds.append(grp.iloc[-1])
        rdi = pd.DatetimeIndex(sorted(set(rds)))
        rdi = rdi[rdi >= pd.Timestamp(start_date)]
        exec_rdi = pd.DatetimeIndex([td for td in rdi if len(both_open_dates[both_open_dates > td]) > 0])
        pending_rdi = pd.DatetimeIndex([td for td in rdi if len(both_open_dates[both_open_dates > td]) == 0])
        periods = []
        for i in range(len(exec_rdi) - 1):
            td = exec_rdi[i]
            f1 = both_open_dates[both_open_dates > td]
            f2 = both_open_dates[both_open_dates > exec_rdi[i + 1]]
            if len(f1) == 0 or len(f2) == 0:
                break
            periods.append((td, f1[0], f2[0], False))
        if len(exec_rdi) > 0:
            fl = both_open_dates[both_open_dates > exec_rdi[-1]]
            if len(fl) > 0:
                periods.append((exec_rdi[-1], fl[0], idx[-1], True))
        sub_accts.append({
            "tr_idx": tidx, "tranche_full": f"V16_Day{dtarg:02d}", "target_share": 1.0 / nt,
            "periods": periods, "pending_rdi": pending_rdi, "pi": 0, "cash": 1000000.0 / nt,
            "holdings": {}, "deferred": set(), "records": [], "last_chosen": [], "last_tw": {},
        })

    min_start_d = min(sa["periods"][0][0] for sa in sub_accts)
    valid_start_d = max(sa["periods"][0][0] for sa in sub_accts)
    end_d = min(sa["periods"][-1][2] for sa in sub_accts)
    sim_dates = idx[(idx >= min_start_d) & (idx <= end_d)]

    eq_s = pd.Series(index=sim_dates, dtype=float)
    daily_w_mat = np.zeros((n_dates, n_cols), dtype=np.float32)
    daily_hold_cnt = np.zeros(len(sim_dates), dtype=np.int32)
    daily_tw_sh = np.full(len(sim_dates), np.nan, dtype=np.float32)
    daily_max_sw = np.zeros(len(sim_dates), dtype=np.float32)
    daily_max_sec_w = np.zeros(len(sim_dates), dtype=np.float32)
    prev_pod_ym = None
    last_port_w: dict[str, float] = {}
    max_init_stk_w = 0.0
    max_init_sec_w = 0.0

    def _select_v16(t_pos: int, in_pos: int, held_keys: set[int]) -> list[int]:
        sc_row = score_mat[t_pos]
        el_e = elig_entry[t_pos]
        el_h = el_h_mat[t_pos]
        is_h = np.zeros(n_cols, dtype=bool)
        for hk in held_keys:
            is_h[hk] = True
        eff_el = np.where(is_h, el_h, el_e)
        vm = eff_el & ex_col_mask & np.isfinite(sc_row) & np.isfinite(px_adj_arr[t_pos]) & (px_adj_arr[t_pos] > 0)
        cands = np.where(vm)[0]
        if len(cands) == 0:
            return []
        cands = cands[np.argsort(-sc_row[cands], kind="mergesort")]
        trad = [int(ci) for ci in cands if _can_trade(in_pos, int(ci))]
        if not trad:
            return []

        nus = max(1, min(top_n - 1, int(round(top_n * us_quota_ratio))))
        ntw = max(1, top_n - nus)
        usc = [ci for ci in trad if us_col_mask[ci]]
        twc = [ci for ci in trad if tw_col_mask[ci]]
        chosen: list[int] = []
        sec_cnt: dict[int, int] = {}

        def _try(ci: int, cap_sec: bool) -> bool:
            if ci in chosen:
                return False
            s_id = int(sector_ids[ci])
            if cap_sec and sec_cnt.get(s_id, 0) >= max_per_sector_cnt:
                return False
            chosen.append(ci)
            sec_cnt[s_id] = sec_cnt.get(s_id, 0) + 1
            return True

        rku = {ci: r + 1 for r, ci in enumerate(usc)}
        rkt = {ci: r + 1 for r, ci in enumerate(twc)}
        bu = max(nus, int(round(nus * hold_buffer_mult)))
        bt = max(ntw, int(round(ntw * hold_buffer_mult)))
        uc = tc = 0
        if hold_buffer_mult > 1.0 and held_keys:
            for ci in sorted([c for c in held_keys if c in rku and rku[c] <= bu], key=lambda x: rku[x]):
                if uc < nus and _try(ci, True):
                    uc += 1
            for ci in sorted([c for c in held_keys if c in rkt and rkt[c] <= bt], key=lambda x: rkt[x]):
                if tc < ntw and _try(ci, True):
                    tc += 1
        for ci in usc:
            if uc >= nus or len(chosen) >= top_n:
                break
            if _try(ci, True):
                uc += 1
        for ci in twc:
            if tc >= ntw or len(chosen) >= top_n:
                break
            if _try(ci, True):
                tc += 1
        for ci in trad:
            if len(chosen) >= top_n:
                break
            _try(ci, False)

        chosen.sort(key=lambda ci: float(sc_row[ci]), reverse=True)
        return chosen[:top_n]

    for d_idx, cur_dt in enumerate(sim_dates):
        cpos = dt_to_pos[cur_dt]
        ym = (cur_dt.year, cur_dt.month)

        if cur_dt >= valid_start_d and nt > 1 and cur_dt.month in (1, 7) and ym != prev_pod_ym:
            sa_navs = [
                sa["cash"] + sum(hi["shares"] * float(px_adj_arr[cpos, ci]) for ci, hi in sa["holdings"].items() if not np.isnan(px_adj_arr[cpos, ci]))
                for sa in sub_accts
            ]
            tot_nav = sum(sa_navs)
            if prev_pod_ym is not None and tot_nav > 0:
                raw_sh = np.array([v / tot_nav for v in sa_navs], dtype=np.float64)
                lo_b = max(0.05, (1.0 - float(sub_corridor)) / nt)
                hi_b = min(0.95, (1.0 + float(sub_corridor)) / nt)
                for _ in range(4):
                    raw_sh = np.clip(raw_sh, lo_b, hi_b)
                    raw_sh /= raw_sh.sum()
                for loc_i, sa in enumerate(sub_accts):
                    sv = sa_navs[loc_i]
                    tgt_sv = tot_nav * float(raw_sh[loc_i])
                    if sv > 0 and abs(tgt_sv - sv) / tot_nav > 0.002:
                        cost = 0.5 * abs(tgt_sv - sv) * (0.0010 * tx_mult)
                        ratio = max(0.0, (tgt_sv - cost)) / sv
                        sa["cash"] *= ratio
                        for ci in sa["holdings"]:
                            sa["holdings"][ci]["shares"] *= ratio
            prev_pod_ym = ym

        for sa in sub_accts:
            if sa["deferred"]:
                for cds in list(sa["deferred"]):
                    if cds not in sa["holdings"]:
                        sa["deferred"].discard(cds)
                        continue
                    if _can_trade(cpos, cds):
                        sa["cash"] += sa["holdings"][cds]["shares"] * float(px_open_arr[cpos, cds]) * (1.0 - fee_sell_arr[cds])
                        del sa["holdings"][cds]
                        sa["deferred"].discard(cds)

        rebal_open_hit = False
        for sa_idx, sa in enumerate(sub_accts):
            while sa["pi"] < len(sa["periods"]) and cur_dt >= sa["periods"][sa["pi"]][1]:
                td, tin, tout, is_act = sa["periods"][sa["pi"]]
                tpos, ipos, opos = dt_to_pos[td], dt_to_pos[tin], dt_to_pos[tout]
                rebal_open_hit = True

                tr_open_vals = [
                    xsa["cash"] + sum(
                        xsa["holdings"][ci]["shares"] * float(px_open_arr[ipos, ci] if _can_trade(ipos, ci) else px_adj_arr[ipos, ci])
                        for ci in xsa["holdings"] if not np.isnan(px_open_arr[ipos, ci] if _can_trade(ipos, ci) else px_adj_arr[ipos, ci])
                    )
                    for xsa in sub_accts
                ]
                tot_port_open = sum(tr_open_vals)
                est_cval = tr_open_vals[sa_idx]
                f_a = max(0.15, est_cval / tot_port_open) if tot_port_open > 0 else sa["target_share"]

                w_other_stk: dict[int, float] = {}
                w_other_sec: dict[int, float] = {}
                if tot_port_open > 0 and nt > 1:
                    for oi, xsa in enumerate(sub_accts):
                        if oi == sa_idx:
                            continue
                        for ci, hi in xsa["holdings"].items():
                            pxv = float(px_open_arr[ipos, ci] if _can_trade(ipos, ci) else px_adj_arr[ipos, ci])
                            if np.isfinite(pxv) and pxv > 0:
                                pw = (hi["shares"] * pxv) / tot_port_open
                                w_other_stk[ci] = w_other_stk.get(ci, 0.0) + pw
                                sid = int(sector_ids[ci])
                                w_other_sec[sid] = w_other_sec.get(sid, 0.0) + pw

                chosen = _select_v16(tpos, ipos, set(sa["holdings"].keys()))
                if len(chosen) == 0 or est_cval <= 0:
                    for ci in list(sa["holdings"].keys()):
                        if _can_trade(ipos, ci):
                            sa["cash"] += sa["holdings"][ci]["shares"] * float(px_open_arr[ipos, ci]) * (1.0 - fee_sell_arr[ci])
                            del sa["holdings"][ci]
                        else:
                            sa["deferred"].add(ci)
                    sa["records"].append({
                        "rebal_date": str(td)[:10], "entry_date": str(tin)[:10],
                        "exit_date": "持有中" if is_act else str(tout)[:10],
                        "tranche": sa["tranche_full"], "pod": "V16_Clean", "is_active": is_act, "picks": [],
                    })
                else:
                    sv_vals = np.array([
                        max(float(semivol_mat[tpos, ci]) if np.isfinite(semivol_mat[tpos, ci]) else 0.25, 0.12)
                        for ci in chosen
                    ], dtype=np.float64)
                    sc_vals = np.array([
                        float(np.clip(score_mat[tpos, ci], -1.5, 2.5)) if np.isfinite(score_mat[tpos, ci]) else 0.0
                        for ci in chosen
                    ], dtype=np.float64)
                    lam_vec = np.array([lam_us if us_col_mask[ci] else lam_tw for ci in chosen], dtype=np.float64)
                    raw_w = np.exp(lam_vec * sc_vals) / (sv_vals ** risk_gamma)
                    if nt > 1 and tot_port_open > 0:
                        wn, _ = _project_bounded_waterfill(
                            chosen, raw_w, sector_ids, w_other_stk, w_other_sec, f_a,
                            entry_stock_cap=entry_stock_cap, entry_sector_cap=entry_sector_cap, max_single_tr=0.28,
                        )
                    else:
                        wn = _project_hard_caps(chosen, raw_w, sector_ids, max_stock_w=entry_stock_cap, max_sector_w=entry_sector_cap)

                    max_init_stk_w = max(max_init_stk_w, float(np.max(wn)))
                    sec_sums: dict[int, float] = {}
                    for ci, wv in zip(chosen, wn):
                        sec_sums[int(sector_ids[ci])] = sec_sums.get(int(sector_ids[ci]), 0.0) + float(wv)
                    max_init_sec_w = max(max_init_sec_w, max(sec_sums.values()))
                    tw_map = {ci: float(w) for ci, w in zip(chosen, wn)}
                    sa["last_chosen"] = chosen
                    sa["last_tw"] = tw_map

                    for ci in list(sa["holdings"].keys()):
                        if ci not in tw_map:
                            if _can_trade(ipos, ci):
                                sa["cash"] += sa["holdings"][ci]["shares"] * float(px_open_arr[ipos, ci]) * (1.0 - fee_sell_arr[ci])
                                del sa["holdings"][ci]
                            else:
                                sa["deferred"].add(ci)

                    cval = sa["cash"] + sum(
                        sa["holdings"][ci]["shares"] * float(px_open_arr[ipos, ci] if _can_trade(ipos, ci) else px_adj_arr[ipos, ci])
                        for ci in sa["holdings"] if not np.isnan(px_open_arr[ipos, ci] if _can_trade(ipos, ci) else px_adj_arr[ipos, ci])
                    )

                    cur_port_sec_v: dict[int, float] = {}
                    for ci_h, hi_h in sa["holdings"].items():
                        px_h = float(px_open_arr[ipos, ci_h] if _can_trade(ipos, ci_h) else px_adj_arr[ipos, ci_h])
                        if np.isfinite(px_h):
                            sid_h = int(sector_ids[ci_h])
                            cur_port_sec_v[sid_h] = cur_port_sec_v.get(sid_h, 0.0) + hi_h["shares"] * px_h

                    for ci, twv in tw_map.items():
                        if ci in sa["holdings"] and _can_trade(ipos, ci):
                            op = float(px_open_arr[ipos, ci])
                            csh = sa["holdings"][ci]["shares"]
                            cw = (csh * op) / cval if cval > 0 else 0.0
                            sid = int(sector_ids[ci])
                            port_cw_i = ((csh * op) / tot_port_open if tot_port_open > 0 else cw * f_a) + w_other_stk.get(ci, 0.0)
                            port_sw_s = (cur_port_sec_v.get(sid, 0.0) / tot_port_open if tot_port_open > 0 else 0.0) + w_other_sec.get(sid, 0.0)
                            force_trim = (cw > 0.28) or (port_cw_i > hard_stock_cap) or (port_sw_s > hard_sector_cap)
                            if (force_trim or abs(cw - twv) > drift_tol) and (cval * twv) < (csh * op):
                                ssh = ((csh * op) - (cval * twv)) / op
                                sa["cash"] += ssh * op * (1.0 - fee_sell_arr[ci])
                                sa["holdings"][ci]["shares"] -= ssh

                    for ci, twv in tw_map.items():
                        if not _can_trade(ipos, ci):
                            continue
                        op = float(px_open_arr[ipos, ci])
                        csh = sa["holdings"][ci]["shares"] if ci in sa["holdings"] else 0.0
                        cw = (csh * op) / cval if cval > 0 else 0.0
                        if ci in sa["holdings"] and abs(cw - twv) <= drift_tol:
                            continue
                        dv = (cval * twv) - (csh * op)
                        if dv > 0 and op > 0 and sa["cash"] > 0:
                            ab = min(sa["cash"], dv)
                            sh = (ab * (1.0 - fee_buy_arr[ci])) / op
                            sa["cash"] -= ab
                            sa["holdings"][ci] = {"shares": (sa["holdings"][ci]["shares"] + sh) if ci in sa["holdings"] else sh}

                    picks = []
                    eff_tr_share = (est_cval / tot_port_open) if tot_port_open > 0 else sa["target_share"]
                    for ci in sorted(tw_map.keys(), key=lambda x: -tw_map[x]):
                        if round(tw_map[ci] * 100.0, 2) <= 0.0:
                            continue
                        p_in = float(px_open_arr[ipos, ci])
                        if is_act:
                            p_out = float(px_adj_arr[opos, ci])
                            if np.isnan(p_out) or p_out <= 0:
                                lvs = max(0, int(last_valid_pos_arr[ci]))
                                p_out = float(px_adj_arr[lvs, ci])
                            ex_str, open_ex = "持有中", False
                        else:
                            eff_out = opos if _can_trade(opos, ci) else _first_tradable(opos, ci)
                            p_out = float(px_open_arr[eff_out, ci])
                            if np.isnan(p_out) or p_out <= 0:
                                p_out = float(px_adj_arr[eff_out, ci])
                            ex_str = str(idx[eff_out])[:10]
                            open_ex = (eff_out != opos)
                        picks.append({
                            "ticker": cols[ci], "pod": "V16_Clean", "entry_date": str(tin)[:10], "exit_date": ex_str,
                            "entry_price": round(p_in, 4), "exit_price": round(p_out, 4),
                            "weight": round(tw_map[ci] * 100.0, 2),
                            "tranche_share_pct": round(eff_tr_share * 100.0, 2),
                            "portfolio_weight_pct": round(tw_map[ci] * eff_tr_share * 100.0, 2),
                            "period_ret": round(((p_out / p_in) - 1.0) * 100.0, 2) if p_in > 0 and p_out > 0 else 0.0,
                            "is_active": is_act, "_open_exit": open_ex,
                        })
                    sa["records"].append({
                        "rebal_date": str(td)[:10], "entry_date": str(tin)[:10],
                        "exit_date": "持有中" if is_act else str(tout)[:10],
                        "tranche": sa["tranche_full"], "pod": "V16_Clean", "is_active": is_act, "picks": picks,
                    })
                sa["pi"] += 1

        if rebal_open_hit:
            def _snap_w() -> tuple[float, dict[int, float], dict[int, float]]:
                pt, psv, psec = 0.0, {}, {}
                for xsa in sub_accts:
                    pt += xsa["cash"]
                    for ci, hi in xsa["holdings"].items():
                        pxv = float(px_open_arr[cpos, ci] if _can_trade(cpos, ci) else px_adj_arr[cpos, ci])
                        if np.isfinite(pxv) and pxv > 0:
                            mv = hi["shares"] * pxv
                            pt += mv
                            psv[ci] = psv.get(ci, 0.0) + mv
                            sid = int(sector_ids[ci])
                            psec[sid] = psec.get(sid, 0.0) + mv
                return pt, psv, psec

            port_tot, port_stk_v, port_sec_v = _snap_w()
            trimmed = False
            if port_tot > 0:
                for ci, mv in list(port_stk_v.items()):
                    if mv / port_tot > hard_stock_cap and _can_trade(cpos, ci):
                        op = float(px_open_arr[cpos, ci])
                        ratio_k = (entry_stock_cap * port_tot) / mv
                        for xsa in sub_accts:
                            if ci in xsa["holdings"]:
                                dsh = xsa["holdings"][ci]["shares"] * (1.0 - ratio_k)
                                xsa["cash"] += dsh * op * (1.0 - fee_sell_arr[ci])
                                xsa["holdings"][ci]["shares"] *= ratio_k
                        trimmed = True
                port_tot, port_stk_v, port_sec_v = _snap_w()
                for sid, smv in list(port_sec_v.items()):
                    if smv / port_tot > hard_sector_cap:
                        sec_cids = [ci for ci in port_stk_v if int(sector_ids[ci]) == sid and _can_trade(cpos, ci)]
                        trad_smv = sum(port_stk_v[ci] for ci in sec_cids)
                        excess_s = smv - entry_sector_cap * port_tot
                        if trad_smv > 0 and excess_s > 0:
                            ratio_s = max(0.0, 1.0 - excess_s / trad_smv)
                            for ci in sec_cids:
                                op = float(px_open_arr[cpos, ci])
                                for xsa in sub_accts:
                                    if ci in xsa["holdings"]:
                                        dsh = xsa["holdings"][ci]["shares"] * (1.0 - ratio_s)
                                        xsa["cash"] += dsh * op * (1.0 - fee_sell_arr[ci])
                                        xsa["holdings"][ci]["shares"] *= ratio_s
                            trimmed = True
                if trimmed:
                    port_tot, port_stk_v, port_sec_v = _snap_w()
                    for xsa in sub_accts:
                        if xsa["cash"] > 100.0 and xsa["last_chosen"]:
                            _reinvest_tranche_cash(
                                xsa, xsa["last_chosen"], xsa["last_tw"], cpos, port_tot,
                                port_stk_v, port_sec_v, sector_ids, px_open_arr, fee_buy_arr, _can_trade,
                                stk_lim=entry_stock_cap, sec_lim=entry_sector_cap,
                            )

        day_tot, day_tw_v = 0.0, 0.0
        day_sw, day_sec_v = {}, {}
        for sa in sub_accts:
            for cdl in list(sa["holdings"].keys()):
                lv = int(last_valid_pos_arr[cdl])
                if 0 <= lv < n_dates - 1 and cpos >= lv:
                    dlpx = float(px_adj_arr[lv, cdl])
                    if not np.isnan(dlpx) and dlpx > 0:
                        sa["cash"] += sa["holdings"][cdl]["shares"] * dlpx * (1.0 - fee_sell_arr[cdl])
                    del sa["holdings"][cdl]
                    sa["deferred"].discard(cdl)
                    for rec in reversed(sa["records"]):
                        for pk in rec["picks"]:
                            if pk["ticker"] == cols[cdl]:
                                pk["exit_date"] = str(idx[lv])[:10]
                                pk["exit_price"] = round(dlpx, 4)
                                pk["period_ret"] = round((dlpx / pk["entry_price"] - 1.0) * 100.0, 2) if pk["entry_price"] > 0 else 0.0
                                pk["_open_exit"] = False
                                break
                        else:
                            continue
                        break
            if sa["cash"] > 0:
                sa["cash"] *= 1.0 + float(cash_ret_arr[cpos])
            day_tot += sa["cash"]
            for ci, hi in sa["holdings"].items():
                pxc = float(px_adj_arr[cpos, ci])
                if not np.isnan(pxc):
                    mv = hi["shares"] * pxc
                    day_tot += mv
                    day_sw[ci] = day_sw.get(ci, 0.0) + mv
                    sid = int(sector_ids[ci])
                    day_sec_v[sid] = day_sec_v.get(sid, 0.0) + mv
                    if tw_col_mask[ci]:
                        day_tw_v += mv

        eq_s.loc[cur_dt] = day_tot / 1000000.0
        daily_hold_cnt[d_idx] = len(day_sw)
        if day_tot > 0 and day_sw:
            for ci, mv in day_sw.items():
                daily_w_mat[cpos, ci] = float(mv / day_tot)
            daily_tw_sh[d_idx] = float(day_tw_v / day_tot)
            daily_max_sw[d_idx] = float(max(day_sw.values()) / day_tot)
            daily_max_sec_w[d_idx] = float(max(day_sec_v.values()) / day_tot)
            if cur_dt == sim_dates[-1]:
                last_port_w = {cols[ci]: round(v / day_tot * 100.0, 2) for ci, v in sorted(day_sw.items(), key=lambda x: -x[1])}

    eq_valid = eq_s.loc[eq_s.index >= valid_start_d]
    eq_valid = eq_valid / float(eq_valid.iloc[0])
    all_records = [rec for sa in sub_accts for rec in sa["records"]]

    pending_rebalances: dict[str, dict] = {}
    for sa_idx, sa in enumerate(sub_accts):
        p_rdi = sa.get("pending_rdi")
        if p_rdi is None or len(p_rdi) == 0:
            continue
        td_p = p_rdi[-1]
        if td_p not in dt_to_pos:
            continue
        tp_p = dt_to_pos[td_p]
        tr_vals_p = [
            xsa["cash"] + sum(
                xsa["holdings"][ci]["shares"] * float(
                    px_adj_arr[tp_p, ci] if (not np.isnan(px_adj_arr[tp_p, ci]) and px_adj_arr[tp_p, ci] > 0)
                    else (px_open_arr[tp_p, ci] if _can_trade(tp_p, ci) else 0.0)
                )
                for ci in xsa["holdings"]
            )
            for xsa in sub_accts
        ]
        tot_port_p = sum(tr_vals_p)
        est_cval_p = tr_vals_p[sa_idx]
        f_a_p = max(0.15, est_cval_p / tot_port_p) if tot_port_p > 0 else sa["target_share"]
        w_other_stk_p: dict[int, float] = {}
        w_other_sec_p: dict[int, float] = {}
        if tot_port_p > 0 and nt > 1:
            for oi, xsa in enumerate(sub_accts):
                if oi == sa_idx:
                    continue
                for ci, hi in xsa["holdings"].items():
                    pxv = float(px_adj_arr[tp_p, ci]) if (not np.isnan(px_adj_arr[tp_p, ci]) and px_adj_arr[tp_p, ci] > 0) else float(px_open_arr[tp_p, ci])
                    if np.isfinite(pxv) and pxv > 0:
                        pw = (hi["shares"] * pxv) / tot_port_p
                        w_other_stk_p[ci] = w_other_stk_p.get(ci, 0.0) + pw
                        sid = int(sector_ids[ci])
                        w_other_sec_p[sid] = w_other_sec_p.get(sid, 0.0) + pw
        chosen_p = _select_v16(tp_p, tp_p, set(sa["holdings"].keys()))
        next_open_str = (td_p + pd.offsets.BDay(1)).strftime("%Y-%m-%d")
        picks_p = []
        eff_tr_share_p = (est_cval_p / tot_port_p) if tot_port_p > 0 else sa["target_share"]
        if len(chosen_p) > 0:
            sv_vals = np.array([
                max(float(semivol_mat[tp_p, ci]) if np.isfinite(semivol_mat[tp_p, ci]) else 0.25, 0.12)
                for ci in chosen_p
            ], dtype=np.float64)
            sc_vals = np.array([
                float(np.clip(score_mat[tp_p, ci], -1.5, 2.5)) if np.isfinite(score_mat[tp_p, ci]) else 0.0
                for ci in chosen_p
            ], dtype=np.float64)
            lam_vec = np.array([lam_us if us_col_mask[ci] else lam_tw for ci in chosen_p], dtype=np.float64)
            raw_w = np.exp(lam_vec * sc_vals) / (sv_vals ** risk_gamma)
            if nt > 1 and tot_port_p > 0:
                wn_p, _ = _project_bounded_waterfill(
                    chosen_p, raw_w, sector_ids, w_other_stk_p, w_other_sec_p, f_a_p,
                    entry_stock_cap=entry_stock_cap, entry_sector_cap=entry_sector_cap, max_single_tr=0.28,
                )
            else:
                wn_p = _project_hard_caps(chosen_p, raw_w, sector_ids, max_stock_w=entry_stock_cap, max_sector_w=entry_sector_cap)
            tw_map_p = {ci: float(w) for ci, w in zip(chosen_p, wn_p)}
            for ci in sorted(tw_map_p.keys(), key=lambda x: -tw_map_p[x]):
                if round(tw_map_p[ci] * 100.0, 2) <= 0.0:
                    continue
                p_sig = float(px_adj_arr[tp_p, ci])
                picks_p.append({
                    "ticker": cols[ci], "pod": "V16_Clean",
                    "entry_date": next_open_str, "exit_date": "明日開盤待執行",
                    "entry_price": round(p_sig, 4) if np.isfinite(p_sig) and p_sig > 0 else 0.0,
                    "exit_price": round(p_sig, 4) if np.isfinite(p_sig) and p_sig > 0 else 0.0,
                    "weight": round(tw_map_p[ci] * 100.0, 2),
                    "tranche_share_pct": round(eff_tr_share_p * 100.0, 2),
                    "portfolio_weight_pct": round(tw_map_p[ci] * eff_tr_share_p * 100.0, 2),
                    "period_ret": 0.0, "is_active": True, "pending_t1": True,
                })
        pending_rebalances[sa["tranche_full"]] = {
            "rebal_date": str(td_p)[:10],
            "entry_date": next_open_str,
            "tranche": sa["tranche_full"],
            "tranche_share_pct": round(eff_tr_share_p * 100.0, 2),
            "picks": picks_p,
        }

    if audit_gatekeeper and env is not None and in_0050_0051_pit is not None:
        assert_post_backtest_trade_and_equity_integrity(
            all_tranche_records=all_records, eq_d=eq_valid, env=env,
            in_0050_0051_pit=in_0050_0051_pit, official_active_tranches=None, verbose=True,
        )

    m_06_09 = (sim_dates >= pd.Timestamp("2006-01-01")) & (sim_dates <= pd.Timestamp("2009-12-31"))
    m_10_26 = sim_dates >= pd.Timestamp("2010-01-04")
    recs_10_26 = [r for r in all_records if r["rebal_date"] >= "2010-01-01"]
    ticker_contrib_10_26: dict[str, float] = {}
    for r in recs_10_26:
        for pk in r["picks"]:
            c_val = (float(pk["portfolio_weight_pct"]) / 100.0) * (float(pk["period_ret"]) / 100.0)
            ticker_contrib_10_26[pk["ticker"]] = ticker_contrib_10_26.get(pk["ticker"], 0.0) + c_val

    ex_stats = {
        "rebal_count": len(all_records),
        "empty_periods_all": int(sum(1 for r in all_records if len(r["picks"]) == 0)),
        "empty_periods_10_26": int(sum(1 for r in recs_10_26 if len(r["picks"]) == 0)),
        "pct_invested_06_09": round(float(np.mean(daily_hold_cnt[m_06_09] > 0) * 100.0), 1) if np.any(m_06_09) else 0.0,
        "pct_invested_10_26": round(float(np.mean(daily_hold_cnt[m_10_26] > 0) * 100.0), 1) if np.any(m_10_26) else 0.0,
        "mean_tw_weight_pct_10_26": round(float(np.nanmean(daily_tw_sh[m_10_26]) * 100.0), 1) if np.any(m_10_26) else 0.0,
        "max_single_stock_w_pct_10_26": round(float(np.max(daily_max_sw[m_10_26]) * 100.0), 2) if np.any(m_10_26) else 0.0,
        "max_sector_w_pct_10_26": round(float(np.max(daily_max_sec_w[m_10_26]) * 100.0), 2) if np.any(m_10_26) else 0.0,
        "max_init_single_stock_w_pct": round(max_init_stk_w * 100.0, 2),
        "max_init_sector_w_pct": round(max_init_sec_w * 100.0, 2),
        "cur_max_single_stock_w_pct": round(max(last_port_w.values()), 2) if last_port_w else 0.0,
        "cur_unique_stocks_count": len(last_port_w),
        "last_port_weights": last_port_w,
        "ticker_contrib_10_26": ticker_contrib_10_26,
        "pending_rebalances": pending_rebalances,
    }
    return eq_valid, all_records, daily_w_mat, ex_stats


def build_v19_macro_resonance_series(
    dates_idx: pd.DatetimeIndex,
    env: dict,
    vix_s: pd.Series,
    db_path: str | None = None,
    gb_th: float = 0.35,
    rate20_th: float = 0.20,
    dxy20_th: float = 0.015,
    vix_th: float = 22.0,
    cutoff_dt: pd.Timestamp | None = None,
) -> dict:
    """
    Build strictly causal `V19` macro double-kill resonance series (`Global Breadth < gb_th` AND `LT5 >= 2/3`):
      LT5 = count(US10Y_20D >= rate20_th, DXY > MA60 & DXY_20D >= dxy20_th, VIX >= vix_th & VIX > MA20) >= 2.
    All series are forward-filled only (zero `.bfill()`), strictly respecting `cutoff_dt` when provided.
    """
    db_p = db_path or os.path.join(ROOT_DIR, "tw_stock.db")
    conn = sqlite3.connect(f"file:{db_p}?mode=ro", uri=True)
    try:
        df_dxy = pd.read_sql_query(
            "SELECT date, dxy FROM macro_indicators WHERE date >= '20030101' AND dxy IS NOT NULL ORDER BY date",
            conn,
        )
    finally:
        conn.close()
    df_dxy["dt"] = pd.to_datetime(df_dxy["date"], format="%Y%m%d", errors="coerce")
    df_dxy = df_dxy.dropna(subset=["dt"]).drop_duplicates("dt", keep="last").set_index("dt").sort_index()
    if cutoff_dt is not None:
        df_dxy = df_dxy.loc[:cutoff_dt]

    dxy = pd.to_numeric(df_dxy["dxy"], errors="coerce").dropna().reindex(dates_idx).ffill()
    dxy_ma60 = dxy.rolling(60, min_periods=40).mean()
    dxy_chg20 = dxy / dxy.shift(20) - 1.0

    d4 = env["data4"]
    gb = d4["global_breadth"]
    u10_chg20 = d4["us10y_chg20"]
    vix = vix_s
    if cutoff_dt is not None:
        gb = gb.loc[:cutoff_dt]
        u10_chg20 = u10_chg20.loc[:cutoff_dt]
        vix = vix.loc[:cutoff_dt]
    gb = gb.reindex(dates_idx).ffill().fillna(0.50)
    u10_chg20 = u10_chg20.reindex(dates_idx).ffill().fillna(0.0)
    vix = vix.reindex(dates_idx).ffill().fillna(16.0)
    vix_ma20 = vix.rolling(20, min_periods=15).mean()

    c_rate = (u10_chg20 >= rate20_th).fillna(False)
    c_dxy = ((dxy > dxy_ma60) & (dxy_chg20 >= dxy20_th)).fillna(False)
    c_vix = ((vix >= vix_th) & (vix > vix_ma20)).fillna(False)
    lt5_count = (c_rate.astype(np.int32) + c_dxy.astype(np.int32) + c_vix.astype(np.int32))
    lt5_active = lt5_count >= 2
    macro_double_kill = (gb < gb_th) & lt5_active

    return {
        "gb": gb,
        "u10_chg20": u10_chg20,
        "dxy": dxy,
        "dxy_chg20": dxy_chg20,
        "vix": vix,
        "lt5_count": lt5_count,
        "lt5_active": lt5_active,
        "macro_double_kill": macro_double_kill,
    }


def apply_v16_endogenous_shield(
    eq_unshielded: pd.Series,
    daily_w_mat: np.ndarray,
    dates_idx: pd.DatetimeIndex,
    vix_s: pd.Series,
    reserve_r_s: pd.Series,
    sigma_crisis: float = 0.22,
    dd_mild: float = -0.065,
    dd_deep: float = -0.095,
    dd_252_deep: float = -0.10,
    vix_mode: str = "extreme",  # 'none' | 'extreme'
    w_floor: float = 0.25,
    deadband: float = 0.15,
    confirm_up_days: int = 5,
    tx_bps: float = 0.0005,
    inverted: bool = False,
    macro_shock_s: pd.Series | None = None,
    macro_cap: float = 0.25,
    execution_lag: int = 1,
) -> tuple[pd.Series, float, np.ndarray, float]:
    """
    Round 16/19 `dd252` + Asymmetric Debounce Endogenous Shield (`t-1` causal):
      - `dd63 <= -0.095` OR `dd252 <= -0.10` (while `P < MA100`) locks `w_floor = 0.25` (beats 2008 slow bear!).
      - Optional `macro_shock_s` (`V19` Global Breadth < 35% & LT5 >= 2/3): pre-emptively caps exposure at `macro_cap` (`t-1` causal).
      - Asymmetric debounce: risk-DOWN executes `0D` signal; risk-UP requires `5` consecutive days.
      - Strict `execution_lag >= 1` (default `1`): signal uses `<= t-1 Close` data, settles rebalance at day `t` Close,
        and applies the new exposure starting day `t+1` (eliminating `0ms` overnight-gap optimism on switch days).
      - Compares `vix_mode="none"` (PureEndo) vs `vix_mode="extreme"` (`VIX>=35` or `VIX/MA20>=1.50 & VIX>=28`).
    """
    common = eq_unshielded.dropna().index
    dt_to_pos = {d: i for i, d in enumerate(dates_idx)}
    c_pos = np.array([dt_to_pos[d] for d in common], dtype=np.int32)

    eq_u = eq_unshielded.loc[common]
    r_port = eq_u.pct_change().fillna(0.0).values
    r_res = reserve_r_s.reindex(common).fillna(0.0).values

    p_lag = eq_u.shift(1).ffill().bfill()
    ma100 = eq_u.rolling(100, min_periods=20).mean().shift(1).ffill().bfill()
    pk63 = eq_u.rolling(63, min_periods=5).max().shift(1).ffill().bfill()
    pk252 = eq_u.rolling(252, min_periods=20).max().shift(1).ffill().bfill()
    dd63 = (p_lag / pk63 - 1.0).fillna(0.0).values
    dd252 = (p_lag / pk252 - 1.0).fillna(0.0).values
    below_ma100 = (p_lag < ma100).fillna(False).values

    alpha = 2.0 / 11.0
    ewma_v = (0.14 ** 2) / (252.0 * 2.0)
    sv10 = np.empty(len(common), dtype=np.float64)
    sv10[0] = 0.14
    for i in range(1, len(common)):
        neg_r = min(float(r_port[i - 1]), 0.0)
        ewma_v = alpha * (neg_r * neg_r) + (1.0 - alpha) * ewma_v
        sv10[i] = float(np.sqrt(252.0 * 2.0 * ewma_v))

    vix_a = vix_s.reindex(common).ffill().fillna(16.0)
    vix_lag = vix_a.shift(1).fillna(16.0).values
    vix_ma20 = vix_a.rolling(20, min_periods=5).mean().shift(1).fillna(16.0).values
    if vix_mode == "extreme":
        vix_shock = ((vix_lag / np.maximum(vix_ma20, 8.0) >= 1.50) & (vix_lag >= 28.0)) | (vix_lag >= 35.0)
    else:
        vix_shock = np.zeros(len(common), dtype=bool)

    if macro_shock_s is not None:
        m_lag = macro_shock_s.reindex(common).shift(1).fillna(False).values.astype(bool)
        eff_floor = float(min(w_floor, macro_cap))
    else:
        m_lag = np.zeros(len(common), dtype=bool)
        eff_floor = float(w_floor)

    nav = np.empty(len(common), dtype=np.float64)
    w_eff_daily = np.ones(len(common), dtype=np.float64)
    cnav, cw, up_streak, n_switches = 1.0, 1.0, 0, 0

    for i in range(len(common)):
        cw_active = cw
        if execution_lag >= 1:
            cnav *= (1.0 + cw_active * r_port[i] + (1.0 - cw_active) * r_res[i])
            w_eff_daily[i] = cw_active

        if i > 0:
            sv = max(sv10[i], 0.08)
            e_vol = 1.0 if sv <= sigma_crisis else float(np.clip(sigma_crisis / sv, w_floor, 1.0))
            if ((dd63[i] <= dd_deep) or (dd252[i] <= dd_252_deep)) and below_ma100[i]:
                e_endo = w_floor
            elif dd63[i] <= dd_mild:
                e_endo = 0.55
            else:
                e_endo = 1.00
            e_vix = 0.35 if vix_shock[i] else 1.00
            e_macro = float(macro_cap) if m_lag[i] else 1.00

            tgt = float(np.clip(min(e_vol, e_endo, e_vix, e_macro), eff_floor, 1.0))
            if inverted:
                tgt = float(np.clip(eff_floor + (1.0 - tgt), eff_floor, 1.0))

            if (tgt <= cw - deadband) or (tgt <= eff_floor + 0.01 and cw > eff_floor + 0.05):
                # 0D risk-reduction signal settled at Close(i), active from day i+1 when execution_lag >= 1
                cnav *= (1.0 - abs(tgt - cw) * tx_bps)
                cw = tgt
                up_streak = 0
                n_switches += 1
            elif (tgt >= cw + deadband) or (tgt >= 0.99 and cw < 0.99):
                up_streak += 1
                if up_streak >= confirm_up_days:
                    cnav *= (1.0 - abs(tgt - cw) * tx_bps)
                    cw = tgt
                    up_streak = 0
                    n_switches += 1
            else:
                up_streak = 0

        if execution_lag == 0:
            cnav *= (1.0 + cw * r_port[i] + (1.0 - cw) * r_res[i])
            w_eff_daily[i] = cw
        nav[i] = cnav

    w_eff_mat = daily_w_mat.copy()
    w_eff_mat[c_pos] = daily_w_mat[c_pos] * w_eff_daily[:, None]
    yrs = max(1.0, len(common) / 252.0)
    return pd.Series(nav, index=common), round(float(np.mean(w_eff_daily) * 100.0), 1), w_eff_mat, round(n_switches / yrs, 1)


def main():
    t0 = time.time()
    print("=" * 125)
    print("🏛️ ROUND 16 ORGAN-TRANSPLANT BREAKTHROUGH (`V16`): Compounder Core × Healthy-22Y US × Bounded Water-Fill × `dd252` Shield")
    print("=" * 125)

    env = prepare_clean_1725_pit_env()
    tw_zero = build_zero_omission_tw_0050_0051_pit()
    infra = build_shared_market_infra(env, tw_zero)
    in_0050_0051_pit = tw_zero["in_0050_0051_pit"].reindex(index=infra["dates_idx"], columns=infra["pit_tw"]).ffill().fillna(False)

    def _lp(fn, builder):
        p = os.path.join(ROOT_DIR, "pit_cache", fn)
        if os.path.exists(p):
            with open(p, "rb") as fp:
                d = pickle.load(fp)
            if len(d.get("dates_idx", [])) == len(infra["dates_idx"]):
                return d
        return builder(force_rebuild=False, save_cache=True)

    f1 = _lp("complementary_pit_factors_v1.pkl", build_all_complementary_factors)
    f3 = _lp("complementary_pit_factors_v3.pkl", build_all_complementary_factors_v3)
    f5 = _lp("complementary_pit_factors_v5.pkl", build_all_complementary_factors_v5)
    f6 = _lp("complementary_pit_factors_v6.pkl", build_all_complementary_factors_v6)
    f7 = _lp("complementary_pit_factors_v7.pkl", build_all_complementary_factors_v7)
    f9 = _lp("complementary_pit_factors_v9.pkl", build_all_complementary_factors_v9)
    f14 = _lp("complementary_pit_factors_v14.pkl", build_all_complementary_factors_v14)

    cols = infra["cols"]
    col_to_idx = {c: i for i, c in enumerate(cols)}
    dates_idx = infra["dates_idx"]
    both_open = infra["both_open_dates"]
    end_dt_str = str(dates_idx[-1])[:10]
    spy = infra["spy_adj"]
    us_m, tw_m = f3["us_col_mask"], f3["tw_col_mask"]
    elig_pit = f3["elig_constituent_pit"]
    sector_ids = np.asarray(f14["sector_ids_fixed"], dtype=np.int32)

    # Inline fast cutoff="2018-12-31" poisoning audit on V16 derived US factors
    p16_shy_noa, p16_can_nofip = build_v16_derived_us_factors(dates_idx, f3, f5, f6, f14, elig_pit, us_m, tw_m)
    cut_ts = pd.Timestamp("2018-12-31")
    p16_shy_p, p16_can_p = build_v16_derived_us_factors(dates_idx, f3, f5, f6, f14, elig_pit, us_m, tw_m, cutoff_poison_ts=cut_ts)
    mpre = dates_idx <= cut_ts
    for nm, a, b in [("P16_US_SHY_NOA_SAFE22Y", p16_shy_noa, p16_shy_p), ("P16_US_CANNIBAL_NOFIP", p16_can_nofip, p16_can_p)]:
        aa, bb = a[mpre], b[mpre]
        fa, fb = np.isfinite(aa), np.isfinite(bb)
        nmis = int(np.sum(fa != fb))
        mad = float(np.max(np.abs(aa[fa & fb] - bb[fa & fb]))) if np.any(fa & fb) else 0.0
        assert nmis == 0 and mad < 1e-6, f"V16 poisoning failed for {nm}: {nmis}, {mad}"
        print(f"  🧪 [Poison 2018-12-31] {nm:24s}: nan_mismatch={nmis}, max_abs_diff={mad:.2e}")

    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=15)
    df0050 = pd.read_sql_query("SELECT date, closing_price FROM daily_stock WHERE stock_id='0050' ORDER BY date ASC", conn)
    conn.close()
    df0050["dt"] = pd.to_datetime(df0050["date"], format="%Y%m%d", errors="coerce")
    tw0050_s = df0050.dropna(subset=["dt"]).drop_duplicates("dt").set_index("dt")["closing_price"].reindex(dates_idx).ffill().bfill()

    with open(os.path.join(ROOT_DIR, "pit_cache", "r21_exogenous_published_cache.pkl"), "rb") as f:
        vix_s = pickle.load(f)["vix_df"]["CLOSE"].reindex(dates_idx).ffill().fillna(16.0)

    res_bil = build_reserve_series(dates_idx, infra, mode="BIL")
    res_def2 = build_reserve_series(dates_idx, infra, mode="DEF2")
    bil_r1d_s = pd.Series(infra["bil_r1d_arr"], index=dates_idx).fillna(0.0)

    ret_1d_all = env["stk_adj"][cols].pct_change(fill_method=None).fillna(0.0).values
    el_shift = np.zeros_like(elig_pit, dtype=bool)
    el_shift[1:] = elig_pit[:-1]
    ew_r1d = np.sum(np.where(el_shift, ret_1d_all, 0.0), axis=1) / np.maximum(np.sum(el_shift, axis=1), 1)
    ew_eq = pd.Series(np.cumprod(1.0 + ew_r1d), index=dates_idx)
    ew_eq = ew_eq / float(ew_eq.iloc[0])

    import export_g11_pit_detailed_history as _eg11
    _orig_vix = _eg11._load_or_build_vix_close_series
    _eg11._load_or_build_vix_close_series = lambda didx: vix_s.reindex(didx).ffill().fillna(16.0)
    try:
        eq_titan, titan_records, _ = run_titan_r26_gold_variants(env, tw_zero, infra, f1, variant="official")
    finally:
        _eg11._load_or_build_vix_close_series = _orig_vix

    w_titan = build_daily_weights_from_records_v3(titan_records, dates_idx, col_to_idx, n_tranches=2)
    titan_m = eq_titan.resample("ME").last().pct_change().dropna()
    spy_m = spy.resample("ME").last().pct_change().dropna()
    ew_m = ew_eq.resample("ME").last().pct_change().dropna()
    titan_ex_spy = (titan_m - spy_m).dropna()
    titan_ex_ew = (titan_m - ew_m).dropna()

    def _ev_wrap(eq_s, w_mat, ex_stats, avg_exp=100.0):
        return eval_candidate_v5(
            eq_s, w_mat, ex_stats, eq_titan, w_titan, spy, titan_m, titan_ex_spy, titan_ex_ew,
            spy_m, ew_m, dates_idx, end_dt_str, avg_exposure_pct=avg_exp
        )

    el85 = make_elig_v3(f3, g5_cap=0.85, op_only=True, no_dilution=True, strict_acct=False)
    el93 = make_elig_v3(f3, g5_cap=0.93, op_only=True, no_dilution=True, strict_acct=False)
    sv_pct = np.asarray(f3["semivol_pct"], dtype=np.float64)
    el85_clean = el85 & (~f9["P9_CLEAN_WATERFALL_VETO"]) & (~f9["P9_CLEAN_INST_DIST_VETO"]) & (sv_pct <= 0.90)
    el93_clean = el93 & (~f9["P9_CLEAN_WATERFALL_VETO"]) & (~f9["P9_CLEAN_INST_DIST_VETO"])

    gate0_rep, sc_v16_wrev, sc_v16_nrev, _, _, _, _ = run_gate0_v16(
        infra, f1, f3, f5, f6, f7, f9, f14, p16_shy_noa, p16_can_nofip, el85_clean
    )
    sc_v12_homog = weighted_composite_nan_safe([
        (f3["P3_CBOP_PROF"], 0.30), (f3["P3_ACQ_VAL"], 0.20), (f3["P3_FUND_GROWTH"], 0.16),
        (f7["P7_GLOBAL_REV_CAT_22Y"], 0.14), (f9["P9_OP_LEV_22Y"], 0.14), (f5["z_rev_21d"], 0.06),
    ], min_avail=2)

    def _run_v16(
        lbl: str,
        sc_m: np.ndarray = sc_v16_wrev,
        day_targets: tuple[int, ...] = (1, 22),
        top_n: int = 5,
        uqr: float = 0.40,
        hb: float = 2.0,
        dtol: float = 0.05,
        lam_tw: float = 0.0,
        gamma: float = 1.0,
        shield_mode: str | None = None,  # None | 'BIL_ENDO' | 'DEF2_ENDO' | 'BIL_EXT' | 'DEF2_EXT'
        sigma_crisis: float = 0.22,
        dd_deep: float = -0.095,
        dd_252_deep: float = -0.10,
        inverted_shield: bool = False,
        tx_mult: float = 1.0,
        exclude_cols: set[int] | None = None,
        audit_gk: bool = False,
        quiet: bool = False,
    ) -> dict:
        eq_u, recs, w_mat, ex = sim_v16_clean_engine(
            infra, f3, f7, sector_ids, sc_m, el85_clean, el93_clean,
            day_targets=day_targets, top_n=top_n, us_quota_ratio=uqr,
            hold_buffer_mult=hb, drift_tol=dtol, lam_us=0.0, lam_tw=lam_tw, risk_gamma=gamma,
            tx_mult=tx_mult, exclude_cols=exclude_cols, env=env, in_0050_0051_pit=in_0050_0051_pit,
            audit_gatekeeper=audit_gk,
        )
        if shield_mode is not None:
            res_s = res_def2 if shield_mode.startswith("DEF2") else res_bil
            vm = "extreme" if shield_mode.endswith("EXT") else "none"
            eq_f, avg_exp, w_eff, sw_yr = apply_v16_endogenous_shield(
                eq_u, w_mat, dates_idx, vix_s, res_s,
                sigma_crisis=sigma_crisis, dd_deep=dd_deep, dd_252_deep=dd_252_deep,
                vix_mode=vm, tx_bps=0.0005 * tx_mult, inverted=inverted_shield,
            )
            ex["shield_switches_per_yr"] = sw_yr
            ev = _ev_wrap(eq_f, w_eff, ex, avg_exp=avg_exp)
        else:
            eq_f, w_eff = eq_u, w_mat
            ev = _ev_wrap(eq_u, w_mat, ex, avg_exp=100.0)
        if not quiet:
            print_row_v5(lbl, ev)
        return {"eval": ev, "eq": eq_f, "eq_unshielded": eq_u, "recs": recs, "w_mat": w_eff, "extra": ex}

    # =========================================================================
    # Loop 1: Unshielded Organ-Transplant V16 (WithRev21 vs NoRev21 vs HomogV12 vs F1)
    # =========================================================================
    print("\n📊 [Loop 1] Unshielded V16 (`Dual 01+22`, Bounded Water-Fill `24%/33%`) vs HomogV12 & F1 Controls:")
    loop1 = {}
    loop1["V16_Unsh_WithRev21"] = _run_v16("V16_Unsh_WithRev21", sc_m=sc_v16_wrev)
    loop1["V16_Unsh_NoRev21"] = _run_v16("V16_Unsh_NoRev21", sc_m=sc_v16_nrev)
    loop1["Ctrl_HomogV12_Dual0122"] = _run_v16("Ctrl_HomogV12_Dual0122", sc_m=sc_v12_homog)
    loop1["Ctrl_EqualWeight (gam=0)"] = _run_v16("Ctrl_EqualWeight (gam=0)", sc_m=sc_v16_wrev, gamma=0.0)
    loop1["Ctrl_InvertedVol (gam=-1)"] = _run_v16("Ctrl_InvertedVol (gam=-1)", sc_m=sc_v16_wrev, gamma=-1.0)
    loop1["Ctrl_InvertedAlpha (-sc)"] = _run_v16("Ctrl_InvertedAlpha (-sc)", sc_m=-sc_v16_wrev)

    # Honest Ex-2026 selection between WithRev21 & NoRev21 (check Ex-2026 & ExSPY <= 0.15)
    ewr = loop1["V16_Unsh_WithRev21"]["eval"]
    enr = loop1["V16_Unsh_NoRev21"]["eval"]
    use_rev21 = (ewr["era_2010_2025_ex26"]["cagr"] >= enr["era_2010_2025_ex26"]["cagr"]) and (ewr["corr_ex_spy_vs_titan_10_26"] <= enr["corr_ex_spy_vs_titan_10_26"] + 0.02)
    sc_best = sc_v16_wrev if use_rev21 else sc_v16_nrev
    win_rev_lbl = "WithRev21" if use_rev21 else "NoRev21"
    print(f"  🏆 Rev21 Ablation Winner (`Ex-2026` primary): {win_rev_lbl} (W={ewr['era_2010_2025_ex26']['cagr']}% ExC={ewr['corr_ex_spy_vs_titan_10_26']} vs N={enr['era_2010_2025_ex26']['cagr']}% ExC={enr['corr_ex_spy_vs_titan_10_26']})")

    # =========================================================================
    # Loop 2: Shield 2x2 Matrix (`PureEndo` vs `ExtremeVIX35` x `BIL` vs `DEF2`) + F1 Controls
    # =========================================================================
    print(f"\n🛡️ [Loop 2] `dd252` + 5D Asymmetric Debounce Shield (`{win_rev_lbl}`) vs Controls:")
    loop2 = {}
    for sm in ("BIL_ENDO", "DEF2_ENDO", "BIL_EXT", "DEF2_EXT"):
        loop2[f"V16_{sm}"] = _run_v16(f"V16_{sm}", sc_m=sc_best, shield_mode=sm, audit_gk=(sm == "DEF2_ENDO"))
    loop2["Ctrl_HomogV12_DEF2_ENDO"] = _run_v16("Ctrl_HomogV12_DEF2_ENDO", sc_m=sc_v12_homog, shield_mode="DEF2_ENDO")
    loop2["Ctrl_HomogV12_DEF2_EXT"] = _run_v16("Ctrl_HomogV12_DEF2_EXT", sc_m=sc_v12_homog, shield_mode="DEF2_EXT")
    loop2["Ctrl_EqualWeight_DEF2_ENDO"] = _run_v16("Ctrl_EqualWeight_DEF2_ENDO", sc_m=sc_best, gamma=0.0, shield_mode="DEF2_ENDO")
    loop2["Ctrl_InvertedVol_DEF2_ENDO"] = _run_v16("Ctrl_InvertedVol_DEF2_ENDO", sc_m=sc_best, gamma=-1.0, shield_mode="DEF2_ENDO")
    loop2["Ctrl_InvertedAlpha_DEF2_ENDO"] = _run_v16("Ctrl_InvertedAlpha_DEF2_ENDO", sc_m=-sc_best, shield_mode="DEF2_ENDO")
    loop2["Ctrl_InvertedShield_DEF2_ENDO"] = _run_v16("Ctrl_InvertedShield_DEF2_ENDO", sc_m=sc_best, shield_mode="DEF2_ENDO", inverted_shield=True)

    # Pin pure-BIL flagship (`V16_BIL_EXT`) as audit target (zero SOV3/DEF2 bond/gold sleeve)
    champ_key, champ_shield, champ = "V16_BIL_EXT", "BIL_EXT", loop2["V16_BIL_EXT"]
    print(
        f"\n  🔒 [Hard Cap Gate F7 Check `{champ_key}`]: "
        f"init_max_stk={champ['extra']['max_init_single_stock_w_pct']}% | init_max_sec={champ['extra']['max_init_sector_w_pct']}% | "
        f"daily_10_26_max_stk={champ['extra']['max_single_stock_w_pct_10_26']}% | "
        f"daily_10_26_max_sec={champ['extra']['max_sector_w_pct_10_26']}% | "
        f"AvgExp={champ['eval']['avg_exposure_pct']}% | Sw/yr={champ['extra']['shield_switches_per_yr']}"
    )

    # =========================================================================
    # Loop 3: F3 Phase, F8 27-Grid, F9 2xCost & Jackknife, F10 Titan Crash
    # =========================================================================
    print(f"\n🗓️ [Gate F3] 4-Anchor Phase Invariance (`{champ_key}`):")
    phase_single, phase_dual = {}, {}
    for d in (1, 10, 15, 22):
        phase_single[f"D{d:02d}"] = _run_v16(f"Phase_Single_D{d:02d}", sc_m=sc_best, day_targets=(d,), shield_mode=champ_shield)["eval"]
    for dtup in [(1, 15), (5, 22), (10, 22), (1, 22)]:
        pl = f"Dual_{dtup[0]:02d}_{dtup[1]:02d}"
        phase_dual[pl] = _run_v16(f"Phase_{pl}", sc_m=sc_best, day_targets=dtup, shield_mode=champ_shield)["eval"]

    print("\n🏔️ [Gate F8] Wide +/-20% 27-Grid Plateau (`sigma_crisis` x `dd_mild` x `dd_252_deep`):")
    grid27 = []
    res_s_ch = res_def2 if champ_shield.startswith("DEF2") else res_bil
    vm_ch = "extreme" if champ_shield.endswith("EXT") else "none"
    unsh_key = f"V16_Unsh_{win_rev_lbl}"
    for sig_g in (0.19, 0.22, 0.25):
        for dm_g in (-0.055, -0.065, -0.075):
            for d252_g in (-0.085, -0.100, -0.115):
                eq_g, avg_g, w_g, _ = apply_v16_endogenous_shield(
                    loop1[unsh_key]["eq"], loop1[unsh_key]["w_mat"],
                    dates_idx, vix_s, res_s_ch, sigma_crisis=sig_g, dd_mild=dm_g, dd_252_deep=d252_g, vix_mode=vm_ch,
                )
                ev_g = _ev_wrap(eq_g, w_g, champ["extra"], avg_exp=avg_g)
                c10g = ev_g["era_2010_2026"]
                grid27.append({
                    "sigma_crisis": sig_g, "dd_mild": dm_g, "dd_252_deep": d252_g,
                    "cagr_10_26": c10g["cagr"], "ex26": ev_g["era_2010_2025_ex26"]["cagr"],
                    "m_mdd_10_26": c10g["m_mdd"], "d_mdd_10_26": c10g["d_mdd"],
                    "sharpe": c10g["sharpe"], "ex_spy_corr": ev_g["corr_ex_spy_vs_titan_10_26"],
                    "pass_mdd13": c10g["m_mdd"] > -13.0, "pass_ortho": ev_g["corr_ex_spy_vs_titan_10_26"] <= 0.15,
                })
    g27_c, g27_m, g27_ex = [x["cagr_10_26"] for x in grid27], [x["m_mdd_10_26"] for x in grid27], [x["ex26"] for x in grid27]
    print(
        f"  -> 27-Grid Summary: CAGR=[{min(g27_c):.2f}%..{max(g27_c):.2f}%] (Ex26 med={np.median(g27_ex):.2f}%) | "
        f"mMDD=[{min(g27_m):.2f}%..{max(g27_m):.2f}%] (<13%: {sum(1 for x in grid27 if x['pass_mdd13'])}/27) | "
        f"Ortho<=0.15: {sum(1 for x in grid27 if x['pass_ortho'])}/27"
    )

    print("\n💸 [Gate F9] Harsh 2x Cost & Full-Wave Jackknife:")
    r_harsh2x = _run_v16("Harsh2x_V16_Core_1x", sc_m=sc_best, shield_mode=champ_shield, tx_mult=2.0)
    contribs = sorted(champ["extra"]["ticker_contrib_10_26"].items(), key=lambda x: -x[1])
    jk_res = {"top10_contributors": [(tk, round(v * 100.0, 2)) for tk, v in contribs[:10]]}
    for dk in (3, 5, 10):
        ex_set = {col_to_idx[tk] for tk, _ in contribs[:dk] if tk in col_to_idx}
        jk_res[f"drop_top{dk}"] = _run_v16(f"JK_DropTop{dk}_V16", sc_m=sc_best, shield_mode=champ_shield, exclude_cols=ex_set)["eval"]

    print("\n🌪️ [Gate F10] Titan Crash-Month Stress & Tier-2 Capital Efficiency Frontier:")
    tit_m_10 = eq_titan.loc["2010-01-04":].resample("ME").last().pct_change().dropna()
    crash_idx = tit_m_10[tit_m_10 < -0.03].index
    crash_res = {"n_crash_months": int(len(crash_idx)), "titan_mean_pct": round(float(tit_m_10.loc[crash_idx].mean() * 100.0), 2), "sleeves": {}}
    for sn, seq in [("SPY", spy), ("V16_Unshld", loop1[unsh_key]["eq"]), (champ_key, champ["eq"])]:
        sm = seq.resample("ME").last().pct_change().dropna().reindex(crash_idx).dropna()
        tm = tit_m_10.reindex(sm.index)
        d = {
            "mean_ret_pct": round(float(sm.mean() * 100.0), 2),
            "median_ret_pct": round(float(sm.median() * 100.0), 2),
            "pct_positive": round(float((sm > 0).mean() * 100.0), 1),
            "pct_beat_titan": round(float((sm > tm).mean() * 100.0), 1),
        }
        crash_res["sleeves"][sn] = d
        print(f"  * {sn:22s}: Titan< -3% ({len(sm)}m) mean={d['mean_ret_pct']:+5.2f}%, med={d['median_ret_pct']:+5.2f}%, pos={d['pct_positive']}%, beat={d['pct_beat_titan']}%")

    tier2 = {}
    for wt, lbl_bb in [(0.50, "Tier2_Barbell_50Titan_50V16"), (0.55, "Tier2_Barbell_55Titan_45V16"), (0.60, "Tier2_Barbell_60Titan_40V16")]:
        eq_bb = combine_barbell_sleeves(eq_titan, champ["eq"], w_a=wt, mode="semi_annual", tx_bps=0.0010)
        m10 = calc_window_metrics(eq_bb, spy, "2010-01-04", end_dt_str)
        mex = calc_window_metrics(eq_bb, spy, "2010-01-04", "2025-12-31")
        m05 = calc_window_metrics(eq_bb, spy, "2005-01-03", end_dt_str)
        tier2[lbl_bb] = {"era_2010_2026": m10, "era_2010_2025_ex26": mex, "era_2005_2026": m05}
        print(f"  🏋️ {lbl_bb:32s}: 10-26={m10['cagr']:5.2f}% (Ex26={mex['cagr']:5.2f}%, mMDD {m10['m_mdd']:6.2f}%, dMDD {m10['d_mdd']:6.2f}%, Shp {m10['sharpe']:.2f}, Cal {m10['calmar']:.2f}) | 05-26={m05['cagr']:5.2f}% ({m05['m_mdd']:6.2f}%)")

    for ml in (1.30, 1.45, 1.60):
        eq_ft, avg_l, avg_fc = apply_v15_financed_calm_voltarget(champ["eq"], vix_s, bil_r1d_s, both_open, max_lev=ml, sigma_bull=0.22, spread_bps=100.0)
        m10 = calc_window_metrics(eq_ft, spy, "2010-01-04", end_dt_str)
        mex = calc_window_metrics(eq_ft, spy, "2010-01-04", "2025-12-31")
        m05 = calc_window_metrics(eq_ft, spy, "2005-01-03", end_dt_str)
        lbl_f = f"Tier2_FinancedVolTgt_max{ml:.2f}x"
        tier2[lbl_f] = {"era_2010_2026": m10, "era_2010_2025_ex26": mex, "era_2005_2026": m05, "avg_lev_pct": avg_l, "avg_fin_cost_pct_yr": avg_fc}
        print(f"  💳 {lbl_f:32s}: 10-26={m10['cagr']:5.2f}% (Ex26={mex['cagr']:5.2f}%, mMDD {m10['m_mdd']:6.2f}%, dMDD {m10['d_mdd']:6.2f}%, Shp {m10['sharpe']:.2f}, Cal {m10['calmar']:.2f}) | AvgLev={avg_l}% FinCost={avg_fc}%/yr | 05-26={m05['cagr']:5.2f}% ({m05['m_mdd']:6.2f}%)")

    c10, c05, cg1, cg2, cex26 = champ["eval"]["era_2010_2026"], champ["eval"]["era_2005_2026"], champ["eval"]["g1_2005_2015"], champ["eval"]["g2_2016_2026"], champ["eval"]["era_2010_2025_ex26"]
    ps_c = [v["era_2010_2026"]["cagr"] for v in phase_single.values()]
    pd_c = [v["era_2010_2026"]["cagr"] for v in phase_dual.values()]
    print("\n" + "=" * 125)
    print(f"📋 ROUND 16 SCOREBOARD (`{champ_key}` | `rev_mode={win_rev_lbl}`):")
    print(f"  * 10-26 / Ex-26     : {c10['cagr']}% / {cex26['cagr']}%  (diff={round(c10['cagr']-cex26['cagr'],2)}%, mMDD={c10['m_mdd']}%, dMDD={c10['d_mdd']}%, Shp={c10['sharpe']}, Cal={c10['calmar']}, AvgExp={champ['eval']['avg_exposure_pct']}%, Sw/yr={champ['extra']['shield_switches_per_yr']})")
    print(f"  * 05-26 / G1 / G2   : {c05['cagr']}% (mMDD={c05['m_mdd']}%, dMDD={c05['d_mdd']}%, Cal={c05['calmar']}) | G1={cg1['cagr']}% / G2={cg2['cagr']}% (Gap={round(cg2['cagr']-cg1['cagr'],2)}%)")
    print(f"  * 2008 / 2020Q1 / 22: 2008={champ['eval']['regimes']['crash_2008']}%, 2018Q4={champ['eval']['regimes']['q4_2018']}%, 2020Q1={champ['eval']['regimes']['covid_2020_q1']}%, 2022={champ['eval']['regimes']['bear_2022']}%")
    print(f"  * Realized Hard Caps: init={champ['extra']['max_init_single_stock_w_pct']}%/{champ['extra']['max_init_sector_w_pct']}%, daily_max={champ['extra']['max_single_stock_w_pct_10_26']}%/{champ['extra']['max_sector_w_pct_10_26']}%")
    print(f"  * Single-Day Phase  : {[round(x,2) for x in ps_c]} | Mean={np.mean(ps_c):.2f}% Spread={max(ps_c)-min(ps_c):.2f}%")
    print(f"  * Dual-Tranche Phase: {[round(x,2) for x in pd_c]} | Mean={np.mean(pd_c):.2f}% Spread={max(pd_c)-min(pd_c):.2f}%")
    print(f"  * ExSPY / MaxOv     : ExSPY={champ['eval']['corr_ex_spy_vs_titan_10_26']} | MaxOv={champ['eval']['overlap']['max_weight_overlap_pct']}% | CrashMo={crash_res['sleeves'][champ_key]}")
    print(f"  * 2xCost / JK Drop5 : Harsh2x={r_harsh2x['eval']['era_2010_2026']['cagr']}% (decay={round(c10['cagr']-r_harsh2x['eval']['era_2010_2026']['cagr'],2)}%) | JK5_Ex26={jk_res['drop_top5']['era_2010_2025_ex26']['cagr']}%")
    print("=" * 125)

    out_payload = {
        "meta": {"generated_at": str(datetime.now()), "end_dt_str": end_dt_str, "runtime_sec": round(time.time() - t0, 1), "champ_key": champ_key, "win_rev_lbl": win_rev_lbl},
        "gate0": gate0_rep,
        "loop1_unshielded": {k: v["eval"] for k, v in loop1.items()},
        "loop2_shield_and_f1": {k: v["eval"] for k, v in loop2.items()},
        "loop2_extras": {k: {ek: ev for ek, ev in v["extra"].items() if ek != "ticker_contrib_10_26"} for k, v in loop2.items()},
        "gate_f3_phase": {"single": phase_single, "dual": phase_dual},
        "gate_f8_grid27": grid27,
        "gate_f9_harsh_jk": {"harsh2x_shield": r_harsh2x["eval"], "jackknife": jk_res},
        "gate_f10_titan_crash": crash_res,
        "tier2_capital_efficiency": tier2,
    }
    with open(OUT_V16_JSON, "w", encoding="utf-8") as f:
        json.dump(out_payload, f, ensure_ascii=False, indent=2)
    print(f"\n💾 Exported Round 16 Full Audit JSON -> {OUT_V16_JSON} ({time.time() - t0:.1f}s)")


if __name__ == "__main__":
    main()
