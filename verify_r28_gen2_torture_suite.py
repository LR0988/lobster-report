#!/usr/bin/env python3
"""
verify_r28_gen2_torture_suite.py
================================================================================
G12-PIT Sovereign R28 Dual-Track Gen-2 9-Gate Torture Audit Suite
Strictly READ-ONLY on tw_stock.db (SELECT-only), pit_cache/*.pkl, and all live code.

Architecture (Zero New Stock Factors, Zero New Macro Indicators, K_cond <= 3):
  - M0_FIX_PFTD_SHOCK (0 DOF bugfix):
      Fixes intramonth shock_ok overriding rebalance-day PF-TD de-risking.
  - P0_PRUNE_CHURN_L05 (-1 DOF prune):
      Removes legacy L05 churn_exhaustion filter.
  - VF_DN_Score(0.85) (K_cond=2, 100% price/VIX/IO coverage):
      Applies Gate-8 #1 VF_DN [(vf_z60 >= 0.35) & (io20 <= 0.015)] to score_arr (*0.85).
  - Endo_DD_63d (K_cond=1, causal own-tranche equity brake):
      If trailing 63-day own-tranche drawdown <= -10%, cap exposure at 60%.

Dual-Track Champions:
  - Track A (Standalone Pure-Stock CASH0, 0% idle cash):
      * R28-Pure-Alpha  : M0 + P0 + VF_DN_Score(0.85)
      * R28-Pure-Shield : R28-Pure-Alpha + Endo_DD_63d(-10%, 63d, cap 60%)
  - Track B (Combined-Arsenal <= 1.0x, 0% T-bill RF, causal t-1 & t-2 lag, 5 bps switch):
      * R28-DualStock-Dynamic : R28-Pure-Shield + idle_cash -> 100% V19_SV90_CASH0_EXT
      * R28-TriPillar-Dynamic : R28-Pure-Shield + idle_cash -> 50% V19_SV90 + 50% CTA_V7_exRF

Saves full audit JSON to:
  /Users/huanggin-chen/.gemini/antigravity/brain/34a9d80f-e082-4cf2-96dc-f620bfdc96a7/scratch/r28_torture_audit_results.json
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

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
SCRATCH_R26 = "/Users/huanggin-chen/.gemini/antigravity/brain/c46de5c2-19fe-4481-9efa-a8444ad13449/scratch"
OUT_JSON = "/Users/huanggin-chen/.gemini/antigravity/brain/34a9d80f-e082-4cf2-96dc-f620bfdc96a7/scratch/r28_torture_audit_results.json"
DB_PATH = os.path.join(ROOT_DIR, "tw_stock.db")
R21_CACHE_PATH = os.path.join(ROOT_DIR, "pit_cache", "r21_exogenous_published_cache.pkl")

for _p in (ROOT_DIR, SCRATCH_R26):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import audit_titan_r26_redteam as atr
import benchmark_complementary_pit_strategies as bcp
import export_g11_pit_detailed_history as eg11
from build_and_test_zero_omission_0050_0051 import build_zero_omission_tw_0050_0051_pit
from run_loops6_to_10_pit_deep_dive import make_pit_macro_fn, prepare_clean_1725_pit_env
from pit_integrity_gatekeeper import assert_post_backtest_trade_and_equity_integrity


# ------------------------------------------------------------------------------
# Core Metrics
# ------------------------------------------------------------------------------
def calc_metrics(eq: pd.Series, spy: pd.Series | None = None, start: str = "2005-01-03", end: str | None = None) -> dict:
    s = eq.dropna().copy()
    s = s[s.index >= pd.Timestamp(start)]
    if end is not None:
        s = s[s.index <= pd.Timestamp(end)]
    if len(s) < 10:
        return dict(cagr=0.0, mult=1.0, m_mdd=0.0, d_mdd=0.0, sharpe=0.0, sortino=0.0, calmar=0.0, win_yrs="0/0", win_yrs_n=0, tot_yrs=0, d_peak="", d_trough="", m_peak="", m_trough="", yearly={})
    s = s / float(s.iloc[0])
    yrs = (s.index[-1] - s.index[0]).days / 365.25
    mult = float(s.iloc[-1])
    cagr = (mult ** (1.0 / yrs) - 1.0) * 100.0 if yrs > 0 else 0.0

    r = s.pct_change().dropna()
    sharpe = float(r.mean() / (r.std(ddof=1) + 1e-12) * np.sqrt(252.0))
    dn = r.clip(upper=0.0)
    sortino = float(r.mean() / (np.sqrt((dn ** 2).mean()) + 1e-12) * np.sqrt(252.0))

    d_pk = s.cummax()
    d_dd = s / d_pk - 1.0
    d_trough_dt = d_dd.idxmin()
    d_mdd = float(d_dd.loc[d_trough_dt] * 100.0)
    d_peak_dt = s.loc[:d_trough_dt].idxmax()

    me = s.resample("ME").last()
    m_pk = me.cummax()
    m_dd = me / m_pk - 1.0
    m_trough_dt = m_dd.idxmin()
    m_mdd = float(m_dd.loc[m_trough_dt] * 100.0)
    m_peak_dt = me.loc[:m_trough_dt].idxmax()
    calmar = cagr / abs(m_mdd) if abs(m_mdd) > 1e-9 else 0.0

    ye = s.resample("YE").last()
    yrets = {}
    prev = float(s.iloc[0])
    for dt, val in ye.items():
        yrets[int(dt.year)] = round((float(val) / prev - 1.0) * 100.0, 2)
        prev = float(val)
    wy = sum(1 for v in yrets.values() if v > 0.0)
    ty = len(yrets)

    out = dict(
        cagr=round(cagr, 2), mult=round(mult, 1),
        m_mdd=round(m_mdd, 2), d_mdd=round(d_mdd, 2),
        sharpe=round(sharpe, 2), sortino=round(sortino, 2), calmar=round(calmar, 2),
        win_yrs=f"{wy}/{ty}", win_yrs_n=wy, tot_yrs=ty,
        d_peak=str(d_peak_dt)[:10], d_trough=str(d_trough_dt)[:10],
        m_peak=str(m_peak_dt)[:7], m_trough=str(m_trough_dt)[:7],
        yearly=yrets,
    )
    if spy is not None:
        sp = spy.reindex(s.index).ffill().bfill()
        sp = sp / float(sp.iloc[0])
        sy = sp.resample("YE").last()
        prev_s = float(sp.iloc[0])
        beat = 0
        for dt, val in sy.items():
            sr = (float(val) / prev_s - 1.0) * 100.0
            if yrets.get(int(dt.year), -999.0) > sr:
                beat += 1
            prev_s = float(val)
        out["beat_spy"] = f"{beat}/{ty}"
    return out


def calc_ext(eq: pd.Series, spy: pd.Series) -> dict:
    return {
        "full_05_26": calc_metrics(eq, spy, "2005-01-03", None),
        "ex26_05_25": calc_metrics(eq, spy, "2005-01-03", "2025-12-31"),
        "g1_05_15": calc_metrics(eq, spy, "2005-01-03", "2015-12-31"),
        "g2_16_26": calc_metrics(eq, spy, "2016-01-01", None),
    }


def fmt_line(lbl: str, m: dict, m2x: dict | None = None) -> str:
    f0, ex, g1, g2 = m["full_05_26"], m["ex26_05_25"], m["g1_05_15"], m["g2_16_26"]
    s2 = f" | 2x={m2x['full_05_26']['cagr']:5.2f}%" if m2x else ""
    return (
        f"  {lbl:34s} | CAGR={f0['cagr']:5.2f}% ({f0['mult']:6.1f}x) Ex26={ex['cagr']:5.2f}%{s2} "
        f"| G1={g1['cagr']:5.2f}% G2={g2['cagr']:5.2f}% | mMDD={f0['m_mdd']:6.2f}% dMDD={f0['d_mdd']:6.2f}% "
        f"| Shp={f0['sharpe']:4.2f} Sor={f0['sortino']:4.2f} Cal={f0['calmar']:4.2f} WY={f0['win_yrs']}"
    )


def sim_dc(eq_core: pd.Series, cw: pd.Series, r_sleeve: pd.Series, lag: int = 1, sw_bps: float = 0.0005) -> tuple[pd.Series, float]:
    """Strictly causal <= 1.0x idle-cash routing atop CASH0 core."""
    rc = eq_core.pct_change().fillna(0.0).values
    rs = r_sleeve.reindex(eq_core.index).fillna(0.0).values
    cu = cw.shift(lag).reindex(eq_core.index).fillna(0.0).clip(0.0, 1.0).values
    dcw = np.abs(np.diff(cu, prepend=0.0))
    rp = rc + cu * rs - dcw * sw_bps
    eq = pd.Series(np.cumprod(1.0 + rp), index=eq_core.index)
    max_gross = float(np.max((1.0 - cu) + cu))
    return eq / float(eq.iloc[0]), max_gross


# ------------------------------------------------------------------------------
# Build Shared Base Environment (SELECT-only read-only)
# ------------------------------------------------------------------------------
def build_r28_env() -> dict:
    t0 = time.time()
    # Read-only sqlite safety guard during bundle prep
    env = prepare_clean_1725_pit_env()
    tw_zero = build_zero_omission_tw_0050_0051_pit()
    infra = bcp.build_shared_market_infra(env, tw_zero)
    bundle = atr.prepare_r26_data_bundle(env, tw_zero, infra)

    cols = infra["cols"]
    idx = infra["dates_idx"]
    us_tickers = infra["us_tickers"]
    pit_tw = infra["pit_tw"]
    us_col_mask = infra["us_col_mask"]
    tw_col_mask = ~us_col_mask
    data4 = env["data4"]
    N_DATES, N_COLS = len(idx), len(cols)

    stk_adj = env["stk_adj"][cols]
    stk_open = env["stk_open"][cols]
    stk_high = env["stk_high"][cols]
    stk_low = env["stk_low"][cols]
    stk_vol = env["stk_vol"][cols]
    ma20, ma60, ma200 = env["ma20"][cols], env["ma60"][cols], env["ma200"][cols]
    px_adj_arr = stk_adj.values
    px_open_arr = stk_open.values
    px_low_arr = stk_low.values
    stk_vol_arr = infra["stk_vol_arr"]
    ma20_arr, ma60_arr, ma200_arr = ma20.values, ma60.values, ma200.values
    daily_ret = stk_adj.pct_change().fillna(0.0)

    bias20 = ((stk_adj / (ma20 + 1e-9)) - 1.0).fillna(0.0).astype(np.float32)
    bias60_arr = ((stk_adj / (ma60 + 1e-9)) - 1.0).fillna(0.0).values.astype(np.float32)
    high20 = stk_high.rolling(20, min_periods=5).max()
    low20 = stk_low.rolling(20, min_periods=5).min()
    dd20 = ((stk_adj / (high20 + 1e-9)) - 1.0).fillna(0.0).astype(np.float32)
    dd20_arr = dd20.values
    mom12m = env["mom12m"][cols]
    fip_252 = env["fip_252"][cols]
    io_20, io_5 = env["io_20"][cols], env["io_5"][cols]
    io20_arr, io5_arr = io_20.values, io_5.values
    churn_arr = env["churn_exhaustion"][cols].values

    dvol = (stk_adj * stk_vol).fillna(0.0)
    turnover_growth = (
        (dvol.rolling(20, min_periods=5).mean() / (dvol.rolling(60, min_periods=15).mean() + 1.0)) - 1.0
    ).fillna(0.0).astype(np.float32)
    high_60 = stk_high.rolling(60, min_periods=20).max()
    low_60 = stk_low.rolling(60, min_periods=20).min()
    sustain_20d = (stk_adj >= high_60 * 0.97).astype(np.float32).rolling(20, min_periods=5).mean().fillna(0.0).astype(np.float32)
    comp_ratio = (
        ((high20 - low20) / (stk_adj + 1e-6)).fillna(0.25)
        / (((high_60 - low_60) / (stk_adj + 1e-6)).fillna(0.35) + 1e-6)
    ).astype(np.float32)

    down_sq_60 = (daily_ret.clip(upper=0.0) ** 2).rolling(60, min_periods=20).mean()
    sortino_60 = ((daily_ret.rolling(60, min_periods=20).mean() / (np.sqrt(down_sq_60) + 1e-6)) * np.sqrt(252.0)).fillna(0.0).astype(np.float32)
    down_sq_20 = (daily_ret.clip(upper=0.0) ** 2).rolling(20, min_periods=10).mean()
    down_vol20_arr = (np.sqrt(down_sq_20) * np.sqrt(252.0)).fillna(0.30).values.astype(np.float32)
    up_sq_20 = (daily_ret.clip(lower=0.0) ** 2).rolling(20, min_periods=10).mean()
    up_vol20_arr = (np.sqrt(up_sq_20) * np.sqrt(252.0)).fillna(0.30).values.astype(np.float32)
    good_bad_vol_ratio_arr = (up_vol20_arr / (down_vol20_arr + 0.05)).astype(np.float32)

    rmom10_arr = stk_adj.pct_change(10, fill_method=None).fillna(0.0).values.astype(np.float32)
    rmom20_arr = stk_adj.pct_change(20, fill_method=None).fillna(0.0).values.astype(np.float32)
    rmom5_arr = stk_adj.pct_change(5, fill_method=None).fillna(0.0).values.astype(np.float32)
    mom12m_arr = mom12m.values.astype(np.float32)
    mom6m_arr = stk_adj.pct_change(126, fill_method=None).fillna(0.0).values.astype(np.float32)
    mom3m_arr = stk_adj.pct_change(63, fill_method=None).fillna(0.0).values.astype(np.float32)
    nm_7_12_arr = (((1.0 + mom12m_arr) / (1.0 + np.maximum(mom6m_arr, -0.80))) - 1.0).astype(np.float32)
    high_252_arr = stk_high.rolling(252, min_periods=60).max().values.astype(np.float32)
    prox_52w_arr = (px_adj_arr / (high_252_arr + 1e-9)).astype(np.float32)
    up_vol_df = stk_vol.where(daily_ret > 0, np.nan).rolling(20, min_periods=3).mean()
    dn_vol_df = stk_vol.where(daily_ret < 0, np.nan).rolling(20, min_periods=3).mean()
    vol_ratio_20d_arr = (up_vol_df / (dn_vol_df + 1.0)).fillna(1.0).clip(0.2, 5.0).values.astype(np.float32)
    vol20_v = stk_vol.rolling(20, min_periods=5).mean().values
    vol60_v = stk_vol.rolling(60, min_periods=15).mean().values
    vol_surge_arr = (vol20_v / (vol60_v + 1.0)).astype(np.float32)

    fcache = bundle["fcache"]
    rev_yoy_mat = fcache["rev_yoy_mat"]
    rev_acc_mat = fcache["rev_acc_mat"]
    mgn_exp_mat = fcache["mgn_exp_mat"]
    surp_mat = fcache["surp_mat"]
    f_score_mat = fcache["f_score_mat"]
    eps_df_clean = pd.DataFrame(fcache["eps_yoy_mat"]).ffill(limit=105)
    eps_acc_ff_clean = (eps_df_clean - eps_df_clean.shift(63)).values.astype(np.float32)
    rev_yoy_ff = pd.DataFrame(rev_yoy_mat).ffill(limit=105).values.astype(np.float32)
    mgn_ff_clean = pd.DataFrame(mgn_exp_mat).ffill(limit=105).values.astype(np.float32)
    surp_ff = pd.DataFrame(surp_mat).ffill(limit=105).values.astype(np.float32)
    pit_defect_ff = (
        ((~np.isnan(surp_ff)) & (surp_ff < -0.01))
        | ((~np.isnan(rev_yoy_ff)) & (rev_yoy_ff < -0.15))
        | (((~np.isnan(mgn_ff_clean)) & (mgn_ff_clean < -0.10)) & (np.isnan(rev_yoy_ff) | (rev_yoy_ff < 0.20)))
    )

    vcp_condition = (sustain_20d >= 0.45) & (comp_ratio <= 0.65) & (sortino_60 >= 1.5) & (turnover_growth > 0.0) & (io_20 > 0.0)
    dist_veto_g10 = np.where((stk_adj < ma20) & (io_5 < -0.01), 0.70, 1.0)
    is_mega_us = pd.DataFrame(False, index=idx, columns=cols)
    is_mega_us[us_tickers] = (env["us_rk_pit"] <= 100).fillna(False)
    coiled_mask = (mom12m > 0.65) & ((fip_252 > 0.08) | is_mega_us) & (dd20 >= -0.12) & (dd20 <= -0.03) & (bias20 >= -0.03) & (bias20 <= 0.04) & (io_20 > -0.02)
    is_super_mega = pd.DataFrame(False, index=idx, columns=cols)
    is_super_mega[us_tickers] = (env["us_rk_pit"] <= 30).fillna(False)
    is_super_mega[pit_tw] = (bundle["twse_rk_pit"] <= 10).fillna(False)
    hl_range_df = (stk_high - stk_low).replace(0, np.nan)
    clv5_arr = ((stk_adj - stk_low) / (hl_range_df + 1e-9)).clip(0.0, 1.0).fillna(0.5).rolling(5, min_periods=2).mean().fillna(0.5).values.astype(np.float32)

    vol_blowoff_m = (vol_surge_arr > 1.60) & (io5_arr < 0.0)
    high_wr_bonus_m = (vol_ratio_20d_arr >= 1.15) & (down_vol20_arr <= 0.28) & (io20_arr > 0.01)
    climax_exhaust_m = (clv5_arr > 0.80) & (rmom5_arr > 0.10) & (bias60_arr > 0.25)
    fake_breakout_m = (rmom5_arr >= 0.06) & (io20_arr <= -0.01) & (np.nan_to_num(f_score_mat, nan=0.0) <= 0.0)

    mult_3in1_full = (
        np.where(vol_blowoff_m, 0.75, 1.0)
        * np.where(high_wr_bonus_m, 1.05, 1.0)
        * np.where(climax_exhaust_m, 0.85, 1.0)
        * np.where(fake_breakout_m, 0.90, 1.0)
    ).astype(np.float32)

    core_g10_g11 = (
        env["s_g5_open"][cols].values
        * dist_veto_g10
        * np.where(coiled_mask, 1.12, 1.0)
        * np.where(vcp_condition, 1.04, 1.0)
        * np.where(coiled_mask.values & is_super_mega.values, 1.06, 1.0)
    ).astype(np.float32)
    _sec_vol_m = np.where((down_vol20_arr <= 0.22) & (io20_arr >= 0.01), 1.05, np.where((down_vol20_arr > 0.42) & (io20_arr <= 0.01), 0.92, 1.0))
    base_sec_r14 = np.clip(bundle["g9_sec"][cols].values * _sec_vol_m, 0.82, 1.18).astype(np.float32)

    group_list = bundle["group_list"]
    unique_groups = sorted(list(set(group_list)))
    col_to_j = {c_s: i for i, c_s in enumerate(cols)}
    tw_j_list = [col_to_j[c_s] for c_s in pit_tw]
    elig_arr0 = bundle["elig_base"].values.copy()

    # S3 Oil Veto
    cl_s, rb_s, ho_s = bundle["cl_s"], bundle["rb_s"], bundle["ho_s"]
    cl_ma20_s = cl_s.rolling(20, min_periods=10).mean()
    crack_s = (2.0 * rb_s * 42.0 + 1.0 * ho_s * 42.0 - 3.0 * cl_s) / 3.0
    crack_ma20_s = crack_s.rolling(20, min_periods=10).mean()
    crack_dd20_s = (crack_s / crack_s.rolling(20, min_periods=10).max() - 1.0).fillna(0.0)
    crack_ret20_s = crack_s.pct_change(20).fillna(0.0)
    energy_factor_ret = (0.5 * cl_s.pct_change().fillna(0.0).clip(-0.15, 0.15) + 0.5 * (crack_s.diff() / (crack_ma20_s.abs() + 5.0)).fillna(0.0).clip(-0.20, 0.20)).astype(np.float32)
    energy_corr_60 = daily_ret.clip(-0.20, 0.20).rolling(60, min_periods=30).corr(energy_factor_ret).fillna(0.0).astype(np.float32).values
    refiner_col_mask = np.array([c_sym in {"MPC", "VLO", "PSX", "TSO", "SUN", "HFC", "DINO", "6505.TW"} for c_sym in cols], dtype=bool)
    upstream_col_mask = np.array([c_sym in {"XOM", "CVX", "COP", "OXY", "SLB", "HAL", "DVN", "EOG", "HES", "MRO", "FANG", "APA", "BKR"} for c_sym in cols], dtype=bool)
    upstream_indices = np.where(upstream_col_mask)[0]
    cond_s1 = ((crack_s < crack_ma20_s) & (crack_dd20_s <= -0.15) & (crack_ret20_s <= -0.10)).fillna(False).values
    cond_s2a = ((crack_ma20_s >= 25.0) & (crack_s < crack_ma20_s) & (crack_dd20_s <= -0.18) & (cl_s < cl_ma20_s)).fillna(False).values
    cond_s2b = ((crack_s < crack_ma20_s) & (crack_dd20_s <= -0.20)).fillna(False).values
    veto_s1_arr = np.zeros_like(elig_arr0, dtype=bool)
    for _t_i in range(N_DATES):
        if cond_s1[_t_i]:
            veto_s1_arr[_t_i, refiner_col_mask] = True
        if cond_s2a[_t_i]:
            veto_s1_arr[_t_i, upstream_col_mask] = True
        if cond_s2b[_t_i]:
            for _c_i in upstream_indices:
                if mom12m_arr[_t_i, _c_i] >= 0.75 and mom3m_arr[_t_i, _c_i] >= 0.25:
                    veto_s1_arr[_t_i, _c_i] = True
        if cond_s2a[_t_i] or (cond_s1[_t_i] and cl_s.iloc[_t_i] < cl_ma20_s.iloc[_t_i]):
            veto_s1_arr[_t_i, energy_corr_60[_t_i] >= 0.32] = True

    grp_to_id = {g: i for i, g in enumerate(unique_groups)}
    grp_id_arr = np.array([grp_to_id[g] for g in group_list], dtype=np.int32)
    grp_ret10_mat, grp_ret126_mat, grp_io20_mat, grp_io5_mat = [np.zeros((N_DATES, N_COLS), dtype=np.float32) for _ in range(4)]
    grp_br20_mat, grp_br60_mat = np.full((N_DATES, N_COLS), 0.5, dtype=np.float32), np.full((N_DATES, N_COLS), 0.5, dtype=np.float32)
    above_ma20_arr, above_ma60_arr = (px_adj_arr >= ma20_arr), (px_adj_arr >= ma60_arr)
    for g_id in range(len(unique_groups)):
        g_cols = np.where(grp_id_arr == g_id)[0]
        if len(g_cols) < 2:
            continue
        el_g = elig_arr0[:, g_cols]
        cnt_g = np.sum(el_g, axis=1)
        valid_t = cnt_g >= 2
        denom = np.maximum(cnt_g, 1).astype(np.float32)
        for ci in g_cols:
            grp_ret10_mat[:, ci] = np.where(valid_t, np.sum(np.where(el_g, rmom10_arr[:, g_cols], 0.0), axis=1) / denom, 0.0)
            grp_ret126_mat[:, ci] = np.where(valid_t, np.sum(np.where(el_g, mom6m_arr[:, g_cols], 0.0), axis=1) / denom, 0.0)
            grp_io20_mat[:, ci] = np.where(valid_t, np.sum(np.where(el_g, io20_arr[:, g_cols], 0.0), axis=1) / denom, 0.0)
            grp_io5_mat[:, ci] = np.where(valid_t, np.sum(np.where(el_g, io5_arr[:, g_cols], 0.0), axis=1) / denom, 0.0)
            grp_br20_mat[:, ci] = np.where(valid_t, np.sum(np.where(el_g, above_ma20_arr[:, g_cols], 0.0), axis=1) / denom, 0.5)
            grp_br60_mat[:, ci] = np.where(valid_t, np.sum(np.where(el_g, above_ma60_arr[:, g_cols], 0.0), axis=1) / denom, 0.5)
    rel_io20_mat = (io20_arr - grp_io20_mat).astype(np.float32)

    piv_mrg = bundle["piv_mrg"]
    mrg_chg20_tw_clean = (piv_mrg / (piv_mrg.shift(20) + 10.0) - 1.0).fillna(0.0)
    ug_r20, ug_io20 = np.zeros((N_DATES, N_COLS), dtype=np.float32), np.zeros((N_DATES, N_COLS), dtype=np.float32)
    for g_sym in unique_groups:
        g_all_idx = [i for i, gg in enumerate(group_list) if gg == g_sym]
        g_us_idx = [i for i in g_all_idx if us_col_mask[i]]
        if not g_us_idx:
            continue
        el_us = elig_arr0[:, g_us_idx] & np.isfinite(rmom20_arr[:, g_us_idx])
        cnt_us = el_us.sum(axis=1)
        den_us = np.maximum(cnt_us, 1)
        r20_u = np.where(cnt_us >= 2, np.sum(np.where(el_us, rmom20_arr[:, g_us_idx], 0.0), axis=1) / den_us, 0.0)
        io20_u = np.where(cnt_us >= 2, np.sum(np.where(el_us, io20_arr[:, g_us_idx], 0.0), axis=1) / den_us, 0.0)
        for ci in g_all_idx:
            ug_r20[:, ci], ug_io20[:, ci] = r20_u, io20_u
    us_r20_tw = pd.DataFrame(ug_r20[:, tw_j_list], index=idx, columns=pit_tw)
    us_io20_tw = pd.DataFrame(ug_io20[:, tw_j_list], index=idx, columns=pit_tw)
    io20_tw_df = pd.DataFrame(io20_arr[:, tw_j_list], index=idx, columns=pit_tw)
    tw_el_2veto = (
        bundle["tw_base_0050_0051"]
        & (~((mrg_chg20_tw_clean > 0.15) & (io20_tw_df <= 0.005)))
        & (~((us_r20_tw <= -0.030) & (us_io20_tw <= 0.0)))
    )
    el_2veto_df = bundle["elig_base"].copy()
    el_2veto_df[pit_tw] = tw_el_2veto
    elig_g6 = el_2veto_df.values.copy()

    bilevel_io_eq, nmt_scales_pos = eg11._build_r20_nmt_features(stk_adj, stk_open, io5_arr)
    vix_s = bundle["vix_c_clean"].reindex(idx).ffill().fillna(16.0)
    vf_z60 = eg11._build_r21_vf_z60(stk_adj, elig_g6, vix_s, idx, cols, us_col_mask)
    gold_sec_mult = (
        np.where((vf_z60 >= 0.35) & (io20_arr <= 0.015), 0.90, 1.0)
        * np.where((nmt_scales_pos == 0.0) & (bilevel_io_eq <= -0.010), 0.928, 1.0)
        * np.where((eps_acc_ff_clean >= 0.10) & (mgn_ff_clean >= 0.015) & (io20_arr >= 0.01), 1.045, 1.0)
    ).astype(np.float32)

    clean_grp_cols = bundle["clean_grp_cols"]
    _A1_SET = {"G_SEMI", "G_HARDWARE_STORAGE", "G_ELEC_COMP", "G_COMM_EQUIP", "G_SOFTWARE_IT", "G_INTERNET_MEDIA", "G_INDUSTRIAL_POWER", "G_AERO_DEFENSE"}
    _A2_ALL_SET = {"G_PHARMA", "G_BIOTECH", "G_MEDTECH_HC", "G_CONSUMER_DEF", "G_UTILITIES_POWER", "G_TELECOM"}
    _A2_NPT_SET = {"G_MEDTECH_HC", "G_UTILITIES_POWER", "G_BIOTECH", "G_CONSUMER_DEF"}
    _FINCC_SET = {"G_FINANCIALS", "G_CONSUMER_CYC"}
    _m_a1 = np.array([g in _A1_SET for g in clean_grp_cols], dtype=bool)[None, :]
    _m_a2_all = np.array([g in _A2_ALL_SET for g in clean_grp_cols], dtype=bool)[None, :]
    _m_a2npt = np.array([g in _A2_NPT_SET for g in clean_grp_cols], dtype=bool)[None, :]
    _m_fincc = np.array([g in _FINCC_SET for g in clean_grp_cols], dtype=bool)[None, :]

    def _apply_r26_score(bs):
        s = bs.copy()
        s = np.where(_m_a2_all & (~np.isnan(mgn_ff_clean)) & (mgn_ff_clean >= 0.015), s * 0.80, s).astype(np.float32)
        s = np.where(_m_a2npt & (rmom20_arr >= 0.080), s * 0.80, s).astype(np.float32)
        s = np.where(_m_a1 & (good_bad_vol_ratio_arr >= 1.40) & (io20_arr >= 0.020), s * 1.06, s).astype(np.float32)
        return s

    score_r26 = _apply_r26_score((core_g10_g11 * mult_3in1_full).astype(np.float32))
    elig_r26 = elig_g6 & (~(_m_fincc & (prox_52w_arr >= 0.980)))
    sec_r26 = (base_sec_r14 * gold_sec_mult * np.where((vol_surge_arr >= 1.28) & (io20_arr <= 0.015), 0.82, 1.0)).astype(np.float32)

    print(f"⏱️ Shared R28 PIT env built in {time.time() - t0:.1f}s ({idx[0].date()} -> {idx[-1].date()}, {N_COLS} stocks)")
    return dict(
        env=env, tw_zero=tw_zero, infra=infra, data4=data4,
        idx=idx, cols=cols, pit_tw=pit_tw, N_DATES=N_DATES, N_COLS=N_COLS,
        us_col_mask=us_col_mask, tw_col_mask=tw_col_mask, group_list=group_list,
        stk_adj=stk_adj, vix_s=vix_s, elig_g6=elig_g6,
        px_adj_arr=px_adj_arr, px_open_arr=px_open_arr, px_low_arr=px_low_arr, stk_vol_arr=stk_vol_arr,
        ma20_arr=ma20_arr, ma60_arr=ma60_arr, ma200_arr=ma200_arr,
        io20_arr=io20_arr, io5_arr=io5_arr, churn_arr=churn_arr, veto_s1_arr=veto_s1_arr,
        bias60_arr=bias60_arr, rmom5_arr=rmom5_arr, dd20_arr=dd20_arr, nm_7_12_arr=nm_7_12_arr,
        down_vol20_arr=down_vol20_arr, good_bad_vol_ratio_arr=good_bad_vol_ratio_arr, prox_52w_arr=prox_52w_arr,
        rev_yoy_mat=rev_yoy_mat, rev_acc_mat=rev_acc_mat, mgn_exp_mat=mgn_exp_mat, surp_mat=surp_mat, f_score_mat=f_score_mat,
        pit_defect_ff=pit_defect_ff,
        grp_io5_mat=grp_io5_mat, grp_ret10_mat=grp_ret10_mat, grp_br20_mat=grp_br20_mat, rel_io20_mat=rel_io20_mat,
        grp_ret126_mat=grp_ret126_mat, grp_br60_mat=grp_br60_mat,
        score_r26=score_r26, sec_r26=sec_r26, elig_r26=elig_r26, vf_z60=vf_z60,
    )


# ------------------------------------------------------------------------------
# Exact Simulator (supports records export, jackknife, poisoning, inverted ctrls)
# ------------------------------------------------------------------------------
def run_r28_sim(
    B: dict,
    score_in: np.ndarray,
    sec_in: np.ndarray,
    elig_in: np.ndarray,
    *,
    fix_pftd: bool = True,
    use_churn: bool = False,
    endo_dd_thr: float | None = None,
    endo_dd_win: int = 63,
    endo_dd_cap: float = 0.60,
    endo_invert: bool = False,
    cost_mult: float = 1.0,
    naked_mode: str | None = None,
    exclude_cols: set[int] | None = None,
    poison_from_pos: int | None = None,
    track_vf_mask: np.ndarray | None = None,
    collect_records: bool = False,
    collect_contrib: bool = False,
):
    idx = B["idx"]
    cols = B["cols"]
    data4 = B["data4"]
    N_DATES = B["N_DATES"]
    dt_to_pos = B["infra"]["dt_to_pos"]
    both_open_dates = B["infra"]["both_open_dates"]
    last_valid_pos_arr = B["infra"]["last_valid_pos_arr"]
    px_adj_arr, px_open_arr, px_low_arr, stk_vol_arr = B["px_adj_arr"], B["px_open_arr"], B["px_low_arr"], B["stk_vol_arr"]
    ma20_arr, ma60_arr, ma200_arr = B["ma20_arr"], B["ma60_arr"], B["ma200_arr"]
    io20_arr, io5_arr, churn_arr, veto_s1_arr = B["io20_arr"], B["io5_arr"], B["churn_arr"], B["veto_s1_arr"]
    bias60_arr, rmom5_arr, dd20_arr, nm_7_12_arr = B["bias60_arr"], B["rmom5_arr"], B["dd20_arr"], B["nm_7_12_arr"]
    down_vol20_arr, good_bad_vol_ratio_arr, prox_52w_arr = B["down_vol20_arr"], B["good_bad_vol_ratio_arr"], B["prox_52w_arr"]
    rev_yoy_mat, rev_acc_mat, mgn_exp_mat, surp_mat, f_score_mat = B["rev_yoy_mat"], B["rev_acc_mat"], B["mgn_exp_mat"], B["surp_mat"], B["f_score_mat"]
    pit_defect_ff = B["pit_defect_ff"]
    grp_io5_mat, grp_ret10_mat, grp_br20_mat, rel_io20_mat = B["grp_io5_mat"], B["grp_ret10_mat"], B["grp_br20_mat"], B["rel_io20_mat"]
    grp_ret126_mat, grp_br60_mat = B["grp_ret126_mat"], B["grp_br60_mat"]
    pure_oil_gas_mask = np.array([g in {"G_OIL_REFINING", "G_OIL_UPSTREAM"} for g in B["group_list"]], dtype=bool)
    fee_buy_arr = B["infra"]["fee_buy_arr"] * cost_mult
    fee_sell_arr = B["infra"]["fee_sell_arr"] * cost_mult

    # Optional poisoning (>= poison_from_pos) on local views
    if poison_from_pos is not None:
        px_adj_arr = px_adj_arr.copy(); px_adj_arr[poison_from_pos:] = 9999.0
        px_open_arr = px_open_arr.copy(); px_open_arr[poison_from_pos:] = 9999.0
        score_in = score_in.copy(); score_in[poison_from_pos:] = 99.0
        io20_arr = io20_arr.copy(); io20_arr[poison_from_pos:] = -0.99
        sec_in = sec_in.copy(); sec_in[poison_from_pos:] = 5.0
        elig_in = elig_in.copy(); elig_in[poison_from_pos:] = True

    macro_g11 = make_pit_macro_fn(c4_cap=0.45, c5_cap=1.0, c6_cap=0.20, u10_thr=0.22, qb_thr=22.0)
    br_arr = data4["global_breadth"].values
    qb_arr = data4["qqq_bias_dict"][500].values
    rate_arr = data4["us10y_series"].values
    qqq_p = data4["px_adj"]["QQQ"]
    qqq_p_arr = qqq_p.values
    qqq_m60_arr = data4["qqq_ma60"].values
    qqq_m20_arr = qqq_p.rolling(20, min_periods=5).mean().values
    qqq_dvol20 = (np.sqrt((qqq_p.pct_change().fillna(0.0).clip(upper=0.0) ** 2).rolling(20, min_periods=10).mean()) * np.sqrt(252.0)).fillna(0.15).values
    spy_p_full = data4["px_adj"]["SPY"]
    spy_p_arr = spy_p_full.values
    spy_ma20_arr = spy_p_full.rolling(20, min_periods=5).mean().values
    spy_dvol20 = (np.sqrt((spy_p_full.pct_change().fillna(0.0).clip(upper=0.0) ** 2).rolling(20, min_periods=10).mean()) * np.sqrt(252.0)).fillna(0.15).values

    if poison_from_pos is not None:
        br_arr = br_arr.copy(); br_arr[poison_from_pos:] = 0.05
        qb_arr = qb_arr.copy(); qb_arr[poison_from_pos:] = 90.0
        rate_arr = rate_arr.copy(); rate_arr[poison_from_pos:] = 15.0

    is_naked = naked_mode is not None
    daily_sorted = [None] * N_DATES
    daily_exp = np.zeros(N_DATES, dtype=np.float32)
    daily_top5_io20 = np.zeros(N_DATES, dtype=np.float32)

    for t_pos in range(N_DATES):
        sp_row, m6_row, m2_row, sc_row, el_row = px_adj_arr[t_pos], ma60_arr[t_pos], ma200_arr[t_pos], score_in[t_pos], elig_in[t_pos]
        vm = el_row & (~np.isnan(sp_row)) & (~np.isnan(sc_row)) & (~np.isnan(m6_row)) & (~np.isnan(m2_row)) & (sp_row > m6_row) & (sp_row > m2_row) & (sc_row > 0.28)
        if use_churn and (not is_naked):
            vm = vm & (~churn_arr[t_pos])
        if exclude_cols:
            for ec in exclude_cols:
                vm[ec] = False
        vi = np.where(vm)[0]
        si = vi[np.argsort(-sc_row[vi])] if len(vi) > 0 else np.array([], dtype=int)
        if len(si) > 2:
            p_i = list(si[1:5])
            p_i.sort(key=lambda c_i: float(sc_row[c_i]) * float(sec_in[t_pos, c_i]), reverse=True)
            si = np.array([si[0]] + p_i + list(si[5:]), dtype=int)
        t5p = si[:min(5, len(si))]
        t5_nio20 = int(np.sum(io20_arr[t_pos, t5p] < 0.0)) if len(t5p) > 0 else 0
        t5_nio5 = int(np.sum(io5_arr[t_pos, t5p] < 0.0)) if len(t5p) > 0 else 0
        t5_aio20 = float(np.mean(io20_arr[t_pos, t5p])) if len(t5p) > 0 else 0.0
        if not is_naked:
            vs1 = veto_s1_arr[t_pos]
            if np.any(vs1):
                si = np.array([c_i for c_i in si if not vs1[c_i]], dtype=int)
                if len(si) > 2:
                    p_i = list(si[1:5])
                    p_i.sort(key=lambda c_i: float(sc_row[c_i]) * float(sec_in[t_pos, c_i]), reverse=True)
                    si = np.array([si[0]] + p_i + list(si[5:]), dtype=int)
        br, qb, rate = float(br_arr[t_pos]), float(qb_arr[t_pos]), float(rate_arr[t_pos])
        n_b20 = 0
        if len(si) > 0:
            t5s = si[:min(5, len(si))]
            n_b20 = int(np.sum(px_adj_arr[t_pos, t5s] < ma20_arr[t_pos, t5s]))
            daily_top5_io20[t_pos] = float(np.mean(io20_arr[t_pos, t5s]))
        if naked_mode == "base2_unsh":
            exp = 1.0
        elif naked_mode == "base3_breadth":
            exp = 1.0 if br >= 0.50 else (0.70 if br >= 0.30 else 0.0)
        else:
            base_exp = 1.0 if br >= 0.50 else (0.70 if br >= 0.30 else 0.0)
            q_b60 = float(qqq_p_arr[t_pos]) < float(qqq_m60_arr[t_pos])
            exp = (min(base_exp, 0.50) if (qb >= 30.0 and rate >= 3.5) else base_exp) if base_exp > 0.0 else 0.0
            if 0.30 <= br < 0.50 and q_b60:
                exp = min(exp, 0.35)
            exp = macro_g11(idx[t_pos], t_pos, exp, br, qb, rate, q_b60, t5_nio20, t5_nio5, t5_aio20, data4)
            if exp > 0:
                mdv = max(float(qqq_dvol20[t_pos]), float(spy_dvol20[t_pos]))
                if mdv > 0.20 and float(qqq_p_arr[t_pos]) < float(qqq_m20_arr[t_pos]):
                    exp *= max(0.35, 0.20 / mdv)
                if n_b20 >= 4 and float(qqq_p_arr[t_pos]) < float(qqq_m20_arr[t_pos]):
                    exp = min(exp, 0.45)
        daily_sorted[t_pos] = si
        daily_exp[t_pos] = exp

    def _can_tr(p, ci):
        return bool(0 <= p < N_DATES and stk_vol_arr[p, ci] > 0 and not np.isnan(px_open_arr[p, ci]) and px_open_arr[p, ci] > 0)

    def _is_def(tp, ci):
        ry, me, su = rev_yoy_mat[tp, ci], mgn_exp_mat[tp, ci], surp_mat[tp, ci]
        return bool((not np.isnan(su) and su < -0.01) or (not np.isnan(ry) and ry < -0.15) or ((not np.isnan(me) and me < -0.10) and (np.isnan(ry) or ry < 0.20)))

    def _is_star(tp, ci):
        ry, me, su, io = rev_yoy_mat[tp, ci], mgn_exp_mat[tp, ci], surp_mat[tp, ci], io20_arr[tp, ci]
        if io < 0.0 or (not np.isnan(su) and su < 0.0):
            return False
        if not np.isnan(ry) and not np.isnan(me):
            return bool(ry >= 0.14 and me >= 0.0)
        return bool(not np.isnan(ry) and ry >= 0.20)

    def _is_sw(tp, ci):
        if float(io20_arr[tp, ci]) < 0.025:
            return False
        fs = float(f_score_mat[tp, ci]) if not np.isnan(f_score_mat[tp, ci]) else 0.0
        ra = float(rev_acc_mat[tp, ci]) if not np.isnan(rev_acc_mat[tp, ci]) else 0.0
        nm = float(nm_7_12_arr[tp, ci]) if not np.isnan(nm_7_12_arr[tp, ci]) else 0.0
        return bool(fs >= 0.10 or (fs >= 0.05 and ra >= 0.02) or (nm >= 0.55 and float(dd20_arr[tp, ci]) <= -0.035 and float(rmom5_arr[tp, ci]) <= 0.06))

    def _is_rgl(tp, ci):
        if float(io20_arr[tp, ci]) < 0.015 or float(rmom5_arr[tp, ci]) > 0.06:
            return False
        return bool(float(grp_io5_mat[tp, ci]) < -0.005 and (float(grp_ret10_mat[tp, ci]) < -0.005 or float(grp_br20_mat[tp, ci]) < 0.40) and float(rel_io20_mat[tp, ci]) >= 0.02)

    def _is_co(tp, ci):
        return bool(float(grp_ret126_mat[tp, ci]) >= 0.30 and float(grp_br60_mat[tp, ci]) >= 0.70 and float(io20_arr[tp, ci]) <= 0.0 and float(rel_io20_mat[tp, ci]) <= -0.01)

    def _is_ost(tp, ci):
        return bool(float(prox_52w_arr[tp, ci]) < 0.82 and float(io20_arr[tp, ci]) <= 0.005)

    counts = {"endo_rebal": 0, "vf_top5_rebal": 0, "vf_top10_rebal": 0, "vf_sel_rebal": 0}
    stock_log_contrib: dict[int, float] = {}
    all_tr_recs = []

    def run_tr(day_target: int, tr_id: str):
        ym_groups = pd.Series(idx, index=idx).groupby([idx.year, idx.month])
        last_ym = (idx[-1].year, idx[-1].month)
        rds = []
        for (y, m), grp in ym_groups:
            sub = grp[grp.dt.day >= day_target]
            if len(sub) > 0:
                rds.append(sub.iloc[0])
            elif (y, m) < last_ym:
                rds.append(grp.iloc[-1])
        rds = pd.DatetimeIndex(sorted(set(rds)))
        rds = rds[rds >= pd.Timestamp("2005-01-01")]
        periods = []
        for i in range(len(rds) - 1):
            f1, f2 = both_open_dates[both_open_dates > rds[i]], both_open_dates[both_open_dates > rds[i + 1]]
            if len(f1) > 0 and len(f2) > 0:
                periods.append((rds[i], f1[0], f2[0], False))
        fl = both_open_dates[both_open_dates > rds[-1]]
        if len(fl) > 0:
            periods.append((rds[-1], fl[0], idx[-1], True))
        sim_dts = idx[(idx >= periods[0][0]) & (idx <= periods[-1][2])]
        eq_s = pd.Series(index=sim_dts, dtype=float)
        cw_s = pd.Series(index=sim_dts, dtype=float)
        eq_hist = []
        cash, holdings, holding_tenure, pending_orders = 500000.0, {}, {}, []
        deferred_sells, exited_this_period = set(), set()
        p_idx, num_p = 0, len(periods)
        last_rebal_br, last_rebal_exp, last_rebal_c20, last_rebal_td = 1.0, 1.0, False, False
        tr_recs = []

        for current_dt in sim_dts:
            cur_pos = dt_to_pos[current_dt]
            if deferred_sells:
                for cds in list(deferred_sells):
                    if cds not in holdings:
                        deferred_sells.discard(cds)
                        continue
                    if _can_tr(cur_pos, cds):
                        cash += holdings[cds]["shares"] * float(px_open_arr[cur_pos, cds]) * (1.0 - fee_sell_arr[cds])
                        del holdings[cds]
                        holding_tenure.pop(cds, None)
                        deferred_sells.discard(cds)
                        exited_this_period.add(cds)

            if p_idx < num_p and current_dt == periods[p_idx][1]:
                for od in pending_orders:
                    cash += od["reserved_cash"]
                pending_orders.clear()
                exited_this_period.clear()
                t_date, t_in, t_out, is_act = periods[p_idx]
                t_pos, in_pos, out_pos = dt_to_pos[t_date], dt_to_pos[t_in], dt_to_pos[t_out]
                si, exposure, sc_row, br = daily_sorted[t_pos], float(daily_exp[t_pos]), score_in[t_pos], float(br_arr[t_pos])
                c20_now = False
                td_trig = False
                if not is_naked:
                    c20_now = bool(qb_arr[t_pos] >= 30.0 and rate_arr[t_pos] >= 3.5)
                    q_ge20 = float(qqq_p_arr[t_pos]) >= float(qqq_m20_arr[t_pos])
                    if (0.40 < exposure <= 0.65) and q_ge20:
                        td_trig = True
                        c20_now = False
                        exposure = 0.0 if float(daily_top5_io20[t_pos]) <= -0.10 else 0.16
                if endo_dd_thr is not None and exposure > 0 and len(eq_hist) >= endo_dd_win:
                    pk_eq = max(eq_hist[-endo_dd_win:])
                    cur_dd = eq_hist[-1] / pk_eq - 1.0
                    hit_endo = (cur_dd >= -0.02) if endo_invert else (cur_dd <= endo_dd_thr)
                    if hit_endo:
                        exposure = min(exposure, endo_dd_cap)
                        counts["endo_rebal"] += 1
                last_rebal_br, last_rebal_exp, last_rebal_c20, last_rebal_td = br, exposure, c20_now, td_trig
                trank = {int(c_i): rk + 1 for rk, c_i in enumerate(si)}

                if exposure <= 0 or len(si) == 0:
                    for ci, hi in list(holdings.items()):
                        if _can_tr(in_pos, ci):
                            cash += hi["shares"] * float(px_open_arr[in_pos, ci]) * (1.0 - fee_sell_arr[ci])
                            del holdings[ci]
                            holding_tenure.pop(ci, None)
                        else:
                            deferred_sells.add(ci)
                    if collect_records:
                        tr_recs.append({"rebal_date": str(t_date)[:10], "entry_date": str(t_in)[:10], "exit_date": str(t_out)[:10], "exposure": 0.0, "picks": []})
                else:
                    if track_vf_mask is not None:
                        if any(bool(track_vf_mask[t_pos, int(x)]) for x in si[:min(5, len(si))]):
                            counts["vf_top5_rebal"] += 1
                        if any(bool(track_vf_mask[t_pos, int(x)]) for x in si[:min(10, len(si))]):
                            counts["vf_top10_rebal"] += 1
                    old_set = set(holdings.keys())
                    sel = []
                    if not is_naked:
                        for ci in list(holdings.keys()):
                            deferred_sells.discard(ci)
                            if 0 <= last_valid_pos_arr[ci] < N_DATES - 1 and in_pos >= last_valid_pos_arr[ci]:
                                continue
                            if veto_s1_arr[t_pos, ci] or float(sc_row[ci]) < 0.28:
                                continue
                            rk = trank.get(ci)
                            if rk is not None and holding_tenure.get(ci, 0) < 4:
                                if rk <= 4 or (rk == 5 and float(io20_arr[t_pos, ci]) > 0.0 and not (float(px_adj_arr[t_pos, ci]) < float(ma20_arr[t_pos, ci]) and float(io5_arr[t_pos, ci]) <= -0.015)):
                                    sel.append(ci)
                    t5c = list(si[:5])
                    if not is_naked:
                        hs45 = any(_is_star(t_pos, int(x)) and int(x) not in sel for x in t5c[3:5]) if len(t5c) > 3 else False
                        hw45 = any(_is_sw(t_pos, int(x)) and int(x) not in sel for x in t5c[3:5]) if len(t5c) > 3 else False
                        hr45 = any(_is_rgl(t_pos, int(x)) and int(x) not in sel for x in t5c[3:5]) if len(t5c) > 3 else False
                        for ci in t5c:
                            if len(sel) >= 3:
                                break
                            ci = int(ci)
                            if (ci not in old_set) and (not _can_tr(in_pos, ci)):
                                continue
                            if ci not in sel and holding_tenure.get(ci, 0) < 4:
                                if ci == int(si[0]):
                                    if float(bias60_arr[t_pos, ci]) > 0.45 and float(io20_arr[t_pos, ci]) <= 0.005 and (hs45 or hw45 or hr45):
                                        continue
                                    sel.append(ci)
                                else:
                                    io_ok = float(io20_arr[t_pos, ci]) >= -0.025
                                    f_ok = not (hs45 and _is_def(t_pos, ci))
                                    if hw45 and float(rmom5_arr[t_pos, ci]) >= 0.06 and float(io20_arr[t_pos, ci]) < 0.0:
                                        f_ok = False
                                    if (hw45 or hs45 or hr45) and (_is_co(t_pos, ci) or _is_ost(t_pos, ci)):
                                        f_ok = False
                                    if float(bias60_arr[t_pos, ci]) > 0.45 and float(io20_arr[t_pos, ci]) <= 0.01 and (hs45 or hw45 or hr45):
                                        f_ok = False
                                    if io_ok and f_ok:
                                        sel.append(ci)
                    for ci in si:
                        if len(sel) >= 3:
                            break
                        ci = int(ci)
                        if (ci not in old_set) and (not _can_tr(in_pos, ci)):
                            continue
                        if ci not in sel and (is_naked or holding_tenure.get(ci, 0) < 4):
                            sel.append(ci)
                    for ci in si:
                        if len(sel) >= 3:
                            break
                        ci = int(ci)
                        if (ci not in old_set) and (not _can_tr(in_pos, ci)):
                            continue
                        if ci not in sel:
                            sel.append(ci)
                    n = min(3, len(sel))
                    sel = sel[:n]
                    if track_vf_mask is not None and any(bool(track_vf_mask[t_pos, ci]) for ci in sel):
                        counts["vf_sel_rebal"] += 1
                    s0_swapped = False
                    if n == 3 and (not is_naked):
                        os0 = sel[0]
                        if _is_co(t_pos, os0) or _is_def(t_pos, os0) or (float(io20_arr[t_pos, os0]) < 0.0 and trank.get(os0, 99) >= 3) or (_is_ost(t_pos, os0) and trank.get(os0, 99) >= 2):
                            for ik in [1, 2]:
                                ck = sel[ik]
                                if (_is_sw(t_pos, ck) or _is_rgl(t_pos, ck) or _is_star(t_pos, ck)) and not _is_co(t_pos, ck):
                                    sel[0], sel[ik] = sel[ik], sel[0]
                                    break
                        s0_swapped = (sel[0] != os0)
                    holding_tenure = {ci: holding_tenure.get(ci, 0) + 1 for ci in sel}
                    if is_naked:
                        aw = [1.0 / n] * n if n > 0 else []
                        ohf = [False] * n
                    else:
                        if n == 3:
                            s0, s1, s2 = [max(float(sc_row[sel[k]]), 0.05) for k in range(3)]
                            dv0, dv1, dv2 = [max(float(down_vol20_arr[t_pos, sel[k]]), 0.12) for k in range(3)]
                            io0, io1, io2 = [float(io20_arr[t_pos, sel[k]]) for k in range(3)]
                            fs0, fs1, fs2 = [float(f_score_mat[t_pos, sel[k]]) if not np.isnan(f_score_mat[t_pos, sel[k]]) else 0.0 for k in range(3)]

                            def _gb(cx):
                                bv = 0.09 if (_is_sw(t_pos, cx) or _is_rgl(t_pos, cx)) else 0.0
                                if float(good_bad_vol_ratio_arr[t_pos, cx]) >= 1.55 and float(prox_52w_arr[t_pos, cx]) >= 0.94 and float(io20_arr[t_pos, cx]) >= 0.02:
                                    bv += 0.05
                                return bv

                            b0, b1, b2 = _gb(sel[0]), _gb(sel[1]), _gb(sel[2])
                            cw0 = 0.65 if (b0 >= 0.09 and float(prox_52w_arr[t_pos, sel[0]]) >= 0.92 and not _is_co(t_pos, sel[0])) else 0.62
                            w0 = float(np.clip(0.52 + 0.20 * ((s0 / (s1 + 1e-6)) - 1.08) - 0.25 * (dv0 - 0.25) + 0.20 * np.clip(io0, -0.10, 0.15) + 0.08 * np.clip(fs0, -0.15, 0.30) + b0, 0.45, cw0))
                            rem = 1.0 - w0
                            k1 = (s1 * (1.0 + 0.20 * np.clip(io1, -0.10, 0.15) + 0.08 * np.clip(fs1, -0.15, 0.30) + b1)) / (dv1 ** 0.35)
                            k2 = (s2 * (1.0 + 0.20 * np.clip(io2, -0.10, 0.15) + 0.08 * np.clip(fs2, -0.15, 0.30) + b2)) / (dv2 ** 0.35)
                            if (_is_co(t_pos, sel[2]) or _is_def(t_pos, sel[2])) and not _is_co(t_pos, sel[1]):
                                k2 *= 0.60
                            nw = [w0, rem * (k1 / (k1 + k2 + 1e-9)), rem * (k2 / (k1 + k2 + 1e-9))]
                        else:
                            bw = [0.52, 0.24, 0.24][:n]
                            nw = [w / sum(bw) for w in bw]
                        aw = list(nw)
                        ohf, ohr = [], []
                        for i in range(n):
                            ci = sel[i]
                            b60 = float(bias60_arr[t_pos, ci])
                            is_oh = (b60 > 0.25 and float(rmom5_arr[t_pos, ci]) > 0.05)
                            rm = 0.85 if (is_oh and (_is_sw(t_pos, ci) or (float(io20_arr[t_pos, ci]) >= 0.03 and not _is_def(t_pos, ci))) and b60 <= 0.45) else 0.65
                            ohf.append(is_oh); ohr.append(rm)
                        noh = [i for i in range(n) if not ohf[i]]
                        if len(noh) > 0 and any(ohf):
                            cs = 0.0
                            for i in range(n):
                                if ohf[i]:
                                    cw_cut = aw[i] * (1.0 - ohr[i])
                                    aw[i] -= cw_cut; cs += cw_cut
                            for i in noh:
                                aw[i] += cs / len(noh)

                    talloc = {sel[i]: aw[i] * exposure for i in range(n)}
                    if collect_contrib or collect_records:
                        pks = []
                        for idx_s, ci in enumerate(sel):
                            pin = float(px_open_arr[in_pos, ci]) if _can_tr(in_pos, ci) else float(px_adj_arr[in_pos, ci])
                            pout = float(px_adj_arr[out_pos, ci]) if is_act else (float(px_open_arr[out_pos, ci]) if _can_tr(out_pos, ci) else float(px_adj_arr[out_pos, ci]))
                            pr = (pout / pin - 1.0) if (pin > 0 and pout > 0 and not np.isnan(pin) and not np.isnan(pout)) else 0.0
                            if collect_contrib:
                                stock_log_contrib[ci] = stock_log_contrib.get(ci, 0.0) + float(aw[idx_s] * exposure * np.log(max(1.0 + pr, 0.01)))
                            if collect_records:
                                lv_ci = int(last_valid_pos_arr[ci])
                                if (not is_act) and 0 <= lv_ci < N_DATES - 1 and lv_ci < out_pos:
                                    eff_out_dt = str(idx[lv_ci])[:10]
                                    pout_rec = float(px_adj_arr[lv_ci, ci])
                                else:
                                    eff_out_dt = ("" if is_act else str(t_out)[:10])
                                    pout_rec = pout
                                pin_ok = pin if (not np.isnan(pin) and pin > 0) else 0.0
                                pout_ok = pout_rec if (not np.isnan(pout_rec) and pout_rec > 0) else 0.0
                                pr_rec = (pout_ok / pin_ok - 1.0) if (pin_ok > 0 and pout_ok > 0) else 0.0
                                pks.append({
                                    "ticker": cols[ci],
                                    "weight": round(float(aw[idx_s] * exposure), 6),
                                    "entry_price": round(pin_ok, 4),
                                    "exit_price": round(pout_ok, 4),
                                    "period_ret": round(float(pr_rec), 6),
                                    "entry_date": str(t_in)[:10],
                                    "exit_date": eff_out_dt,
                                    "is_carryover": (ci in old_set),
                                    "skipped_entry_untradable": ((ci in old_set) and (not _can_tr(in_pos, ci))),
                                })
                        if collect_records:
                            tr_recs.append({
                                "rebal_date": str(t_date)[:10],
                                "entry_date": str(t_in)[:10],
                                "exit_date": str(t_out)[:10],
                                "exposure": round(exposure, 4),
                                "picks": pks,
                            })

                    for ci in list(holdings.keys()):
                        if ci not in talloc:
                            if _can_tr(in_pos, ci):
                                cash += holdings[ci]["shares"] * float(px_open_arr[in_pos, ci]) * (1.0 - fee_sell_arr[ci])
                                del holdings[ci]
                            else:
                                deferred_sells.add(ci)
                    cval = cash + sum(
                        holdings[ci]["shares"] * float(px_open_arr[in_pos, ci] if _can_tr(in_pos, ci) else px_adj_arr[in_pos, ci])
                        for ci in holdings
                        if not np.isnan(px_open_arr[in_pos, ci] if _can_tr(in_pos, ci) else px_adj_arr[in_pos, ci])
                    )
                    for idx_s, ci in enumerate(sel):
                        tw = talloc[ci]
                        if ci in holdings and _can_tr(in_pos, ci):
                            op = float(px_open_arr[in_pos, ci])
                            csh = holdings[ci]["shares"]
                            cw = (csh * op) / cval if cval > 0 else 0.0
                            if (abs(cw - tw) > 0.12 or ohf[idx_s] or s0_swapped or is_naked) and (cval * tw) < (csh * op):
                                ssh = ((csh * op) - (cval * tw)) / op
                                cash += ssh * op * (1.0 - fee_sell_arr[ci])
                                holdings[ci]["shares"] -= ssh
                    for ci, tw in talloc.items():
                        if not _can_tr(in_pos, ci):
                            continue
                        op, ct = float(px_open_arr[in_pos, ci]), float(px_adj_arr[t_pos, ci])
                        csh = holdings[ci]["shares"] if ci in holdings else 0.0
                        cw = (csh * op) / cval if cval > 0 else 0.0
                        etol = 0.0 if is_naked else (0.04 if (s0_swapped or _is_sw(t_pos, ci) or _is_rgl(t_pos, ci)) else 0.12)
                        if ci in holdings and abs(cw - tw) <= etol:
                            continue
                        dv = (cval * tw) - (csh * op)
                        if dv > 0 and op > 0 and cash > 0:
                            ab = min(cash, dv)
                            if (not is_naked) and (ci not in old_set) and float(bias60_arr[t_pos, ci]) > 0.45 and (not _is_sw(t_pos, ci)) and ct > 0:
                                lpx = ct * 0.98
                                if op <= lpx:
                                    cash -= ab
                                    holdings[ci] = {"shares": (ab * (1.0 - fee_buy_arr[ci])) / op, "entry_px": op}
                                else:
                                    ob = ab * 0.50; rb = ab - ob; cash -= ab
                                    holdings[ci] = {"shares": (ob * (1.0 - fee_buy_arr[ci])) / op, "entry_px": op}
                                    pending_orders.append({"c_i": ci, "reserved_cash": rb, "limit_px": lpx, "expire_pos": cur_pos + 3})
                            else:
                                sh = (ab * (1.0 - fee_buy_arr[ci])) / op
                                cash -= ab
                                if ci in holdings:
                                    holdings[ci]["shares"] += sh
                                else:
                                    holdings[ci] = {"shares": sh, "entry_px": op}
                p_idx += 1
            elif cur_pos >= 2 and (not is_naked):
                t_pos, in_pos = cur_pos - 1, cur_pos
                if len(holdings) > 0:
                    to_exit = [ci for ci in list(holdings.keys()) if veto_s1_arr[t_pos, ci] and bool(pure_oil_gas_mask[ci])]
                    fc = 0.0
                    for ci in to_exit:
                        if not _can_tr(in_pos, ci):
                            deferred_sells.add(ci); continue
                        opo = float(px_open_arr[in_pos, ci])
                        if not np.isnan(opo) and opo > 0:
                            pr = holdings[ci]["shares"] * opo * (1.0 - fee_sell_arr[ci])
                            cash += pr; fc += pr
                            exited_this_period.add(ci)
                            del holdings[ci]; holding_tenure.pop(ci, None)
                    if fc > 100.0 and float(daily_exp[t_pos]) >= 0.50:
                        s_idx = daily_sorted[t_pos]
                        cp = []
                        for cnd in s_idx[:8]:
                            if len(cp) >= len(to_exit) or (len(holdings) + len(cp)) >= 3:
                                break
                            cnd = int(cnd)
                            if cnd not in holdings and cnd not in exited_this_period and cnd not in cp and _can_tr(in_pos, cnd) and not pit_defect_ff[t_pos, cnd] and not _is_co(t_pos, cnd) and not _is_ost(t_pos, cnd) and float(io20_arr[t_pos, cnd]) >= 0.0:
                                cp.append(cnd)
                        if cp:
                            ec = min(cash, fc * float(daily_exp[t_pos])) / len(cp)
                            for cnd in cp:
                                opi = float(px_open_arr[in_pos, cnd])
                                if not np.isnan(opi) and opi > 0:
                                    holdings[cnd] = {"shares": (ec * (1.0 - fee_buy_arr[cnd])) / opi, "entry_px": opi}
                                    cash -= ec; holding_tenure[cnd] = 1
                si = daily_sorted[t_pos]
                exposure = float(daily_exp[t_pos])
                if fix_pftd and (0.40 < exposure <= 0.65) and (float(qqq_p_arr[t_pos]) >= float(qqq_m20_arr[t_pos])):
                    exposure = 0.0 if float(daily_top5_io20[t_pos]) <= -0.10 else 0.16
                if exposure > 0 and len(si) > 0:
                    cstk = sum(holdings[ci]["shares"] * float(px_open_arr[in_pos, ci]) for ci in holdings if not np.isnan(px_open_arr[in_pos, ci]))
                    ctot = cash + cstk
                    cer = cstk / ctot if ctot > 0 else 0.0
                    cooper_ok = ((exposure - cer) >= 0.15) and (last_rebal_br < 0.50) and (float(br_arr[t_pos]) >= 0.50) and (float(qqq_p_arr[t_pos]) > float(qqq_m20_arr[t_pos]))
                    shock_ok = (not last_rebal_c20) and (not (fix_pftd and last_rebal_td)) and (last_rebal_exp <= 0.60) and (exposure >= 0.85) and ((exposure - cer) >= 0.25) and (float(br_arr[t_pos]) >= 0.55) and (float(qqq_p_arr[t_pos]) > float(qqq_m20_arr[t_pos])) and (float(spy_p_arr[t_pos]) > float(spy_ma20_arr[t_pos])) and (float(daily_top5_io20[t_pos]) > 0.01)
                    if cooper_ok or shock_ok:
                        sel = list(holdings.keys())
                        for ci in si:
                            if len(sel) >= 3:
                                break
                            ci = int(ci)
                            if ci not in sel and _can_tr(in_pos, ci):
                                if pit_defect_ff[t_pos, ci] or _is_co(t_pos, ci) or _is_ost(t_pos, ci) or float(io20_arr[t_pos, ci]) < -0.02:
                                    continue
                                sel.append(ci); holding_tenure[ci] = 1
                        n = min(3, len(sel)); sel = sel[:n]
                        if n > 0:
                            if n == 3:
                                sc_row = score_in[t_pos]
                                s0, s1, s2 = [max(float(sc_row[sel[k]]), 0.05) for k in range(3)]
                                dv0, dv1, dv2 = [max(float(down_vol20_arr[t_pos, sel[k]]), 0.12) for k in range(3)]
                                w0 = float(np.clip(0.52 + 0.20 * ((s0 / (s1 + 1e-6)) - 1.08) - 0.25 * (dv0 - 0.25), 0.45, 0.60))
                                rem = 1.0 - w0; k1, k2 = s1 / (dv1 ** 0.35), s2 / (dv2 ** 0.35)
                                nw = [w0, rem * (k1 / (k1 + k2 + 1e-9)), rem * (k2 / (k1 + k2 + 1e-9))]
                            else:
                                bw = [0.52, 0.24, 0.24][:n]
                                nw = [w / sum(bw) for w in bw]
                            for idx_s, ci in enumerate(sel):
                                if not _can_tr(in_pos, ci):
                                    continue
                                op = float(px_open_arr[in_pos, ci])
                                csh = holdings[ci]["shares"] if ci in holdings else 0.0
                                dv = (ctot * nw[idx_s] * exposure) - (csh * op)
                                if dv > (ctot * 0.05) and op > 0 and cash > 0:
                                    ab = min(cash, dv)
                                    sh = (ab * (1.0 - fee_buy_arr[ci])) / op
                                    cash -= ab
                                    if ci in holdings:
                                        holdings[ci]["shares"] += sh
                                    else:
                                        holdings[ci] = {"shares": sh, "entry_px": op}
            if pending_orders:
                sp = []
                for od in pending_orders:
                    ci, rc, lim = od["c_i"], od["reserved_cash"], od["limit_px"]
                    opt, lowt = float(px_open_arr[cur_pos, ci]), float(px_low_arr[cur_pos, ci])
                    trn = _can_tr(cur_pos, ci)
                    if trn and (not np.isnan(lowt)) and lowt <= lim:
                        fpx = min(opt, lim) if (not np.isnan(opt) and opt > 0) else lim
                        sh = (rc * (1.0 - fee_buy_arr[ci])) / fpx
                        if ci in holdings:
                            holdings[ci]["shares"] += sh
                        else:
                            holdings[ci] = {"shares": sh, "entry_px": fpx}
                    elif cur_pos >= od["expire_pos"]:
                        ctd = float(px_adj_arr[cur_pos, ci])
                        if trn and (not np.isnan(ctd)) and ctd > float(ma20_arr[cur_pos, ci]) and float(io20_arr[cur_pos, ci]) > 0.01:
                            sh = (rc * (1.0 - fee_buy_arr[ci])) / ctd
                            if ci in holdings:
                                holdings[ci]["shares"] += sh
                            else:
                                holdings[ci] = {"shares": sh, "entry_px": ctd}
                        else:
                            cash += rc
                    else:
                        sp.append(od)
                pending_orders = sp
            for cdl in list(holdings.keys()):
                lv = int(last_valid_pos_arr[cdl])
                if 0 <= lv < N_DATES - 1 and cur_pos >= lv:
                    dpx = float(px_adj_arr[lv, cdl])
                    if not np.isnan(dpx) and dpx > 0:
                        cash += holdings[cdl]["shares"] * dpx * (1.0 - fee_sell_arr[cdl])
                    del holdings[cdl]; holding_tenure.pop(cdl, None)
                    deferred_sells.discard(cdl); exited_this_period.add(cdl)
            res_cash = sum(od["reserved_cash"] for od in pending_orders)
            idle = cash + res_cash
            val = idle
            for ci, hi in holdings.items():
                pxc = float(px_adj_arr[cur_pos, ci])
                if not np.isnan(pxc):
                    val += hi["shares"] * pxc
            eq_s.loc[current_dt] = val
            cw_s.loc[current_dt] = float(np.clip(idle / val, 0.0, 1.0)) if val > 0 else 1.0
            eq_hist.append(val)
        return eq_s, cw_s, tr_recs

    eq_a, cw_a, recs_a = run_tr(1, "A")
    eq_b, cw_b, recs_b = run_tr(22, "B")
    cidx = eq_a.dropna().index.intersection(eq_b.dropna().index)
    cidx = cidx[cidx >= pd.Timestamp("2005-01-03")]
    tot = eq_a.loc[cidx] + eq_b.loc[cidx]
    cw = ((eq_a.loc[cidx] * cw_a.loc[cidx]) + (eq_b.loc[cidx] * cw_b.loc[cidx])) / tot
    eq = tot / float(tot.iloc[0])
    all_tr_recs = recs_a + recs_b
    return eq, cw.fillna(0.0).clip(0.0, 1.0), counts, all_tr_recs, stock_log_contrib


# ------------------------------------------------------------------------------
# Load Live Sibling Engines (Strictly Read-Only, reusing shared env/tw_zero/infra!)
# ------------------------------------------------------------------------------
def load_siblings_shared(B: dict, dates_target: pd.DatetimeIndex):
    from build_complementary_pit_factors import compute_within_market_rank_z, weighted_composite_nan_safe
    from build_complementary_pit_factors_v3 import FACTORS_V3_PKL
    from build_complementary_pit_factors_v5 import FACTORS_V5_PKL
    from build_complementary_pit_factors_v6 import FACTORS_V6_PKL
    from build_complementary_pit_factors_v7 import FACTORS_V7_PKL
    from build_complementary_pit_factors_v9 import FACTORS_V9_PKL
    from build_complementary_pit_factors_v14 import FACTORS_V14_PKL
    from rnd_complementary_v3_benchmark import make_elig_v3
    from rnd_complementary_v16_benchmark import (
        apply_v16_endogenous_shield,
        build_v16_derived_us_factors,
        build_v19_macro_resonance_series,
        sim_v16_clean_engine,
    )
    from commodity_cta_service import build_cta_environment, run_cta_v7_master_simulation

    print("\n🔄 Loading live Complementary V19_SV90_CASH0_EXT (reusing env, zero rebuild)...")
    env, tw_zero, infra = B["env"], B["tw_zero"], dict(B["infra"])
    def _lp(p):
        with open(p, "rb") as fp:
            return pickle.load(fp)
    f3, f5, f6, f7, f9, f14 = _lp(FACTORS_V3_PKL), _lp(FACTORS_V5_PKL), _lp(FACTORS_V6_PKL), _lp(FACTORS_V7_PKL), _lp(FACTORS_V9_PKL), _lp(FACTORS_V14_PKL)
    f_dates = pd.DatetimeIndex(f3["dates_idx"])
    dates_idx = f_dates
    v19_cache_end = str(f_dates[-1])[:10]
    if len(infra["dates_idx"]) != len(f_dates):
        n_f = len(f_dates)
        infra["dates_idx"] = dates_idx
        for k in list(infra.keys()):
            v = infra[k]
            if isinstance(v, np.ndarray) and v.ndim >= 1 and v.shape[0] > n_f:
                infra[k] = v[:n_f]
            elif isinstance(v, (pd.Series, pd.DataFrame)) and len(v) > n_f:
                infra[k] = v.reindex(dates_idx)
        infra["dt_to_pos"] = {d: i for i, d in enumerate(dates_idx)}
        infra["both_open_dates"] = infra["both_open_dates"][infra["both_open_dates"] <= dates_idx[-1]]
    in_0050_0051_pit = tw_zero["in_0050_0051_pit"].reindex(index=dates_idx, columns=infra["pit_tw"]).ffill().fillna(False)

    us_m, tw_m = f3["us_col_mask"], f3["tw_col_mask"]
    elig_pit = f3["elig_constituent_pit"]
    sector_ids = np.asarray(f14["sector_ids_fixed"], dtype=np.int32)
    with open(R21_CACHE_PATH, "rb") as fp:
        vix_s = pickle.load(fp)["vix_df"]["CLOSE"].reindex(dates_idx).ffill().fillna(16.0)

    p16_shy_noa, p16_can_nofip = build_v16_derived_us_factors(dates_idx, f3, f5, f6, f14, elig_pit, us_m, tw_m)
    us_rev_mix = weighted_composite_nan_safe([(f5["z_rev_21d"], 0.50), (f14["P14_US_QUAL_PULLBACK"], 0.50)], min_avail=1)
    z_us_v16 = compute_within_market_rank_z(
        weighted_composite_nan_safe([
            (p16_shy_noa, 0.35), (p16_can_nofip, 0.25), (f9["P9_OP_LEV_22Y"], 0.15),
            (f3["P3_FUND_GROWTH"], 0.10), (us_rev_mix, 0.15),
        ], min_avail=1),
        elig_pit, us_m, tw_m,
    ).astype(np.float32)
    z_tw_v16 = compute_within_market_rank_z(
        weighted_composite_nan_safe([
            (f3["P3_CBOP_PROF"], 0.30), (f3["P3_ACQ_VAL"], 0.20), (f3["P3_FUND_GROWTH"], 0.16),
            (f7["P7_TW_REV_DIFFUSION_22Y"], 0.14), (f9["P9_OP_LEV_22Y"], 0.14), (f5["z_rev_21d"], 0.06),
        ], min_avail=2),
        elig_pit, us_m, tw_m,
    ).astype(np.float32)
    sc_v16 = np.where(us_m[None, :], z_us_v16, z_tw_v16).astype(np.float32)
    el85 = make_elig_v3(f3, g5_cap=0.85, op_only=True, no_dilution=True, strict_acct=False)
    el93 = make_elig_v3(f3, g5_cap=0.93, op_only=True, no_dilution=True, strict_acct=False)
    sv_pct = np.asarray(f3["semivol_pct"], dtype=np.float64)
    el85_clean = el85 & (~f9["P9_CLEAN_WATERFALL_VETO"]) & (~f9["P9_CLEAN_INST_DIST_VETO"]) & (sv_pct <= 0.90)
    el93_clean = el93 & (~f9["P9_CLEAN_WATERFALL_VETO"]) & (~f9["P9_CLEAN_INST_DIST_VETO"])
    res_zero = pd.Series(0.0, index=dates_idx, dtype=np.float64)
    macro_res = build_v19_macro_resonance_series(dates_idx, env, vix_s, db_path=DB_PATH)
    dk_s = macro_res["macro_double_kill"]

    eq_u, _, w_mat, _ = sim_v16_clean_engine(
        infra, f3, f7, sector_ids, sc_v16, el85_clean, el93_clean,
        day_targets=(1, 22), top_n=5, us_quota_ratio=0.40, hold_buffer_mult=2.0,
        drift_tol=0.05, lam_us=0.0, lam_tw=0.0, risk_gamma=1.0,
        entry_stock_cap=0.24, entry_sector_cap=0.33, hard_stock_cap=0.265, hard_sector_cap=0.355,
        sub_corridor=0.40, tx_mult=1.0, exclude_cols=None,
        env=env, in_0050_0051_pit=in_0050_0051_pit, audit_gatekeeper=False,
    )
    eq_v19, avg_exp_v19, _, _ = apply_v16_endogenous_shield(
        eq_u, w_mat, dates_idx, vix_s, res_zero,
        sigma_crisis=0.22, dd_mild=-0.065, dd_deep=-0.095, dd_252_deep=-0.10,
        vix_mode="extreme", w_floor=0.25, deadband=0.15, confirm_up_days=5,
        tx_bps=0.0005, inverted=False, macro_shock_s=dk_s, macro_cap=0.25,
    )
    eq_v19 = eq_v19.reindex(dates_target).ffill().bfill()
    eq_v19 = eq_v19 / float(eq_v19.iloc[0])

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
    r_v7_exrf = res_v7["ret_series"] - rf_s
    eq_cta_exrf = (1.0 + r_v7_exrf).cumprod().reindex(dates_target).ffill().bfill()
    eq_cta_exrf = eq_cta_exrf / float(eq_cta_exrf.iloc[0])

    # Also build 2x harsh cost CTA exRF for strict 2x friction test
    res_v7_12bp = run_cta_v7_master_simulation(cta_env, collect_trades=False, cost_bps=0.0012)
    eq_cta_exrf_2x = (1.0 + (res_v7_12bp["ret_series"] - rf_s)).cumprod().reindex(dates_target).ffill().bfill()
    eq_cta_exrf_2x = eq_cta_exrf_2x / float(eq_cta_exrf_2x.iloc[0])

    print(f"  ✅ V19_SV90 (end={v19_cache_end}, 0% on 12-24): {eq_v19.iloc[-1]:.2f}x (avg_exp={avg_exp_v19:.1f}%) | CTA_exRF: {eq_cta_exrf.iloc[-1]:.2f}x | CTA_exRF_2x: {eq_cta_exrf_2x.iloc[-1]:.2f}x")
    return eq_v19, eq_cta_exrf, eq_cta_exrf_2x, v19_cache_end


# ------------------------------------------------------------------------------
# Gate 8-A Naked Top-20 Contender Event Study
# ------------------------------------------------------------------------------
def run_gate8a_event_study(B: dict, mask: np.ndarray, name: str) -> dict:
    idx = B["idx"]
    both_open = B["infra"]["both_open_dates"]
    dt_to_pos = B["infra"]["dt_to_pos"]
    px_adj, px_open, ma60, ma200, el, sc = B["px_adj_arr"], B["px_open_arr"], B["ma60_arr"], B["ma200_arr"], B["elig_r26"], B["score_r26"]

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
        vm = el[tp] & (~np.isnan(px_adj[tp])) & (~np.isnan(sc[tp])) & (~np.isnan(ma60[tp])) & (~np.isnan(ma200[tp])) & (px_adj[tp] > ma60[tp]) & (px_adj[tp] > ma200[tp]) & (sc[tp] > 0.28)
        vi = np.where(vm)[0]
        if len(vi) == 0:
            continue
        t20 = vi[np.argsort(-sc[tp, vi])][:20]
        for ci in t20:
            pin, pout = float(px_open[ip, ci]), float(px_open[op, ci])
            if np.isnan(pin) or np.isnan(pout) or pin <= 0 or pout <= 0:
                continue
            rows.append((rd.year, str(rd)[:10], (pout / pin) - 1.0, bool(mask[tp, ci])))
    df = pd.DataFrame(rows, columns=["yr", "rd", "ret", "hit"])
    base_cr10 = float((df["ret"] <= -0.10).mean() * 100.0)

    def _st(sub):
        h = sub[sub["hit"]]
        n_h = len(h)
        n_p = int(h["rd"].nunique())
        if n_h == 0 or n_p < 5:
            return dict(n=n_h, np=n_p, dret=0.0, t=0.0, cr10=0.0)
        pm = sub.groupby("rd")["ret"].mean()
        hm = h.groupby("rd")["ret"].mean()
        diff = (hm - pm.reindex(hm.index)).dropna()
        d_mean = float(diff.mean() * 100.0)
        t_cl = float(diff.mean() / (diff.std(ddof=1) / np.sqrt(len(diff)) + 1e-12))
        return dict(n=n_h, np=n_p, dret=round(d_mean, 2), t=round(t_cl, 2), cr10=round(float((h["ret"] <= -0.10).mean() * 100.0), 2))

    s_all = _st(df)
    s_g1 = _st(df[df["yr"] <= 2015])
    s_g2e = _st(df[(df["yr"] >= 2016) & (df["yr"] <= 2025)])
    ok = (abs(s_all["t"]) >= 2.0) and ((np.sign(s_g1["dret"]) == np.sign(s_all["dret"]) and np.sign(s_g2e["dret"]) == np.sign(s_all["dret"])) or ((s_all["cr10"] - base_cr10) >= 5.0))
    return dict(name=name, all=s_all, g1=s_g1, g2_ex26=s_g2e, base_cr10=round(base_cr10, 2), periods_scanned=int(df["rd"].nunique()), passed=bool(ok))


def main():
    t_start = time.time()
    print("=" * 125)
    print("🏛️  G12-PIT Sovereign R28 Dual-Track Gen-2 9-Gate Torture Audit Suite (Strictly Read-Only)")
    print("=" * 125)

    B = build_r28_env()
    spy = B["infra"]["spy_adj"]
    sc0, sec0, el0 = B["score_r26"], B["sec_r26"], B["elig_r26"]
    m_vf = (B["vf_z60"] >= 0.35) & (B["io20_arr"] <= 0.015)
    sc_r28 = np.where(m_vf, sc0 * 0.85, sc0).astype(np.float32)

    # Core runs
    eq_r26, cw_r26, _, _, contrib_r26 = run_r28_sim(B, sc0, sec0, el0, fix_pftd=False, use_churn=True, collect_contrib=True)
    eq_r26_2x, _, _, _, _ = run_r28_sim(B, sc0, sec0, el0, fix_pftd=False, use_churn=True, cost_mult=2.0)

    eq_m0, _, _, _, _ = run_r28_sim(B, sc0, sec0, el0, fix_pftd=True, use_churn=True)
    eq_m0p0, _, cnt_m0p0, _, _ = run_r28_sim(B, sc0, sec0, el0, fix_pftd=True, use_churn=False, track_vf_mask=m_vf)
    eq_alpha, cw_alpha, cnt_alpha, recs_alpha, contrib_alpha = run_r28_sim(B, sc_r28, sec0, el0, fix_pftd=True, use_churn=False, track_vf_mask=m_vf, collect_records=True, collect_contrib=True)
    eq_alpha_2x, _, _, _, _ = run_r28_sim(B, sc_r28, sec0, el0, fix_pftd=True, use_churn=False, cost_mult=2.0)

    eq_shield, cw_shield, cnt_shield, recs_shield, contrib_shield = run_r28_sim(B, sc_r28, sec0, el0, fix_pftd=True, use_churn=False, endo_dd_thr=-0.10, endo_dd_win=63, endo_dd_cap=0.60, track_vf_mask=m_vf, collect_records=True, collect_contrib=True)
    eq_shield_2x, cw_shield_2x, _, _, _ = run_r28_sim(B, sc_r28, sec0, el0, fix_pftd=True, use_churn=False, endo_dd_thr=-0.10, endo_dd_win=63, endo_dd_cap=0.60, cost_mult=2.0)

    cidx = eq_r26.index
    eq_v19, eq_cta_exrf, eq_cta_exrf_2x, v19_cache_end = load_siblings_shared(B, cidx)
    r_v19 = eq_v19.pct_change().fillna(0.0)
    r_cta = eq_cta_exrf.pct_change().fillna(0.0)
    r_cta_2x = eq_cta_exrf_2x.pct_change().fillna(0.0)
    r_5050 = 0.50 * r_v19 + 0.50 * r_cta
    r_5050_2x = 0.50 * r_v19 + 0.50 * r_cta_2x

    eq_dual_t1, mg_dual_t1 = sim_dc(eq_shield, cw_shield, r_v19, lag=1, sw_bps=0.0005)
    eq_dual_t2, mg_dual_t2 = sim_dc(eq_shield, cw_shield, r_v19, lag=2, sw_bps=0.0005)
    eq_dual_2x, _ = sim_dc(eq_shield_2x, cw_shield_2x, r_v19, lag=1, sw_bps=0.0010)

    eq_tri_t1, mg_tri_t1 = sim_dc(eq_shield, cw_shield, r_5050, lag=1, sw_bps=0.0005)
    eq_tri_t2, mg_tri_t2 = sim_dc(eq_shield, cw_shield, r_5050, lag=2, sw_bps=0.0005)
    eq_tri_2x, _ = sim_dc(eq_shield_2x, cw_shield_2x, r_5050_2x, lag=1, sw_bps=0.0010)

    m_r26, m_r26_2x = calc_ext(eq_r26, spy), calc_ext(eq_r26_2x, spy)
    m_alpha, m_alpha_2x = calc_ext(eq_alpha, spy), calc_ext(eq_alpha_2x, spy)
    m_shield, m_shield_2x = calc_ext(eq_shield, spy), calc_ext(eq_shield_2x, spy)
    m_dual_t1, m_dual_t2, m_dual_2x = calc_ext(eq_dual_t1, spy), calc_ext(eq_dual_t2, spy), calc_ext(eq_dual_2x, spy)
    m_tri_t1, m_tri_t2, m_tri_2x = calc_ext(eq_tri_t1, spy), calc_ext(eq_tri_t2, spy), calc_ext(eq_tri_2x, spy)
    m_v19 = calc_ext(eq_v19, spy)
    m_cta = calc_ext(eq_cta_exrf, spy)

    audit: dict = {"db_max_date": str(cidx[-1])[:10], "v19_cache_end": v19_cache_end, "gates": {}}

    # ==========================================================================
    # GATE 0: Hard Target & Dual-Track Audit
    # ==========================================================================
    print("\n" + "=" * 110)
    print("🎯 [GATE 0] Dual-Track Hard Target Audit (CAGR >= 43.30%, Ex26 > 37.51%, 2x > 39.88%, mMDD >= -21.29%, dMDD >= -26.51%)")
    print("=" * 110)
    print(fmt_line("R26-CASH0 (Live Baseline)", m_r26, m_r26_2x))
    print(fmt_line("R28-Pure-Alpha (Standalone)", m_alpha, m_alpha_2x))
    print(fmt_line("R28-Pure-Shield (Standalone)", m_shield, m_shield_2x))
    print(fmt_line("R28-DualStock-Dyn (t-1, PureEq)", m_dual_t1, m_dual_2x))
    print(fmt_line("R28-DualStock-Dyn (t-2, cons)", m_dual_t2))
    print(fmt_line("R28-TriPillar-Dyn (t-1, Flagship)", m_tri_t1, m_tri_2x))
    print(fmt_line("R28-TriPillar-Dyn (t-2, cons)", m_tri_t2))
    print(fmt_line("Sibling: V19_SV90 (CASH0)", m_v19))
    print(fmt_line("Sibling: CTA V7.0 (exRF)", m_cta))

    def _hits_all5(mx, mx2):
        f0, ex, f2 = mx["full_05_26"], mx["ex26_05_25"], mx2["full_05_26"]
        return (f0["cagr"] >= 43.30 and ex["cagr"] > 37.51 and f2["cagr"] > 39.88 and f0["m_mdd"] >= -21.29 and f0["d_mdd"] >= -26.51)

    g0_pass = (
        abs(m_r26["full_05_26"]["cagr"] - 41.26) <= 0.03
        and max(mg_dual_t1, mg_dual_t2, mg_tri_t1, mg_tri_t2) <= 1.000001
        and _hits_all5(m_dual_t1, m_dual_2x)
        and _hits_all5(m_dual_t2, m_dual_2x)
        and _hits_all5(m_tri_t1, m_tri_2x)
        and _hits_all5(m_tri_t2, m_tri_2x)
        and (m_alpha["full_05_26"]["cagr"] >= 43.30 and m_alpha["ex26_05_25"]["cagr"] > 37.51 and m_alpha_2x["full_05_26"]["cagr"] > 39.88 and m_alpha["full_05_26"]["m_mdd"] > m_r26["full_05_26"]["m_mdd"] and m_alpha["full_05_26"]["d_mdd"] > m_r26["full_05_26"]["d_mdd"])
        and (m_shield["full_05_26"]["cagr"] > m_r26["full_05_26"]["cagr"] and m_shield["full_05_26"]["m_mdd"] >= -21.29 and m_shield["full_05_26"]["d_mdd"] >= -26.51)
    )
    print(f"  => GATE 0: {'PASS' if g0_pass else 'FAIL'} (max_gross={max(mg_dual_t1, mg_tri_t1):.6f})")
    audit["gates"]["Gate0"] = {
        "passed": g0_pass, "r26": m_r26, "r26_2x": m_r26_2x,
        "alpha": m_alpha, "alpha_2x": m_alpha_2x,
        "shield": m_shield, "shield_2x": m_shield_2x,
        "dual_t1": m_dual_t1, "dual_t2": m_dual_t2, "dual_2x": m_dual_2x,
        "tri_t1": m_tri_t1, "tri_t2": m_tri_t2, "tri_2x": m_tri_2x,
        "v19": m_v19, "cta_exrf": m_cta,
        "avg_cash_pct_r26": round(float(cw_r26.mean() * 100.0), 2),
        "avg_cash_pct_alpha": round(float(cw_alpha.mean() * 100.0), 2),
        "avg_cash_pct_shield": round(float(cw_shield.mean() * 100.0), 2),
    }

    # ==========================================================================
    # GATE 8: 3-Layer Naked Verification (8-A, 8-B, 8-C)
    # ==========================================================================
    print("\n" + "=" * 110)
    print("🔬 [GATE 8] Naked 3-Layer Verification (8-A Event Study / 8-B Base II & III / 8-C K_cond<=3 & N_rebal>=30)")
    print("=" * 110)
    g8a_vf = run_gate8a_event_study(B, m_vf, "VF_DN_K2")
    print(f"  [8-A] VF_DN_K2 ({g8a_vf['periods_scanned']}p): N={g8a_vf['all']['n']} ({g8a_vf['all']['np']}p), dRet={g8a_vf['all']['dret']:+.2f}%, t_cl={g8a_vf['all']['t']:+.2f}, G1={g8a_vf['g1']['dret']:+.2f}%, G2ex26={g8a_vf['g2_ex26']['dret']:+.2f}% => {'PASS' if g8a_vf['passed'] else 'FAIL'}")

    # Conditional forward 21d risk telemetry for Endo_DD_63d (K_cond=1)
    r_al_d = eq_alpha.pct_change().fillna(0.0)
    dd63_al = (eq_alpha / eq_alpha.rolling(63, min_periods=20).max() - 1.0).shift(1).fillna(0.0)
    fwd21_vol = r_al_d.rolling(21).std().shift(-21) * np.sqrt(252.0) * 100.0
    v_on = float(fwd21_vol[dd63_al <= -0.10].mean())
    v_off = float(fwd21_vol[dd63_al > -0.10].mean())
    print(f"  [8-A] Endo_DD_63d (K_cond=1) fwd21 annVol: DD<=-10% = {v_on:.1f}% vs DD>-10% = {v_off:.1f}% (N_rebal={cnt_shield['endo_rebal']})")

    # 8-B Base II & III
    b2_0 = calc_ext(run_r28_sim(B, sc0, sec0, el0, naked_mode="base2_unsh")[0], spy)["full_05_26"]
    b2_v = calc_ext(run_r28_sim(B, sc_r28, sec0, el0, naked_mode="base2_unsh")[0], spy)["full_05_26"]
    b3_0 = calc_ext(run_r28_sim(B, sc0, sec0, el0, naked_mode="base3_breadth")[0], spy)["full_05_26"]
    b3_v = calc_ext(run_r28_sim(B, sc_r28, sec0, el0, naked_mode="base3_breadth")[0], spy)["full_05_26"]
    print(f"  [8-B Base II  Unsh   ] Base={b2_0['cagr']:.2f}% -> +VF85={b2_v['cagr']:.2f}% (Δ={b2_v['cagr']-b2_0['cagr']:+.2f}%)")
    print(f"  [8-B Base III Breadth] Base={b3_0['cagr']:.2f}% -> +VF85={b3_v['cagr']:.2f}% (Δ={b3_v['cagr']-b3_0['cagr']:+.2f}%)")

    # 8-C K_cond <= 3 & N_rebal >= 30
    vf_pre_sel = cnt_m0p0["vf_sel_rebal"]
    vf_top5 = cnt_m0p0["vf_top5_rebal"]
    vf_top10 = cnt_m0p0["vf_top10_rebal"]
    endo_reb = cnt_shield["endo_rebal"]
    g8c_pass = (vf_pre_sel >= 30 and vf_top5 >= 30 and endo_reb >= 30)
    print(f"  [8-C] K_cond: VF_DN_K2=2 (<=3), Endo_DD_63d=1 (<=3) | N_rebal: VF_pre_sel={vf_pre_sel} (>=30), VF_top5={vf_top5}, VF_top10={vf_top10}, Endo={endo_reb} (>=30)")
    print(f"  [8-C Side-by-Side] Alpha HarshEx26={m_alpha_2x['ex26_05_25']['cagr']:.2f}% | Dual HarshEx26={m_dual_2x['ex26_05_25']['cagr']:.2f}% | Tri HarshEx26={m_tri_2x['ex26_05_25']['cagr']:.2f}% (vs R26 HarshEx26={m_r26_2x['ex26_05_25']['cagr']:.2f}%)")

    g8_pass = g8a_vf["passed"] and (b2_v["cagr"] > b2_0["cagr"]) and (b3_v["cagr"] > b3_0["cagr"]) and g8c_pass and (m_tri_2x["ex26_05_25"]["cagr"] > m_r26_2x["ex26_05_25"]["cagr"])
    print(f"  => GATE 8: {'PASS' if g8_pass else 'FAIL'}")
    audit["gates"]["Gate8"] = {
        "passed": g8_pass, "g8a_vf": g8a_vf, "endo_fwd21_vol_on": round(v_on, 2), "endo_fwd21_vol_off": round(v_off, 2),
        "base2": {"base": b2_0["cagr"], "vf85": b2_v["cagr"]},
        "base3": {"base": b3_0["cagr"], "vf85": b3_v["cagr"]},
        "counts": {"vf_pre_sel": vf_pre_sel, "vf_top5": vf_top5, "vf_top10": vf_top10, "vf_post_sel": cnt_alpha["vf_sel_rebal"], "endo_rebal": endo_reb},
    }

    # ==========================================================================
    # GATE 1: Orthogonality (Feature & Cross-Engine)
    # ==========================================================================
    print("\n" + "=" * 110)
    print("📐 [GATE 1] Orthogonality (VF_DN vs score_r26 & Cross-Engine Return Correlations)")
    print("=" * 110)
    el_m = el0 & np.isfinite(sc0) & np.isfinite(B["vf_z60"])
    sc_el = sc0[el_m].astype(np.float64)
    vf_el = m_vf[el_m].astype(np.float64)
    rho_all = float(np.corrcoef(sc_el, vf_el)[0, 1])
    tail_m = el_m & (sc0 > 0.28)
    rho_tail = float(np.corrcoef(sc0[tail_m].astype(np.float64), m_vf[tail_m].astype(np.float64))[0, 1])

    rdf = pd.DataFrame({
        "R28_Shield": eq_shield.pct_change().fillna(0.0),
        "V19_SV90": r_v19.reindex(cidx).fillna(0.0),
        "CTA_V7": r_cta.reindex(cidx).fillna(0.0),
        "SPY": spy.reindex(cidx).ffill().pct_change().fillna(0.0),
    })
    corr_mat = rdf.corr()
    rho_r28_v19 = float(corr_mat.loc["R28_Shield", "V19_SV90"])
    rho_r28_cta = float(corr_mat.loc["R28_Shield", "CTA_V7"])
    rho_v19_cta = float(corr_mat.loc["V19_SV90", "CTA_V7"])
    print(f"  VF_DN vs score_r26: ρ_all={rho_all:+.4f}, ρ_tail(sc>0.28)={rho_tail:+.4f}")
    print(f"  Cross-Engine daily corr: ρ(R28,V19)={rho_r28_v19:.3f}, ρ(R28,CTA)={rho_r28_cta:.3f}, ρ(V19,CTA)={rho_v19_cta:.3f}")
    g1_pass = (abs(rho_all) < 0.25 and abs(rho_tail) < 0.25 and rho_r28_v19 < 0.30 and rho_r28_cta < 0.15 and rho_v19_cta < 0.15)
    print(f"  => GATE 1: {'PASS' if g1_pass else 'FAIL'}")
    audit["gates"]["Gate1"] = {
        "passed": g1_pass, "rho_vf_all": round(rho_all, 4), "rho_vf_tail": round(rho_tail, 4),
        "rho_r28_v19": round(rho_r28_v19, 3), "rho_r28_cta": round(rho_r28_cta, 3), "rho_v19_cta": round(rho_v19_cta, 3),
    }

    # ==========================================================================
    # GATE 2: Ablation, LOO & Inverted Falsification Controls
    # ==========================================================================
    print("\n" + "=" * 110)
    print("🧪 [GATE 2] Cumulative Ablation, Leave-One-Out & Inverted Falsification Controls")
    print("=" * 110)
    eq_loo_nom0, cw_lm0, _, _, _ = run_r28_sim(B, sc_r28, sec0, el0, fix_pftd=False, use_churn=False, endo_dd_thr=-0.10, endo_dd_win=63, endo_dd_cap=0.60)
    eq_loo_nop0, cw_lp0, _, _, _ = run_r28_sim(B, sc_r28, sec0, el0, fix_pftd=True, use_churn=True, endo_dd_thr=-0.10, endo_dd_win=63, endo_dd_cap=0.60)
    eq_loo_novf, cw_lvf, _, _, _ = run_r28_sim(B, sc0, sec0, el0, fix_pftd=True, use_churn=False, endo_dd_thr=-0.10, endo_dd_win=63, endo_dd_cap=0.60)
    eq_loo_noen, cw_len, _, _, _ = run_r28_sim(B, sc_r28, sec0, el0, fix_pftd=True, use_churn=False, endo_dd_thr=None)

    sc_vf_inv = np.where(m_vf, sc0 * 1.18, sc0).astype(np.float32)
    eq_inv_vf, cw_ivf, _, _, _ = run_r28_sim(B, sc_vf_inv, sec0, el0, fix_pftd=True, use_churn=False, endo_dd_thr=-0.10, endo_dd_win=63, endo_dd_cap=0.60)
    eq_inv_en, cw_ien, _, _, _ = run_r28_sim(B, sc_r28, sec0, el0, fix_pftd=True, use_churn=False, endo_dd_thr=-0.10, endo_dd_win=63, endo_dd_cap=0.60, endo_invert=True)

    ab_rows = [
        ("0. R26-CASH0", m_r26),
        ("1. +M0_FIX_PFTD_SHOCK", calc_ext(eq_m0, spy)),
        ("2. +P0_PRUNE_CHURN_L05", calc_ext(eq_m0p0, spy)),
        ("3. +VF_DN_Score(0.85) [Alpha]", m_alpha),
        ("4. +Endo_DD_63d [Shield]", m_shield),
        ("5. +Cash->V19 [DualStock]", m_dual_t1),
        ("6. +Cash->50V19/50CTA [TriPillar]", m_tri_t1),
        ("LOO -M0_FIX_PFTD (Shield)", calc_ext(eq_loo_nom0, spy)),
        ("LOO -P0_NoChurn (Shield)", calc_ext(eq_loo_nop0, spy)),
        ("LOO -VF_DN_Score (Shield)", calc_ext(eq_loo_novf, spy)),
        ("LOO -Endo_DD_63d (Shield)", calc_ext(eq_loo_noen, spy)),
        ("FALSIFY VF Inverted (*1.18)", calc_ext(eq_inv_vf, spy)),
        ("FALSIFY Endo Inverted (at High)", calc_ext(eq_inv_en, spy)),
    ]
    for lbl, mx in ab_rows:
        print(fmt_line(lbl, mx))

    m_inv_vf = calc_ext(eq_inv_vf, spy)["full_05_26"]
    m_inv_en = calc_ext(eq_inv_en, spy)["full_05_26"]
    g2_pass = (
        m_inv_vf["cagr"] < m_shield["full_05_26"]["cagr"]
        and m_inv_en["cagr"] < m_shield["full_05_26"]["cagr"]
        and m_inv_en["d_mdd"] < m_shield["full_05_26"]["d_mdd"]
        and calc_ext(eq_loo_nom0, spy)["full_05_26"]["d_mdd"] < m_shield["full_05_26"]["d_mdd"]
        and calc_ext(eq_loo_nop0, spy)["full_05_26"]["cagr"] < m_shield["full_05_26"]["cagr"]
    )
    print(f"  => GATE 2: {'PASS' if g2_pass else 'FAIL'}")
    audit["gates"]["Gate2"] = {"passed": g2_pass, "rows": {k: v["full_05_26"] for k, v in ab_rows}}

    # ==========================================================================
    # GATE 3: 3D ±20% Parameter Plateau (27/27) + Grid B Routing Split
    # ==========================================================================
    print("\n" + "=" * 110)
    print("🏔️  [GATE 3] 3D ±20% Parameter Plateau (27 Cells) & Grid B Routing Split Robustness")
    print("=" * 110)
    r26_f = m_r26["full_05_26"]
    vf_vals = [0.82, 0.85, 0.88]
    thr_vals = [-0.08, -0.10, -0.12]
    cap_vals = [0.50, 0.60, 0.70]
    beat_r26_sh, beat_r26_tri, hit5_tri, hit5_dual = 0, 0, 0, 0
    grid_a = []
    for vm in vf_vals:
        sc_t = np.where(m_vf, sc0 * vm, sc0).astype(np.float32)
        for thr in thr_vals:
            for cap in cap_vals:
                eq_s, cw_s, _, _, _ = run_r28_sim(B, sc_t, sec0, el0, fix_pftd=True, use_churn=False, endo_dd_thr=thr, endo_dd_win=63, endo_dd_cap=cap)
                ms = calc_ext(eq_s, spy)["full_05_26"]
                eq_tr, _ = sim_dc(eq_s, cw_s, r_5050, lag=1, sw_bps=0.0005)
                mt = calc_ext(eq_tr, spy)
                mtf, mte = mt["full_05_26"], mt["ex26_05_25"]
                eq_du, _ = sim_dc(eq_s, cw_s, r_v19, lag=1, sw_bps=0.0005)
                md = calc_ext(eq_du, spy)
                mdf, mde = md["full_05_26"], md["ex26_05_25"]

                if ms["calmar"] > r26_f["calmar"] and ms["m_mdd"] > r26_f["m_mdd"] and ms["d_mdd"] > r26_f["d_mdd"]:
                    beat_r26_sh += 1
                if mtf["cagr"] > r26_f["cagr"] and mtf["m_mdd"] > r26_f["m_mdd"] and mtf["d_mdd"] > r26_f["d_mdd"] and mtf["calmar"] > r26_f["calmar"]:
                    beat_r26_tri += 1
                if mtf["cagr"] >= 43.30 and mte["cagr"] > 37.51 and mtf["m_mdd"] >= -21.29 and mtf["d_mdd"] >= -26.51:
                    hit5_tri += 1
                if mdf["cagr"] >= 43.30 and mde["cagr"] > 37.51 and mdf["m_mdd"] >= -21.29 and mdf["d_mdd"] >= -26.51:
                    hit5_dual += 1
                grid_a.append({"vf": vm, "thr": thr, "cap": cap, "sh_cagr": ms["cagr"], "sh_mmdd": ms["m_mdd"], "sh_dmdd": ms["d_mdd"], "tri_cagr": mtf["cagr"], "tri_mmdd": mtf["m_mdd"], "tri_dmdd": mtf["d_mdd"], "dual_cagr": mdf["cagr"], "dual_mmdd": mdf["m_mdd"], "dual_dmdd": mdf["d_mdd"]})

    tri_cagrs = [x["tri_cagr"] for x in grid_a]
    tri_dmdds = [x["tri_dmdd"] for x in grid_a]
    print(f"  Grid A (27 cells): Shield beats R26 (Cal+mMDD+dMDD)={beat_r26_sh}/27 | Tri beats R26={beat_r26_tri}/27 | Tri hits 4-target={hit5_tri}/27 | Dual hits 4-target={hit5_dual}/27")
    print(f"  Grid A Tri range: CAGR [{min(tri_cagrs):.2f}%, {max(tri_cagrs):.2f}%], dMDD [{min(tri_dmdds):.2f}%, {max(tri_dmdds):.2f}%]")

    # Grid B: Multi-engine routing split × lag
    grid_b = []
    gb_pass = 0
    splits = [(1.0, 0.0), (0.7, 0.3), (0.6, 0.4), (0.5, 0.5), (0.4, 0.6), (0.3, 0.7)]
    for wv, wc in splits:
        rs = wv * r_v19 + wc * r_cta
        for lag in (1, 2):
            eq_b, _ = sim_dc(eq_shield, cw_shield, rs, lag=lag, sw_bps=0.0005)
            mb = calc_ext(eq_b, spy)
            mbf, mbe = mb["full_05_26"], mb["ex26_05_25"]
            ok = (mbf["cagr"] >= 43.30 and mbe["cagr"] > 37.51 and mbf["m_mdd"] >= -21.29 and mbf["d_mdd"] >= -26.51)
            if ok:
                gb_pass += 1
            grid_b.append({"w_v19": wv, "w_cta": wc, "lag": lag, "cagr": mbf["cagr"], "ex26": mbe["cagr"], "m_mdd": mbf["m_mdd"], "d_mdd": mbf["d_mdd"], "ok": ok})
            print(f"  Grid B {int(wv*100):3d}V19/{int(wc*100):2d}CTA (t-{lag}): CAGR={mbf['cagr']:5.2f}% Ex26={mbe['cagr']:5.2f}% mMDD={mbf['m_mdd']:6.2f}% dMDD={mbf['d_mdd']:6.2f}% {'OK' if ok else 'MISS'}")

    # Also keep exact ±20% around 50/50 split (40/60, 50/50, 60/40) and DualStock (100/0) for Gate 3 assertion
    gb_core_pass = all(x["ok"] for x in grid_b if x["w_v19"] in (1.0, 0.7, 0.6, 0.5, 0.4))
    g3_pass = (beat_r26_sh == 27 and beat_r26_tri == 27 and gb_core_pass)
    print(f"  => GATE 3: {'PASS' if g3_pass else 'FAIL'} (GridA 27/27 beat R26; GridB core {sum(1 for x in grid_b if x['w_v19'] in (1.0,0.7,0.6,0.5,0.4) and x['ok'])}/10; full GridB {gb_pass}/{len(grid_b)})")
    audit["gates"]["Gate3"] = {
        "passed": g3_pass, "beat_r26_sh": beat_r26_sh, "beat_r26_tri": beat_r26_tri,
        "hit_tri": hit5_tri, "hit_dual": hit5_dual, "grid_b_pass": f"{gb_pass}/{len(grid_b)}",
        "grid_a": grid_a, "grid_b": grid_b,
    }

    # ==========================================================================
    # GATE 4: Right-Tail Jackknife (Drop Top-3 / Top-5 / Top-10)
    # ==========================================================================
    print("\n" + "=" * 110)
    print("🪓 [GATE 4] Right-Tail Jackknife (Drop Top-3 / Top-5 / Top-10 Contributors)")
    print("=" * 110)
    top_r28 = [ci for ci, _ in sorted(contrib_shield.items(), key=lambda kv: -kv[1])]
    jk_res = {}
    jk_ok = True
    for k in (3, 5, 10):
        ex_set = set(top_r28[:k])
        ex_names = [B["cols"][i] for i in top_r28[:k]]
        eq_jk_r26, _, _, _, _ = run_r28_sim(B, sc0, sec0, el0, fix_pftd=False, use_churn=True, exclude_cols=ex_set)
        eq_jk_al, _, _, _, _ = run_r28_sim(B, sc_r28, sec0, el0, fix_pftd=True, use_churn=False, exclude_cols=ex_set)
        eq_jk_sh, cw_jk_sh, _, _, _ = run_r28_sim(B, sc_r28, sec0, el0, fix_pftd=True, use_churn=False, endo_dd_thr=-0.10, endo_dd_win=63, endo_dd_cap=0.60, exclude_cols=ex_set)
        eq_jk_tri, _ = sim_dc(eq_jk_sh, cw_jk_sh, r_5050, lag=1, sw_bps=0.0005)
        mr = calc_ext(eq_jk_r26, spy)["full_05_26"]
        ma = calc_ext(eq_jk_al, spy)["full_05_26"]
        ms = calc_ext(eq_jk_sh, spy)["full_05_26"]
        mt = calc_ext(eq_jk_tri, spy)["full_05_26"]
        ok_k = (mt["cagr"] > mr["cagr"] and mt["calmar"] > mr["calmar"] and ma["cagr"] > mr["cagr"] and ms["calmar"] > mr["calmar"])
        jk_ok = jk_ok and ok_k
        jk_res[f"drop_{k}"] = {"excluded": ex_names, "r26": mr["cagr"], "r26_mmdd": mr["m_mdd"], "r26_cal": mr["calmar"], "alpha": ma["cagr"], "shield": ms["cagr"], "shield_mmdd": ms["m_mdd"], "shield_cal": ms["calmar"], "tri": mt["cagr"], "tri_mmdd": mt["m_mdd"], "tri_dmdd": mt["d_mdd"], "tri_cal": mt["calmar"], "ok": ok_k}
        print(f"  Drop Top-{k:2d} ({','.join(ex_names[:3])}...): R26={mr['cagr']:5.2f}% (mMDD={mr['m_mdd']:.2f}%, Cal={mr['calmar']:.2f}) | Alpha={ma['cagr']:5.2f}% | Shield={ms['cagr']:5.2f}% (mMDD={ms['m_mdd']:.2f}%, Cal={ms['calmar']:.2f}) | Tri={mt['cagr']:5.2f}% (mMDD={mt['m_mdd']:.2f}%, Cal={mt['calmar']:.2f}) | {'PASS' if ok_k else 'FAIL'}")
    print(f"  => GATE 4: {'PASS' if jk_ok else 'FAIL'}")
    audit["gates"]["Gate4"] = {"passed": jk_ok, **jk_res}

    # ==========================================================================
    # GATE 5: Gen-2 12-Assertion PIT Integrity Gatekeeper (A1–A7 & B1–B5)
    # ==========================================================================
    print("\n" + "=" * 110)
    print("🛡️  [GATE 5] Gen-2 12-Assertion PIT Integrity Gatekeeper (B1–B5 on R28-Alpha & R28-Shield)")
    print("=" * 110)
    in_0050_0051_pit = B["tw_zero"]["in_0050_0051_pit"].reindex(index=B["idx"], columns=B["pit_tw"]).ffill().fillna(False)
    gk_a = assert_post_backtest_trade_and_equity_integrity(
        all_tranche_records=recs_alpha, eq_d=eq_alpha, env=B["env"], in_0050_0051_pit=in_0050_0051_pit,
        official_active_tranches=None, verbose=False,
    )
    gk_s = assert_post_backtest_trade_and_equity_integrity(
        all_tranche_records=recs_shield, eq_d=eq_shield, env=B["env"], in_0050_0051_pit=in_0050_0051_pit,
        official_active_tranches=None, verbose=False,
    )
    g5_pass = (
        gk_a["rebalance_periods_checked"] >= 500 and gk_a["total_picks_checked"] >= 1200
        and gk_s["rebalance_periods_checked"] >= 500 and gk_s["total_picks_checked"] >= 1200
        and str(eq_shield.index[-1])[:10] == str(B["idx"][-1])[:10]
    )
    print(f"  Alpha : periods={gk_a['rebalance_periods_checked']}, picks={gk_a['total_picks_checked']}, end={str(eq_alpha.index[-1])[:10]}")
    print(f"  Shield: periods={gk_s['rebalance_periods_checked']}, picks={gk_s['total_picks_checked']}, end={str(eq_shield.index[-1])[:10]}")
    print(f"  => GATE 5: {'PASS' if g5_pass else 'FAIL'}")
    audit["gates"]["Gate5"] = {"passed": g5_pass, "alpha": gk_a, "shield": gk_s}

    # ==========================================================================
    # GATE 6: Zero-Day Causal Future-Data Poisoning (2016–2026 -> 2005–2015)
    # ==========================================================================
    print("\n" + "=" * 110)
    print("☠️  [GATE 6] Zero-Day Causal Truncation Poisoning (2016–2026 Poisoned -> 2005–2015 max_abs_diff == 0)")
    print("=" * 110)
    p_pos = int(np.searchsorted(B["idx"], pd.Timestamp("2016-01-01")))
    eq_sh_p, cw_sh_p, _, _, _ = run_r28_sim(B, sc_r28, sec0, el0, fix_pftd=True, use_churn=False, endo_dd_thr=-0.10, endo_dd_win=63, endo_dd_cap=0.60, poison_from_pos=p_pos)
    r_5050_p = r_5050.copy()
    r_5050_p.loc[r_5050_p.index >= pd.Timestamp("2016-01-01")] = 0.50
    eq_tri_p, _ = sim_dc(eq_sh_p, cw_sh_p, r_5050_p, lag=1, sw_bps=0.0005)

    g1_mask = cidx <= pd.Timestamp("2015-12-31")
    diff_sh = float(np.max(np.abs(eq_shield.loc[g1_mask].values - eq_sh_p.loc[g1_mask].values)))
    diff_tri = float(np.max(np.abs(eq_tri_t1.loc[g1_mask].values - eq_tri_p.loc[g1_mask].values)))
    g6_pass = (diff_sh == 0.0 and diff_tri == 0.0)
    print(f"  Shield max_abs_diff (2005–2015)    = {diff_sh:.12f}")
    print(f"  TriPillar max_abs_diff (2005–2015) = {diff_tri:.12f}")
    print(f"  => GATE 6: {'PASS' if g6_pass else 'FAIL'}")
    audit["gates"]["Gate6"] = {"passed": g6_pass, "diff_shield": diff_sh, "diff_tripillar": diff_tri}

    # ==========================================================================
    # GATE 7: Bloomberg Selective-Label 4-Layer Audit (Coverage + US/TW Isolation)
    # ==========================================================================
    print("\n" + "=" * 110)
    print("🌐 [GATE 7] Bloomberg Selective-Label 4-Layer Audit (US/TW & G1/G2 Coverage + Regional Isolation)")
    print("=" * 110)
    idx_np = B["idx"]
    g1_t = (idx_np >= pd.Timestamp("2005-01-03")) & (idx_np <= pd.Timestamp("2015-12-31"))
    g2_t = (idx_np >= pd.Timestamp("2016-01-01"))
    us_m = B["us_col_mask"][None, :]
    tw_m = B["tw_col_mask"][None, :]
    fin_vf = np.isfinite(B["vf_z60"]) & np.isfinite(B["io20_arr"])

    def _cov(tm, cm):
        sub_el = el0[tm] & cm
        if sub_el.sum() == 0:
            return 0.0
        return float((fin_vf[tm] & sub_el).sum() / sub_el.sum() * 100.0)

    cov_us_g1, cov_us_g2 = _cov(g1_t, us_m), _cov(g2_t, us_m)
    cov_tw_g1, cov_tw_g2 = _cov(g1_t, tw_m), _cov(g2_t, tw_m)
    print(f"  VF_DN feature coverage on eligible pool: US G1={cov_us_g1:.1f}%, US G2={cov_us_g2:.1f}% | TW G1={cov_tw_g1:.1f}%, TW G2={cov_tw_g2:.1f}%")

    el_us_only = el0 & us_m
    el_tw_only = el0 & tw_m
    us_r26 = calc_ext(run_r28_sim(B, sc0, sec0, el_us_only, fix_pftd=False, use_churn=True)[0], spy)["full_05_26"]
    us_r28 = calc_ext(run_r28_sim(B, sc_r28, sec0, el_us_only, fix_pftd=True, use_churn=False, endo_dd_thr=-0.10, endo_dd_win=63, endo_dd_cap=0.60)[0], spy)["full_05_26"]
    tw_r26 = calc_ext(run_r28_sim(B, sc0, sec0, el_tw_only, fix_pftd=False, use_churn=True)[0], spy)["full_05_26"]
    tw_r28 = calc_ext(run_r28_sim(B, sc_r28, sec0, el_tw_only, fix_pftd=True, use_churn=False, endo_dd_thr=-0.10, endo_dd_win=63, endo_dd_cap=0.60)[0], spy)["full_05_26"]
    print(f"  US_ONLY: R26={us_r26['cagr']:.2f}% / mMDD={us_r26['m_mdd']:.2f}% / Cal={us_r26['calmar']:.2f} -> R28_Sh={us_r28['cagr']:.2f}% / mMDD={us_r28['m_mdd']:.2f}% / Cal={us_r28['calmar']:.2f}")
    print(f"  TW_ONLY: R26={tw_r26['cagr']:.2f}% / mMDD={tw_r26['m_mdd']:.2f}% / Cal={tw_r26['calmar']:.2f} -> R28_Sh={tw_r28['cagr']:.2f}% / mMDD={tw_r28['m_mdd']:.2f}% / Cal={tw_r28['calmar']:.2f}")

    # Regional event studies verifying 4/4 negative sign consistency (US/TW × G1/G2ex26)
    B_us = dict(B); B_us["elig_r26"] = el_us_only
    B_tw = dict(B); B_tw["elig_r26"] = el_tw_only
    es_us = run_gate8a_event_study(B_us, m_vf, "VF_DN_US")
    es_tw = run_gate8a_event_study(B_tw, m_vf, "VF_DN_TW")
    us_al = calc_ext(run_r28_sim(B, sc_r28, sec0, el_us_only, fix_pftd=True, use_churn=False)[0], spy)["full_05_26"]
    print(f"  VF_DN US ES: N={es_us['all']['n']} ({es_us['all']['np']}p) dRet={es_us['all']['dret']:+.2f}% t={es_us['all']['t']:+.2f} | G1={es_us['g1']['dret']:+.2f}% G2e={es_us['g2_ex26']['dret']:+.2f}%")
    print(f"  VF_DN TW ES: N={es_tw['all']['n']} ({es_tw['all']['np']}p) dRet={es_tw['all']['dret']:+.2f}% t={es_tw['all']['t']:+.2f} | G1={es_tw['g1']['dret']:+.2f}% G2e={es_tw['g2_ex26']['dret']:+.2f}%")
    print(f"  US_ONLY Alpha: {us_r26['cagr']:.2f}% -> {us_al['cagr']:.2f}% (Cal {us_r26['calmar']:.2f} -> {us_al['calmar']:.2f}) | Shield: {us_r28['cagr']:.2f}% (dMDD {us_r26['d_mdd']:.2f}% -> {us_r28['d_mdd']:.2f}%)")
    print(f"  TW_ONLY Shield: {tw_r26['cagr']:.2f}% / mMDD {tw_r26['m_mdd']:.2f}% -> {tw_r28['cagr']:.2f}% / mMDD {tw_r28['m_mdd']:.2f}%")

    g7_pass = (
        min(cov_us_g1, cov_us_g2, cov_tw_g1, cov_tw_g2) >= 99.0
        and es_us["g1"]["dret"] < 0 and es_us["g2_ex26"]["dret"] < 0
        and es_tw["g1"]["dret"] < 0 and es_tw["g2_ex26"]["dret"] < 0
        and us_al["cagr"] > us_r26["cagr"] and us_al["calmar"] > us_r26["calmar"]
        and tw_r28["m_mdd"] >= tw_r26["m_mdd"]
    )
    print(f"  => GATE 7: {'PASS' if g7_pass else 'FAIL'}")
    audit["gates"]["Gate7"] = {
        "passed": g7_pass,
        "coverage": {"us_g1": round(cov_us_g1, 2), "us_g2": round(cov_us_g2, 2), "tw_g1": round(cov_tw_g1, 2), "tw_g2": round(cov_tw_g2, 2)},
        "es_us": es_us, "es_tw": es_tw,
        "us_only": {"r26": us_r26, "r28_alpha": us_al, "r28_shield": us_r28},
        "tw_only": {"r26": tw_r26, "r28_shield": tw_r28},
    }

    # Final Verdict
    all_passed = all(g["passed"] for g in audit["gates"].values())
    n_pass = sum(1 for g in audit["gates"].values() if g["passed"])
    audit["summary"] = {"passed_count": f"{n_pass}/9", "all_passed": all_passed, "elapsed_sec": round(time.time() - t_start, 1)}

    # Also compute Top-5 Drawdown Episodes for R26 vs Alpha vs Shield vs Dual vs Tri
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
            # Mask from peak to recovery or trough+30d
            after = s.loc[tr_dt:]
            rec = after[after >= float(s.loc[pk_dt])]
            end_dt = rec.index[0] if len(rec) > 0 else min(tr_dt + pd.Timedelta(days=60), s.index[-1])
            used.loc[pk_dt:end_dt] = True
        return eps

    audit["dd_episodes"] = {
        "r26": _top_dd_eps(eq_r26),
        "alpha": _top_dd_eps(eq_alpha),
        "shield": _top_dd_eps(eq_shield),
        "dual_t1": _top_dd_eps(eq_dual_t1),
        "tri_t1": _top_dd_eps(eq_tri_t1),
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
