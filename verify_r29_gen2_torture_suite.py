#!/usr/bin/env python3
"""
verify_r29_gen2_torture_suite.py
================================================================================
G12-PIT Sovereign R29 Gen-2 9-Gate Torture Audit Suite
Strictly READ-ONLY on tw_stock.db (SELECT-only), pit_cache/*.pkl, and all live code.

Architecture (Built atop R28-Pure-Alpha: M0_FIX_PFTD_SHOCK + P0_PRUNE_CHURN_L05 + VF_DN_Score(0.85)):
  1. GRP_CAP_2 (max_per_grp=2, K_cond=1, N_rebal>=30):
       Caps stocks per clean_grp at <=2 across the 3-slot tranche selection loops
       (final unrestricted fallback only if <3 tradable stocks exist elsewhere).
  2. EXV_DAMP (ex_vol = vol_60d / (1 + 0.50 * clip(sc_r28, 0, 2.5));
       sc / max(1.0, (ex_vol / 0.40) ** 0.45), K_cond=1, 100% US/TW coverage):
       Score-orthogonalized excess-volatility damper that penalizes uncompensated
       high-volatility names without clipping high-conviction compounders (fixes
       raw vol_60d's tail colinearity).
       Together, R28 + GRP_CAP_2 + EXV_DAMP = R29-Pure-Alpha.
  3. NB20_CALIB (n_b20 >= 2 and QQQ < QQQ_MA20 -> min(exp, nb20_cap), K_cond=2, N_rebal>=30):
       Recalibrates the legacy n_b20 >= 4 rule (masked by dist_veto_g10) without adding
       new indicators. Keep shock_ok (last_rebal_exp <= 0.60) untouched (0 DOF).
       * Flagship R29-Sovereign      : nb20_cap = 0.60 (21/22 winning years)
       * Co-Variant R29-Sovereign-NB70 : nb20_cap = 0.70
  4. ENDO_DD_13 (endo_dd_thr=-0.13, endo_dd_win=63, endo_dd_cap=0.60, K_cond=1, N_rebal>=30):
       Recalibrates R28's Endo_DD_63d trigger from -10% to -13% to eliminate bull-pullback
       false alarms while capping severe regime drawdowns.

Saves full audit JSON to:
  /Users/huanggin-chen/.gemini/antigravity/brain/cc9ed0fa-9542-4865-9015-c9f6ffeb704b/scratch/r29_torture_audit_results.json
================================================================================
"""
from __future__ import annotations

import inspect
import json
import os
import pickle
import sqlite3
import sys
import time
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = "/Users/huanggin-chen/.gemini/antigravity/brain/cc9ed0fa-9542-4865-9015-c9f6ffeb704b/scratch"
OUT_JSON = os.path.join(OUT_DIR, "r29_torture_audit_results.json")
DB_PATH = os.path.join(ROOT_DIR, "tw_stock.db")

if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import verify_r28_gen2_torture_suite as vr28
from pit_integrity_gatekeeper import assert_post_backtest_trade_and_equity_integrity


# ------------------------------------------------------------------------------
# Bit-exact R29 Simulator (derived directly from vr28.run_r28_sim)
# ------------------------------------------------------------------------------
def _compile_run_r29_sim():
    src = inspect.getsource(vr28.run_r28_sim)
    src_r29 = (
        src.replace("def run_r28_sim(\n", "def run_r29_sim(\n")
        .replace(
            "    endo_invert: bool = False,\n",
            (
                "    endo_invert: bool = False,\n"
                "    max_per_grp: int = 99,\n"
                "    nb20_thr: int = 4,\n"
                "    nb20_cap: float = 0.45,\n"
                "    nb20_invert: bool = False,\n"
            ),
        )
        .replace(
            '    counts = {"endo_rebal": 0, "vf_top5_rebal": 0, "vf_top10_rebal": 0, "vf_sel_rebal": 0}',
            '    counts = {"endo_rebal": 0, "nb20_rebal": 0, "grp_cap_rebal": 0, "vf_top5_rebal": 0, "vf_top10_rebal": 0, "vf_sel_rebal": 0}',
        )
        .replace(
            "                if n_b20 >= 4 and float(qqq_p_arr[t_pos]) < float(qqq_m20_arr[t_pos]):\n"
            "                    exp = min(exp, 0.45)",
            """                if nb20_invert:
                    if n_b20 == 0 and float(qqq_p_arr[t_pos]) >= float(qqq_m20_arr[t_pos]):
                        exp = min(exp, nb20_cap)
                else:
                    if n_b20 >= 4 and float(qqq_p_arr[t_pos]) < float(qqq_m20_arr[t_pos]):
                        exp = min(exp, 0.45)
                    elif n_b20 >= nb20_thr and float(qqq_p_arr[t_pos]) < float(qqq_m20_arr[t_pos]):
                        exp = min(exp, nb20_cap)""",
        )
        .replace(
            "                last_rebal_br, last_rebal_exp, last_rebal_c20, last_rebal_td = br, exposure, c20_now, td_trig",
            """                if (not is_naked) and nb20_thr < 4 and len(si) > 0:
                    _nb = int(np.sum(px_adj_arr[t_pos, si[:min(5, len(si))]] < ma20_arr[t_pos, si[:min(5, len(si))]]))
                    if _nb >= nb20_thr and float(qqq_p_arr[t_pos]) < float(qqq_m20_arr[t_pos]):
                        counts["nb20_rebal"] += 1
                last_rebal_br, last_rebal_exp, last_rebal_c20, last_rebal_td = br, exposure, c20_now, td_trig""",
        )
        .replace(
            "        last_rebal_br, last_rebal_exp, last_rebal_c20, last_rebal_td = 1.0, 1.0, False, False",
            """        last_rebal_br, last_rebal_exp, last_rebal_c20, last_rebal_td = 1.0, 1.0, False, False
        grp_arr_l = B["group_list"]
        def _gok(sl, cc):
            if max_per_grp >= 99 or is_naked:
                return True
            ok_g = sum(1 for x in sl if grp_arr_l[x] == grp_arr_l[cc]) < max_per_grp
            if not ok_g:
                counts["grp_cap_rebal"] += 1
            return ok_g""",
        )
        .replace(
            "                                if rk <= 4 or (rk == 5 and float(io20_arr[t_pos, ci]) > 0.0 and not (float(px_adj_arr[t_pos, ci]) < float(ma20_arr[t_pos, ci]) and float(io5_arr[t_pos, ci]) <= -0.015)):\n"
            "                                    sel.append(ci)",
            "                                if rk <= 4 or (rk == 5 and float(io20_arr[t_pos, ci]) > 0.0 and not (float(px_adj_arr[t_pos, ci]) < float(ma20_arr[t_pos, ci]) and float(io5_arr[t_pos, ci]) <= -0.015)):\n"
            "                                    if _gok(sel, ci): sel.append(ci)",
        )
        .replace(
            "                                    sel.append(ci)\n                                else:",
            "                                    if _gok(sel, ci): sel.append(ci)\n                                else:",
        )
        .replace(
            "                                    if io_ok and f_ok:\n"
            "                                        sel.append(ci)",
            "                                    if io_ok and f_ok and _gok(sel, ci):\n"
            "                                        sel.append(ci)",
        )
        .replace(
            "                        if ci not in sel and (is_naked or holding_tenure.get(ci, 0) < 4):\n"
            "                            sel.append(ci)",
            "                        if ci not in sel and (is_naked or holding_tenure.get(ci, 0) < 4) and _gok(sel, ci):\n"
            "                            sel.append(ci)",
        )
    )
    ns = dict(vr28.__dict__)
    exec(src_r29, ns)
    return ns["run_r29_sim"]


run_r29_sim = _compile_run_r29_sim()


def make_sc_exv(
    sc_base: np.ndarray,
    vol_60d_arr: np.ndarray,
    exv_beta: float = 0.50,
    exv_thr: float = 0.40,
    exv_pow: float = 0.45,
    poison_from_pos: int | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    v = vol_60d_arr.copy() if poison_from_pos is not None else vol_60d_arr
    sb = sc_base.copy() if poison_from_pos is not None else sc_base
    if poison_from_pos is not None:
        v[poison_from_pos:] = 9.99
        sb[poison_from_pos:] = 99.0
    ex_vol = (v / (1.0 + exv_beta * np.clip(sb, 0.0, 2.5))).astype(np.float32)
    mult = (1.0 / np.maximum(1.0, (ex_vol / exv_thr) ** exv_pow)).astype(np.float32)
    sc_out = (sb * mult).astype(np.float32)
    return sc_out, (ex_vol >= exv_thr), mult


# ------------------------------------------------------------------------------
# Load Live Complementary V24_T24_SeqCat (CASH0) & Commodity CTA V7.0 (exRF)
# ------------------------------------------------------------------------------
def load_v24_and_cta_shared(B: dict, dates_target: pd.DatetimeIndex):
    from build_complementary_pit_factors_v3 import FACTORS_V3_PKL
    from build_complementary_pit_factors_v5 import FACTORS_V5_PKL
    from build_complementary_pit_factors_v6 import FACTORS_V6_PKL
    from build_complementary_pit_factors_v7 import FACTORS_V7_PKL
    from build_complementary_pit_factors_v9 import FACTORS_V9_PKL
    from build_complementary_pit_factors_v14 import FACTORS_V14_PKL
    from rnd_complementary_v3_benchmark import make_elig_v3
    from complementary_v24_engine import (
        V24_TITANSYNC_SPECS,
        apply_v24_dual_envelope_shield_with_telemetry,
        build_v24_composites,
        clean_tw_zombie_tails,
        sim_v24_multimonth_netted,
    )
    from commodity_cta_service import build_cta_environment, run_cta_v7_master_simulation

    print("\n🔄 Loading live Complementary V24_T24_SeqCat (CASH0, reusing shared env)...")
    env, tw_zero, infra = B["env"], B["tw_zero"], dict(B["infra"])

    def _lp(p: str):
        with open(p, "rb") as fp:
            return pickle.load(fp)

    f3 = _lp(FACTORS_V3_PKL)
    f5 = _lp(FACTORS_V5_PKL)
    f6 = _lp(FACTORS_V6_PKL)
    f7 = _lp(FACTORS_V7_PKL)
    f9 = _lp(FACTORS_V9_PKL)
    f14 = _lp(FACTORS_V14_PKL)
    f_dates = pd.DatetimeIndex(f3["dates_idx"])
    v24_cache_end = str(f_dates[-1])[:10]

    if len(infra["dates_idx"]) != len(f_dates):
        n_f = len(f_dates)
        infra["dates_idx"] = f_dates
        for k in list(infra.keys()):
            v = infra[k]
            if isinstance(v, np.ndarray) and v.ndim >= 1 and v.shape[0] > n_f:
                infra[k] = v[:n_f]
            elif isinstance(v, (pd.Series, pd.DataFrame)) and len(v) > n_f:
                infra[k] = v.reindex(f_dates)
        infra["dt_to_pos"] = {d: i for i, d in enumerate(f_dates)}
        infra["both_open_dates"] = infra["both_open_dates"][infra["both_open_dates"] <= f_dates[-1]]

    cols = infra["cols"]
    col_to_idx = {c: i for i, c in enumerate(cols)}
    infra_cash0 = dict(infra)
    infra_cash0["bil_r1d_arr"] = np.zeros(len(f_dates), dtype=np.float64)
    lvp_clean, vol_clean, zombie_log = clean_tw_zombie_tails(
        tw_zero, f_dates, col_to_idx, infra["last_valid_pos_arr"], infra["stk_vol_arr"]
    )
    infra_cash0["last_valid_pos_arr"] = lvp_clean
    infra_cash0["stk_vol_arr"] = vol_clean

    us_m, tw_m = f3["us_col_mask"], f3["tw_col_mask"]
    elig_pit = f3["elig_constituent_pit"]
    sector_ids = np.asarray(f14["sector_ids_fixed"], dtype=np.int32)

    v24_comp = build_v24_composites(f_dates, f3, f5, f6, f7, f14, elig_pit, us_m, tw_m)
    sc_seq25 = v24_comp["sc_seq25"]

    el85 = make_elig_v3(f3, g5_cap=0.85, op_only=True, no_dilution=True, strict_acct=False)
    el93 = make_elig_v3(f3, g5_cap=0.93, op_only=True, no_dilution=True, strict_acct=False)
    sv_pct = np.asarray(f3["semivol_pct"], dtype=np.float64)
    el85_clean = el85 & (~f9["P9_CLEAN_WATERFALL_VETO"]) & (~f9["P9_CLEAN_INST_DIST_VETO"]) & (sv_pct <= 0.90)
    el93_clean = el93 & (~f9["P9_CLEAN_WATERFALL_VETO"]) & (~f9["P9_CLEAN_INST_DIST_VETO"])

    _v24_sim_kw = dict(
        hold_buffer_mult=2.0, drift_tol=0.05, top_n=5, us_quota_ratio=0.40, risk_gamma=1.0,
        entry_stock_cap=0.24, entry_sector_cap=0.33, hard_stock_cap=0.265, hard_sector_cap=0.355,
        sub_corridor=0.40, release_breakdown=False, tx_mult=1.0,
    )
    _v24_sh_kw = dict(
        ma_fast=100, ma_slow=200, d_start=0.04, d_full=0.10, w_floor=0.25,
        deadband_dn=0.20, deadband_up=0.20, confirm_up_days=3, boundary_snap=True,
        tx_bps=0.0005, execution_lag=1,
    )

    eq_unsh, w_unsh, _, _ = sim_v24_multimonth_netted(
        infra_cash0, f3, f7, sector_ids, sc_seq25, el85_clean, el93_clean,
        tranche_specs=V24_TITANSYNC_SPECS, collect_records=False, **_v24_sim_kw,
    )
    eq_v24, avg_exp_v24, _, _, _, _ = apply_v24_dual_envelope_shield_with_telemetry(
        eq_unsh, w_unsh, f_dates, **_v24_sh_kw,
    )
    eq_v24 = eq_v24.reindex(dates_target).ffill().bfill()
    eq_v24 = eq_v24 / float(eq_v24.iloc[0])

    # Also build 2x harsh friction V24
    _v24_sim_kw_2x = dict(_v24_sim_kw, tx_mult=2.0)
    _v24_sh_kw_2x = dict(_v24_sh_kw, tx_bps=0.0010)
    eq_unsh_2x, w_unsh_2x, _, _ = sim_v24_multimonth_netted(
        infra_cash0, f3, f7, sector_ids, sc_seq25, el85_clean, el93_clean,
        tranche_specs=V24_TITANSYNC_SPECS, collect_records=False, **_v24_sim_kw_2x,
    )
    eq_v24_2x, _, _, _, _, _ = apply_v24_dual_envelope_shield_with_telemetry(
        eq_unsh_2x, w_unsh_2x, f_dates, **_v24_sh_kw_2x,
    )
    eq_v24_2x = eq_v24_2x.reindex(dates_target).ffill().bfill()
    eq_v24_2x = eq_v24_2x / float(eq_v24_2x.iloc[0])

    print("🔄 Loading live Commodity CTA V7.0-Pure-Runner (tw_stock.db mode=ro)...")
    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=30.0)
    meta_df = pd.read_sql_query("SELECT * FROM commodity_futures_metadata", conn)
    daily_df = pd.read_sql_query("SELECT * FROM commodity_futures_daily WHERE date >= '2004-01-01' ORDER BY date ASC", conn)
    sov_df = pd.read_sql_query("SELECT date, ticker, adj_close FROM global_sovereign_daily WHERE ticker IN ('BIL','SPY','QQQ','GLD') ORDER BY date ASC", conn)
    macro_df = pd.read_sql_query("SELECT date, dxy, us10y FROM macro_indicators ORDER BY date ASC", conn)
    conn.close()
    cta_env = build_cta_environment(meta_df, daily_df, sov_df, macro_df, recompute_from_ohlc=False)
    res_v7 = run_cta_v7_master_simulation(cta_env, collect_trades=False)
    rf_s = pd.Series(cta_env["RF"], index=cta_env["bt_idx"])
    eq_cta_exrf = (1.0 + (res_v7["ret_series"] - rf_s)).cumprod().reindex(dates_target).ffill().bfill()
    eq_cta_exrf = eq_cta_exrf / float(eq_cta_exrf.iloc[0])

    res_v7_12bp = run_cta_v7_master_simulation(cta_env, collect_trades=False, cost_bps=0.0012)
    eq_cta_exrf_2x = (1.0 + (res_v7_12bp["ret_series"] - rf_s)).cumprod().reindex(dates_target).ffill().bfill()
    eq_cta_exrf_2x = eq_cta_exrf_2x / float(eq_cta_exrf_2x.iloc[0])

    print(
        f"  ✅ V24_T24_SeqCat (end={v24_cache_end}, cleaned={len(zombie_log)} TW tails): "
        f"{eq_v24.iloc[-1]:.2f}x (avg_exp={avg_exp_v24:.1f}%) | CTA_exRF: {eq_cta_exrf.iloc[-1]:.2f}x | CTA_2x: {eq_cta_exrf_2x.iloc[-1]:.2f}x"
    )
    return eq_v24, eq_v24_2x, eq_cta_exrf, eq_cta_exrf_2x, v24_cache_end


# ------------------------------------------------------------------------------
# Gate 8-A Crash-Rate Excess Event Study (for HV_60 tail-risk damper)
# ------------------------------------------------------------------------------
def run_gate8a_cr10_study(B: dict, score_mat: np.ndarray, mask: np.ndarray, name: str) -> dict:
    idx = B["idx"]
    both_open = B["infra"]["both_open_dates"]
    dt_to_pos = B["infra"]["dt_to_pos"]
    px_adj, px_open, ma60, ma200, el = (
        B["px_adj_arr"], B["px_open_arr"], B["ma60_arr"], B["ma200_arr"], B["elig_r26"]
    )
    rds = []
    ym_groups = pd.Series(idx, index=idx).groupby([idx.year, idx.month])
    last_ym = (idx[-1].year, idx[-1].month)
    for day_t in (1, 22):
        for (y, m), grp in ym_groups:
            sub = grp[grp.dt.day >= day_t]
            if len(sub) > 0:
                rds.append(sub.iloc[0])
            elif (y, m) < last_ym:
                rds.append(grp.iloc[-1])
    rds = pd.DatetimeIndex(sorted(set(rds)))
    rds = rds[(rds >= pd.Timestamp("2005-01-01")) & (rds <= pd.Timestamp("2026-11-30"))]

    rows = []
    for rd in rds:
        f1 = both_open[both_open > rd]
        if len(f1) == 0:
            continue
        t_in = f1[0]
        f2 = both_open[both_open >= t_in + pd.Timedelta(days=14)]
        if len(f2) == 0:
            continue
        t_out = f2[0]
        tp, ip, op = dt_to_pos[rd], dt_to_pos[t_in], dt_to_pos[t_out]
        vm = (
            el[tp] & (~np.isnan(px_adj[tp])) & (~np.isnan(score_mat[tp]))
            & (~np.isnan(ma60[tp])) & (~np.isnan(ma200[tp]))
            & (px_adj[tp] > ma60[tp]) & (px_adj[tp] > ma200[tp]) & (score_mat[tp] > 0.28)
        )
        vi = np.where(vm)[0]
        if len(vi) == 0:
            continue
        t20 = vi[np.argsort(-score_mat[tp, vi])][:20]
        for ci in t20:
            pin, pout = float(px_open[ip, ci]), float(px_open[op, ci])
            if np.isnan(pin) or np.isnan(pout) or pin <= 0 or pout <= 0:
                continue
            ret = (pout / pin) - 1.0
            rows.append((rd.year, str(rd)[:10], ret, 1.0 if ret <= -0.10 else 0.0, bool(mask[tp, ci])))
    df = pd.DataFrame(rows, columns=["yr", "rd", "ret", "cr10", "hit"])

    def _st(sub: pd.DataFrame) -> dict:
        if len(sub) == 0:
            return dict(n=0, np=0, base_cr10=0.0, hit_cr10=0.0, ex_cr10=0.0, t_cr10=0.0, dret=0.0)
        h = sub[sub["hit"]]
        n_h = len(h)
        n_p = int(h["rd"].nunique())
        b_cr = float(sub["cr10"].mean() * 100.0)
        if n_h == 0 or n_p < 5:
            return dict(n=n_h, np=n_p, base_cr10=round(b_cr, 2), hit_cr10=0.0, ex_cr10=0.0, t_cr10=0.0, dret=0.0)
        pm_cr = sub.groupby("rd")["cr10"].mean()
        hm_cr = h.groupby("rd")["cr10"].mean()
        diff_cr = (hm_cr - pm_cr.reindex(hm_cr.index)).dropna()
        t_cr = float(diff_cr.mean() / (diff_cr.std(ddof=1) / np.sqrt(len(diff_cr)) + 1e-12))

        pm_r = sub.groupby("rd")["ret"].mean()
        hm_r = h.groupby("rd")["ret"].mean()
        dret = float((hm_r - pm_r.reindex(hm_r.index)).dropna().mean() * 100.0)
        h_cr = float(h["cr10"].mean() * 100.0)
        return dict(
            n=n_h, np=n_p,
            base_cr10=round(b_cr, 2), hit_cr10=round(h_cr, 2),
            ex_cr10=round(h_cr - b_cr, 2), t_cr10=round(t_cr, 2),
            dret=round(dret, 2),
        )

    s_all = _st(df)
    s_g1 = _st(df[df["yr"] <= 2015])
    s_g2e = _st(df[(df["yr"] >= 2016) & (df["yr"] <= 2025)])
    ok = (
        s_all["ex_cr10"] >= 5.0 and s_all["t_cr10"] >= 2.0
        and s_g1["hit_cr10"] >= 1.8 * max(s_g1["base_cr10"], 1e-6) and s_g1["t_cr10"] >= 2.0
        and s_g2e["hit_cr10"] >= 1.8 * max(s_g2e["base_cr10"], 1e-6) and s_g2e["t_cr10"] >= 2.0
    )
    return dict(name=name, all=s_all, g1=s_g1, g2_ex26=s_g2e, passed=bool(ok))


def episode_dds(eq_s: pd.Series) -> dict:
    pk = eq_s.cummax()
    dd = (eq_s / pk - 1.0) * 100.0
    return {
        "2006": round(float(dd.loc["2006"].min()), 2),
        "2010": round(float(dd.loc["2010"].min()), 2),
        "2011_12": round(float(dd.loc["2011":"2012"].min()), 2),
        "2020_H1": round(float(dd.loc["2020-01":"2020-06"].min()), 2),
        "2021_H2": round(float(dd.loc["2021-07":"2021-12"].min()), 2),
        "2026": round(float(dd.loc["2026"].min()), 2),
    }


def _top_dd_eps(eq_s: pd.Series, k: int = 5):
    s = eq_s.dropna()
    pk = s.cummax()
    dd = s / pk - 1.0
    eps = []
    used = pd.Series(False, index=s.index)
    for _ in range(k):
        masked = dd.mask(used, 0.0)
        tr_dt = masked.idxmin()
        val = float(masked.loc[tr_dt] * 100.0)
        if val >= -1.0:
            break
        pk_dt = s.loc[:tr_dt].idxmax()
        eps.append({"peak": str(pk_dt)[:10], "trough": str(tr_dt)[:10], "dd_pct": round(val, 2)})
        after = s.loc[tr_dt:]
        rec = after[after >= float(s.loc[pk_dt])]
        end_dt = rec.index[0] if len(rec) > 0 else min(tr_dt + pd.Timedelta(days=60), s.index[-1])
        used.loc[pk_dt:end_dt] = True
    return eps


def main():
    t_start = time.time()
    os.makedirs(OUT_DIR, exist_ok=True)
    print("=" * 125)
    print("🏛️  G12-PIT Sovereign R29 Gen-2 9-Gate Torture Audit Suite (Strictly Read-Only)")
    print("=" * 125)

    B = vr28.build_r28_env()
    spy = B["infra"]["spy_adj"]
    env = B["env"]
    cols = B["cols"]
    stk_adj = env["stk_adj"][cols]
    px_ret = stk_adj.pct_change().fillna(0.0)
    vol_60d_arr = (px_ret.rolling(60, min_periods=20).std() * np.sqrt(252.0)).fillna(0.30).values.astype(np.float32)

    sc0, sec0, el0 = B["score_r26"], B["sec_r26"], B["elig_r26"]
    m_vf = (B["vf_z60"] >= 0.35) & (B["io20_arr"] <= 0.015)
    sc_r28 = np.where(m_vf, sc0 * 0.85, sc0).astype(np.float32)

    # Bit-exact parity assertion vs vr28.run_r28_sim
    eq_chk_ref, _, _, _, _ = vr28.run_r28_sim(B, sc_r28, sec0, el0, fix_pftd=True, use_churn=False)
    eq_chk_r29, _, _, _, _ = run_r29_sim(B, sc_r28, sec0, el0, fix_pftd=True, use_churn=False)
    parity_diff = float(np.max(np.abs(eq_chk_ref.values - eq_chk_r29.values)))
    print(f"✅ Bit-identity parity check vs vr28.run_r28_sim: max_abs_diff = {parity_diff:.12f}")
    assert parity_diff == 0.0, f"Bit-identity failed: {parity_diff}"

    # Locked R29 Parameters (Score-Orthogonalized EXV_DAMP + Flagship nb20_cap=0.60)
    EXV_BETA, EXV_THR, EXV_POW = 0.50, 0.40, 0.45
    NB_THR, NB_CAP, NB_CAP_ALT = 2, 0.60, 0.70
    ENDO_THR, ENDO_WIN, ENDO_CAP = -0.13, 63, 0.60
    ex_vol_arr = (vol_60d_arr / (1.0 + EXV_BETA * np.clip(sc_r28, 0.0, 2.5))).astype(np.float32)
    sc_exv, m_exv, exv_mult = make_sc_exv(sc_r28, vol_60d_arr, EXV_BETA, EXV_THR, EXV_POW)

    # Core Baseline & R29 Runs
    eq_r26, cw_r26, _, _, _ = vr28.run_r28_sim(B, sc0, sec0, el0, fix_pftd=False, use_churn=True)
    eq_r26_2x, _, _, _, _ = vr28.run_r28_sim(B, sc0, sec0, el0, fix_pftd=False, use_churn=True, cost_mult=2.0)

    eq_r28 = eq_chk_ref
    _, cw_r28, _, recs_r28, _ = vr28.run_r28_sim(B, sc_r28, sec0, el0, fix_pftd=True, use_churn=False, collect_records=True)
    eq_r28_2x, _, _, _, _ = vr28.run_r28_sim(B, sc_r28, sec0, el0, fix_pftd=True, use_churn=False, cost_mult=2.0)

    # R29-Pure-Alpha (GRP_CAP_2 + EXV_DAMP)
    eq_r29a, cw_r29a, cnt_r29a, recs_r29a, _ = run_r29_sim(
        B, sc_exv, sec0, el0, fix_pftd=True, use_churn=False,
        max_per_grp=2, track_vf_mask=m_exv, collect_records=True,
    )
    eq_r29a_2x, _, _, _, _ = run_r29_sim(
        B, sc_exv, sec0, el0, fix_pftd=True, use_churn=False,
        max_per_grp=2, cost_mult=2.0,
    )

    # Flagship R29-Sovereign (GRP_CAP_2 + EXV_DAMP + NB20_CALIB(0.60) + ENDO_DD_13)
    eq_r29s, cw_r29s, cnt_r29s, recs_r29s, contrib_r29s = run_r29_sim(
        B, sc_exv, sec0, el0, fix_pftd=True, use_churn=False,
        max_per_grp=2, nb20_thr=NB_THR, nb20_cap=NB_CAP,
        endo_dd_thr=ENDO_THR, endo_dd_win=ENDO_WIN, endo_dd_cap=ENDO_CAP,
        track_vf_mask=m_exv, collect_records=True, collect_contrib=True,
    )
    eq_r29s_2x, cw_r29s_2x, _, _, _ = run_r29_sim(
        B, sc_exv, sec0, el0, fix_pftd=True, use_churn=False,
        max_per_grp=2, nb20_thr=NB_THR, nb20_cap=NB_CAP,
        endo_dd_thr=ENDO_THR, endo_dd_win=ENDO_WIN, endo_dd_cap=ENDO_CAP,
        cost_mult=2.0,
    )

    # Co-Variant R29-Sovereign-NB70 (nb20_cap=0.70)
    eq_r29w, cw_r29w, cnt_r29w, recs_r29w, _ = run_r29_sim(
        B, sc_exv, sec0, el0, fix_pftd=True, use_churn=False,
        max_per_grp=2, nb20_thr=NB_THR, nb20_cap=NB_CAP_ALT,
        endo_dd_thr=ENDO_THR, endo_dd_win=ENDO_WIN, endo_dd_cap=ENDO_CAP,
        track_vf_mask=m_exv, collect_records=True,
    )
    eq_r29w_2x, _, _, _, _ = run_r29_sim(
        B, sc_exv, sec0, el0, fix_pftd=True, use_churn=False,
        max_per_grp=2, nb20_thr=NB_THR, nb20_cap=NB_CAP_ALT,
        endo_dd_thr=ENDO_THR, endo_dd_win=ENDO_WIN, endo_dd_cap=ENDO_CAP,
        cost_mult=2.0,
    )

    cidx = eq_r29s.index
    eq_v24, eq_v24_2x, eq_cta_exrf, eq_cta_exrf_2x, v24_cache_end = load_v24_and_cta_shared(B, cidx)
    from benchmark_complementary_pit_strategies import combine_barbell_sleeves

    r_v24 = eq_v24.pct_change().fillna(0.0)
    r_v24_2x = eq_v24_2x.pct_change().fillna(0.0)
    r_cta = eq_cta_exrf.pct_change().fillna(0.0)
    r_cta_2x = eq_cta_exrf_2x.pct_change().fillna(0.0)
    r_5050 = 0.50 * r_v24 + 0.50 * r_cta
    r_5050_2x = 0.50 * r_v24_2x + 0.50 * r_cta_2x

    # Combined Zero-Leverage (<= 1.0x) Pairings atop R29-Sovereign
    eq_dyn_v24_t1, mg_dv1 = vr28.sim_dc(eq_r29s, cw_r29s, r_v24, lag=1, sw_bps=0.0005)
    eq_dyn_v24_t2, mg_dv2 = vr28.sim_dc(eq_r29s, cw_r29s, r_v24, lag=2, sw_bps=0.0005)
    eq_dyn_v24_2x, _ = vr28.sim_dc(eq_r29s_2x, cw_r29s_2x, r_v24_2x, lag=1, sw_bps=0.0010)

    eq_tri_t1, mg_tr1 = vr28.sim_dc(eq_r29s, cw_r29s, r_5050, lag=1, sw_bps=0.0005)
    eq_tri_t2, mg_tr2 = vr28.sim_dc(eq_r29s, cw_r29s, r_5050, lag=2, sw_bps=0.0005)
    eq_tri_2x, _ = vr28.sim_dc(eq_r29s_2x, cw_r29s_2x, r_5050_2x, lag=1, sw_bps=0.0010)

    eq_bb50_sa_r28 = combine_barbell_sleeves(eq_r28, eq_v24, w_a=0.50, mode="semi_annual", tx_bps=0.0010)
    eq_bb50_sa_r29 = combine_barbell_sleeves(eq_r29s, eq_v24, w_a=0.50, mode="semi_annual", tx_bps=0.0010)
    eq_bb50_q_r29 = combine_barbell_sleeves(eq_r29s, eq_v24, w_a=0.50, mode="quarterly", tx_bps=0.0010)

    m_r26, m_r26_2x = vr28.calc_ext(eq_r26, spy), vr28.calc_ext(eq_r26_2x, spy)
    m_r28, m_r28_2x = vr28.calc_ext(eq_r28, spy), vr28.calc_ext(eq_r28_2x, spy)
    m_r29a, m_r29a_2x = vr28.calc_ext(eq_r29a, spy), vr28.calc_ext(eq_r29a_2x, spy)
    m_r29s, m_r29s_2x = vr28.calc_ext(eq_r29s, spy), vr28.calc_ext(eq_r29s_2x, spy)
    m_r29w, m_r29w_2x = vr28.calc_ext(eq_r29w, spy), vr28.calc_ext(eq_r29w_2x, spy)
    m_v24 = vr28.calc_ext(eq_v24, spy)
    m_cta = vr28.calc_ext(eq_cta_exrf, spy)
    m_dv1, m_dv2, m_dv2x = vr28.calc_ext(eq_dyn_v24_t1, spy), vr28.calc_ext(eq_dyn_v24_t2, spy), vr28.calc_ext(eq_dyn_v24_2x, spy)
    m_tr1, m_tr2, m_tr2x = vr28.calc_ext(eq_tri_t1, spy), vr28.calc_ext(eq_tri_t2, spy), vr28.calc_ext(eq_tri_2x, spy)
    m_bb50_sa_r28 = vr28.calc_ext(eq_bb50_sa_r28, spy)
    m_bb50_sa_r29 = vr28.calc_ext(eq_bb50_sa_r29, spy)
    m_bb50_q_r29 = vr28.calc_ext(eq_bb50_q_r29, spy)

    audit: dict = {
        "db_max_date": str(cidx[-1])[:10],
        "v24_cache_end": v24_cache_end,
        "parity_diff_vs_r28": parity_diff,
        "params": {
            "max_per_grp": 2,
            "exv_beta": EXV_BETA, "exv_thr": EXV_THR, "exv_pow": EXV_POW,
            "nb20_thr": NB_THR, "nb20_cap_flagship": NB_CAP, "nb20_cap_nb70": NB_CAP_ALT,
            "endo_dd_thr": ENDO_THR, "endo_dd_win": ENDO_WIN, "endo_dd_cap": ENDO_CAP,
        },
        "gates": {},
    }

    # ==========================================================================
    # GATE 0: Hard Target & Standalone + Combined Dominance
    # ==========================================================================
    print("\n" + "=" * 120)
    print("🎯 [GATE 0] Standalone CASH0 Dominance vs Live R28-Pure-Alpha & Combined <=1.0x V24_SeqCat / CTA Arsenal")
    print("=" * 120)
    print(vr28.fmt_line("R26-CASH0 (Historical Base)", m_r26, m_r26_2x))
    print(vr28.fmt_line("R28-Pure-Alpha (LIVE Base)", m_r28, m_r28_2x))
    print(vr28.fmt_line("R29-Pure-Alpha (GRP2+EXV)", m_r29a, m_r29a_2x))
    print(vr28.fmt_line("R29-Sovereign (Flagship nb=0.60)", m_r29s, m_r29s_2x))
    print(vr28.fmt_line("R29-Sovereign-NB70 (nb=0.70)", m_r29w, m_r29w_2x))
    print(vr28.fmt_line("Sibling: Live V24_SeqCat (CASH0)", m_v24))
    print(vr28.fmt_line("Sibling: CTA V7.0 (exRF)", m_cta))
    print(vr28.fmt_line("50/50 SA Barbell: R28+V24", m_bb50_sa_r28))
    print(vr28.fmt_line("50/50 SA Barbell: R29+V24", m_bb50_sa_r29))
    print(vr28.fmt_line("50/50 Q  Barbell: R29+V24", m_bb50_q_r29))
    print(vr28.fmt_line("DynCash(t-1): R29 -> V24", m_dv1, m_dv2x))
    print(vr28.fmt_line("DynCash(t-2): R29 -> V24", m_dv2))
    print(vr28.fmt_line("TriPillar(t-1): R29->50V24/50CTA", m_tr1, m_tr2x))
    print(vr28.fmt_line("TriPillar(t-2): R29->50V24/50CTA", m_tr2))

    r28f = m_r28["full_05_26"]
    r29f = m_r29s["full_05_26"]
    g0_checks = {
        "r26_parity": abs(m_r26["full_05_26"]["cagr"] - 41.22) <= 0.05,
        "r28_parity": abs(r28f["cagr"] - 43.35) <= 0.03,
        "max_gross_le_1": max(mg_dv1, mg_dv2, mg_tr1, mg_tr2) <= 1.000001,
        "cagr_gt_r28": r29f["cagr"] > r28f["cagr"],
        "ex26_gt_r28": m_r29s["ex26_05_25"]["cagr"] > m_r28["ex26_05_25"]["cagr"],
        "harsh2x_gt_r28": m_r29s_2x["full_05_26"]["cagr"] > m_r28_2x["full_05_26"]["cagr"],
        "mmdd_beat_r28_and_20": (r29f["m_mdd"] > r28f["m_mdd"]) and (r29f["m_mdd"] >= -20.00),
        "dmdd_beat_r28_and_245": (r29f["d_mdd"] > r28f["d_mdd"]) and (r29f["d_mdd"] >= -24.50),
        "sharpe_gt_r28": r29f["sharpe"] > r28f["sharpe"],
        "sortino_gt_r28": r29f["sortino"] > r28f["sortino"],
        "calmar_gt_r28": r29f["calmar"] > r28f["calmar"],
        "win_yrs_ge_r28": r29f["win_yrs_n"] >= r28f["win_yrs_n"],
    }
    g0_pass = all(g0_checks.values())
    print(f"  => GATE 0: {'PASS' if g0_pass else 'FAIL'} | checks={g0_checks} | max_gross={max(mg_dv1, mg_tr1):.6f}")
    audit["gates"]["Gate0"] = {
        "passed": g0_pass, "checks": g0_checks,
        "r26": m_r26, "r26_2x": m_r26_2x,
        "r28": m_r28, "r28_2x": m_r28_2x,
        "r29_alpha": m_r29a, "r29_alpha_2x": m_r29a_2x,
        "r29_sov": m_r29s, "r29_sov_2x": m_r29s_2x,
        "r29_nb70": m_r29w, "r29_nb70_2x": m_r29w_2x,
        "v24": m_v24, "cta_exrf": m_cta,
        "bb50_sa_r28": m_bb50_sa_r28, "bb50_sa_r29": m_bb50_sa_r29, "bb50_q_r29": m_bb50_q_r29,
        "dyn_v24_t1": m_dv1, "dyn_v24_t2": m_dv2, "dyn_v24_2x": m_dv2x,
        "tri_t1": m_tr1, "tri_t2": m_tr2, "tri_2x": m_tr2x,
        "avg_cash_pct_r28": round(float(cw_r28.mean() * 100.0), 2),
        "avg_cash_pct_r29a": round(float(cw_r29a.mean() * 100.0), 2),
        "avg_cash_pct_r29s": round(float(cw_r29s.mean() * 100.0), 2),
        "avg_cash_pct_r29nb70": round(float(cw_r29w.mean() * 100.0), 2),
        "episode_dds": {
            "r28": episode_dds(eq_r28),
            "r29_sov": episode_dds(eq_r29s),
            "r29_nb70": episode_dds(eq_r29w),
        },
        "top_dd_episodes": {
            "r28": _top_dd_eps(eq_r28),
            "r29_sov": _top_dd_eps(eq_r29s),
            "r29_nb70": _top_dd_eps(eq_r29w),
            "tri_t1": _top_dd_eps(eq_tri_t1),
        },
    }

    # ==========================================================================
    # GATE 8: 3-Layer Naked Verification (8-A, 8-B, 8-C)
    # ==========================================================================
    print("\n" + "=" * 120)
    print("🔬 [GATE 8] Naked 3-Layer Verification (8-A Event Study / 8-B Base II & III / 8-C K_cond<=3 & N_rebal>=30)")
    print("=" * 120)
    g8a_vf = vr28.run_gate8a_event_study(B, m_vf, "VF_DN_K2")
    g8a_exv_dret = vr28.run_gate8a_event_study(dict(B, score_r26=sc_r28), m_exv, "EXV_DAMP_DRET")
    g8a_exv_cr10 = run_gate8a_cr10_study(B, sc_r28, m_exv, "EXV_DAMP_CR10")
    print(f"  [8-A] VF_DN_K2 ({g8a_vf['periods_scanned']}p): N={g8a_vf['all']['n']} ({g8a_vf['all']['np']}p), dRet={g8a_vf['all']['dret']:+.2f}%, t_cl={g8a_vf['all']['t']:+.2f}, G1={g8a_vf['g1']['dret']:+.2f}%, G2e={g8a_vf['g2_ex26']['dret']:+.2f}% => {'PASS' if g8a_vf['passed'] else 'FAIL'}")
    print(f"  [8-A] EXV_DAMP_DRET ({g8a_exv_dret['periods_scanned']}p): N={g8a_exv_dret['all']['n']} ({g8a_exv_dret['all']['np']}p), dRet={g8a_exv_dret['all']['dret']:+.2f}%, t_cl={g8a_exv_dret['all']['t']:+.2f}, G1={g8a_exv_dret['g1']['dret']:+.2f}%, G2e={g8a_exv_dret['g2_ex26']['dret']:+.2f}% => {'PASS' if g8a_exv_dret['passed'] else 'FAIL'}")
    print(f"  [8-A] EXV_DAMP_CR10: N={g8a_exv_cr10['all']['n']} ({g8a_exv_cr10['all']['np']}p), CR10={g8a_exv_cr10['all']['hit_cr10']:.2f}% vs base {g8a_exv_cr10['all']['base_cr10']:.2f}% (ex={g8a_exv_cr10['all']['ex_cr10']:+.2f}%, t_cr={g8a_exv_cr10['all']['t_cr10']:+.2f}) | G1 ex={g8a_exv_cr10['g1']['ex_cr10']:+.2f}% G2e ex={g8a_exv_cr10['g2_ex26']['ex_cr10']:+.2f}% => {'PASS' if g8a_exv_cr10['passed'] else 'FAIL'}")

    # Forward 21-day realized annualized vol telemetry for ENDO_DD_13 & NB20_CALIB (logged only)
    r_a_d = eq_r29a.pct_change().fillna(0.0)
    dd63_a = (eq_r29a / eq_r29a.rolling(63, min_periods=20).max() - 1.0).shift(1).fillna(0.0)
    fwd21_vol = r_a_d.rolling(21).std().shift(-21) * np.sqrt(252.0) * 100.0
    endo_v_on = float(fwd21_vol[dd63_a <= ENDO_THR].mean())
    endo_v_off = float(fwd21_vol[dd63_a > ENDO_THR].mean())

    # NB20 forward 21d vol telemetry
    data4 = B["data4"]
    qqq_p = data4["px_adj"]["QQQ"]
    qqq_m20 = qqq_p.rolling(20, min_periods=5).mean()
    nb20_hit_s = pd.Series(False, index=cidx)
    px_adj_arr, ma20_arr, ma60_arr, ma200_arr = B["px_adj_arr"], B["ma20_arr"], B["ma60_arr"], B["ma200_arr"]
    dt_to_pos = B["infra"]["dt_to_pos"]
    for dt_c in cidx:
        tp = dt_to_pos[dt_c]
        if float(qqq_p.iloc[tp]) >= float(qqq_m20.iloc[tp]):
            continue
        vm = el0[tp] & (~np.isnan(px_adj_arr[tp])) & (~np.isnan(sc_exv[tp])) & (~np.isnan(ma60_arr[tp])) & (~np.isnan(ma200_arr[tp])) & (px_adj_arr[tp] > ma60_arr[tp]) & (px_adj_arr[tp] > ma200_arr[tp]) & (sc_exv[tp] > 0.28)
        vi = np.where(vm)[0]
        if len(vi) == 0:
            continue
        t5 = vi[np.argsort(-sc_exv[tp, vi])][:5]
        if int(np.sum(px_adj_arr[tp, t5] < ma20_arr[tp, t5])) >= NB_THR:
            nb20_hit_s.loc[dt_c] = True
    nb20_hit_lag = nb20_hit_s.shift(1, fill_value=False).astype(bool)
    nb_v_on = float(fwd21_vol[nb20_hit_lag].mean())
    nb_v_off = float(fwd21_vol[~nb20_hit_lag].mean())
    print(f"  [8-A telemetry] ENDO_DD_13 fwd21 annVol: on={endo_v_on:.1f}% vs off={endo_v_off:.1f}% | NB20_CALIB fwd21 annVol: on={nb_v_on:.1f}% vs off={nb_v_off:.1f}%")

    # 8-B Base II & Base III
    b2_r26 = vr28.calc_ext(run_r29_sim(B, sc0, sec0, el0, naked_mode="base2_unsh")[0], spy)["full_05_26"]
    b2_r28 = vr28.calc_ext(run_r29_sim(B, sc_r28, sec0, el0, naked_mode="base2_unsh")[0], spy)["full_05_26"]
    b2_exv = vr28.calc_ext(run_r29_sim(B, sc_exv, sec0, el0, naked_mode="base2_unsh")[0], spy)["full_05_26"]
    b3_r26 = vr28.calc_ext(run_r29_sim(B, sc0, sec0, el0, naked_mode="base3_breadth")[0], spy)["full_05_26"]
    b3_r28 = vr28.calc_ext(run_r29_sim(B, sc_r28, sec0, el0, naked_mode="base3_breadth")[0], spy)["full_05_26"]
    b3_exv = vr28.calc_ext(run_r29_sim(B, sc_exv, sec0, el0, naked_mode="base3_breadth")[0], spy)["full_05_26"]
    print(f"  [8-B Base II  Unsh   ] R26={b2_r26['cagr']:.2f}% | R28={b2_r28['cagr']:.2f}% (mMDD={b2_r28['m_mdd']:.2f}%, Shp={b2_r28['sharpe']:.2f}, Cal={b2_r28['calmar']:.2f}) -> +EXV={b2_exv['cagr']:.2f}% (mMDD={b2_exv['m_mdd']:.2f}%, Shp={b2_exv['sharpe']:.2f}, Cal={b2_exv['calmar']:.2f})")
    print(f"  [8-B Base III Breadth] R26={b3_r26['cagr']:.2f}% | R28={b3_r28['cagr']:.2f}% (mMDD={b3_r28['m_mdd']:.2f}%, Shp={b3_r28['sharpe']:.2f}, Cal={b3_r28['calmar']:.2f}) -> +EXV={b3_exv['cagr']:.2f}% (mMDD={b3_exv['m_mdd']:.2f}%, Shp={b3_exv['sharpe']:.2f}, Cal={b3_exv['calmar']:.2f})")

    # 8-C K_cond <= 3 & N_rebal >= 30
    n_grp = cnt_r29s["grp_cap_rebal"]
    n_exv_t5 = cnt_r29a["vf_top5_rebal"]
    n_nb = cnt_r29s["nb20_rebal"]
    n_en = cnt_r29s["endo_rebal"]
    g8c_pass = (n_grp >= 30 and n_exv_t5 >= 30 and n_nb >= 30 and n_en >= 30)
    print(f"  [8-C] K_cond: GRP=1, EXV=1, NB20=2, ENDO=1 (all <=3) | N_rebal: grp={n_grp}, exv_top5={n_exv_t5}, nb20={n_nb}, endo={n_en} (all >=30)")

    g8b_pass = (
        b2_exv["cagr"] > b2_r26["cagr"] and b3_exv["cagr"] > b3_r26["cagr"]
        and b2_exv["cagr"] > b2_r28["cagr"] and b3_exv["cagr"] > b3_r28["cagr"]
    )
    g8_pass = g8a_vf["passed"] and g8a_exv_dret["passed"] and g8a_exv_cr10["passed"] and g8b_pass and g8c_pass
    print(f"  => GATE 8: {'PASS' if g8_pass else 'FAIL'}")
    audit["gates"]["Gate8"] = {
        "passed": g8_pass, "g8a_vf": g8a_vf, "g8a_exv_dret": g8a_exv_dret, "g8a_exv_cr10": g8a_exv_cr10,
        "endo_fwd21_vol": {"on": round(endo_v_on, 2), "off": round(endo_v_off, 2)},
        "nb20_fwd21_vol": {"on": round(nb_v_on, 2), "off": round(nb_v_off, 2)},
        "base2": {"r26": b2_r26, "r28": b2_r28, "exv": b2_exv},
        "base3": {"r26": b3_r26, "r28": b3_r28, "exv": b3_exv},
        "counts": {"grp_cap_rebal": n_grp, "exv_top5_rebal": n_exv_t5, "nb20_rebal": n_nb, "endo_rebal": n_en},
    }

    # ==========================================================================
    # GATE 1: Orthogonality
    # ==========================================================================
    print("\n" + "=" * 120)
    print("📐 [GATE 1] Orthogonality (Feature Mults & Cross-Engine Return Correlations)")
    print("=" * 120)
    el_m = el0 & np.isfinite(sc0) & np.isfinite(sc_r28) & np.isfinite(B["vf_z60"]) & np.isfinite(vol_60d_arr)
    tail_m_vf = el_m & (sc0 > 0.28)
    tail_m_exv = el_m & (sc_r28 > 0.28)
    exv_mult_64 = exv_mult.astype(np.float64)

    rho_vf_all = float(np.corrcoef(sc0[el_m].astype(np.float64), m_vf[el_m].astype(np.float64))[0, 1])
    rho_vf_tail = float(np.corrcoef(sc0[tail_m_vf].astype(np.float64), m_vf[tail_m_vf].astype(np.float64))[0, 1])
    rho_exv_all = float(np.corrcoef(sc_r28[el_m].astype(np.float64), exv_mult_64[el_m])[0, 1])
    rho_exv_tail = float(np.corrcoef(sc_r28[tail_m_exv].astype(np.float64), exv_mult_64[tail_m_exv])[0, 1])

    rdf = pd.DataFrame({
        "R29_Sov": eq_r29s.pct_change().fillna(0.0),
        "V24_SeqCat": r_v24.reindex(cidx).fillna(0.0),
        "CTA_V7": r_cta.reindex(cidx).fillna(0.0),
        "SPY": spy.reindex(cidx).ffill().pct_change().fillna(0.0),
    })
    cmat = rdf.corr()
    rho_r29_v24 = float(cmat.loc["R29_Sov", "V24_SeqCat"])
    rho_r29_cta = float(cmat.loc["R29_Sov", "CTA_V7"])
    rho_v24_cta = float(cmat.loc["V24_SeqCat", "CTA_V7"])
    print(f"  VF_DN    vs sc_r26 : ρ_all={rho_vf_all:+.4f}, ρ_tail={rho_vf_tail:+.4f}")
    print(f"  EXV_DAMP vs sc_r28 : ρ_all={rho_exv_all:+.4f}, ρ_tail={rho_exv_tail:+.4f}")
    print(f"  Cross-Engine corr  : ρ(R29,V24)={rho_r29_v24:.3f}, ρ(R29,CTA)={rho_r29_cta:.3f}, ρ(V24,CTA)={rho_v24_cta:.3f}")
    g1_pass = (
        abs(rho_vf_all) < 0.25 and abs(rho_vf_tail) < 0.25
        and abs(rho_exv_all) < 0.25 and abs(rho_exv_tail) < 0.25
        and rho_r29_v24 < 0.35 and rho_r29_cta < 0.15 and rho_v24_cta < 0.15
    )
    print(f"  => GATE 1: {'PASS' if g1_pass else 'FAIL'}")
    audit["gates"]["Gate1"] = {
        "passed": g1_pass,
        "rho_vf_all": round(rho_vf_all, 4), "rho_vf_tail": round(rho_vf_tail, 4),
        "rho_exv_all": round(rho_exv_all, 4), "rho_exv_tail": round(rho_exv_tail, 4),
        "rho_r29_v24": round(rho_r29_v24, 3), "rho_r29_cta": round(rho_r29_cta, 3), "rho_v24_cta": round(rho_v24_cta, 3),
    }

    # ==========================================================================
    # GATE 2: Cumulative Ablation, LOO & 3x Inverted Falsification Controls
    # ==========================================================================
    print("\n" + "=" * 120)
    print("🧪 [GATE 2] Cumulative Ablation, Leave-One-Out & 3x Inverted Falsification Controls")
    print("=" * 120)
    eq_ab_g, _, _, _, _ = run_r29_sim(B, sc_r28, sec0, el0, fix_pftd=True, use_churn=False, max_per_grp=2)
    eq_ab_ghn, _, _, _, _ = run_r29_sim(B, sc_exv, sec0, el0, fix_pftd=True, use_churn=False, max_per_grp=2, nb20_thr=NB_THR, nb20_cap=NB_CAP)

    eq_loo_grp, _, _, _, _ = run_r29_sim(B, sc_exv, sec0, el0, fix_pftd=True, use_churn=False, max_per_grp=99, nb20_thr=NB_THR, nb20_cap=NB_CAP, endo_dd_thr=ENDO_THR, endo_dd_win=ENDO_WIN, endo_dd_cap=ENDO_CAP)
    eq_loo_exv, _, _, _, _ = run_r29_sim(B, sc_r28, sec0, el0, fix_pftd=True, use_churn=False, max_per_grp=2, nb20_thr=NB_THR, nb20_cap=NB_CAP, endo_dd_thr=ENDO_THR, endo_dd_win=ENDO_WIN, endo_dd_cap=ENDO_CAP)
    eq_loo_nb, _, _, _, _ = run_r29_sim(B, sc_exv, sec0, el0, fix_pftd=True, use_churn=False, max_per_grp=2, nb20_thr=4, nb20_cap=0.45, endo_dd_thr=ENDO_THR, endo_dd_win=ENDO_WIN, endo_dd_cap=ENDO_CAP)
    eq_loo_en = eq_ab_ghn

    sc_exv_inv = (sc_r28 * np.maximum(1.0, (ex_vol_arr / EXV_THR) ** EXV_POW)).astype(np.float32)
    eq_inv_exv, _, _, _, _ = run_r29_sim(B, sc_exv_inv, sec0, el0, fix_pftd=True, use_churn=False, max_per_grp=2, nb20_thr=NB_THR, nb20_cap=NB_CAP, endo_dd_thr=ENDO_THR, endo_dd_win=ENDO_WIN, endo_dd_cap=ENDO_CAP)
    eq_inv_nb, _, _, _, _ = run_r29_sim(B, sc_exv, sec0, el0, fix_pftd=True, use_churn=False, max_per_grp=2, nb20_thr=NB_THR, nb20_cap=NB_CAP, nb20_invert=True, endo_dd_thr=ENDO_THR, endo_dd_win=ENDO_WIN, endo_dd_cap=ENDO_CAP)
    eq_inv_en, _, _, _, _ = run_r29_sim(B, sc_exv, sec0, el0, fix_pftd=True, use_churn=False, max_per_grp=2, nb20_thr=NB_THR, nb20_cap=NB_CAP, endo_dd_thr=ENDO_THR, endo_dd_win=ENDO_WIN, endo_dd_cap=ENDO_CAP, endo_invert=True)

    ab_rows = [
        ("0. R28-Pure-Alpha (LIVE)", m_r28),
        ("1. +GRP_CAP_2", vr28.calc_ext(eq_ab_g, spy)),
        ("2. +EXV_DAMP [R29-Alpha]", m_r29a),
        ("3. +NB20_CALIB(0.60)", vr28.calc_ext(eq_ab_ghn, spy)),
        ("4. +ENDO_DD_13 [R29-Sovereign]", m_r29s),
        ("LOO -GRP_CAP_2", vr28.calc_ext(eq_loo_grp, spy)),
        ("LOO -EXV_DAMP", vr28.calc_ext(eq_loo_exv, spy)),
        ("LOO -NB20_CALIB", vr28.calc_ext(eq_loo_nb, spy)),
        ("LOO -ENDO_DD_13", vr28.calc_ext(eq_loo_en, spy)),
        ("FALSIFY EXV Inverted (boost exv)", vr28.calc_ext(eq_inv_exv, spy)),
        ("FALSIFY NB20 Inverted (cap bull)", vr28.calc_ext(eq_inv_nb, spy)),
        ("FALSIFY ENDO Inverted (cap high)", vr28.calc_ext(eq_inv_en, spy)),
    ]
    for lbl, mx in ab_rows:
        print(vr28.fmt_line(lbl, mx))

    mf_s = m_r29s["full_05_26"]
    mf_lg = vr28.calc_ext(eq_loo_grp, spy)["full_05_26"]
    mf_lx = vr28.calc_ext(eq_loo_exv, spy)["full_05_26"]
    mf_ln = vr28.calc_ext(eq_loo_nb, spy)["full_05_26"]
    mf_le = vr28.calc_ext(eq_loo_en, spy)["full_05_26"]
    mf_ix = vr28.calc_ext(eq_inv_exv, spy)["full_05_26"]
    mf_in = vr28.calc_ext(eq_inv_nb, spy)["full_05_26"]
    mf_ie = vr28.calc_ext(eq_inv_en, spy)["full_05_26"]

    g2_pass = (
        all(x["calmar"] < mf_s["calmar"] for x in (mf_lg, mf_lx, mf_ln, mf_le))
        and mf_lg["cagr"] < mf_s["cagr"] and mf_lx["cagr"] < mf_s["cagr"]
        and mf_ln["m_mdd"] < mf_s["m_mdd"] and mf_ln["d_mdd"] < mf_s["d_mdd"]
        and mf_le["m_mdd"] < mf_s["m_mdd"] and mf_le["d_mdd"] < mf_s["d_mdd"]
        and all(x["cagr"] < mf_s["cagr"] and x["calmar"] < mf_s["calmar"] for x in (mf_ix, mf_in, mf_ie))
    )
    print(f"  => GATE 2: {'PASS' if g2_pass else 'FAIL'}")
    audit["gates"]["Gate2"] = {"passed": g2_pass, "rows": {k: v["full_05_26"] for k, v in ab_rows}}

    # ==========================================================================
    # GATE 3: 3D ±20% 27-Cell Parameter Plateau + Grid B Routing Split
    # ==========================================================================
    print("\n" + "=" * 120)
    print("🏔️  [GATE 3] 3D ±20% 27-Cell Parameter Plateau (exv_thr × nb20_cap × endo_dd_thr) & Grid B Routing")
    print("=" * 120)
    r26_f = m_r26["full_05_26"]
    r28_f = m_r28["full_05_26"]
    vt_grid = [0.32, 0.40, 0.48]
    nbc_grid = [0.48, 0.60, 0.72]
    eth_grid = [-0.104, -0.130, -0.156]

    sh_beat_r26_r28, tri_beat_all4 = 0, 0
    grid_a = []
    for vt_g in vt_grid:
        sc_g, _, _ = make_sc_exv(sc_r28, vol_60d_arr, EXV_BETA, vt_g, EXV_POW)
        for nbc_g in nbc_grid:
            for eth_g in eth_grid:
                eq_g, cw_g, _, _, _ = run_r29_sim(
                    B, sc_g, sec0, el0, fix_pftd=True, use_churn=False,
                    max_per_grp=2, nb20_thr=NB_THR, nb20_cap=nbc_g,
                    endo_dd_thr=eth_g, endo_dd_win=ENDO_WIN, endo_dd_cap=ENDO_CAP,
                )
                mg = vr28.calc_ext(eq_g, spy)["full_05_26"]
                eq_tg, _ = vr28.sim_dc(eq_g, cw_g, r_5050, lag=1, sw_bps=0.0005)
                mt = vr28.calc_ext(eq_tg, spy)["full_05_26"]
                if (
                    mg["cagr"] > r26_f["cagr"] and mg["m_mdd"] > r26_f["m_mdd"] and mg["d_mdd"] > r26_f["d_mdd"] and mg["calmar"] > r26_f["calmar"]
                    and mg["m_mdd"] > r28_f["m_mdd"] and mg["d_mdd"] > r28_f["d_mdd"] and mg["calmar"] > r28_f["calmar"]
                ):
                    sh_beat_r26_r28 += 1
                if (
                    mt["cagr"] > r26_f["cagr"] and mt["m_mdd"] > r26_f["m_mdd"] and mt["d_mdd"] > r26_f["d_mdd"] and mt["calmar"] > r26_f["calmar"]
                    and mt["cagr"] > r28_f["cagr"] and mt["m_mdd"] > r28_f["m_mdd"] and mt["d_mdd"] > r28_f["d_mdd"] and mt["calmar"] > r28_f["calmar"]
                ):
                    tri_beat_all4 += 1
                grid_a.append({
                    "exv_thr": vt_g, "nb_cap": nbc_g, "endo_thr": eth_g,
                    "s_cagr": mg["cagr"], "s_mmdd": mg["m_mdd"], "s_dmdd": mg["d_mdd"], "s_cal": mg["calmar"],
                    "t_cagr": mt["cagr"], "t_mmdd": mt["m_mdd"], "t_dmdd": mt["d_mdd"], "t_cal": mt["calmar"],
                })

    sc_vals = [x["s_cagr"] for x in grid_a]
    sm_vals = [x["s_mmdd"] for x in grid_a]
    sd_vals = [x["s_dmdd"] for x in grid_a]
    tc_vals = [x["t_cagr"] for x in grid_a]
    print(f"  Grid A (27 cells): Standalone CASH0 beat R26&R28 (mMDD+dMDD+Cal)={sh_beat_r26_r28}/27 | TriPillar V24+CTA beat R26&R28 (ALL 4)={tri_beat_all4}/27")
    print(f"  Grid A Standalone ranges: CAGR [{min(sc_vals):.2f}%, {max(sc_vals):.2f}%] | mMDD [{min(sm_vals):.2f}%, {max(sm_vals):.2f}%] | dMDD [{min(sd_vals):.2f}%, {max(sd_vals):.2f}%]")
    print(f"  Grid A TriPillar ranges : CAGR [{min(tc_vals):.2f}%, {max(tc_vals):.2f}%]")

    grid_b = []
    gb_pass = 0
    for wv, wc in [(1.0, 0.0), (0.7, 0.3), (0.6, 0.4), (0.5, 0.5), (0.4, 0.6), (0.3, 0.7)]:
        rs = wv * r_v24 + wc * r_cta
        for lag in (1, 2):
            eq_b, _ = vr28.sim_dc(eq_r29s, cw_r29s, rs, lag=lag, sw_bps=0.0005)
            mb = vr28.calc_ext(eq_b, spy)
            mbf, mbe = mb["full_05_26"], mb["ex26_05_25"]
            ok_b = (
                mbf["cagr"] > r28_f["cagr"] and mbe["cagr"] > m_r28["ex26_05_25"]["cagr"]
                and mbf["m_mdd"] > r28_f["m_mdd"] and mbf["d_mdd"] > r28_f["d_mdd"]
                and mbf["calmar"] > r28_f["calmar"]
            )
            if ok_b:
                gb_pass += 1
            grid_b.append({"w_v24": wv, "w_cta": wc, "lag": lag, "cagr": mbf["cagr"], "ex26": mbe["cagr"], "m_mdd": mbf["m_mdd"], "d_mdd": mbf["d_mdd"], "calmar": mbf["calmar"], "ok": ok_b})
            print(f"  Grid B {int(wv*100):3d}V24/{int(wc*100):2d}CTA (t-{lag}): CAGR={mbf['cagr']:5.2f}% Ex26={mbe['cagr']:5.2f}% mMDD={mbf['m_mdd']:6.2f}% dMDD={mbf['d_mdd']:6.2f}% Cal={mbf['calmar']:.2f} {'OK' if ok_b else 'MISS'}")

    g3_pass = (sh_beat_r26_r28 == 27 and tri_beat_all4 == 27 and gb_pass == 12)
    print(f"  => GATE 3: {'PASS' if g3_pass else 'FAIL'} (GridA S={sh_beat_r26_r28}/27, T={tri_beat_all4}/27 | GridB={gb_pass}/12)")
    audit["gates"]["Gate3"] = {
        "passed": g3_pass, "sh_beat_r26_r28": sh_beat_r26_r28, "tri_beat_all4": tri_beat_all4,
        "grid_b_pass": f"{gb_pass}/12", "grid_a": grid_a, "grid_b": grid_b,
    }

    # ==========================================================================
    # GATE 4: Right-Tail Jackknife (Drop Top-3 / Top-5 / Top-10)
    # ==========================================================================
    print("\n" + "=" * 120)
    print("🪓 [GATE 4] Right-Tail Jackknife (Drop Top-3 / Top-5 / Top-10 Contributors)")
    print("=" * 120)
    top_r29 = [ci for ci, _ in sorted(contrib_r29s.items(), key=lambda kv: -kv[1])]
    jk_res = {}
    jk_ok = True
    for k in (3, 5, 10):
        ex_set = set(top_r29[:k])
        ex_names = [cols[i] for i in top_r29[:k]]
        mr26 = vr28.calc_ext(vr28.run_r28_sim(B, sc0, sec0, el0, fix_pftd=False, use_churn=True, exclude_cols=ex_set)[0], spy)["full_05_26"]
        mr28 = vr28.calc_ext(vr28.run_r28_sim(B, sc_r28, sec0, el0, fix_pftd=True, use_churn=False, exclude_cols=ex_set)[0], spy)["full_05_26"]
        mr29a = vr28.calc_ext(run_r29_sim(B, sc_exv, sec0, el0, fix_pftd=True, use_churn=False, max_per_grp=2, exclude_cols=ex_set)[0], spy)["full_05_26"]
        eq_js, cw_js, _, _, _ = run_r29_sim(
            B, sc_exv, sec0, el0, fix_pftd=True, use_churn=False,
            max_per_grp=2, nb20_thr=NB_THR, nb20_cap=NB_CAP,
            endo_dd_thr=ENDO_THR, endo_dd_win=ENDO_WIN, endo_dd_cap=ENDO_CAP,
            exclude_cols=ex_set,
        )
        mr29s = vr28.calc_ext(eq_js, spy)["full_05_26"]
        mt = vr28.calc_ext(vr28.sim_dc(eq_js, cw_js, r_5050, lag=1, sw_bps=0.0005)[0], spy)["full_05_26"]
        ok_k = (
            mr29a["cagr"] > mr26["cagr"]
            and mr29s["m_mdd"] > mr26["m_mdd"] and mr29s["d_mdd"] > mr26["d_mdd"] and mr29s["calmar"] > mr26["calmar"]
            and mr29s["m_mdd"] > mr28["m_mdd"] and mr29s["d_mdd"] > mr28["d_mdd"]
            and mt["cagr"] > mr26["cagr"] and mt["calmar"] > mr26["calmar"]
        )
        jk_ok = jk_ok and ok_k
        jk_res[f"drop_{k}"] = {"excluded": ex_names, "r26": mr26, "r28": mr28, "r29a": mr29a, "r29s": mr29s, "tri": mt, "ok": ok_k}
        print(
            f"  Drop Top-{k:2d} ({','.join(ex_names[:3])}...): "
            f"R26={mr26['cagr']:5.2f}%({mr26['m_mdd']:.1f}/{mr26['d_mdd']:.1f},Cal {mr26['calmar']:.2f}) | "
            f"R28={mr28['cagr']:5.2f}%({mr28['m_mdd']:.1f}/{mr28['d_mdd']:.1f}) | "
            f"R29A={mr29a['cagr']:5.2f}% | "
            f"R29S={mr29s['cagr']:5.2f}%({mr29s['m_mdd']:.1f}/{mr29s['d_mdd']:.1f},Cal {mr29s['calmar']:.2f}) | "
            f"Tri={mt['cagr']:5.2f}%(Cal {mt['calmar']:.2f}) | {'PASS' if ok_k else 'FAIL'}"
        )
    print(f"  => GATE 4: {'PASS' if jk_ok else 'FAIL'}")
    audit["gates"]["Gate4"] = {"passed": jk_ok, **jk_res}

    # ==========================================================================
    # GATE 5: Gen-2 12-Assertion PIT Integrity Gatekeeper (B1–B5)
    # ==========================================================================
    print("\n" + "=" * 120)
    print("🛡️  [GATE 5] Gen-2 12-Assertion PIT Integrity Gatekeeper (B1–B5 on R29-Alpha, R29-Sovereign, R29-Sovereign-NB70)")
    print("=" * 120)
    in_0050_0051_pit = B["tw_zero"]["in_0050_0051_pit"].reindex(index=B["idx"], columns=B["pit_tw"]).ffill().fillna(False)
    gk_a = assert_post_backtest_trade_and_equity_integrity(all_tranche_records=recs_r29a, eq_d=eq_r29a, env=env, in_0050_0051_pit=in_0050_0051_pit, official_active_tranches=None, verbose=False)
    gk_s = assert_post_backtest_trade_and_equity_integrity(all_tranche_records=recs_r29s, eq_d=eq_r29s, env=env, in_0050_0051_pit=in_0050_0051_pit, official_active_tranches=None, verbose=False)
    gk_w = assert_post_backtest_trade_and_equity_integrity(all_tranche_records=recs_r29w, eq_d=eq_r29w, env=env, in_0050_0051_pit=in_0050_0051_pit, official_active_tranches=None, verbose=False)
    g5_pass = (
        gk_a["rebalance_periods_checked"] >= 500 and gk_a["total_picks_checked"] >= 1200
        and gk_s["rebalance_periods_checked"] >= 500 and gk_s["total_picks_checked"] >= 1200
        and gk_w["rebalance_periods_checked"] >= 500 and gk_w["total_picks_checked"] >= 1200
        and str(eq_r29s.index[-1])[:10] == str(B["idx"][-1])[:10]
    )
    print(f"  R29-Alpha : periods={gk_a['rebalance_periods_checked']}, picks={gk_a['total_picks_checked']}, end={str(eq_r29a.index[-1])[:10]}")
    print(f"  R29-Sov   : periods={gk_s['rebalance_periods_checked']}, picks={gk_s['total_picks_checked']}, end={str(eq_r29s.index[-1])[:10]}")
    print(f"  R29-NB70  : periods={gk_w['rebalance_periods_checked']}, picks={gk_w['total_picks_checked']}, end={str(eq_r29w.index[-1])[:10]}")
    print(f"  => GATE 5: {'PASS' if g5_pass else 'FAIL'}")
    audit["gates"]["Gate5"] = {"passed": g5_pass, "r29_alpha": gk_a, "r29_sov": gk_s, "r29_nb70": gk_w}

    # ==========================================================================
    # GATE 6: Zero-Day Causal Future-Data Poisoning (2016–2026 -> 2005–2015)
    # ==========================================================================
    print("\n" + "=" * 120)
    print("☠️  [GATE 6] Zero-Day Causal Future-Data Poisoning (2016–2026 Poisoned -> 2005–2015 max_abs_diff == 0)")
    print("=" * 120)
    p_pos = int(np.searchsorted(B["idx"], pd.Timestamp("2016-01-01")))
    sc_exv_p, _, _ = make_sc_exv(sc_r28, vol_60d_arr, EXV_BETA, EXV_THR, EXV_POW, poison_from_pos=p_pos)
    eq_sp, cw_sp, _, _, _ = run_r29_sim(
        B, sc_exv_p, sec0, el0, fix_pftd=True, use_churn=False,
        max_per_grp=2, nb20_thr=NB_THR, nb20_cap=NB_CAP,
        endo_dd_thr=ENDO_THR, endo_dd_win=ENDO_WIN, endo_dd_cap=ENDO_CAP,
        poison_from_pos=p_pos,
    )
    r_5050_p = r_5050.copy()
    r_5050_p.loc[r_5050_p.index >= pd.Timestamp("2016-01-01")] = 0.50
    eq_tp, _ = vr28.sim_dc(eq_sp, cw_sp, r_5050_p, lag=1, sw_bps=0.0005)

    g1_mask = cidx <= pd.Timestamp("2015-12-31")
    diff_s = float(np.max(np.abs(eq_r29s.loc[g1_mask].values - eq_sp.loc[g1_mask].values)))
    diff_t = float(np.max(np.abs(eq_tri_t1.loc[g1_mask].values - eq_tp.loc[g1_mask].values)))
    g6_pass = (diff_s == 0.0 and diff_t == 0.0)
    print(f"  R29-Sovereign max_abs_diff (2005–2015) = {diff_s:.12f}")
    print(f"  TriPillar     max_abs_diff (2005–2015) = {diff_t:.12f}")
    print(f"  => GATE 6: {'PASS' if g6_pass else 'FAIL'}")
    audit["gates"]["Gate6"] = {"passed": g6_pass, "diff_r29_sov": diff_s, "diff_tripillar": diff_t}

    # ==========================================================================
    # GATE 7: Bloomberg Selective-Label 4-Layer Audit (Coverage + US/TW Isolation)
    # ==========================================================================
    print("\n" + "=" * 120)
    print("🌐 [GATE 7] Bloomberg Selective-Label 4-Layer Audit (US/TW & G1/G2 Coverage + Regional Isolation)")
    print("=" * 120)
    idx_np = B["idx"]
    g1_t = (idx_np >= pd.Timestamp("2005-01-03")) & (idx_np <= pd.Timestamp("2015-12-31"))
    g2_t = idx_np >= pd.Timestamp("2016-01-01")
    us_m = B["us_col_mask"][None, :]
    tw_m = B["tw_col_mask"][None, :]
    fin_vf = np.isfinite(B["vf_z60"]) & np.isfinite(B["io20_arr"])
    fin_vol60 = np.isfinite(vol_60d_arr)
    fin_sc_exv = np.isfinite(sc_exv)

    def _cov(fin_mat, tm, cm, require_scored: bool = False):
        sub_el = el0[tm] & cm
        if require_scored:
            sub_el = sub_el & np.isfinite(sc_r28[tm])
        return float((fin_mat[tm] & sub_el).sum() / max(sub_el.sum(), 1) * 100.0)

    cov_vf = {"us_g1": round(_cov(fin_vf, g1_t, us_m), 2), "us_g2": round(_cov(fin_vf, g2_t, us_m), 2), "tw_g1": round(_cov(fin_vf, g1_t, tw_m), 2), "tw_g2": round(_cov(fin_vf, g2_t, tw_m), 2)}
    cov_vol60 = {"us_g1": round(_cov(fin_vol60, g1_t, us_m), 2), "us_g2": round(_cov(fin_vol60, g2_t, us_m), 2), "tw_g1": round(_cov(fin_vol60, g1_t, tw_m), 2), "tw_g2": round(_cov(fin_vol60, g2_t, tw_m), 2)}
    cov_exv_scored = {"us_g1": round(_cov(fin_sc_exv, g1_t, us_m, True), 2), "us_g2": round(_cov(fin_sc_exv, g2_t, us_m, True), 2), "tw_g1": round(_cov(fin_sc_exv, g1_t, tw_m, True), 2), "tw_g2": round(_cov(fin_sc_exv, g2_t, tw_m, True), 2)}
    print(f"  VF_DN           coverage (eligible): US G1={cov_vf['us_g1']:.1f}% G2={cov_vf['us_g2']:.1f}% | TW G1={cov_vf['tw_g1']:.1f}% G2={cov_vf['tw_g2']:.1f}%")
    print(f"  vol_60d         coverage (eligible): US G1={cov_vol60['us_g1']:.1f}% G2={cov_vol60['us_g2']:.1f}% | TW G1={cov_vol60['tw_g1']:.1f}% G2={cov_vol60['tw_g2']:.1f}%")
    print(f"  EXV_DAMP output coverage (scored)  : US G1={cov_exv_scored['us_g1']:.1f}% G2={cov_exv_scored['us_g2']:.1f}% | TW G1={cov_exv_scored['tw_g1']:.1f}% G2={cov_exv_scored['tw_g2']:.1f}%")

    el_us = el0 & us_m
    el_tw = el0 & tw_m
    B_us = dict(B); B_us["elig_r26"] = el_us
    B_tw = dict(B); B_tw["elig_r26"] = el_tw
    es_vf_us = vr28.run_gate8a_event_study(B_us, m_vf, "VF_DN_US")
    es_vf_tw = vr28.run_gate8a_event_study(B_tw, m_vf, "VF_DN_TW")
    es_exv_us = vr28.run_gate8a_event_study(dict(B_us, score_r26=sc_r28), m_exv, "EXV_DAMP_US")
    es_exv_tw = vr28.run_gate8a_event_study(dict(B_tw, score_r26=sc_r28), m_exv, "EXV_DAMP_TW")
    print(f"  VF_DN    dRet (4/4 neg): US G1={es_vf_us['g1']['dret']:+.2f}% G2e={es_vf_us['g2_ex26']['dret']:+.2f}% | TW G1={es_vf_tw['g1']['dret']:+.2f}% G2e={es_vf_tw['g2_ex26']['dret']:+.2f}%")
    print(f"  EXV_DAMP dRet (4/4 neg): US G1={es_exv_us['g1']['dret']:+.2f}% G2e={es_exv_us['g2_ex26']['dret']:+.2f}% | TW G1={es_exv_tw['g1']['dret']:+.2f}% G2e={es_exv_tw['g2_ex26']['dret']:+.2f}%")

    us_r28 = vr28.calc_ext(vr28.run_r28_sim(B, sc_r28, sec0, el_us, fix_pftd=True, use_churn=False)[0], spy)["full_05_26"]
    us_r29a = vr28.calc_ext(run_r29_sim(B, sc_exv, sec0, el_us, fix_pftd=True, use_churn=False, max_per_grp=2)[0], spy)["full_05_26"]
    us_r29s = vr28.calc_ext(run_r29_sim(B, sc_exv, sec0, el_us, fix_pftd=True, use_churn=False, max_per_grp=2, nb20_thr=NB_THR, nb20_cap=NB_CAP, endo_dd_thr=ENDO_THR, endo_dd_win=ENDO_WIN, endo_dd_cap=ENDO_CAP)[0], spy)["full_05_26"]

    tw_r28 = vr28.calc_ext(vr28.run_r28_sim(B, sc_r28, sec0, el_tw, fix_pftd=True, use_churn=False)[0], spy)["full_05_26"]
    tw_r29a = vr28.calc_ext(run_r29_sim(B, sc_exv, sec0, el_tw, fix_pftd=True, use_churn=False, max_per_grp=2)[0], spy)["full_05_26"]
    tw_r29s = vr28.calc_ext(run_r29_sim(B, sc_exv, sec0, el_tw, fix_pftd=True, use_churn=False, max_per_grp=2, nb20_thr=NB_THR, nb20_cap=NB_CAP, endo_dd_thr=ENDO_THR, endo_dd_win=ENDO_WIN, endo_dd_cap=ENDO_CAP)[0], spy)["full_05_26"]

    print(f"  US_ONLY: R28={us_r28['cagr']:.2f}%/{us_r28['m_mdd']:.2f}%(Cal {us_r28['calmar']:.2f}) | R29A={us_r29a['cagr']:.2f}%/{us_r29a['m_mdd']:.2f}%(Cal {us_r29a['calmar']:.2f}) | R29S={us_r29s['cagr']:.2f}%/{us_r29s['m_mdd']:.2f}%(Cal {us_r29s['calmar']:.2f})")
    print(f"  TW_ONLY: R28={tw_r28['cagr']:.2f}%/{tw_r28['m_mdd']:.2f}%(Cal {tw_r28['calmar']:.2f}) | R29A={tw_r29a['cagr']:.2f}%/{tw_r29a['m_mdd']:.2f}%(Cal {tw_r29a['calmar']:.2f}) | R29S={tw_r29s['cagr']:.2f}%/{tw_r29s['m_mdd']:.2f}%(Cal {tw_r29s['calmar']:.2f})")

    g7_pass = (
        min(cov_vf.values()) >= 99.0 and min(cov_vol60.values()) >= 99.0 and min(cov_exv_scored.values()) >= 99.9
        and es_vf_us["g1"]["dret"] < 0 and es_vf_us["g2_ex26"]["dret"] < 0
        and es_vf_tw["g1"]["dret"] < 0 and es_vf_tw["g2_ex26"]["dret"] < 0
        and es_exv_us["g1"]["dret"] < 0 and es_exv_us["g2_ex26"]["dret"] < 0
        and es_exv_tw["g1"]["dret"] < 0 and es_exv_tw["g2_ex26"]["dret"] < 0
        and us_r29a["cagr"] > us_r28["cagr"]
        and us_r29s["cagr"] > us_r28["cagr"] and us_r29s["m_mdd"] > us_r28["m_mdd"] and us_r29s["calmar"] > us_r28["calmar"]
        and tw_r29a["cagr"] > tw_r28["cagr"]
    )
    print(f"  => GATE 7: {'PASS' if g7_pass else 'FAIL'}")
    audit["gates"]["Gate7"] = {
        "passed": g7_pass, "coverage_vf": cov_vf, "coverage_vol60": cov_vol60, "coverage_exv_scored": cov_exv_scored,
        "es_vf_us": es_vf_us, "es_vf_tw": es_vf_tw, "es_exv_us": es_exv_us, "es_exv_tw": es_exv_tw,
        "us_only": {"r28": us_r28, "r29_alpha": us_r29a, "r29_sov": us_r29s},
        "tw_only": {"r28": tw_r28, "r29_alpha": tw_r29a, "r29_sov": tw_r29s},
    }

    # Latest 2026 Rebalance Sync Audit (R28 vs R29)
    latest_r28 = sorted(recs_r28, key=lambda x: x["rebal_date"])[-4:]
    latest_r29 = sorted(recs_r29s, key=lambda x: x["rebal_date"])[-4:]
    audit["latest_rebalances"] = {"r28": latest_r28, "r29_sov": latest_r29}
    print("\n📅 Latest 4 Rebalances (R29-Sovereign):")
    for r in latest_r29:
        pks = ", ".join(f"{p['ticker']}({p['weight']*100:.1f}%)" for p in r["picks"]) or "100% CASH"
        print(f"  {r['rebal_date']} -> {r['exit_date'] or 'ACTIVE'} | exp={r['exposure']:.2f} | {pks}")

    # Final Verdict
    all_passed = all(g["passed"] for g in audit["gates"].values())
    n_pass = sum(1 for g in audit["gates"].values() if g["passed"])
    audit["summary"] = {
        "passed_count": f"{n_pass}/9",
        "all_passed": all_passed,
        "elapsed_sec": round(time.time() - t_start, 1),
    }

    with open(OUT_JSON, "w", encoding="utf-8") as fp:
        json.dump(audit, fp, ensure_ascii=False, indent=2)

    print("\n" + "=" * 125)
    print(f"🏁 FINAL 9-GATE AUDIT VERDICT: {n_pass}/9 {'PASS ✅' if all_passed else 'FAIL ❌'} | Elapsed: {audit['summary']['elapsed_sec']}s")
    print(f"💾 Saved JSON: {OUT_JSON}")
    print("=" * 125)
    sys.exit(0 if all_passed else 1)


if __name__ == "__main__":
    main()
