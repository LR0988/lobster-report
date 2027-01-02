#!/usr/bin/env python3
"""
export_g11_pit_detailed_history.py
================================================================================
【G12-PIT Sovereign R29-CASH0 (R29-Sovereign) 歷年績效與逐筆詳細進出全景資料庫生成器】
================================================================================
功能：
1. 完整實裝 G12-PIT Sovereign R29-CASH0 (R29-Sovereign 純現金 0% 防守版) 官方生產模型所有參數與權威指標
   (9/9 全閘門酷刑審計認證 R29 四核正交升級 × R28 三核升級 × 5 大族群微結構正交支柱 × 嚴選正交因子 + R14 正交防護 + R13[P1/P2/P4] + 182檔下市美股產業對齊)：
   - [R29 Upgrade #1: GRP_CAP_2] (max_per_grp=2, K_cond=1) 前 3 層選股迴圈單一族群上限 2 檔，消除 3-of-3 團滅風險
   - [R29 Upgrade #2: EXV_DAMP] (beta=0.50, thr=0.40, pow=0.45, K_cond=1) 分數正交化超額波動阻尼
   - [R29 Upgrade #3: NB20_CALIB] (n_b20>=2 & QQQ<QQQ_MA20 -> min(exp, 0.60), K_cond=2) 校準 Top-5 領頭羊破月線減震
   - [R29 Upgrade #4: ENDO_DD_13] (63D 回撤 <= -13% -> min(exp, 0.60), K_cond=1) 梯隊內生回撤煞車校準
   - [R28 Upgrade #1: M0_FIX_PFTD_SHOCK] (0 DOF) 修復月內 R13 P2 shock_ok 覆蓋調倉日 R14 P4 (PF-TD) 降倉防線的狀態漏傳
   - [R28 Upgrade #2: P0_PRUNE_CHURN_L05] (-1 DOF) 移除負貢獻舊濾網 L05 churn_exhaustion
   - [R28 Upgrade #3: R28_P1_VF_SCORE85] (K_cond=2) vf_z60 >= 0.35 & io20 <= 0.015 下沉至主排序 score ×0.85 (保護 Slot #0；sec_arr 維持 ×0.90)
   - [R26 Pillar #1: F1d_A2ALL_PMGN_PEN] A2 醫療防禦族群 PIT 營益率擴張 >= +1.5% 峰值回歸懲罰 (score ×0.80)
   - [R26 Pillar #2: F2c_FINCC_P52_VETO] 金融/週期消費 52W 高點接近度 >= 0.980 突破力竭否決 (elig = False)
   - [R26 Pillar #3: R25_P1_A2NPT_RM20_PEN] 非藥非電信防禦避風港 20D 急漲 >= +8% 均值回歸懲罰 (score ×0.80)
   - [R26 Pillar #4: R25_P2_A1_GBV14_IO20_SCORE] A1 科技工業複利成長股 良性半方差 >= 1.40 × IO20 >= +2% 加乘 (score ×1.06)
   - [R26 Pillar #5: R26_P1_VS128_IO15_SEC82] Rank #2~#5 爆量滯漲無機構吸籌 (VolSurge >= 1.28 × IO20 <= +1.5%) 二階降級 (sec ×0.82)
   - [GOLD_6 #1~#6] R21_VF_DN(×0.90) + R20_NMT_DN(×0.928) + R17_EA_ME_B(×1.045) + TW_MRG_VETO + TW_US_PEER_VETO + SOV3_CASH 四象限主權避險現金池
   - [Strict Pruned -3] 拔除 L03B 尾端追高降權、L04B 死貓跳懲罰、L11 3D 動態任期截斷 (回歸純粹 4 期上限)
   - [R14 + R13 + R12] PF-TD / CSH-DM1 / CIE-1 / SEC-VOL1 + P1/P2/P4 + M1主帥扶正 + M5真龍頭4%解鎖 + 23族群輪動
2. 匯出 2005–2026 全歷史 22 年每一次調倉 (Tranche 1 & Tranche 22) 的每一筆進出明細。
3. 2026 當前最新選股與進行中持倉清單 (供使用者對照核對「我有沒有買對」)。
4. 全歷史股票代號反查索引 (all_trades_lookup)。
"""

import io
import os
import json
import pickle
import sqlite3
import urllib.request
import numpy as np
import pandas as pd
import yfinance as yf
import warnings

warnings.filterwarnings("ignore")

import forensic_open_pool_sniper as fops
import global_sovereign_service as gss
from run_loops6_to_10_pit_deep_dive import prepare_clean_1725_pit_env, make_pit_macro_fn
from build_and_test_zero_omission_0050_0051 import build_zero_omission_tw_0050_0051_pit

def asym_stepped_winner_tr_dd(peak_pnl: float) -> float:
    return 0.09 if peak_pnl < 0.20 else (0.13 if peak_pnl < 0.50 else 0.16)

def build_exposure_reason(exp_pct: float, br_val: float, td_triggered: bool = False) -> str:
    exp = float(exp_pct if exp_pct is not None else 100.0)
    br_pct = round(float(br_val) * 100.0, 1) if (br_val is not None and float(br_val) <= 1.5) else round(float(br_val or 63.3), 1)
    if td_triggered:
        if exp <= 0.5:
            return f"全球寬幅 {br_pct}%，觸發 R14-P4 高檔頂背離 × Top5 機構劇烈派發護盾 (QQQ 仍撐月線上但宏觀警報亮燈且機構淨流出 ≤-10%) ➔ 0% 空倉觀望避險"
        return f"全球寬幅 {br_pct}%，觸發 R14-P4 未破月線高檔頂背離預警護盾 (宏觀警報壓抑曝險但 QQQ 尚未回檔宣洩) ➔ 收斂至 {exp:.0f}% 試單防禦"
    if exp >= 99.5:
        return f"全球寬幅 {br_pct}% (≥50% 多頭標準) 且無過熱/破線警訊 ➔ 100% 滿倉進攻"
    elif abs(exp - 95.0) < 1.0:
        return f"全球寬幅 {br_pct}% (30~50% 警戒區)，因 QQQ 守穩季線且選擇權莊家地板支撐 ➔ 回補至 95%"
    elif abs(exp - 82.0) < 1.0:
        return f"全球寬幅 {br_pct}% (<30% 深熊區)，因 QQQ 站上月線且寬幅急彈 ≥8% 機構吸籌 ➔ V轉先遣 82%"
    elif abs(exp - 72.0) < 1.0:
        return f"全球寬幅 {br_pct}%，觸發 C1 護盾 (10Y美債殖利率急升 × 選擇權避險減弱) ➔ 預防降倉至 72%"
    elif abs(exp - 70.0) < 1.0:
        return f"全球寬幅 {br_pct}% 落入 30%~50% 警戒區 (QQQ 仍守穩季線) ➔ 防禦降倉至 70%"
    elif abs(exp - 65.0) < 1.0:
        return f"全球寬幅 {br_pct}%，觸發 C2 護盾 (QQQ跌破季線 × 科技相對轉弱 × 機構流出) ➔ 降倉至 65%"
    elif abs(exp - 60.0) < 1.0:
        return f"全球寬幅 {br_pct}%，觸發 C3 護盾 / R29 NB20(Top5≥2破月線×QQQ<20MA) / R29 ENDO_DD_13(梯隊63D回撤≤-13%) ➔ 降倉至 60%"
    elif abs(exp - 50.0) < 1.0:
        if br_pct >= 50.0:
            return f"全球寬幅 {br_pct}%，觸發模組 C 2.0 過熱閥門 (QQQ年線乖離 ≥30% × 10Y美債 ≥3.5%) ➔ 半倉防禦 50%"
        else:
            return f"全球寬幅 {br_pct}% (30~50% 警戒區) × 選擇權異常放量避險 ➔ 半倉防禦 50%"
    elif abs(exp - 45.0) < 1.0:
        return f"全球寬幅 {br_pct}%，觸發 C4 護盾 / Top5 領頭羊集體跌破月線護盾 (≥4/5 破 20MA 且 QQQ 破月線) ➔ 降倉至 45%"
    elif abs(exp - 35.0) < 1.0:
        return f"全球寬幅 {br_pct}% (30~50% 警戒區) 且 QQQ 跌破 60MA 季線 (M1減震器) ➔ 降倉至 35%"
    elif abs(exp - 20.0) < 1.0:
        return f"全球寬幅 {br_pct}% (30~50% 警戒區) 且 QQQ 破季線 + SPY 破月線雙殺 (C6護盾) ➔ 極度防禦 20%"
    elif exp <= 0.5:
        return f"全球寬幅 {br_pct}% (<30% 全面空頭警戒區) ➔ 100% 空倉抱現金避險"
    else:
        return f"全球寬幅 {br_pct}%，觸發大盤下行半波動率連續縮放護盾 (Moreira & Muir 2017 / Wang & Yan 2021) ➔ 動態曝險 {exp:.1f}%"

def _roc_to_ann_str(ym) -> str:
    ym_s = str(ym).strip()
    if len(ym_s) < 5 or not ym_s.isdigit():
        return "2099-01-10"
    y, m = int(ym_s[:3]) + 1911, int(ym_s[3:5])
    return f"{y + 1:04d}-01-10" if m == 12 else f"{y:04d}-{m + 1:02d}-10"

def _causal_align_series(raw_s: pd.Series, dates_idx: pd.DatetimeIndex, fill_val: float = 0.0) -> pd.Series:
    """Strictly causal forward-fill alignment (ZERO .bfill() allowed)."""
    s_clean = pd.to_numeric(raw_s, errors="coerce").dropna().sort_index()
    s_clean = s_clean[~s_clean.index.duplicated(keep="last")]
    if len(s_clean) == 0:
        return pd.Series(fill_val, index=dates_idx, dtype=np.float64)
    union_idx = s_clean.index.union(dates_idx).sort_values()
    aligned = s_clean.reindex(union_idx).ffill().reindex(dates_idx)
    if np.isnan(fill_val):
        return aligned.astype(np.float64)
    return aligned.fillna(fill_val).astype(np.float64)

def _load_or_build_sov3_ohlc(dates_idx: pd.DatetimeIndex, conn_twse: sqlite3.Connection) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load or build PIT-aligned Open/Close DataFrames for SOV3_CASH ETFs (IEF, TBF, GLD_DB)."""
    import requests
    from datetime import datetime
    from zoneinfo import ZoneInfo

    cache_path = os.path.join("pit_cache", "sov3_etf_ohlc.pkl")
    req_max = dates_idx[-1]
    try:
        r_spy_sig = conn_twse.execute(
            "SELECT date, close, volume FROM global_sovereign_daily WHERE ticker='SPY' ORDER BY date DESC LIMIT 1"
        ).fetchone()
        sov3_sig = f"{r_spy_sig[0]}|{round(float(r_spy_sig[1] or 0), 4)}|{int(float(r_spy_sig[2] or 0))}" if r_spy_sig else ""
    except Exception:
        sov3_sig = ""

    cached_c = None
    cached_o = None
    if os.path.exists(cache_path):
        try:
            with open(cache_path, "rb") as fp:
                cached = pickle.load(fp)
            c_df = cached.get("close")
            o_df = cached.get("open")
            if (
                isinstance(c_df, pd.DataFrame)
                and isinstance(o_df, pd.DataFrame)
                and {"IEF", "TBF", "GLD_DB"}.issubset(c_df.columns)
                and {"IEF", "TBF", "GLD_DB"}.issubset(o_df.columns)
            ):
                cached_c, cached_o = c_df, o_df
                if c_df.index.max() >= req_max and (not sov3_sig or cached.get("sov3_sig") == sov3_sig):
                    return c_df.reindex(dates_idx).ffill(), o_df.reindex(dates_idx).ffill()
        except Exception:
            pass

    use_incremental = (
        cached_c is not None
        and cached_o is not None
        and len(cached_c) >= 4000
        and cached_c.index.min() <= pd.Timestamp("2010-01-01")
    )

    etf_close = pd.DataFrame(index=dates_idx)
    etf_open = pd.DataFrame(index=dates_idx)
    end_str = (req_max + pd.Timedelta(days=3)).strftime("%Y-%m-%d")

    def _fetch_chart_api_series(tk_sym: str, incremental_tail: bool) -> tuple[pd.Series, pd.Series]:
        try:
            if incremental_tail:
                url = f"https://query1.finance.yahoo.com/v8/finance/chart/{tk_sym}?range=2mo&interval=1d"
            else:
                p2 = int(time.time()) + 86400 * 3
                url = f"https://query1.finance.yahoo.com/v8/finance/chart/{tk_sym}?period1=1072915200&period2={p2}&interval=1d"
            r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=15).json()
            res = r["chart"]["result"][0]
            meta = res["meta"]
            tz = ZoneInfo(meta.get("exchangeTimezoneName", "America/New_York"))
            ts_list = res.get("timestamp") or []
            q = (res.get("indicators", {}).get("quote") or [{}])[0]
            adj_arr = ((res.get("indicators", {}).get("adjclose") or [{}])[0]).get("adjclose") or []
            o_raw = q.get("open") or []
            c_raw = q.get("close") or []
            c_dict, o_dict = {}, {}
            for idx_k, ts_v in enumerate(ts_list):
                cv = c_raw[idx_k] if idx_k < len(c_raw) else None
                ov = o_raw[idx_k] if idx_k < len(o_raw) else None
                av = adj_arr[idx_k] if idx_k < len(adj_arr) else cv
                if cv is None or float(cv) <= 0:
                    continue
                cv_f = float(cv)
                av_f = float(av) if (av is not None and float(av) > 0) else cv_f
                ov_f = float(ov) if (ov is not None and float(ov) > 0) else cv_f
                ratio = av_f / cv_f
                d_ts = pd.Timestamp(datetime.fromtimestamp(ts_v, tz).strftime("%Y-%m-%d"))
                c_dict[d_ts] = av_f
                o_dict[d_ts] = ov_f * ratio
            rmp = meta.get("regularMarketPrice")
            rmt = meta.get("regularMarketTime")
            if rmp is not None and rmt:
                d_ts = pd.Timestamp(datetime.fromtimestamp(rmt, tz).strftime("%Y-%m-%d"))
                q_opens = [x for x in o_raw if x is not None]
                raw_o = meta.get("regularMarketOpen") or (q_opens[-1] if q_opens else rmp)
                c_dict[d_ts] = float(rmp)
                o_dict[d_ts] = float(raw_o)
            c_s = pd.Series(c_dict, dtype=float).sort_index()
            o_s = pd.Series(o_dict, dtype=float).sort_index()
            return c_s, o_s
        except Exception as e_api:
            print(f"  ⚠️ SOV3 {tk_sym} Yahoo Chart API fallback warning: {e_api}")
            return pd.Series(dtype=float), pd.Series(dtype=float)

    for tk in ["IEF", "TBF"]:
        c_ser = pd.Series(dtype=float)
        o_ser = pd.Series(dtype=float)
        for attempt in range(2):
            try:
                if use_incremental:
                    d = yf.download(tk, period="2mo", progress=False, auto_adjust=True)
                else:
                    d = yf.download(tk, start="2004-01-01", end=end_str, progress=False, auto_adjust=True)
                if isinstance(d.columns, pd.MultiIndex):
                    d.columns = d.columns.get_level_values(0)
                if not d.empty and not d["Close"].dropna().empty:
                    c_ser = d["Close"].dropna().copy()
                    o_ser = d["Open"].dropna().copy()
                    if getattr(c_ser.index, "tz", None) is not None:
                        c_ser.index = c_ser.index.tz_localize(None)
                    if getattr(o_ser.index, "tz", None) is not None:
                        o_ser.index = o_ser.index.tz_localize(None)
                    break
            except Exception:
                pass
            time.sleep(1.0)

        # Fallback to direct Yahoo Chart API v8 if yf.download failed or lags req_max / live meta
        if c_ser.empty or c_ser.index.max() < req_max or pd.isna(c_ser.iloc[-1]):
            api_c, api_o = _fetch_chart_api_series(tk, incremental_tail=(use_incremental and not c_ser.empty))
            if not api_c.empty:
                c_ser = api_c.combine_first(c_ser) if not c_ser.empty else api_c
                o_ser = api_o.combine_first(o_ser) if not o_ser.empty else api_o

        # Preserve full cached history if available
        if cached_c is not None and tk in cached_c.columns and cached_o is not None and tk in cached_o.columns:
            hist_c = cached_c[tk].dropna()
            hist_o = cached_o[tk].dropna()
            c_ser = c_ser.combine_first(hist_c) if not c_ser.empty else hist_c
            o_ser = o_ser.combine_first(hist_o) if not o_ser.empty else hist_o

        if c_ser.empty:
            raise RuntimeError(f"yfinance failed to download {tk} for SOV3_CASH.")

        etf_close[tk] = c_ser.reindex(dates_idx).ffill()
        etf_open[tk] = o_ser.reindex(dates_idx).ffill()

    df_gld_db = pd.read_sql_query(
        "SELECT date, open, close, adj_close FROM global_sovereign_daily WHERE ticker='GLD' ORDER BY date ASC",
        conn_twse,
    )
    df_gld_db["dt"] = pd.to_datetime(df_gld_db["date"])
    df_gld_db = df_gld_db.drop_duplicates("dt", keep="last").set_index("dt")
    ratio_adj = (df_gld_db["adj_close"] / df_gld_db["close"].replace(0, np.nan)).fillna(1.0)
    etf_close["GLD_DB"] = df_gld_db["adj_close"].reindex(dates_idx).ffill()
    etf_open["GLD_DB"] = (df_gld_db["open"] * ratio_adj).reindex(dates_idx).ffill()

    os.makedirs("pit_cache", exist_ok=True)
    with open(cache_path, "wb") as fp:
        pickle.dump({"close": etf_close, "open": etf_open, "sov3_sig": sov3_sig}, fp, protocol=pickle.HIGHEST_PROTOCOL)
    return etf_close, etf_open

def _build_sov3_cash_series(
    dates_idx: pd.DatetimeIndex,
    gp_s: pd.Series,
    bil_s: pd.Series,
    u10_chg20_s: pd.Series,
    u10_s: pd.Series,
    br_s: pd.Series,
    qqq_p_s: pd.Series,
    etf_close: pd.DataFrame,
    etf_open: pd.DataFrame,
    s_sov: float = 1.0,
) -> tuple[pd.Series, np.ndarray, np.ndarray, np.ndarray, int]:
    """Simulate SOV3_CASH four-quadrant sovereign reserve with t-1 signals -> Open[t] + 5bps execution."""
    n_dates = len(dates_idx)
    bil_r1d = bil_s.values.astype(np.float64)
    g_r1d = gp_s.pct_change().fillna(0.0)
    g_v20 = g_r1d.rolling(20).std() * np.sqrt(252.0)
    g_b60 = (gp_s / (gp_s.rolling(60).mean() + 1e-9)) - 1.0
    g_ma40 = gp_s.rolling(40).mean()
    g_ma60 = gp_s.rolling(60).mean()
    g_ma200 = gp_s.rolling(200).mean()
    g_m1m, g_m3m = gp_s.pct_change(21), gp_s.pct_change(63)
    g_dm1 = ~(((gp_s < g_ma40) & (g_m1m < -0.02)) | (g_m1m < -0.05))
    g_ok = (
        (gp_s > g_ma60) & (gp_s > g_ma200) & (g_m3m > 0.02) & (g_r1d.abs() < 0.08)
        & g_dm1 & (g_v20 <= 0.18) & (g_b60 <= 0.08) & (u10_chg20_s < 0.20)
    ).shift(1).fillna(False).to_numpy(dtype=np.float64)

    ief_p = etf_close["IEF"]
    ief_vol20 = ief_p.pct_change().rolling(20).std() * np.sqrt(252.0)
    ief_bias60 = (ief_p / ief_p.rolling(60).mean()) - 1.0
    ief_m1m, ief_m3m = ief_p.pct_change(21), ief_p.pct_change(63)
    ief_dm1 = ~(((ief_p < ief_p.rolling(40).mean()) & (ief_m1m < -0.01)) | (ief_m1m < -0.02))
    i_ok = (
        (ief_p > ief_p.rolling(60).mean()) & (ief_p > ief_p.rolling(200).mean()) & (ief_m3m > 0.01)
        & ief_dm1 & (ief_vol20 <= 0.072 * s_sov) & (ief_bias60 <= 0.028 * s_sov) & (u10_chg20_s <= 0.04 * s_sov)
    ).shift(1).fillna(False).to_numpy(dtype=np.float64)

    tbf_p = etf_close["TBF"]
    tbf_vol20 = tbf_p.pct_change().rolling(20).std() * np.sqrt(252.0)
    tbf_bias60 = (tbf_p / tbf_p.rolling(60).mean()) - 1.0
    tbf_m1m, tbf_m3m = tbf_p.pct_change(21), tbf_p.pct_change(63)
    tbf_dm1 = ~(((tbf_p < tbf_p.rolling(40).mean()) & (tbf_m1m < -0.02)) | (tbf_m1m < -0.04))
    qqq_b60 = qqq_p_s < qqq_p_s.rolling(60).mean()
    t_ok = (
        ((br_s < 0.65) | qqq_b60)
        & (tbf_p > tbf_p.rolling(60).mean()) & (tbf_p > tbf_p.rolling(200).mean()) & (tbf_m3m > 0.02)
        & tbf_dm1 & (tbf_vol20 <= 0.20 * s_sov) & (tbf_bias60 <= 0.10 * s_sov) & (u10_s > u10_s.rolling(60).mean())
    ).shift(1).fillna(False).to_numpy(dtype=np.float64)

    w_dict = {
        "GLD_DB": g_ok * 0.50,
        "IEF": i_ok * (1.0 - g_ok) * (1.0 - t_ok) * 0.50,
        "TBF": t_ok * (1.0 - g_ok) * (1.0 - i_ok) * 0.50,
    }
    fee = 0.0005
    tot = np.zeros(n_dates, dtype=np.float64)
    prev_w = {k: 0.0 for k in w_dict}
    c_m = {k: etf_close[k].values.astype(np.float64) for k in w_dict}
    o_m = {k: etf_open[k].values.astype(np.float64) for k in w_dict}
    v_m = {}
    for k in w_dict:
        va = np.isfinite(c_m[k]) & (c_m[k] > 0) & np.isfinite(o_m[k]) & (o_m[k] > 0)
        va[0] = False
        va[1:] &= np.isfinite(c_m[k][:-1]) & (c_m[k][:-1] > 0)
        v_m[k] = va

    for t in range(n_dates):
        dr, u_on, u_id = 0.0, 0.0, 0.0
        for k, wa in w_dict.items():
            wt = float(wa[t]) if v_m[k][t] else 0.0
            wp = prev_w[k]
            if wp == 0.0 and wt == 0.0:
                continue
            ct, ot, cp = c_m[k][t], o_m[k][t], (c_m[k][t - 1] if t > 0 else o_m[k][t])
            wc, wb, ws = min(wp, wt), max(0.0, wt - wp), max(0.0, wp - wt)
            dr += wc * (ct / cp - 1.0) + ws * (ot / cp - 1.0) + wb * (ct / ot - 1.0) - (wb + ws) * fee
            u_on += wc + ws
            u_id += wc + wb
            prev_w[k] = wt
        dr += 0.5 * (max(0.0, 1.0 - u_on) + max(0.0, 1.0 - u_id)) * bil_r1d[t]
        tot[t] = dr

    non_gld_days = int(((w_dict["IEF"] > 0) | ((w_dict["TBF"] > 0) & v_m["TBF"])).sum())
    return pd.Series(tot, index=dates_idx), g_ok, i_ok, t_ok * v_m["TBF"], non_gld_days

def _build_r20_nmt_features(
    stk_adj_df: pd.DataFrame,
    stk_open_df: pd.DataFrame,
    io5_mat: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Causal Bilevel Volatility-Equalized Tokenization & Nonlinear Multi-Scale Convergence (R20)."""
    ret1 = stk_adj_df.pct_change(fill_method=None)
    io_raw_1d = (stk_adj_df / stk_open_df.where(stk_open_df > 0)) - 1.0
    io_1d = io_raw_1d.fillna(0.0)
    io8_s = io_1d.rolling(8, min_periods=4).sum().values
    io14_s = io_1d.rolling(14, min_periods=7).sum().values
    io22_s = io_1d.rolling(22, min_periods=11).sum().values
    io34_s = io_1d.rolling(34, min_periods=17).sum().values
    io63_s = io_1d.rolling(63, min_periods=25).sum().values
    rv_d2 = (ret1 ** 2).fillna(0.0)
    rv8 = np.sqrt(rv_d2.rolling(8, min_periods=5).sum()).values
    rv14 = np.sqrt(rv_d2.rolling(14, min_periods=8).sum()).values
    rv22 = np.sqrt(rv_d2.rolling(22, min_periods=12).sum()).values
    rv34 = np.sqrt(rv_d2.rolling(34, min_periods=18).sum()).values
    tau_star = 0.095
    stack_d = np.stack(
        [np.abs(rv8 - tau_star), np.abs(rv14 - tau_star), np.abs(rv22 - tau_star), np.abs(rv34 - tau_star)],
        axis=0,
    )
    stack_io_eq = np.stack(
        [io8_s * (20.0 / 8.0), io14_s * (20.0 / 14.0), io22_s * (20.0 / 22.0), io34_s * (20.0 / 34.0)],
        axis=0,
    )
    best_k = np.argmin(np.nan_to_num(stack_d, nan=999.0), axis=0)
    bilevel_io_eq = np.take_along_axis(stack_io_eq, best_k[None, :, :], axis=0)[0].astype(np.float32)
    nmt_scales_pos = (
        (io5_mat > 0.002).astype(np.float32)
        + (io14_s > 0.008).astype(np.float32)
        + (io34_s > 0.020).astype(np.float32)
        + (io63_s > 0.035).astype(np.float32)
    ) / 4.0
    return bilevel_io_eq, nmt_scales_pos

def _load_or_build_vix_close_series(dates_idx: pd.DatetimeIndex) -> pd.Series:
    """Load cached CBOE VIX close series or refresh from official CBOE CSV (zero lookahead)."""
    cache_path = os.path.join("pit_cache", "r21_exogenous_published_cache.pkl")
    req_end = str(dates_idx[-1].date())
    cached_vix_s = None
    if os.path.exists(cache_path):
        try:
            with open(cache_path, "rb") as fp:
                cached = pickle.load(fp)
            if isinstance(cached.get("vix_df"), pd.DataFrame) and "CLOSE" in cached["vix_df"].columns:
                cached_vix_s = cached["vix_df"]["CLOSE"]
            if (
                cached.get("cache_version") == 1
                and cached.get("max_date") == req_end
                and cached_vix_s is not None
                and len(cached_vix_s) == len(dates_idx)
            ):
                return cached_vix_s
        except Exception:
            pass

    try:
        req = urllib.request.Request(
            "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv",
            headers={"User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            vix_raw = pd.read_csv(io.BytesIO(resp.read()))
        vix_raw["dt"] = pd.to_datetime(vix_raw["DATE"], format="mixed")
        vix_dedup = vix_raw.drop_duplicates("dt", keep="last").set_index("dt")["CLOSE"].sort_index()
        aligned = _causal_align_series(vix_dedup, dates_idx, fill_val=15.0)
        try:
            os.makedirs("pit_cache", exist_ok=True)
            with open(cache_path, "wb") as fp:
                pickle.dump({"cache_version": 1, "max_date": req_end, "vix_df": pd.DataFrame({"CLOSE": aligned})}, fp, protocol=pickle.HIGHEST_PROTOCOL)
        except Exception:
            pass
        return aligned
    except Exception as e_vix:
        if cached_vix_s is not None and not cached_vix_s.empty:
            print(f"  ⚠️ CBOE VIX fetch warning ({e_vix}), falling back to forward-filled cached VIX")
            return _causal_align_series(cached_vix_s, dates_idx, fill_val=15.0)
        raise

def _build_r21_vf_z60(
    stk_adj_df: pd.DataFrame,
    elig_arr_in: np.ndarray,
    vix_c_s: pd.Series,
    dates_idx: pd.DatetimeIndex,
    cols: list[str],
    us_col_mask: np.ndarray,
) -> np.ndarray:
    """Causal Option-Fear Beta (vf_z60): vol-standardized 60D excess return sensitivity on VIX spike days (R21)."""
    n_dates, n_cols = len(dates_idx), len(cols)
    vix_c = vix_c_s.ffill().fillna(15.0)
    el_df = pd.DataFrame(elig_arr_in, index=dates_idx, columns=cols)
    ret_1d = stk_adj_df.pct_change(fill_method=None).clip(-0.25, 0.25).fillna(0.0)
    us_mkt_ret = ret_1d.loc[:, us_col_mask].where(el_df.loc[:, us_col_mask]).mean(axis=1).fillna(0.0)
    tw_mkt_ret = ret_1d.loc[:, ~us_col_mask].where(el_df.loc[:, ~us_col_mask]).mean(axis=1).fillna(0.0)
    ex_ret = ret_1d.copy()
    ex_ret.loc[:, us_col_mask] = ret_1d.loc[:, us_col_mask].sub(us_mkt_ret, axis=0)
    ex_ret.loc[:, ~us_col_mask] = ret_1d.loc[:, ~us_col_mask].sub(tw_mkt_ret, axis=0)
    stk_sd60 = ex_ret.rolling(60, min_periods=20).std().fillna(0.02).clip(lower=0.008).values.astype(np.float32)

    vix_d1 = vix_c.diff(1).fillna(0.0)
    vix_sd60 = vix_d1.rolling(60, min_periods=20).std().fillna(1.2).clip(lower=0.6)
    v_us = (vix_d1 >= 0.75 * vix_sd60).astype(float)
    v_tw = v_us.shift(1).fillna(0.0)

    m = np.zeros((n_dates, n_cols), dtype=np.float32)
    m[:, us_col_mask] = v_us.values.astype(np.float32)[:, None]
    m[:, ~us_col_mask] = v_tw.values.astype(np.float32)[:, None]
    m_df = pd.DataFrame(m, index=dates_idx, columns=cols)
    in_s = (ex_ret * m_df).rolling(60, min_periods=15).sum()
    in_n = m_df.rolling(60, min_periods=15).sum()
    ot_s = (ex_ret * (1.0 - m_df)).rolling(60, min_periods=15).sum()
    ot_n = (1.0 - m_df).rolling(60, min_periods=15).sum()
    vf_exr60 = np.where(in_n >= 3, in_s / (in_n + 1.0) - ot_s / (ot_n + 1.0), 0.0).astype(np.float32)
    return (vf_exr60 / stk_sd60).astype(np.float32)

def main():
    print("=" * 80)
    print("🚀 G12-PIT Sovereign 逐筆詳細進出全景歷史資料庫生成中...")
    print("=" * 80)

    tw_zero = build_zero_omission_tw_0050_0051_pit()
    env = prepare_clean_1725_pit_env()

    cols = env["all_open_tickers"]
    idx = env["stk_adj"].index
    us_tickers = env["us_tickers"]
    pit_tw = env["pit_tw"]

    in_0050_0051_pit = tw_zero["in_0050_0051_pit"].reindex(index=idx, columns=pit_tw).ffill().fillna(False)

    conn_twse = sqlite3.connect("tw_stock.db")
    pit_tw_ids = [s.replace(".TW", "") for s in pit_tw]
    ph_all = ",".join(["?"] * len(pit_tw_ids))
    df_twse_daily = pd.read_sql_query(
        f"""
        SELECT date, stock_id, trade_value
        FROM daily_stock
        WHERE stock_id IN ({ph_all})
          AND market_type IN ('上市', 'TWSE')
        """,
        conn_twse,
        params=pit_tw_ids,
    )

    df_twse_daily["dt"] = pd.to_datetime(df_twse_daily["date"], format="%Y%m%d", errors="coerce")
    df_twse_daily = df_twse_daily.dropna(subset=["dt"]).drop_duplicates(subset=["dt", "stock_id"], keep="last")
    df_twse_daily["ticker"] = df_twse_daily["stock_id"] + ".TW"
    piv_twse_val = df_twse_daily.pivot(index="dt", columns="ticker", values="trade_value").reindex(index=idx, columns=pit_tw).fillna(0.0)
    is_twse_listed_pit = (piv_twse_val > 0).rolling(20, min_periods=1).max() > 0
    twse_adv60 = piv_twse_val.rolling(60, min_periods=15).mean()
    twse_rk_pit = twse_adv60.where(is_twse_listed_pit).rank(axis=1, ascending=False, method="min")

    tw_base_0050_0051 = (
        in_0050_0051_pit
        & is_twse_listed_pit
        & (twse_rk_pit <= 30)
        & (env["avg_order_rk"][pit_tw] <= 30)
        & (env["raw_px_tw"][pit_tw] >= 50.0)
        & (env["pe_mat"][pit_tw] > 0)
        & (env["pe_mat"][pit_tw] <= 45.0)
        & ((~env["roe_mat"][pit_tw].notna()) | (env["roe_mat"][pit_tw] >= 20.0))
        & ((~env["roe_mat"][pit_tw].notna()) | (env["tr20_mat"][pit_tw] > 0.001) | (env["fr20_mat"][pit_tw] > 0.002))
        & (env["io_20"][pit_tw] > -0.10)
        & (env["fip_126"][pit_tw] > 0.05)
    )
    elig_base = pd.DataFrame(False, index=idx, columns=cols)
    elig_base[us_tickers] = env["us_pit_elig_base"] & (env["us_rk_pit"] <= 100)
    elig_base[pit_tw] = tw_base_0050_0051

    g9_sec = fops.make_g9_secondary_mult(env)
    macro_g11 = make_pit_macro_fn(c4_cap=0.45, c5_cap=1.0, c6_cap=0.20, u10_thr=0.22, qb_thr=22.0)

    stk_adj = env["stk_adj"][cols]
    stk_open = env["stk_open"][cols]
    stk_high = env["stk_high"][cols]
    stk_low = env["stk_low"][cols]
    stk_vol = env["stk_vol"][cols]

    ma20 = env["ma20"][cols]
    ma60 = env["ma60"][cols]
    ma200 = env["ma200"][cols]

    bias20 = ((stk_adj / (ma20 + 1e-9)) - 1.0).fillna(0.0).astype(np.float32)
    bias60 = env["bias60"][cols]
    high20 = stk_high.rolling(20, min_periods=5).max()
    low20 = stk_low.rolling(20, min_periods=5).min()
    dd20 = ((stk_adj / (high20 + 1e-9)) - 1.0).fillna(0.0).astype(np.float32)

    mom12m = env["mom12m"][cols]
    r_mom10 = stk_adj.pct_change(10).fillna(0.0).astype(np.float32)
    r_mom5 = stk_adj.pct_change(5).fillna(0.0).astype(np.float32)
    fip_252 = env["fip_252"][cols]
    io_20 = env["io_20"][cols]
    io_5 = env["io_5"][cols]

    dvol = (stk_adj * stk_vol).fillna(0.0)
    turnover_growth = ((dvol.rolling(20, min_periods=5).mean() / (dvol.rolling(60, min_periods=15).mean() + 1.0)) - 1.0).fillna(0.0).astype(np.float32)

    high_60 = stk_high.rolling(60, min_periods=20).max()
    low_60 = stk_low.rolling(60, min_periods=20).min()
    sustain_20d = (stk_adj >= high_60 * 0.97).astype(np.float32).rolling(20, min_periods=5).mean().fillna(0.0).astype(np.float32)
    comp_ratio = (((high20 - low20) / (stk_adj + 1e-6)).fillna(0.25) / (((high_60 - low_60) / (stk_adj + 1e-6)).fillna(0.35) + 1e-6)).astype(np.float32)

    daily_ret = stk_adj.pct_change().fillna(0.0)
    down_sq_60 = (daily_ret.clip(upper=0.0) ** 2).rolling(60, min_periods=20).mean()
    sortino_60 = ((daily_ret.rolling(60, min_periods=20).mean() / (np.sqrt(down_sq_60) + 1e-6)) * np.sqrt(252.0)).fillna(0.0).astype(np.float32)
    down_sq_20 = (daily_ret.clip(upper=0.0) ** 2).rolling(20, min_periods=10).mean()
    down_vol_20 = (np.sqrt(down_sq_20) * np.sqrt(252.0)).fillna(0.30).astype(np.float32)

    vcp_condition = (sustain_20d >= 0.45) & (comp_ratio <= 0.65) & (sortino_60 >= 1.5) & (turnover_growth > 0.0) & (io_20 > 0.0)

    dist_veto_g10 = np.where((stk_adj < ma20) & (io_5 < -0.01), 0.70, 1.0)
    is_mega_us = pd.DataFrame(False, index=idx, columns=cols)
    is_mega_us[us_tickers] = (env["us_rk_pit"] <= 100).fillna(False)

    fip_cond = (fip_252 > 0.08) | is_mega_us
    coiled_mask = (mom12m > 0.65) & fip_cond & (dd20 >= -0.12) & (dd20 <= -0.03) & (bias20 >= -0.03) & (bias20 <= 0.04) & (io_20 > -0.02)
    coiled_spring_g11 = np.where(coiled_mask, 1.12, 1.0)
    score_g11 = (env["s_g5_open"][cols] * dist_veto_g10 * coiled_spring_g11).astype(np.float32)

    # [Strict Pruned: 拔除負貢獻 L03B_FRINGE_PEN 尾端追高降權]
    # 1. VCP 波動收斂加分 (×1.04)
    # 2. 超級巨頭領頭羊 (US Rank<=30 / TW Rank<=10) 潛龍回檔蹲點加乘 (×1.06, t=+3.74 / -5.03)
    is_super_mega = pd.DataFrame(False, index=idx, columns=cols)
    is_super_mega[us_tickers] = (env["us_rk_pit"] <= 30).fillna(False)
    is_super_mega[pit_tw] = (twse_rk_pit <= 10).fillna(False)

    exp262_base_mult = np.where(vcp_condition, 1.04, 1.0).astype(np.float32)
    m_coiled_plus_mega = np.where(coiled_mask.values & is_super_mega.values, 1.06, 1.0).astype(np.float32)
    champ_score_arr = ((score_g11 * exp262_base_mult).values * m_coiled_plus_mega).astype(np.float32)

    data4 = env["data4"]
    dates_idx = stk_adj.index
    dt_to_pos = {d: i for i, d in enumerate(dates_idx)}

    px_adj_arr = stk_adj.values
    px_open_arr = stk_open.values
    px_low_arr = stk_low.values
    ma20_arr = ma20.values
    ma60_arr = ma60.values
    ma200_arr = ma200.values
    bias60_arr = ((stk_adj / (ma60 + 1e-9)) - 1.0).fillna(0.0).values.astype(np.float32)
    sustain_arr = sustain_20d.values
    rmom10_arr = stk_adj.pct_change(10, fill_method=None).fillna(0.0).values.astype(np.float32)
    rmom20_arr = stk_adj.pct_change(20, fill_method=None).fillna(0.0).values.astype(np.float32)
    rmom5_arr = stk_adj.pct_change(5, fill_method=None).fillna(0.0).values.astype(np.float32)
    daily_ret_arr = daily_ret.values.astype(np.float32)
    down_vol20_arr = down_vol_20.values.astype(np.float32)
    io20_arr = io_20.values
    io5_arr = io_5.values
    churn_arr = env["churn_exhaustion"][cols].values
    elig_arr = elig_base.values
    # 🌟 [R14 P2: SEC-VOL1] 二階狙擊手下行半波動率純化 (僅調整 Rank #2~#5 內部排序，100% 不動 Rank #1 與連任保護帶)
    _sec_vol_m = np.where(
        (down_vol20_arr <= 0.22) & (io20_arr >= 0.01), 1.05,
        np.where((down_vol20_arr > 0.42) & (io20_arr <= 0.01), 0.92, 1.0)
    )
    sec_arr = np.clip(g9_sec[cols].values * _sec_vol_m, 0.82, 1.18).astype(np.float32)

    # 🌟 George & Hwang (2004 JF) 52-Week High Proximity & Segal et al. (2015 JFE) Good-vs-Bad Semivariance
    high_252_arr = stk_high.rolling(252, min_periods=60).max().values.astype(np.float32)
    prox_52w_arr = (px_adj_arr / (high_252_arr + 1e-9)).astype(np.float32)
    up_sq_20 = (daily_ret.clip(lower=0.0) ** 2).rolling(20, min_periods=10).mean()
    up_vol20_arr = (np.sqrt(up_sq_20) * np.sqrt(252.0)).fillna(0.30).values.astype(np.float32)
    good_bad_vol_ratio_arr = (up_vol20_arr / (down_vol20_arr + 0.05)).astype(np.float32)

    # 🌟 3-in-1 動能微結構濾網 (12M × 3M × 1M 死貓跳懲罰 + 爆量派發懲罰 + 量價收斂高勝率加分)
    mom12m_arr = mom12m.values.astype(np.float32)
    mom6m_arr = stk_adj.pct_change(126, fill_method=None).fillna(0.0).values.astype(np.float32)
    nm_7_12_arr = (((1.0 + mom12m_arr) / (1.0 + np.maximum(mom6m_arr, -0.80))) - 1.0).astype(np.float32)
    dd20_arr = dd20.values.astype(np.float32)
    mom3m_arr = stk_adj.pct_change(63, fill_method=None).fillna(0.0).values.astype(np.float32)
    mom1m_arr = stk_adj.pct_change(21, fill_method=None).fillna(0.0).values.astype(np.float32)
    up_vol_df = stk_vol.where(daily_ret > 0, np.nan).rolling(20, min_periods=3).mean()
    dn_vol_df = stk_vol.where(daily_ret < 0, np.nan).rolling(20, min_periods=3).mean()
    vol_ratio_20d_arr = (up_vol_df / (dn_vol_df + 1.0)).fillna(1.0).clip(0.2, 5.0).values.astype(np.float32)
    vol20_v = stk_vol.rolling(20, min_periods=5).mean().values
    vol60_v = stk_vol.rolling(60, min_periods=15).mean().values
    vol_surge_arr = (vol20_v / (vol60_v + 1.0)).astype(np.float32)

    # 預先載入嚴格 Point-In-Time (filed <= t_date) 當期已公告財報成長矩陣 (SEC EDGAR 10-Q/10-K + 台股季報三率/月營收)
    from pit_fundamental_service import load_or_build_pit_fund_matrices, auto_refresh_live_candidates_sec_edgar
    _fcache = load_or_build_pit_fund_matrices(dates_idx, cols)
    rev_yoy_mat = _fcache["rev_yoy_mat"]
    rev_acc_mat = _fcache["rev_acc_mat"]
    mgn_exp_mat = _fcache["mgn_exp_mat"]
    surp_mat = _fcache["surp_mat"]
    f_score_mat = _fcache["f_score_mat"]

    # [Strict Pruned: 拔除負貢獻 L04B_DEAD_CAT 死貓跳懲罰] 保留爆量派發 × 量價收斂 × 極值力竭 × 假突破攔截
    vol_blowoff_mask = (vol_surge_arr > 1.60) & (io5_arr < 0.0)
    high_wr_bonus_mask = (vol_ratio_20d_arr >= 1.15) & (down_vol20_arr <= 0.28) & (io20_arr > 0.01)
    # 🌟 5日極值收高力竭阻尼 (Bogousslavsky 2021 JFE × Jegadeesh 1990 JF: CLV_5D > 0.80 & Ret_5D > 10% & Bias60 > 25% ➔ ×0.85)
    hl_range_df = (stk_high - stk_low).replace(0, np.nan)
    clv_daily_df = ((stk_adj - stk_low) / (hl_range_df + 1e-9)).clip(0.0, 1.0).fillna(0.5)
    clv5_arr = clv_daily_df.rolling(5, min_periods=2).mean().fillna(0.5).values.astype(np.float32)
    climax_exhaust_mask = (clv5_arr > 0.80) & (rmom5_arr > 0.10) & (bias60_arr > 0.25)
    # 🌟 假突破散戶追高攔截 (Lehmann 1990 QJE × Lou 2019 JFE: Ret_5D >= 6% & IO_20 <= -1% & 無財報支撐 ➔ ×0.90)
    fake_breakout_mask = (rmom5_arr >= 0.06) & (io20_arr <= -0.01) & (np.nan_to_num(f_score_mat, nan=0.0) <= 0.0)
    mult_3in1 = (
        np.where(vol_blowoff_mask, 0.75, 1.0)
        * np.where(high_wr_bonus_mask, 1.05, 1.0)
        * np.where(climax_exhaust_mask, 0.85, 1.0)
        * np.where(fake_breakout_mask, 0.90, 1.0)
    ).astype(np.float32)
    score_arr = (champ_score_arr * mult_3in1).astype(np.float32)
    min_score_thr = 0.28

    global_breadth = data4["global_breadth"]
    # 🌟 [R14 P3: CSH-DM1] 主權避險現金池黃金破位流動性保護鎖 (嚴格 t-1 訊號：當 GLD<MA40 & 1M<-2% 或 1M<-5% 時切回 100% BIL 短債)
    _df_sov_cb = pd.read_sql_query(
        "SELECT date, ticker, adj_close FROM global_sovereign_daily WHERE ticker IN ('GLD', 'BIL') ORDER BY date ASC",
        conn_twse,
    )
    _df_sov_cb["dt"] = pd.to_datetime(_df_sov_cb["date"])
    _piv_sov_cb = _df_sov_cb.pivot(index="dt", columns="ticker", values="adj_close").reindex(dates_idx).ffill()
    _gld_p_s = _piv_sov_cb["GLD"]
    _bil_r1d_s = _piv_sov_cb["BIL"].pct_change().fillna(0.00008).clip(-0.01, 0.01)
    _gld_ma40_s = _gld_p_s.rolling(40).mean()
    _gld_m1m_s = _gld_p_s.pct_change(21)
    _csh_dm1_ok = (~(((_gld_p_s < _gld_ma40_s) & (_gld_m1m_s < -0.02)) | (_gld_m1m_s < -0.05))).shift(1).fillna(True).values
    safe_cash_ret = pd.Series(np.where(_csh_dm1_ok, data4["safe_cash_ret"].values, _bil_r1d_s.values), index=dates_idx)
    us10y_series = data4["us10y_series"]
    qqq_bias = data4["qqq_bias_dict"][500]
    qqq_p = data4["px_adj"]["QQQ"]
    qqq_ma60 = data4["qqq_ma60"]
    all_dates = data4["all_dates"]

    is_tw_arr = np.array([c_sym.endswith(".TW") for c_sym in cols])
    fee_buy_arr = np.where(is_tw_arr, 0.001425 * 0.28, 0.0005)
    fee_sell_arr = np.where(is_tw_arr, (0.001425 * 0.28) + 0.003, 0.0005)

    drift_tol = 0.12
    macro_cap = 0.35
    base_weights = [0.52, 0.24, 0.24]
    pool_k = 5
    tenure_max_rk = 5

    # 🌟 實裝方案 S3 (S1/S2/Beta)：雙層完整能源與裂解價差下行排雷閥門
    df_mac = pd.read_sql_query(
        "SELECT date, oil_wti, gasoline, heating_oil, crack_spread_321 FROM macro_indicators ORDER BY date ASC",
        conn_twse,
    )
    df_mac["dt"] = pd.to_datetime(df_mac["date"], format="%Y%m%d", errors="coerce")
    df_mac = df_mac.dropna(subset=["dt"]).drop_duplicates(subset=["dt"], keep="last").set_index("dt")
    df_mac.index = df_mac.index.astype(dates_idx.dtype)

    cl_s = df_mac["oil_wti"].reindex(dates_idx).ffill()
    rb_s = df_mac["gasoline"].reindex(dates_idx).ffill()
    ho_s = df_mac["heating_oil"].reindex(dates_idx).ffill()
    cl_ma20_s = cl_s.rolling(20, min_periods=10).mean()
    crack_s = (2.0 * rb_s * 42.0 + 1.0 * ho_s * 42.0 - 3.0 * cl_s) / 3.0
    crack_ma20_s = crack_s.rolling(20, min_periods=10).mean()
    crack_dd20_s = (crack_s / crack_s.rolling(20, min_periods=10).max() - 1.0).fillna(0.0)
    crack_ret20_s = crack_s.pct_change(20).fillna(0.0)

    cl_ret = cl_s.pct_change().fillna(0.0).clip(-0.15, 0.15)
    crack_diff = (crack_s.diff() / (crack_ma20_s.abs() + 5.0)).fillna(0.0).clip(-0.20, 0.20)
    energy_factor_ret = (0.5 * cl_ret + 0.5 * crack_diff).astype(np.float32)
    stk_ret_clean = daily_ret.clip(-0.20, 0.20)
    energy_corr_60 = stk_ret_clean.rolling(60, min_periods=30).corr(energy_factor_ret).fillna(0.0).astype(np.float32).values

    PURE_REFINERS_SET = {"MPC", "VLO", "PSX", "TSO", "SUN", "HFC", "DINO", "6505.TW"}
    UPSTREAM_CRUDE_SET = {"XOM", "CVX", "COP", "OXY", "SLB", "HAL", "DVN", "EOG", "HES", "MRO", "FANG", "APA", "BKR"}
    refiner_col_mask = np.array([c_sym in PURE_REFINERS_SET for c_sym in cols], dtype=bool)
    upstream_col_mask = np.array([c_sym in UPSTREAM_CRUDE_SET for c_sym in cols], dtype=bool)
    upstream_indices = np.where(upstream_col_mask)[0]

    cond_s1_crack_veto = ((crack_s < crack_ma20_s) & (crack_dd20_s <= -0.15) & (crack_ret20_s <= -0.10)).fillna(False).values
    cond_s2a_oil_veto = ((crack_ma20_s >= 25.0) & (crack_s < crack_ma20_s) & (crack_dd20_s <= -0.18) & (cl_s < cl_ma20_s)).fillna(False).values
    cond_s2b_macro = ((crack_s < crack_ma20_s) & (crack_dd20_s <= -0.20)).fillna(False).values

    veto_s1_arr = np.zeros_like(elig_arr, dtype=bool)
    for _t_i in range(len(dates_idx)):
        if cond_s1_crack_veto[_t_i]:
            veto_s1_arr[_t_i, refiner_col_mask] = True
        if cond_s2a_oil_veto[_t_i]:
            veto_s1_arr[_t_i, upstream_col_mask] = True
        if cond_s2b_macro[_t_i]:
            for _c_i in upstream_indices:
                if mom12m_arr[_t_i, _c_i] >= 0.75 and mom3m_arr[_t_i, _c_i] >= 0.25:
                    veto_s1_arr[_t_i, _c_i] = True
        if cond_s2a_oil_veto[_t_i] or (cond_s1_crack_veto[_t_i] and cl_s.iloc[_t_i] < cl_ma20_s.iloc[_t_i]):
            veto_s1_arr[_t_i, energy_corr_60[_t_i] >= 0.32] = True

    # 🌟 R12 跨市場 23 功能性產業族群輪動矩陣 (Moskowitz & Grinblatt 1999 JF × Ehsani & Linnainmaa 2022 JF)
    with open("industry_map.json", "r", encoding="utf-8") as _f_im:
        _imap = json.load(_f_im)

    _US_HIST_OVERRIDE = {
        "ANTM": ("Healthcare", "Healthcare Plans"), "MRO": ("Energy", "Oil & Gas E&P"),
        "X": ("Basic Materials", "Steel"), "JNPR": ("Technology", "Communication Equipment"),
        "HES": ("Energy", "Oil & Gas E&P"), "GPS": ("Consumer Cyclical", "Apparel Retail"),
        "WBA": ("Healthcare", "Drug Manufacturers"), "ATVI": ("Communication Services", "Electronic Gaming & Multimedia"),
        "TWTR": ("Communication Services", "Internet Content & Information"), "ABMD": ("Healthcare", "Medical Devices"),
        "FISV": ("Technology", "Information Technology Services"), "XLNX": ("Technology", "Semiconductors"),
        "ALTR": ("Technology", "Semiconductors"), "BRCM": ("Technology", "Semiconductors"),
        "LLTC": ("Technology", "Semiconductors"), "NVLS": ("Technology", "Semiconductor Equipment & Materials"),
        "SNDK": ("Technology", "Computer Hardware"), "CELG": ("Healthcare", "Biotechnology"),
        "ALXN": ("Healthcare", "Biotechnology"), "AGN": ("Healthcare", "Drug Manufacturers"),
        "MYL": ("Healthcare", "Drug Manufacturers"), "ESRX": ("Healthcare", "Healthcare Plans"),
        "AET": ("Healthcare", "Healthcare Plans"), "ABC": ("Healthcare", "Medical Distribution"),
        "GMCR": ("Consumer Defensive", "Packaged Foods"), "MON": ("Basic Materials", "Agricultural Inputs"),
        "PCP": ("Industrials", "Aerospace & Defense"), "RTN": ("Industrials", "Aerospace & Defense"),
        "LLL": ("Industrials", "Aerospace & Defense"), "COL": ("Industrials", "Aerospace & Defense"),
        "CAM": ("Energy", "Oil & Gas Equipment & Services"), "DO": ("Energy", "Oil & Gas Drilling"),
        "NE": ("Energy", "Oil & Gas Drilling"), "ESV": ("Energy", "Oil & Gas Drilling"),
        "CHK": ("Energy", "Oil & Gas E&P"), "SWN": ("Energy", "Oil & Gas E&P"),
        "RRC": ("Energy", "Oil & Gas E&P"), "MUR": ("Energy", "Oil & Gas E&P"),
        "NBL": ("Energy", "Oil & Gas E&P"), "APC": ("Energy", "Oil & Gas E&P"),
        "PXD": ("Energy", "Oil & Gas E&P"), "CXO": ("Energy", "Oil & Gas E&P"),
        "CNX": ("Energy", "Oil & Gas E&P"), "ANR": ("Energy", "Thermal Coal"),
        "BTU": ("Energy", "Thermal Coal"), "SUN": ("Energy", "Oil & Gas Refining & Marketing"),
        "TSO": ("Energy", "Oil & Gas Refining & Marketing"), "HFC": ("Energy", "Oil & Gas Refining & Marketing"),
        "ANDV": ("Energy", "Oil & Gas Refining & Marketing"), "EMC": ("Technology", "Computer Hardware"),
        # [R14 D1] 補齊 134 檔歷史 S&P 500 下市/併購公司精確 GICS 產業歸類 (共 182 檔，消除 G_UNCLASSIFIED 盲區)
        "COG": ("Energy", "Oil & Gas E&P"), "CTRA": ("Energy", "Oil & Gas E&P"), "DNR": ("Energy", "Oil & Gas E&P"),
        "NFX": ("Energy", "Oil & Gas E&P"), "QEP": ("Energy", "Oil & Gas E&P"), "STR": ("Energy", "Oil & Gas E&P"),
        "WLL": ("Energy", "Oil & Gas E&P"), "WPX": ("Energy", "Oil & Gas E&P"), "XEC": ("Energy", "Oil & Gas E&P"),
        "MEE": ("Energy", "Thermal Coal"),
        "CNXT": ("Technology", "Semiconductors"), "LSI": ("Technology", "Semiconductors"),
        "MXIM": ("Technology", "Semiconductors"), "NSM": ("Technology", "Semiconductors"),
        "WFR": ("Technology", "Semiconductors"),
        "ANSS": ("Technology", "Software"), "CA": ("Technology", "Software"), "CDAY": ("Technology", "Software"),
        "CERN": ("Technology", "Software"), "CSC": ("Technology", "Information Technology Services"),
        "CSRA": ("Technology", "Information Technology Services"), "CTXS": ("Technology", "Software"),
        "FI": ("Technology", "Information Technology Services"), "FLT": ("Technology", "Information Technology Services"),
        "MFE": ("Technology", "Software"), "NCR": ("Technology", "Computer Hardware"),
        "NLOK": ("Technology", "Software"), "NUAN": ("Technology", "Software"), "PSFT": ("Technology", "Software"),
        "SPLK": ("Technology", "Software"), "SUNW": ("Technology", "Computer Hardware"),
        "SLR": ("Technology", "Electronic Components"), "MOLX": ("Technology", "Electronic Components"),
        "TLAB": ("Technology", "Communication Equipment"), "CMVT": ("Technology", "Software"),
        "SAI": ("Technology", "Information Technology Services"), "ARC": ("Technology", "Software"),
        "AMLN": ("Healthcare", "Biotechnology"), "BGEN": ("Healthcare", "Biotechnology"),
        "CHIR": ("Healthcare", "Biotechnology"), "COV": ("Healthcare", "Medical Devices"),
        "CTLT": ("Healthcare", "Drug Manufacturers"), "CVH": ("Healthcare", "Healthcare Plans"),
        "ENDP": ("Healthcare", "Drug Manufacturers"), "EVHC": ("Healthcare", "Healthcare Plans"),
        "HOLX": ("Healthcare", "Medical Devices"), "LNCR": ("Healthcare", "Healthcare Plans"),
        "MEDI": ("Healthcare", "Biotechnology"), "MLNM": ("Healthcare", "Biotechnology"),
        "MNK": ("Healthcare", "Drug Manufacturers"), "PDCO": ("Healthcare", "Medical Distribution"),
        "PKI": ("Healthcare", "Diagnostics & Research"), "PLL": ("Industrials", "Specialty Industrial Machinery"),
        "RX": ("Healthcare", "Diagnostics & Research"), "SGEN": ("Healthcare", "Biotechnology"),
        "SHPG": ("Healthcare", "Drug Manufacturers"), "VAR": ("Healthcare", "Medical Devices"),
        "ABK": ("Financial Services", "Insurance"), "AGC": ("Financial Services", "Insurance"),
        "BK": ("Financial Services", "Asset Management"), "CBH": ("Financial Services", "Banks"),
        "CMA": ("Financial Services", "Banks"), "DFS": ("Financial Services", "Credit Services"),
        "DNB": ("Financial Services", "Financial Data"), "ETFC": ("Financial Services", "Capital Markets"),
        "FRC": ("Financial Services", "Banks"), "INFO": ("Financial Services", "Financial Data"),
        "JP": ("Financial Services", "Insurance"), "LM": ("Financial Services", "Asset Management"),
        "MMC": ("Financial Services", "Insurance"), "NYX": ("Financial Services", "Capital Markets"),
        "ONE": ("Financial Services", "Banks"), "PBCT": ("Financial Services", "Banks"),
        "RE": ("Financial Services", "Insurance"), "SAF": ("Financial Services", "Insurance"),
        "SIVB": ("Financial Services", "Banks"), "SNV": ("Financial Services", "Banks"),
        "SUB": ("Financial Services", "Banks"), "WLTW": ("Financial Services", "Insurance"),
        "XL": ("Financial Services", "Insurance"), "ADS": ("Financial Services", "Credit Services"),
        "AL": ("Basic Materials", "Aluminum"), "ARNC": ("Basic Materials", "Aluminum"),
        "MTL": ("Basic Materials", "Steel"), "RYI": ("Basic Materials", "Steel"),
        "GRA": ("Basic Materials", "Specialty Chemicals"), "GLK": ("Basic Materials", "Specialty Chemicals"),
        "BLL": ("Consumer Cyclical", "Packaging"), "BMS": ("Consumer Cyclical", "Packaging"),
        "SEE": ("Consumer Cyclical", "Packaging"), "WRK": ("Consumer Cyclical", "Packaging"),
        "CBE": ("Industrials", "Electrical Equipment"), "FBHS": ("Industrials", "Building Products"),
        "FLIR": ("Industrials", "Aerospace & Defense"), "GR": ("Industrials", "Aerospace & Defense"),
        "KSU": ("Industrials", "Railroads"), "NAV": ("Industrials", "Trucking"),
        "SRCL": ("Industrials", "Waste Management"), "YRCW": ("Industrials", "Trucking"),
        "AYE": ("Utilities", "Utilities"), "EFU": ("Utilities", "Utilities"),
        "KSE": ("Utilities", "Utilities"), "SCG": ("Utilities", "Utilities"),
        "DRE": ("Real Estate", "REIT"), "PEAK": ("Real Estate", "REIT"), "PCH": ("Real Estate", "REIT"),
        "AT": ("Communication Services", "Telecom Services"), "CBB": ("Communication Services", "Telecom Services"),
        "LEAP": ("Communication Services", "Telecom Services"), "NIHD": ("Communication Services", "Telecom Services"),
        "CVG": ("Communication Services", "Telecom Services"), "DISCA": ("Communication Services", "Entertainment"),
        "DISCK": ("Communication Services", "Entertainment"), "DISH": ("Communication Services", "Entertainment"),
        "IAC": ("Communication Services", "Internet Content"), "IPG": ("Communication Services", "Advertising"),
        "LSXMA": ("Communication Services", "Entertainment"), "LSXMK": ("Communication Services", "Entertainment"),
        "MDP": ("Communication Services", "Publishing"), "NLSN": ("Industrials", "Consulting"),
        "SNI": ("Communication Services", "Entertainment"), "TGNA": ("Communication Services", "Broadcasting"),
        "TRB": ("Communication Services", "Publishing"), "TWX": ("Communication Services", "Entertainment"),
        "VIAC": ("Communication Services", "Entertainment"), "VMED": ("Communication Services", "Telecom Services"),
        "ABS": ("Consumer Defensive", "Grocery"), "SVU": ("Consumer Defensive", "Grocery"),
        "CCE": ("Consumer Defensive", "Beverages"), "HNZ": ("Consumer Defensive", "Packaged Foods"),
        "K": ("Consumer Defensive", "Packaged Foods"), "UN": ("Consumer Defensive", "Household Products"),
        "UST": ("Consumer Defensive", "Tobacco"), "RAD": ("Consumer Defensive", "Drug Retailers"),
        "BBBY": ("Consumer Cyclical", "Specialty Retail"), "BIG": ("Consumer Cyclical", "Discount Stores"),
        "CTB": ("Consumer Cyclical", "Auto Parts"), "FL": ("Consumer Cyclical", "Apparel Retail"),
        "HBI": ("Consumer Cyclical", "Apparel"), "IGT": ("Consumer Cyclical", "Gambling"),
        "JNY": ("Consumer Cyclical", "Apparel"), "JWN": ("Consumer Cyclical", "Department Stores"),
        "LUB": ("Consumer Cyclical", "Restaurants"), "ODP": ("Consumer Cyclical", "Specialty Retail"),
        "PBY": ("Consumer Cyclical", "Auto Parts"), "PETM": ("Consumer Cyclical", "Specialty Retail"),
        "QRTEA": ("Consumer Cyclical", "Internet Retail"), "RSH": ("Consumer Cyclical", "Specialty Retail"),
        "TIF": ("Consumer Cyclical", "Luxury Goods"), "TSG": ("Consumer Cyclical", "Gambling"),
        "TUP": ("Consumer Cyclical", "Household"), "WYND": ("Consumer Cyclical", "Lodging"),
        "ATGE": ("Consumer Defensive", "Education"),
        # [R14 Full-503 S&P 500 & Delisted GICS Complete Alignment — 0 G_UNCLASSIFIED]
        "APP": ("Communication Services", "Advertising Agencies"),
        "BALL": ("Consumer Cyclical", "Packaging & Containers"),
        "BBI": ("Consumer Cyclical", "Specialty Retail"),
        "BBWI": ("Consumer Cyclical", "Specialty Retail"),
        "BE": ("Industrials", "Electrical Equipment & Parts"),
        "BF-B": ("Consumer Defensive", "Beverages - Wineries & Distilleries"),
        "BF.B": ("Consumer Defensive", "Beverages - Wineries & Distilleries"),
        "BFO": ("Consumer Defensive", "Packaged Foods"),
        "BMC": ("Technology", "Software"),
        "BRK.B": ("Financial Services", "Insurance - Diversified"),
        "CEN": ("Technology", "Software"),
        "COIN": ("Financial Services", "Capital Markets"),
        "CPAY": ("Technology", "Software - Infrastructure"),
        "DAY": ("Technology", "Software - Application"),
        "EG": ("Financial Services", "Insurance - Reinsurance"),
        "ELV": ("Healthcare", "Healthcare Plans"),
        "EXE": ("Energy", "Oil & Gas E&P"),
        "FB": ("Communication Services", "Internet Content & Information"),
        "FDXF": ("Industrials", "Integrated Freight & Logistics"),
        "FMCN": ("Communication Services", "Advertising Agencies"),
        "GAS": ("Utilities", "Utilities - Regulated Gas"),
        "GSX": ("Industrials", "Specialty Industrial Machinery"),
        "HAR": ("Technology", "Consumer Electronics"),
        "HI": ("Industrials", "Specialty Industrial Machinery"),
        "HONA": ("Industrials", "Aerospace & Defense"),
        "HOT": ("Consumer Cyclical", "Lodging"),
        "MRSH": ("Financial Services", "Insurance Brokers"),
        "OKTA": ("Technology", "Software - Infrastructure"),
        "P": ("Technology", "Computer Hardware"),
        "PCL": ("Real Estate", "REIT - Specialty"),
        "PSKY": ("Communication Services", "Entertainment"),
        "PTV": ("Consumer Cyclical", "Packaging & Containers"),
        "Q": ("Technology", "Semiconductor Equipment & Materials"),
        "RDDT": ("Communication Services", "Internet Content & Information"),
        "RDS-A": ("Energy", "Oil & Gas Integrated"),
        "RRD": ("Industrials", "Specialty Business Services"),
        "RVTY": ("Healthcare", "Diagnostics & Research"),
        "SBL": ("Technology", "Communication Equipment"),
        "SKYD": ("Communication Services", "Entertainment"),
        "SOLV": ("Healthcare", "Medical Instruments & Supplies"),
        "SW": ("Consumer Cyclical", "Packaging & Containers"),
        "TA": ("Consumer Cyclical", "Specialty Retail"),
        "TEG": ("Utilities", "Utilities - Regulated Electric"),
        "THY": ("Basic Materials", "Other Industrial Metals & Mining"),
        "TIE": ("Basic Materials", "Other Industrial Metals & Mining"),
        "TKO": ("Communication Services", "Entertainment"),
        "TWLO": ("Technology", "Software - Infrastructure"),
        "USAI": ("Communication Services", "Internet Content & Information"),
        "VLTO": ("Industrials", "Specialty Industrial Machinery"),
        "VMRK": ("Real Estate", "REIT - Residential"),
        "VTRS": ("Healthcare", "Drug Manufacturers"),
        "VYLR": ("Basic Materials", "Agricultural Inputs"),
        "WTW": ("Financial Services", "Insurance Brokers"),
        "XYZ": ("Technology", "Software - Infrastructure"),
    }
    _TW_EXACT_OVERRIDE = {
        "2330.TW": ("Technology", "Semiconductors"), "2303.TW": ("Technology", "Semiconductors"),
        "2454.TW": ("Technology", "Semiconductors"), "3034.TW": ("Technology", "Semiconductors"),
        "2379.TW": ("Technology", "Semiconductors"), "3443.TW": ("Technology", "Semiconductors"),
        "3661.TW": ("Technology", "Semiconductors"), "2408.TW": ("Technology", "Semiconductors"),
        "2344.TW": ("Technology", "Semiconductors"), "3711.TW": ("Technology", "Semiconductors"),
        "3035.TW": ("Technology", "Semiconductors"), "6531.TW": ("Technology", "Semiconductors"),
        "2448.TW": ("Technology", "Electronic Components"), "2317.TW": ("Technology", "Computer Hardware"),
        "2382.TW": ("Technology", "Computer Hardware"), "3231.TW": ("Technology", "Computer Hardware"),
        "2357.TW": ("Technology", "Computer Hardware"), "2353.TW": ("Technology", "Computer Hardware"),
        "2376.TW": ("Technology", "Computer Hardware"), "2377.TW": ("Technology", "Computer Hardware"),
        "2395.TW": ("Technology", "Computer Hardware"), "6669.TW": ("Technology", "Computer Hardware"),
        "2301.TW": ("Technology", "Computer Hardware"), "3017.TW": ("Technology", "Computer Hardware"),
        "2327.TW": ("Technology", "Electronic Components"), "2492.TW": ("Technology", "Electronic Components"),
        "3037.TW": ("Technology", "Electronic Components"), "8046.TW": ("Technology", "Electronic Components"),
        "3189.TW": ("Technology", "Electronic Components"), "2308.TW": ("Technology", "Electronic Components"),
        "3008.TW": ("Technology", "Electronic Components"), "2345.TW": ("Technology", "Communication Equipment"),
        "2498.TW": ("Technology", "Communication Equipment"),
        "6504.TW": ("Consumer Defensive", "Household & Personal Products"),
        "6505.TW": ("Energy", "Oil & Gas Refining & Marketing"),
        "6510.TW": ("Technology", "Semiconductors"),
        "6515.TW": ("Technology", "Semiconductor Equipment & Materials"),
        "6525.TW": ("Technology", "Semiconductors"),
        "6526.TW": ("Technology", "Semiconductors"),
        "6533.TW": ("Technology", "Semiconductors"),
        "6541.TW": ("Healthcare", "Biotechnology"),
        "6547.TW": ("Healthcare", "Biotechnology"),
        "6550.TW": ("Healthcare", "Biotechnology"),
        "6552.TW": ("Technology", "Semiconductors"),
        "6558.TW": ("Industrials", "Electrical Equipment & Parts"),
        "6582.TW": ("Basic Materials", "Specialty Chemicals"),
        "6589.TW": ("Healthcare", "Biotechnology"),
        "6592.TW": ("Financial Services", "Credit Services"),
        "6598.TW": ("Healthcare", "Biotechnology"),
    }
    _TW_PREFIX_MAP = {
        "11": ("Basic Materials", "Building Materials"), "12": ("Consumer Defensive", "Packaged Foods"),
        "13": ("Basic Materials", "Specialty Chemicals"), "14": ("Consumer Cyclical", "Apparel & Textiles"),
        "15": ("Industrials", "Specialty Industrial Machinery"), "16": ("Industrials", "Electrical Equipment & Parts"),
        "17": ("Healthcare", "Drug Manufacturers"), "18": ("Basic Materials", "Building Materials"),
        "19": ("Basic Materials", "Paper & Paper Products"), "20": ("Basic Materials", "Steel"),
        "21": ("Consumer Cyclical", "Auto Parts"), "22": ("Consumer Cyclical", "Auto Manufacturers"),
        "23": ("Technology", "Electronic Components"), "24": ("Technology", "Semiconductors"),
        "25": ("Real Estate", "Real Estate"), "26": ("Industrials", "Marine Shipping & Airlines"),
        "27": ("Consumer Cyclical", "Travel & Leisure"), "28": ("Financial Services", "Banks & Financials"),
        "29": ("Consumer Cyclical", "Specialty Retail"), "30": ("Technology", "Electronic Components"),
        "31": ("Technology", "Electronic Components"), "32": ("Technology", "Computer Hardware"),
        "33": ("Technology", "Electronic Components"), "34": ("Technology", "Electronic Components"),
        "35": ("Technology", "Semiconductors"), "36": ("Technology", "Electronic Components"),
        "37": ("Technology", "Computer Hardware"), "49": ("Technology", "Communication Equipment"),
        "52": ("Technology", "Semiconductors"), "53": ("Technology", "Electronic Components"),
        "54": ("Technology", "Electronic Components"), "55": ("Real Estate", "Real Estate"),
        "58": ("Financial Services", "Banks & Financials"), "61": ("Technology", "Electronic Components"),
        "62": ("Technology", "Electronic Components"), "64": ("Technology", "Semiconductors"),
        "65": ("Technology", "Semiconductors"), "66": ("Technology", "Computer Hardware"),
        "67": ("Technology", "Semiconductors"), "80": ("Technology", "Semiconductors"),
        "81": ("Technology", "Electronic Components"), "82": ("Technology", "Electronic Components"),
        "84": ("Consumer Cyclical", "Specialty Retail"), "99": ("Consumer Cyclical", "Travel & Leisure"),
    }

    def _normalize_group(sec, ind):
        if ind is None: ind = ""
        if sec is None: sec = "Unclassified"
        ind_l = ind.lower()
        if "semiconductor" in ind_l or "solar" in ind_l: return "G_SEMI"
        if "hardware" in ind_l or "consumer electronics" in ind_l or "data storage" in ind_l: return "G_HARDWARE_STORAGE"
        if "electronic component" in ind_l or "scientific & technical" in ind_l or "opto" in ind_l: return "G_ELEC_COMP"
        if "communication equipment" in ind_l: return "G_COMM_EQUIP"
        if "software" in ind_l or "information technology" in ind_l: return "G_SOFTWARE_IT"
        if "internet" in ind_l or "gaming" in ind_l or "entertainment" in ind_l or "advertising" in ind_l or "media" in ind_l: return "G_INTERNET_MEDIA"
        if "telecom" in ind_l: return "G_TELECOM"
        if "biotech" in ind_l: return "G_BIOTECH"
        if "drug" in ind_l or "pharma" in ind_l: return "G_PHARMA"
        if "medical" in ind_l or "diagnostics" in ind_l or "healthcare" in ind_l: return "G_MEDTECH_HC"
        if "refining" in ind_l: return "G_OIL_REFINING"
        if "oil & gas" in ind_l or "coal" in ind_l or sec == "Energy": return "G_OIL_UPSTREAM"
        if "aerospace" in ind_l or "defense" in ind_l: return "G_AERO_DEFENSE"
        if "shipping" in ind_l or "marine" in ind_l or "airline" in ind_l or "rail" in ind_l or "freight" in ind_l or "trucking" in ind_l: return "G_TRANSPORT_SHIPPING"
        if "electrical equipment" in ind_l or "industrial machinery" in ind_l or "building products" in ind_l or "engineering" in ind_l or sec == "Industrials": return "G_INDUSTRIAL_POWER"
        if "steel" in ind_l or "copper" in ind_l or "aluminum" in ind_l or "metal" in ind_l or "gold" in ind_l or "mining" in ind_l: return "G_METALS_MINING"
        if "chemical" in ind_l or "agricultural" in ind_l or sec == "Basic Materials": return "G_CHEMICALS_MAT"
        if "auto" in ind_l: return "G_AUTO"
        if "home" in ind_l or "residential" in ind_l or sec == "Real Estate": return "G_HOUSING_REIT"
        if "retail" in ind_l or "apparel" in ind_l or "department" in ind_l or "restaurant" in ind_l or "travel" in ind_l or "lodging" in ind_l or "leisure" in ind_l or sec == "Consumer Cyclical": return "G_CONSUMER_CYC"
        if sec == "Consumer Defensive" or "food" in ind_l or "beverage" in ind_l or "household" in ind_l or "tobacco" in ind_l: return "G_CONSUMER_DEF"
        if "bank" in ind_l or "insurance" in ind_l or "capital" in ind_l or "asset" in ind_l or "credit" in ind_l or "financial" in ind_l or sec == "Financial Services": return "G_FINANCIALS"
        if sec == "Utilities" or "utilities" in ind_l or "power" in ind_l: return "G_UTILITIES_POWER"
        return f"G_{sec.upper()}"

    _group_list = []
    for _c_sym in cols:
        if _c_sym in _TW_EXACT_OVERRIDE: _sec, _ind = _TW_EXACT_OVERRIDE[_c_sym]
        elif _c_sym in _US_HIST_OVERRIDE: _sec, _ind = _US_HIST_OVERRIDE[_c_sym]
        else:
            _info = _imap.get(_c_sym, {})
            _sec, _ind = _info.get("sector"), _info.get("industry")
            if (_sec is None or _ind is None) and _c_sym.endswith(".TW") and _c_sym[:2] in _TW_PREFIX_MAP:
                _sec, _ind = _TW_PREFIX_MAP[_c_sym[:2]]
        _group_list.append(_normalize_group(_sec, _ind))

    _unique_groups = sorted(list(set(_group_list)))
    _grp_to_id = {g: i for i, g in enumerate(_unique_groups)}
    _grp_id_arr = np.array([_grp_to_id[g] for g in _group_list], dtype=np.int32)
    _N_GRPS = len(_unique_groups)
    _unclass_id = _grp_to_id.get("G_UNCLASSIFIED", -1)

    _N_DT, _N_CL = px_adj_arr.shape
    grp_ret10_mat = np.zeros((_N_DT, _N_CL), dtype=np.float32)
    grp_ret20_mat = np.zeros((_N_DT, _N_CL), dtype=np.float32)
    grp_ret63_mat = np.zeros((_N_DT, _N_CL), dtype=np.float32)
    grp_ret126_mat = np.zeros((_N_DT, _N_CL), dtype=np.float32)
    grp_io20_mat = np.zeros((_N_DT, _N_CL), dtype=np.float32)
    grp_io5_mat = np.zeros((_N_DT, _N_CL), dtype=np.float32)
    grp_br20_mat = np.full((_N_DT, _N_CL), 0.5, dtype=np.float32)
    grp_br60_mat = np.full((_N_DT, _N_CL), 0.5, dtype=np.float32)
    _above_ma20_arr = (px_adj_arr >= ma20_arr)
    _above_ma60_arr = (px_adj_arr >= ma60_arr)

    for _g_id in range(_N_GRPS):
        if _g_id == _unclass_id: continue
        _g_mask = (_grp_id_arr == _g_id)
        if np.sum(_g_mask) < 2: continue
        _g_cols = np.where(_g_mask)[0]
        _el_g = elig_arr[:, _g_cols]
        _cnt_g = np.sum(_el_g, axis=1)
        _valid_t = _cnt_g >= 2
        _denom = np.maximum(_cnt_g, 1).astype(np.float32)
        _r10_g = np.where(_valid_t, np.sum(np.where(_el_g, rmom10_arr[:, _g_cols], 0.0), axis=1) / _denom, 0.0)
        _r20_g = np.where(_valid_t, np.sum(np.where(_el_g, rmom20_arr[:, _g_cols], 0.0), axis=1) / _denom, 0.0)
        _r63_g = np.where(_valid_t, np.sum(np.where(_el_g, mom3m_arr[:, _g_cols], 0.0), axis=1) / _denom, 0.0)
        _r126_g = np.where(_valid_t, np.sum(np.where(_el_g, mom6m_arr[:, _g_cols], 0.0), axis=1) / _denom, 0.0)
        _io20_g = np.where(_valid_t, np.sum(np.where(_el_g, io20_arr[:, _g_cols], 0.0), axis=1) / _denom, 0.0)
        _io5_g = np.where(_valid_t, np.sum(np.where(_el_g, io5_arr[:, _g_cols], 0.0), axis=1) / _denom, 0.0)
        _br20_g = np.where(_valid_t, np.sum(np.where(_el_g, _above_ma20_arr[:, _g_cols], 0.0), axis=1) / _denom, 0.5)
        _br60_g = np.where(_valid_t, np.sum(np.where(_el_g, _above_ma60_arr[:, _g_cols], 0.0), axis=1) / _denom, 0.5)
        for _c_i in _g_cols:
            grp_ret10_mat[:, _c_i] = _r10_g
            grp_ret20_mat[:, _c_i] = _r20_g
            grp_ret63_mat[:, _c_i] = _r63_g
            grp_ret126_mat[:, _c_i] = _r126_g
            grp_io20_mat[:, _c_i] = _io20_g
            grp_io5_mat[:, _c_i] = _io5_g
            grp_br20_mat[:, _c_i] = _br20_g
            grp_br60_mat[:, _c_i] = _br60_g

    rel_io20_mat = (io20_arr - grp_io20_mat).astype(np.float32)

    # 🌟 [GOLD_6 實戰引擎 (Gate 8 脫護盾裸測認證 6 大純金正交因子)]
    # 1. R17_EA_ME_B: PIT 財報 EPS YoY 63D 加速度 >= +10% & 營益率擴張 >= +1.5% & IO20 >= +1% ➔ ×1.045
    eps_df_clean = pd.DataFrame(_fcache["eps_yoy_mat"]).ffill(limit=105)
    eps_acc_ff_clean = (eps_df_clean - eps_df_clean.shift(63)).values.astype(np.float32)
    mgn_ff_clean = pd.DataFrame(mgn_exp_mat).ffill(limit=105).values.astype(np.float32)

    # 2. TW_MRG_VETO: 台股散戶融資餘額 20D 暴增 > 15% 且機構未買超 (IO20 <= 0.5%) 否決入場
    col_to_j = {c: i for i, c in enumerate(cols)}
    tw_j_list = [col_to_j[c] for c in pit_tw]
    us_col_mask = np.array([not c.endswith(".TW") for c in cols], dtype=bool)
    _n_dates_g6, _n_cols_g6 = len(dates_idx), len(cols)

    df_ms = pd.read_sql_query(
        f"SELECT date, stock_id, margin_balance FROM stock_margin_daily WHERE stock_id IN ({ph_all})",
        conn_twse,
        params=pit_tw_ids,
    )
    df_ms["dt"] = pd.to_datetime(df_ms["date"], format="%Y%m%d", errors="coerce")
    df_ms = df_ms.dropna(subset=["dt"]).drop_duplicates(subset=["dt", "stock_id"], keep="last")
    df_ms["ticker"] = df_ms["stock_id"] + ".TW"
    piv_mrg = df_ms.pivot(index="dt", columns="ticker", values="margin_balance").reindex(index=idx, columns=pit_tw).ffill()
    mrg_chg20_tw_clean = (piv_mrg / (piv_mrg.shift(20) + 10.0) - 1.0).fillna(0.0)

    # 3. TW_US_PEER_VETO: 基於原始 US eligible 成分計算美股同族群 20D 平均漲幅與 IO20，同族群領跌時跨海否決台股
    ug_r20 = np.zeros((_n_dates_g6, _n_cols_g6), dtype=np.float32)
    ug_io20 = np.zeros((_n_dates_g6, _n_cols_g6), dtype=np.float32)
    for _g_sym in _unique_groups:
        _g_all_idx = [i for i, gg in enumerate(_group_list) if gg == _g_sym]
        _g_us_idx = [i for i in _g_all_idx if us_col_mask[i]]
        if not _g_us_idx:
            continue
        _el_us = elig_arr[:, _g_us_idx] & np.isfinite(rmom20_arr[:, _g_us_idx])
        _cnt_us = _el_us.sum(axis=1)
        _den_us = np.maximum(_cnt_us, 1)
        _r20_u = np.where(_cnt_us >= 2, np.sum(np.where(_el_us, rmom20_arr[:, _g_us_idx], 0.0), axis=1) / _den_us, 0.0)
        _io20_u = np.where(_cnt_us >= 2, np.sum(np.where(_el_us, io20_arr[:, _g_us_idx], 0.0), axis=1) / _den_us, 0.0)
        for _ci in _g_all_idx:
            ug_r20[:, _ci] = _r20_u
            ug_io20[:, _ci] = _io20_u

    us_r20_tw = pd.DataFrame(ug_r20[:, tw_j_list], index=idx, columns=pit_tw)
    us_io20_tw = pd.DataFrame(ug_io20[:, tw_j_list], index=idx, columns=pit_tw)

    # 更新台股資格矩陣並覆蓋 elig_arr (必須先更新 elig_arr，再計算依賴 post-2-veto elig_arr 的 R21 vf_z60)
    io20_tw_df = pd.DataFrame(io20_arr[:, tw_j_list], index=idx, columns=pit_tw)
    tw_el_2veto = (
        tw_base_0050_0051
        & (~((mrg_chg20_tw_clean > 0.15) & (io20_tw_df <= 0.005)))
        & (~((us_r20_tw <= -0.030) & (us_io20_tw <= 0.0)))
    )
    el_2veto_df = elig_base.copy()
    el_2veto_df[pit_tw] = tw_el_2veto
    elig_arr = el_2veto_df.values.copy()

    # 4. 純現金 0% 防守模式 (空頭減倉與閒置現金維持 0.0% 利率，不配置 GLD / IEF / TBF / BIL)
    safe_cash_ret = pd.Series(0.0, index=dates_idx, dtype=np.float64)

    # 5 & 6. R20_NMT_DN (雙層波動均等化與非線性多尺度背離 ×0.928) × R21_VF_DN (VIX 恐慌脆弱度排雷 ×0.90)
    bilevel_io_eq, nmt_scales_pos = _build_r20_nmt_features(stk_adj, stk_open, io5_arr)
    vix_c_clean = _load_or_build_vix_close_series(dates_idx)
    vf_z60 = _build_r21_vf_z60(stk_adj, elig_arr, vix_c_clean, dates_idx, cols, us_col_mask)

    gold_sec_mult = (
        np.where((vf_z60 >= 0.35) & (io20_arr <= 0.015), 0.90, 1.0)
        * np.where((nmt_scales_pos == 0.0) & (bilevel_io_eq <= -0.010), 0.928, 1.0)
        * np.where((eps_acc_ff_clean >= 0.10) & (mgn_ff_clean >= 0.015) & (io20_arr >= 0.01), 1.045, 1.0)
    ).astype(np.float32)
    sec_arr = (sec_arr * gold_sec_mult).astype(np.float32)

    def _clean_group_r26(raw_g: str) -> str:
        if raw_g == "G_TECHNOLOGY":
            return "G_HARDWARE_STORAGE"
        if raw_g == "G_COMMUNICATION SERVICES":
            return "G_INTERNET_MEDIA"
        if raw_g == "G_HEALTHCARE":
            return "G_MEDTECH_HC"
        return raw_g

    _A1_SET = {
        "G_SEMI", "G_HARDWARE_STORAGE", "G_ELEC_COMP", "G_COMM_EQUIP",
        "G_SOFTWARE_IT", "G_INTERNET_MEDIA", "G_INDUSTRIAL_POWER", "G_AERO_DEFENSE",
    }
    _A2_ALL_SET = {
        "G_PHARMA", "G_BIOTECH", "G_MEDTECH_HC",
        "G_CONSUMER_DEF", "G_UTILITIES_POWER", "G_TELECOM",
    }
    _A2_NPT_SET = {"G_MEDTECH_HC", "G_UTILITIES_POWER", "G_BIOTECH", "G_CONSUMER_DEF"}
    _FINCC_SET = {"G_FINANCIALS", "G_CONSUMER_CYC"}

    _clean_grp_cols = [_clean_group_r26(g) for g in _group_list]
    _m_a1 = np.array([g in _A1_SET for g in _clean_grp_cols], dtype=bool)[None, :]
    _m_a2_all = np.array([g in _A2_ALL_SET for g in _clean_grp_cols], dtype=bool)[None, :]
    _m_a2npt = np.array([g in _A2_NPT_SET for g in _clean_grp_cols], dtype=bool)[None, :]
    _m_fincc = np.array([g in _FINCC_SET for g in _clean_grp_cols], dtype=bool)[None, :]

    # [R26-GOLD 5-Pillar Orthogonal Overlay (8/8 Gates Certified, K_cond <= 3)]
    # 1. F1d_A2ALL_PMGN_PEN (R24-P1): A2_HC_DEF_SHELTER & mgn_exp_ff >= 0.015 -> score * 0.80
    _t_f1d = _m_a2_all & (~np.isnan(mgn_ff_clean)) & (mgn_ff_clean >= 0.015)
    score_arr = np.where(_t_f1d, score_arr * 0.80, score_arr).astype(np.float32)

    # 2. F2c_FINCC_P52_VETO (R24-P2): (G_FINANCIALS | G_CONSUMER_CYC) & prox_52w >= 0.980 -> elig = False
    _t_f2c = _m_fincc & (prox_52w_arr >= 0.980)
    elig_arr = elig_arr & (~_t_f2c)

    # 3. R25_P1_A2NPT_RM20_PEN (R25-P1): A2_NOT_PHTEL & rmom20 >= 0.080 -> score * 0.80
    _t_r25_p1 = _m_a2npt & (rmom20_arr >= 0.080)
    score_arr = np.where(_t_r25_p1, score_arr * 0.80, score_arr).astype(np.float32)

    # 4. R25_P2_A1_GBV14_IO20_SCORE (R25-P2): A1_TECH_IND & good_bad_vol >= 1.40 & io20 >= 0.020 -> score * 1.06
    _t_r25_p2 = _m_a1 & (good_bad_vol_ratio_arr >= 1.40) & (io20_arr >= 0.020)
    score_arr = np.where(_t_r25_p2, score_arr * 1.06, score_arr).astype(np.float32)

    # 5. R26_P1_VS128_IO15_SEC82 (R26-P1): vol_surge >= 1.28 & io20 <= 0.015 -> sec * 0.82
    _t_r26_p1 = (vol_surge_arr >= 1.28) & (io20_arr <= 0.015)
    sec_arr = np.where(_t_r26_p1, sec_arr * 0.82, sec_arr).astype(np.float32)

    # 6. R28_P1_VF_SCORE85 (R28-Pure-Alpha): vf_z60 >= 0.35 & io20 <= 0.015 -> score * 0.85 (protects Slot #0; sec_arr retains 0.90)
    _t_r28_vf = (vf_z60 >= 0.35) & (io20_arr <= 0.015)
    score_arr = np.where(_t_r28_vf, score_arr * 0.85, score_arr).astype(np.float32)

    # 7. R29_P1_EXV_DAMP (Score-Orthogonalized Excess-Volatility Damper, K_cond=1):
    #    ex_vol = vol_60d / (1.0 + 0.50 * clip(score_r28, 0.0, 2.5))
    #    score = score_r28 / max(1.0, (ex_vol / 0.40) ** 0.45)
    _vol_60d_arr = (stk_adj.pct_change().fillna(0.0).rolling(60, min_periods=20).std() * np.sqrt(252.0)).fillna(0.30).values.astype(np.float32)
    _ex_vol_arr = (_vol_60d_arr / (1.0 + 0.50 * np.clip(score_arr, 0.0, 2.5))).astype(np.float32)
    score_arr = (score_arr / np.maximum(1.0, (_ex_vol_arr / 0.40) ** 0.45)).astype(np.float32)

    def get_stock_name(tk):
        base = tk.split(".")[0]
        if base in gss.GLOBAL_STOCK_NAME_MAP:
            return gss.GLOBAL_STOCK_NAME_MAP[base].split(" (")[0]
        if tk.endswith(".TW"):
            c = conn_twse.cursor()
            c.execute("SELECT stock_name FROM daily_stock WHERE stock_id = ? AND stock_name IS NOT NULL ORDER BY date DESC LIMIT 1", (base,))
            r = c.fetchone()
            if r and r[0]:
                return r[0]
        return tk

    all_tranche_records = []
    pending_next_open_rebalances = {}

    N_DATES = len(dates_idx)
    daily_sorted = [None] * N_DATES
    daily_exp = np.zeros(N_DATES, dtype=np.float32)
    br_arr = global_breadth.values
    qb_arr = qqq_bias.values
    rate_arr = us10y_series.values
    qqq_p_arr = qqq_p.values
    qqq_m60_arr = qqq_ma60.values
    qqq_ma20 = qqq_p.rolling(20, min_periods=5).mean()
    qqq_m20_arr = qqq_ma20.values
    qqq_ret = qqq_p.pct_change().fillna(0.0)
    qqq_dvol20 = (np.sqrt((qqq_ret.clip(upper=0.0) ** 2).rolling(20, min_periods=10).mean()) * np.sqrt(252.0)).fillna(0.15).values
    spy_p_full = data4["px_adj"]["SPY"]
    spy_p_arr = spy_p_full.values
    spy_ma20_arr = spy_p_full.rolling(20, min_periods=5).mean().values
    spy_ret = spy_p_full.pct_change().fillna(0.0)
    spy_dvol20 = (np.sqrt((spy_ret.clip(upper=0.0) ** 2).rolling(20, min_periods=10).mean()) * np.sqrt(252.0)).fillna(0.15).values
    daily_top5_io20 = np.zeros(N_DATES, dtype=np.float32)
    pure_oil_gas_mask = np.array([g in {"G_OIL_REFINING", "G_OIL_UPSTREAM"} for g in _group_list], dtype=bool)
    rev_yoy_ff = pd.DataFrame(rev_yoy_mat).ffill(limit=105).values.astype(np.float32)
    mgn_exp_ff = pd.DataFrame(mgn_exp_mat).ffill(limit=105).values.astype(np.float32)
    surp_ff = pd.DataFrame(surp_mat).ffill(limit=105).values.astype(np.float32)
    pit_defect_ff = (
        ((~np.isnan(surp_ff)) & (surp_ff < -0.01))
        | ((~np.isnan(rev_yoy_ff)) & (rev_yoy_ff < -0.15))
        | (((~np.isnan(mgn_exp_ff)) & (mgn_exp_ff < -0.10)) & (np.isnan(rev_yoy_ff) | (rev_yoy_ff < 0.20)))
    )

    for t_pos in range(N_DATES):
        sp_row = px_adj_arr[t_pos]
        m6_row = ma60_arr[t_pos]
        m2_row = ma200_arr[t_pos]
        sc_row = score_arr[t_pos]
        el_row = elig_arr[t_pos]
        ch_row = churn_arr[t_pos]
        valid_mask = (
            el_row
            & (~np.isnan(sp_row))
            & (~np.isnan(sc_row))
            & (~np.isnan(m6_row))
            & (~np.isnan(m2_row))
            & (sp_row > m6_row)
            & (sp_row > m2_row)
            & (sc_row > min_score_thr)
        )
        valid_indices = np.where(valid_mask)[0]
        if len(valid_indices) > 0:
            sorted_indices = valid_indices[np.argsort(-sc_row[valid_indices])]
        else:
            sorted_indices = np.array([], dtype=int)
        if sec_arr is not None and len(sorted_indices) > 2:
            top1_i = [sorted_indices[0]]
            pool_i = list(sorted_indices[1:pool_k])
            rest_i = list(sorted_indices[pool_k:])
            pool_i.sort(key=lambda c_i: float(sc_row[c_i]) * float(sec_arr[t_pos, c_i]), reverse=True)
            sorted_indices = np.array(top1_i + pool_i + rest_i, dtype=int)
        top5_pre = sorted_indices[:min(5, len(sorted_indices))]
        if len(top5_pre) > 0:
            top5_neg_io20 = int(np.sum(io20_arr[t_pos, top5_pre] < 0.0))
            top5_neg_io5 = int(np.sum(io5_arr[t_pos, top5_pre] < 0.0))
            top5_avg_io20 = float(np.mean(io20_arr[t_pos, top5_pre]))
        else:
            top5_neg_io20, top5_neg_io5, top5_avg_io20 = 0, 0, 0.0
        v_row_s1 = veto_s1_arr[t_pos]
        if np.any(v_row_s1):
            sorted_indices = np.array([c_i for c_i in sorted_indices if not v_row_s1[c_i]], dtype=int)
            if sec_arr is not None and len(sorted_indices) > 2:
                top1_i = [sorted_indices[0]]
                pool_i = list(sorted_indices[1:pool_k])
                rest_i = list(sorted_indices[pool_k:])
                pool_i.sort(key=lambda c_i: float(sc_row[c_i]) * float(sec_arr[t_pos, c_i]), reverse=True)
                sorted_indices = np.array(top1_i + pool_i + rest_i, dtype=int)
        br = float(br_arr[t_pos])
        base_exp = 1.0 if br >= 0.50 else (0.70 if br >= 0.30 else 0.0)
        qb = float(qb_arr[t_pos])
        rate = float(rate_arr[t_pos])
        qqq_below_ma60 = float(qqq_p_arr[t_pos]) < float(qqq_m60_arr[t_pos])
        exposure = (min(base_exp, 0.50) if (qb >= 30.0 and rate >= 3.5) else base_exp) if base_exp > 0.0 else 0.0
        if 0.30 <= br < 0.50 and qqq_below_ma60:
            exposure = min(exposure, macro_cap)
        exposure = macro_g11(dates_idx[t_pos], t_pos, exposure, br, qb, rate, qqq_below_ma60, top5_neg_io20, top5_neg_io5, top5_avg_io20, data4)
        # 🌟 學術文獻驗證升級 (Moreira & Muir 2017 JF / Wang & Yan 2021 JBF / Han, Zhou & Zhu 2016 JFE):
        # 1. 大盤 20日下行半波動率連續縮放 (當 QQQ < MA20 且 max(QQQ_dvol20, SPY_dvol20) > 20% 時，曝險按 0.20 / mdv 連續降檔)
        # 2. Top-5 領頭羊集體破月線減震器 (當 Top-5 中 >= 4 檔跌破 20MA 且 QQQ < MA20 時，曝險上限鎖定 45%)
        if exposure > 0:
            mdv = max(float(qqq_dvol20[t_pos]), float(spy_dvol20[t_pos]))
            if mdv > 0.20 and float(qqq_p_arr[t_pos]) < float(qqq_m20_arr[t_pos]):
                exposure = exposure * max(0.35, 0.20 / mdv)
            if len(sorted_indices) > 0:
                t5_slice = sorted_indices[:min(5, len(sorted_indices))]
                n_below_ma20 = int(np.sum(px_adj_arr[t_pos, t5_slice] < ma20_arr[t_pos, t5_slice]))
                if n_below_ma20 >= 4 and float(qqq_p_arr[t_pos]) < float(qqq_m20_arr[t_pos]):
                    exposure = min(exposure, 0.45)
                elif n_below_ma20 >= 2 and float(qqq_p_arr[t_pos]) < float(qqq_m20_arr[t_pos]):
                    exposure = min(exposure, 0.60)
        daily_sorted[t_pos] = sorted_indices
        daily_exp[t_pos] = exposure
        if len(sorted_indices) > 0:
            t5_io_slice = sorted_indices[:min(5, len(sorted_indices))]
            daily_top5_io20[t_pos] = float(np.mean(io20_arr[t_pos, t5_io_slice]))

    # 主動刷新最新實盤 Top-10 候選股之 SEC EDGAR 10-Q/10-K 當期財報
    if daily_sorted[-1] is not None and len(daily_sorted[-1]) > 0:
        live_top10_syms = [cols[int(i)] for i in daily_sorted[-1][:10]]
        auto_refresh_live_candidates_sec_edgar(live_top10_syms, force=False)

    def _is_pit_fund_defect(t_pos_idx: int, ci: int) -> bool:
        ry = rev_yoy_mat[t_pos_idx, ci]
        me = mgn_exp_mat[t_pos_idx, ci]
        su = surp_mat[t_pos_idx, ci]
        if not np.isnan(su) and su < -0.01:
            return True
        if not np.isnan(ry) and ry < -0.15:
            return True
        if (not np.isnan(me) and me < -0.10) and (np.isnan(ry) or ry < 0.20):
            return True
        return False

    def _is_pit_fund_star(t_pos_idx: int, ci: int) -> bool:
        ry = rev_yoy_mat[t_pos_idx, ci]
        me = mgn_exp_mat[t_pos_idx, ci]
        su = surp_mat[t_pos_idx, ci]
        io = io20_arr[t_pos_idx, ci]
        if io < 0.0:
            return False
        if not np.isnan(su) and su < 0.0:
            return False
        if not np.isnan(ry) and not np.isnan(me):
            return bool(ry >= 0.14 and me >= 0.0)
        if not np.isnan(ry):
            return bool(ry >= 0.20)
        return False

    def _is_super_winner(t_pos_idx: int, ci: int) -> bool:
        io = float(io20_arr[t_pos_idx, ci])
        if io < 0.025:
            return False
        fs = float(f_score_mat[t_pos_idx, ci]) if not np.isnan(f_score_mat[t_pos_idx, ci]) else 0.0
        ra = float(rev_acc_mat[t_pos_idx, ci]) if not np.isnan(rev_acc_mat[t_pos_idx, ci]) else 0.0
        nm = float(nm_7_12_arr[t_pos_idx, ci]) if not np.isnan(nm_7_12_arr[t_pos_idx, ci]) else 0.0
        dd = float(dd20_arr[t_pos_idx, ci])
        r5 = float(rmom5_arr[t_pos_idx, ci])
        if fs >= 0.10 or (fs >= 0.05 and ra >= 0.02):
            return True
        if nm >= 0.55 and dd <= -0.035 and r5 <= 0.06:
            return True
        return False

    def _is_resilient_group_leader(t_pos_idx: int, ci: int) -> bool:
        io = float(io20_arr[t_pos_idx, ci])
        r5 = float(rmom5_arr[t_pos_idx, ci])
        if io < 0.015 or r5 > 0.06:
            return False
        g_io5 = float(grp_io5_mat[t_pos_idx, ci])
        g_r10 = float(grp_ret10_mat[t_pos_idx, ci])
        g_br20 = float(grp_br20_mat[t_pos_idx, ci])
        rel_io = float(rel_io20_mat[t_pos_idx, ci])
        return bool(g_io5 < -0.005 and (g_r10 < -0.005 or g_br20 < 0.40) and rel_io >= 0.02)

    def _is_crowded_outflow(t_pos_idx: int, ci: int) -> bool:
        return bool(
            float(grp_ret126_mat[t_pos_idx, ci]) >= 0.30
            and float(grp_br60_mat[t_pos_idx, ci]) >= 0.70
            and float(io20_arr[t_pos_idx, ci]) <= 0.0
            and float(rel_io20_mat[t_pos_idx, ci]) <= -0.01
        )

    def _is_overhead_supply_trap(t_pos_idx: int, ci: int) -> bool:
        return bool(float(prox_52w_arr[t_pos_idx, ci]) < 0.82 and float(io20_arr[t_pos_idx, ci]) <= 0.005)

    stk_vol_arr = stk_vol.values
    us_col_mask = np.array([not c.endswith(".TW") for c in cols], dtype=bool)
    tw_col_mask = ~us_col_mask
    us_mkt_open = (stk_vol_arr[:, us_col_mask] > 0).sum(axis=1) > 50
    tw_mkt_open = (stk_vol_arr[:, tw_col_mask] > 0).sum(axis=1) > 30
    both_open_dates = dates_idx[us_mkt_open & tw_mkt_open]
    last_valid_pos_arr = np.array([
        int(np.where((stk_vol_arr[:, ci] > 0) & (~np.isnan(px_adj_arr[:, ci])))[0][-1])
        if np.any((stk_vol_arr[:, ci] > 0) & (~np.isnan(px_adj_arr[:, ci]))) else -1
        for ci in range(len(cols))
    ], dtype=np.int32)

    def _can_trade_today(pos_i: int, ci: int) -> bool:
        return bool(
            0 <= pos_i < N_DATES
            and stk_vol_arr[pos_i, ci] > 0
            and not np.isnan(px_open_arr[pos_i, ci])
            and px_open_arr[pos_i, ci] > 0
        )

    def _first_tradable_pos(start_i: int, ci: int) -> int:
        lv = int(last_valid_pos_arr[ci])
        if lv >= 0 and start_i > lv:
            return lv
        for k in range(max(0, start_i), N_DATES):
            if _can_trade_today(k, ci):
                return k
        return min(max(0, start_i), N_DATES - 1)

    def sim_tranche(day_target, tranche_name, init_cap=500000.0):
        ym_groups = pd.Series(dates_idx, index=dates_idx).groupby([dates_idx.year, dates_idx.month])
        last_ym = (dates_idx[-1].year, dates_idx[-1].month)
        rebal_dates = []
        for (y, m), grp in ym_groups:
            sub = grp[grp.dt.day >= day_target]
            if len(sub) > 0:
                rebal_dates.append(sub.iloc[0])
            elif (y, m) < last_ym:
                rebal_dates.append(grp.iloc[-1])
        rebal_dates = pd.DatetimeIndex(sorted(list(set(rebal_dates))))
        rebal_dates = rebal_dates[rebal_dates >= pd.Timestamp("2005-01-01")]

        exec_rebal_dates = pd.DatetimeIndex([td for td in rebal_dates if len(both_open_dates[both_open_dates > td]) > 0])
        pending_rebal_dates = pd.DatetimeIndex([td for td in rebal_dates if len(both_open_dates[both_open_dates > td]) == 0])

        periods = []
        for i in range(len(exec_rebal_dates) - 1):
            t_date = exec_rebal_dates[i]
            fut = both_open_dates[both_open_dates > t_date]
            if len(fut) == 0: break
            t_in = fut[0]
            next_rebal = exec_rebal_dates[i + 1]
            fut_next = both_open_dates[both_open_dates > next_rebal]
            if len(fut_next) == 0: break
            t_out = fut_next[0]
            periods.append((t_date, t_in, t_out, False))
        eq_cutoff = periods[-1][2]
        if len(exec_rebal_dates) > 0:
            t_last = exec_rebal_dates[-1]
            fut_last = both_open_dates[both_open_dates > t_last]
            if len(fut_last) > 0:
                periods.append((t_last, fut_last[0], dates_idx[-1], True))

        all_sim_dates = dates_idx[(dates_idx >= periods[0][0]) & (dates_idx <= periods[-1][2])]
        daily_equity = pd.Series(index=all_sim_dates, dtype=float)
        cash = init_cap
        holdings = {}
        holding_tenure = {}
        pending_orders = []
        deferred_sells = set()
        exited_this_period = set()
        p_idx = 0
        num_p = len(periods)
        last_rebal_br = 1.0
        last_rebal_exp = 1.0
        last_rebal_c20 = False
        last_rebal_td = False
        eq_hist = []

        def _gok(sl_list, cand_ci: int) -> bool:
            return sum(1 for x_ci in sl_list if _group_list[x_ci] == _group_list[cand_ci]) < 2

        for current_dt in all_sim_dates:
            cur_pos = dt_to_pos[current_dt]

            # 先執行前一交易日因個股停牌/單邊假日而遞延的賣單 (當今日開盤恢復交易且有成交量立即成交)
            if deferred_sells:
                for c_ds in list(deferred_sells):
                    if c_ds not in holdings:
                        deferred_sells.discard(c_ds)
                        continue
                    if _can_trade_today(cur_pos, c_ds):
                        op_ds = float(px_open_arr[cur_pos, c_ds])
                        cash += holdings[c_ds]["shares"] * op_ds * (1.0 - fee_sell_arr[c_ds])
                        del holdings[c_ds]
                        holding_tenure.pop(c_ds, None)
                        deferred_sells.discard(c_ds)
                        exited_this_period.add(c_ds)
                        if all_tranche_records and all_tranche_records[-1]["tranche"] == tranche_name:
                            sym_ds = cols[c_ds]
                            for pk in all_tranche_records[-1]["picks"]:
                                if pk["ticker"] == sym_ds and pk.get("is_active", False):
                                    pk["exit_price"] = round(op_ds, 2)
                                    pk["period_ret"] = round((op_ds / pk["entry_price"] - 1.0) * 100.0, 2) if pk["entry_price"] > 0 else 0.0
                                    pk["exit_date"] = str(current_dt)[:10]
                                    pk["is_active"] = False
                                    pk["action"] = f"⏳ {str(current_dt)[5:10].replace('-', '/')} 遞延賣出成交"

            if p_idx < num_p and current_dt == periods[p_idx][1]:
                for od in pending_orders:
                    cash += od["reserved_cash"]
                pending_orders.clear()
                exited_this_period.clear()
                t_date, t_in, t_out, is_active_tranche = periods[p_idx]
                t_pos = dt_to_pos[t_date]
                in_pos = dt_to_pos[t_in]
                out_pos = dt_to_pos[t_out]

                sorted_indices = daily_sorted[t_pos]
                exposure = float(daily_exp[t_pos])
                sc_row = score_arr[t_pos]
                br = float(br_arr[t_pos])
                c20_now = bool(qb_arr[t_pos] >= 30.0 and rate_arr[t_pos] >= 3.5)
                q_ge20 = float(qqq_p_arr[t_pos]) >= float(qqq_m20_arr[t_pos])
                t5_io = float(daily_top5_io20[t_pos])
                td_triggered = False
                # 🌟 [R14 P4: PF-TD] 未破月線高檔頂背離 × 機構派發預警護盾 (0.40<Exp<=0.65 & QQQ>=MA20)
                if (0.40 < exposure <= 0.65) and q_ge20:
                    td_triggered = True
                    c20_now = False
                    if t5_io <= -0.10:
                        exposure = 0.0
                    else:
                        exposure = 0.16
                # [R29 ENDO_DD_13] 梯隊自身因果 63 日回撤 <= -13% 時曝險上限 60%
                if exposure > 0 and len(eq_hist) >= 63:
                    _pk_eq = max(eq_hist[-63:])
                    if _pk_eq > 0 and (eq_hist[-1] / _pk_eq - 1.0) <= -0.13:
                        exposure = min(exposure, 0.60)
                last_rebal_br = br
                last_rebal_exp = exposure
                last_rebal_c20 = c20_now
                last_rebal_td = td_triggered
                ticker_rank = {int(c_i): rk + 1 for rk, c_i in enumerate(sorted_indices)}

                if exposure <= 0 or len(sorted_indices) == 0:
                    for c_i, hinfo in list(holdings.items()):
                        if _can_trade_today(in_pos, c_i):
                            out_px = px_open_arr[in_pos, c_i]
                            cash += hinfo["shares"] * out_px * (1.0 - fee_sell_arr[c_i])
                            del holdings[c_i]
                            holding_tenure.pop(c_i, None)
                        else:
                            deferred_sells.add(c_i)
                    if is_active_tranche:
                        ny, nm = (t_date.year + 1, 1) if t_date.month == 12 else (t_date.year, t_date.month + 1)
                        cand_nxt = pd.Timestamp(year=ny, month=nm, day=(1 if day_target == 1 else 22))
                        while cand_nxt.weekday() >= 5 or (cand_nxt.month == 1 and cand_nxt.day == 1):
                            cand_nxt += pd.Timedelta(days=1)
                        zero_exit_str = f"持有中 (預計 {cand_nxt.strftime('%Y-%m-%d')} 換倉)"
                    else:
                        zero_exit_str = str(t_out)[:10]
                    all_tranche_records.append({
                        "year": int(t_date.year),
                        "rebal_date": str(t_date)[:10],
                        "entry_date": str(t_in)[:10],
                        "exit_date": zero_exit_str,
                        "tranche": tranche_name,
                        "exposure_pct": 0.0,
                        "breadth": round(br, 2),
                        "defense_reason": build_exposure_reason(0.0, round(br, 2), td_triggered=td_triggered),
                        "is_active": is_active_tranche,
                        "picks": []
                    })
                else:
                    old_holdings_set = set(holdings.keys())
                    selected_stks = []

                    # [3D 動能演化動態任期 + 純粹連任規則]
                    # 1. 預設最長任期 4 期；若短線爆發過熱 (3M>150% & 1M>35%) 縮短為 2 期；若黃金加速主升段 (12M 100~280% & 3M 40~110% & 1M<=32%) 延長為 5 期
                    # 2. 前4名無條件連任，第5名要求主力日內淨吸籌 (IO20>0) 且未破月線加速出貨，且分數 >= 0.28
                    for c_i in list(holdings.keys()):
                        deferred_sells.discard(c_i)
                        if 0 <= last_valid_pos_arr[c_i] < N_DATES - 1 and in_pos >= last_valid_pos_arr[c_i]:
                            continue
                        if veto_s1_arr[t_pos, c_i]:
                            continue
                        if float(sc_row[c_i]) < min_score_thr:
                            continue
                        tenure = holding_tenure.get(c_i, 0)
                        rk = ticker_rank.get(c_i, None)
                        cur_c = float(px_adj_arr[t_pos, c_i])
                        m20_c = float(ma20_arr[t_pos, c_i])
                        # [Strict Pruned: 拔除負貢獻 L11_DYN_TENURE_3D 動態任期截斷，維持純粹 4 期上限]
                        max_t = 4
                        if rk is not None and tenure < max_t:
                            if rk <= 4 or (rk == 5 and float(io20_arr[t_pos, c_i]) > 0.0 and not (cur_c < m20_c and float(io5_arr[t_pos, c_i]) <= -0.015)):
                                if _gok(selected_stks, c_i):
                                    selected_stks.append(c_i)

                    # 🌟 Top-5 席次機構吸籌過濾 × 財報雙動能換馬 × R12 族群輪動抗跌真龍頭與 52W 套牢籌碼排雷
                    top5_cands = list(sorted_indices[:pool_k])
                    has_star_45 = any(
                        _is_pit_fund_star(t_pos, int(x)) and int(x) not in selected_stks
                        for x in top5_cands[3:pool_k]
                    ) if len(top5_cands) > 3 else False
                    has_sw_45 = any(
                        _is_super_winner(t_pos, int(x)) and int(x) not in selected_stks
                        for x in top5_cands[3:pool_k]
                    ) if len(top5_cands) > 3 else False
                    has_rgl_45 = any(
                        _is_resilient_group_leader(t_pos, int(x)) and int(x) not in selected_stks
                        for x in top5_cands[3:pool_k]
                    ) if len(top5_cands) > 3 else False
                    for c_i in top5_cands:
                        if len(selected_stks) >= 3: break
                        c_i = int(c_i)
                        if (c_i not in old_holdings_set) and (not _can_trade_today(in_pos, c_i)):
                            continue
                        tenure = holding_tenure.get(c_i, 0)
                        if c_i not in selected_stks and tenure < 4:
                            if c_i == int(sorted_indices[0]):
                                # [R13 P4] 極端拋物線乖離 (Bias60 > 45%) 且無機構吸籌之新倉候選，優先禮讓給 Rank 4~5 乾淨真龍頭
                                if float(bias60_arr[t_pos, c_i]) > 0.45 and float(io20_arr[t_pos, c_i]) <= 0.005 and (has_star_45 or has_sw_45 or has_rgl_45):
                                    continue
                                if _gok(selected_stks, c_i):
                                    selected_stks.append(c_i)
                            else:
                                io_ok = float(io20_arr[t_pos, c_i]) >= -0.025
                                fund_ok = not (has_star_45 and _is_pit_fund_defect(t_pos, c_i))
                                if has_sw_45 and float(rmom5_arr[t_pos, c_i]) >= 0.06 and float(io20_arr[t_pos, c_i]) < 0.0:
                                    fund_ok = False
                                if (has_sw_45 or has_star_45 or has_rgl_45) and _is_crowded_outflow(t_pos, c_i):
                                    fund_ok = False
                                if (has_sw_45 or has_star_45 or has_rgl_45) and _is_overhead_supply_trap(t_pos, c_i):
                                    fund_ok = False
                                if float(bias60_arr[t_pos, c_i]) > 0.45 and float(io20_arr[t_pos, c_i]) <= 0.01 and (has_star_45 or has_sw_45 or has_rgl_45):
                                    fund_ok = False
                                if io_ok and fund_ok and _gok(selected_stks, c_i):
                                    selected_stks.append(c_i)

                    for c_i in sorted_indices:
                        if len(selected_stks) >= 3: break
                        c_i = int(c_i)
                        if (c_i not in old_holdings_set) and (not _can_trade_today(in_pos, c_i)):
                            continue
                        tenure = holding_tenure.get(c_i, 0)
                        if c_i not in selected_stks and tenure < 4 and _gok(selected_stks, c_i):
                            selected_stks.append(c_i)

                    for c_i in sorted_indices:
                        if len(selected_stks) >= 3: break
                        c_i = int(c_i)
                        if (c_i not in old_holdings_set) and (not _can_trade_today(in_pos, c_i)):
                            continue
                        if c_i not in selected_stks:
                            selected_stks.append(c_i)

                    n = min(3, len(selected_stks))
                    selected_stks = selected_stks[:n]

                    # 🌟 R12 機制 M1：主帥席位 (Slot #0, 52%~65% 重倉位) 退化降級與真龍頭扶正
                    slot0_swapped = False
                    if n == 3:
                        old_s0 = selected_stks[0]
                        s0_bad = (
                            _is_crowded_outflow(t_pos, old_s0)
                            or _is_pit_fund_defect(t_pos, old_s0)
                            or (float(io20_arr[t_pos, old_s0]) < 0.0 and ticker_rank.get(old_s0, 99) >= 3)
                            or (_is_overhead_supply_trap(t_pos, old_s0) and ticker_rank.get(old_s0, 99) >= 2)
                        )
                        if s0_bad:
                            for idx_k in [1, 2]:
                                ck = selected_stks[idx_k]
                                if (_is_super_winner(t_pos, ck) or _is_resilient_group_leader(t_pos, ck) or _is_pit_fund_star(t_pos, ck)) and not _is_crowded_outflow(t_pos, ck):
                                    selected_stks[0], selected_stks[idx_k] = selected_stks[idx_k], selected_stks[0]
                                    break
                        if selected_stks[0] != old_s0:
                            slot0_swapped = True

                    holding_tenure = {c_i: holding_tenure.get(c_i, 0) + 1 for c_i in selected_stks}
                    if n == 3:
                        s0 = max(float(sc_row[selected_stks[0]]), 0.05)
                        s1 = max(float(sc_row[selected_stks[1]]), 0.05)
                        s2 = max(float(sc_row[selected_stks[2]]), 0.05)
                        dv0 = max(float(down_vol20_arr[t_pos, selected_stks[0]]), 0.12)
                        dv1 = max(float(down_vol20_arr[t_pos, selected_stks[1]]), 0.12)
                        dv2 = max(float(down_vol20_arr[t_pos, selected_stks[2]]), 0.12)
                        io0 = float(io20_arr[t_pos, selected_stks[0]])
                        io1 = float(io20_arr[t_pos, selected_stks[1]])
                        io2 = float(io20_arr[t_pos, selected_stks[2]])
                        fs0 = float(f_score_mat[t_pos, selected_stks[0]]) if not np.isnan(f_score_mat[t_pos, selected_stks[0]]) else 0.0
                        fs1 = float(f_score_mat[t_pos, selected_stks[1]]) if not np.isnan(f_score_mat[t_pos, selected_stks[1]]) else 0.0
                        fs2 = float(f_score_mat[t_pos, selected_stks[2]]) if not np.isnan(f_score_mat[t_pos, selected_stks[2]]) else 0.0

                        def _get_b_bonus(ci_x):
                            b_val = 0.09 if (_is_super_winner(t_pos, ci_x) or _is_resilient_group_leader(t_pos, ci_x)) else 0.0
                            if float(good_bad_vol_ratio_arr[t_pos, ci_x]) >= 1.55 and float(prox_52w_arr[t_pos, ci_x]) >= 0.94 and float(io20_arr[t_pos, ci_x]) >= 0.02:
                                b_val += 0.05
                            return b_val

                        b0 = _get_b_bonus(selected_stks[0])
                        b1 = _get_b_bonus(selected_stks[1])
                        b2 = _get_b_bonus(selected_stks[2])
                        ratio_01 = s0 / (s1 + 1e-6)
                        cur_w0_cap = 0.65 if (b0 >= 0.09 and float(prox_52w_arr[t_pos, selected_stks[0]]) >= 0.92 and not _is_crowded_outflow(t_pos, selected_stks[0])) else 0.62
                        w0 = float(np.clip(
                            0.52 + 0.20 * (ratio_01 - 1.08) - 0.25 * (dv0 - 0.25)
                            + 0.20 * np.clip(io0, -0.10, 0.15)
                            + 0.08 * np.clip(fs0, -0.15, 0.30)
                            + b0,
                            0.45, cur_w0_cap
                        ))
                        rem = 1.0 - w0
                        k1 = (s1 * (1.0 + 0.20 * np.clip(io1, -0.10, 0.15) + 0.08 * np.clip(fs1, -0.15, 0.30) + b1)) / (dv1 ** 0.35)
                        k2 = (s2 * (1.0 + 0.20 * np.clip(io2, -0.10, 0.15) + 0.08 * np.clip(fs2, -0.15, 0.30) + b2)) / (dv2 ** 0.35)
                        if (_is_crowded_outflow(t_pos, selected_stks[2]) or _is_pit_fund_defect(t_pos, selected_stks[2])) and not _is_crowded_outflow(t_pos, selected_stks[1]):
                            k2 *= 0.60
                        norm_weights = [w0, rem * (k1 / (k1 + k2 + 1e-9)), rem * (k2 / (k1 + k2 + 1e-9))]
                    else:
                        bw_slice = base_weights[:n]
                        tot_bw = sum(bw_slice)
                        norm_weights = [w / tot_bw for w in bw_slice]

                    # 🌟 1B Top-3 內部過熱降權轉移 + 超級大牛股溫和過熱保護 (Gervais et al. 2001 JF × Da et al. 2014 RFS: Soft_85_Below_45)
                    adj_weights = list(norm_weights)
                    oh_flags = []
                    oh_retains = []
                    for i in range(n):
                        ci = selected_stks[i]
                        b60 = float(bias60_arr[t_pos, ci])
                        r5 = float(rmom5_arr[t_pos, ci])
                        is_oh = (b60 > 0.25 and r5 > 0.05)
                        retain_mult = 0.65
                        if is_oh:
                            is_sw_i = _is_super_winner(t_pos, ci) or (float(io20_arr[t_pos, ci]) >= 0.03 and not _is_pit_fund_defect(t_pos, ci))
                            if is_sw_i and b60 <= 0.45:
                                retain_mult = 0.85
                        oh_flags.append(is_oh)
                        oh_retains.append(retain_mult)
                    non_oh_idx = [i for i in range(n) if not oh_flags[i]]
                    if len(non_oh_idx) > 0 and any(oh_flags):
                        cut_sum = 0.0
                        for i in range(n):
                            if oh_flags[i]:
                                c_w = adj_weights[i] * (1.0 - oh_retains[i])
                                adj_weights[i] -= c_w
                                cut_sum += c_w
                        add_each = cut_sum / len(non_oh_idx)
                        for i in non_oh_idx:
                            adj_weights[i] += add_each

                    target_alloc = {selected_stks[idx_s]: adj_weights[idx_s] * exposure for idx_s in range(n)}

                    raw_tw_df = env.get("raw_px_tw", None)
                    raw_us_df = env.get("raw_px_us", None)
                    period_picks_info = []
                    for idx_s, c_i in enumerate(selected_stks):
                        sym = cols[c_i]
                        eff_out_pos = None
                        eff_in_pos = in_pos if _can_trade_today(in_pos, c_i) else _first_tradable_pos(in_pos, c_i)
                        p_in = float(px_open_arr[eff_in_pos, c_i])
                        # 若為當前進行中調倉，出場價格取最新收盤價
                        if is_active_tranche:
                            p_out = float(px_adj_arr[out_pos, c_i])
                        else:
                            eff_out_pos = out_pos if _can_trade_today(out_pos, c_i) else _first_tradable_pos(out_pos, c_i)
                            p_out = float(px_open_arr[eff_out_pos, c_i])
                            if np.isnan(p_out) or p_out <= 0:
                                p_out = float(px_adj_arr[eff_out_pos, c_i])
                        p_ret = ((p_out / p_in) - 1.0) * 100.0 if (p_in > 0 and p_out > 0 and not np.isnan(p_in) and not np.isnan(p_out)) else 0.0

                        disp_in = p_in
                        disp_out = p_out
                        if sym.endswith(".TW") and raw_tw_df is not None and sym in raw_tw_df.columns:
                            raw_c_in = float(raw_tw_df.iloc[in_pos][sym])
                            adj_c_in = float(px_adj_arr[in_pos, c_i])
                            if raw_c_in > 0 and not np.isnan(raw_c_in) and adj_c_in > 0 and not np.isnan(adj_c_in):
                                disp_in = p_in * (raw_c_in / adj_c_in)
                                disp_out = disp_in * (1.0 + p_ret / 100.0)
                        elif not sym.endswith(".TW") and raw_us_df is not None and sym in raw_us_df.columns:
                            raw_c_in = float(raw_us_df.iloc[in_pos][sym])
                            adj_c_in = float(px_adj_arr[in_pos, c_i])
                            if raw_c_in > 0 and not np.isnan(raw_c_in) and adj_c_in > 0 and not np.isnan(adj_c_in):
                                disp_in = p_in * (raw_c_in / adj_c_in)
                                if sym == "AAPL":
                                    in_dt = dates_idx[in_pos]
                                    if in_dt < pd.Timestamp("2005-02-28"):
                                        disp_in *= 56.0
                                    elif in_dt < pd.Timestamp("2014-06-09"):
                                        disp_in *= 28.0
                                    elif in_dt < pd.Timestamp("2020-08-31"):
                                        disp_in *= 4.0
                                disp_out = disp_in * (1.0 + p_ret / 100.0)

                        is_retained = c_i in old_holdings_set
                        is_tilted_down = (oh_flags[idx_s] and len(non_oh_idx) > 0)
                        is_p4_staged = (not is_retained) and (float(bias60_arr[t_pos, c_i]) > 0.45) and (not _is_super_winner(t_pos, c_i))
                        if is_retained:
                            action_label = "🔄 贏家續抱 (過熱降權)" if is_tilted_down else "🔄 贏家續抱"
                        elif is_p4_staged:
                            action_label = "🟢 買入建倉 (P4高乖離分批低接)"
                        else:
                            action_label = "🟢 買入建倉 (過熱降權)" if is_tilted_down else "🟢 買入建倉"

                        pk_item = {
                            "rank": idx_s + 1,
                            "ticker": sym,
                            "name": get_stock_name(sym),
                            "market": "TW" if sym.endswith(".TW") else "US",
                            "weight": round(adj_weights[idx_s] * exposure * 100.0, 1),
                            "entry_price": round(disp_in, 2),
                            "exit_price": round(disp_out, 2),
                            "period_ret": round(p_ret, 2),
                            "is_active": is_active_tranche,
                            "action": action_label,
                            "tenure_months": holding_tenure.get(c_i, 1)
                        }
                        if eff_in_pos != in_pos:
                            pk_item["entry_date"] = str(dates_idx[eff_in_pos])[:10]
                        if (not is_active_tranche) and (eff_out_pos is not None) and eff_out_pos != out_pos:
                            pk_item["exit_date"] = str(dates_idx[eff_out_pos])[:10]
                        period_picks_info.append(pk_item)

                    next_sched_str = "預計下次月初換倉" if day_target == 1 else "預計下次月下旬換倉"
                    if is_active_tranche:
                        ny, nm = (t_date.year + 1, 1) if t_date.month == 12 else (t_date.year, t_date.month + 1)
                        cand_nxt = pd.Timestamp(year=ny, month=nm, day=(1 if day_target == 1 else 22))
                        while cand_nxt.weekday() >= 5 or (cand_nxt.month == 1 and cand_nxt.day == 1):
                            cand_nxt += pd.Timedelta(days=1)
                        next_sched_str = f"持有中 (預計 {cand_nxt.strftime('%Y-%m-%d')} 換倉)"
                    cur_tranche_rec = {
                        "year": int(t_date.year),
                        "rebal_date": str(t_date)[:10],
                        "entry_date": str(t_in)[:10],
                        "exit_date": next_sched_str if is_active_tranche else str(t_out)[:10],
                        "tranche": tranche_name,
                        "exposure_pct": round(exposure * 100.0, 1),
                        "breadth": round(br, 2),
                        "defense_reason": build_exposure_reason(round(exposure * 100.0, 1), round(br, 2), td_triggered=td_triggered),
                        "is_active": is_active_tranche,
                        "picks": period_picks_info
                    }
                    all_tranche_records.append(cur_tranche_rec)

                    for c_i in list(holdings.keys()):
                        if c_i not in target_alloc:
                            if _can_trade_today(in_pos, c_i):
                                out_px = px_open_arr[in_pos, c_i]
                                cash += holdings[c_i]["shares"] * out_px * (1.0 - fee_sell_arr[c_i])
                                del holdings[c_i]
                            else:
                                deferred_sells.add(c_i)

                    cur_val = cash + sum(
                        holdings[c_i]["shares"] * float(px_open_arr[in_pos, c_i] if _can_trade_today(in_pos, c_i) else px_adj_arr[in_pos, c_i])
                        for c_i in holdings
                        if not np.isnan(px_open_arr[in_pos, c_i] if _can_trade_today(in_pos, c_i) else px_adj_arr[in_pos, c_i])
                    )
                    for idx_s, c_i in enumerate(selected_stks):
                        tgt_w = target_alloc[c_i]
                        if c_i in holdings and _can_trade_today(in_pos, c_i):
                            op = float(px_open_arr[in_pos, c_i])
                            cur_sh = holdings[c_i]["shares"]
                            cur_w = (cur_sh * op) / cur_val if cur_val > 0 else 0.0
                            force_trim = oh_flags[idx_s] or slot0_swapped
                            if (abs(cur_w - tgt_w) > drift_tol or force_trim) and (cur_val * tgt_w) < (cur_sh * op):
                                sell_sh = ((cur_sh * op) - (cur_val * tgt_w)) / op
                                cash += sell_sh * op * (1.0 - fee_sell_arr[c_i])
                                holdings[c_i]["shares"] -= sell_sh

                    for c_i, tgt_w in target_alloc.items():
                        if not _can_trade_today(in_pos, c_i):
                            continue
                        op = float(px_open_arr[in_pos, c_i])
                        c_t = float(px_adj_arr[t_pos, c_i])
                        cur_sh = holdings[c_i]["shares"] if c_i in holdings else 0.0
                        cur_w = (cur_sh * op) / cur_val if cur_val > 0 else 0.0
                        eff_tol = 0.04 if (slot0_swapped or _is_super_winner(t_pos, c_i) or _is_resilient_group_leader(t_pos, c_i)) else drift_tol
                        if c_i in holdings and abs(cur_w - tgt_w) <= eff_tol:
                            continue
                        diff_val = (cur_val * tgt_w) - (cur_sh * op)
                        if diff_val > 0 and op > 0 and cash > 0:
                            actual_buy = min(cash, diff_val)
                            is_new = c_i not in old_holdings_set
                            # [R13 P4] 極端拋物線乖離 (Bias60 > 45%) 新倉 50/50 分批低接保護 (50% T+1 開盤 + 50% 掛 C_T×0.98 等 3 日)
                            if is_new and float(bias60_arr[t_pos, c_i]) > 0.45 and (not _is_super_winner(t_pos, c_i)) and c_t > 0:
                                lim_px = c_t * 0.98
                                if op <= lim_px:
                                    sh = (actual_buy * (1.0 - fee_buy_arr[c_i])) / op
                                    cash -= actual_buy
                                    holdings[c_i] = {"shares": sh, "entry_px": op, "peak_px": op}
                                else:
                                    open_b = actual_buy * 0.50
                                    rem_b = actual_buy - open_b
                                    sh0 = (open_b * (1.0 - fee_buy_arr[c_i])) / op
                                    cash -= actual_buy
                                    holdings[c_i] = {"shares": sh0, "entry_px": op, "peak_px": op}
                                    pending_orders.append({
                                        "c_i": c_i,
                                        "reserved_cash": rem_b,
                                        "limit_px": lim_px,
                                        "expire_pos": cur_pos + 3,
                                    })
                            else:
                                sh = (actual_buy * (1.0 - fee_buy_arr[c_i])) / op
                                cash -= actual_buy
                                if c_i in holdings:
                                    holdings[c_i]["shares"] += sh
                                else:
                                    holdings[c_i] = {"shares": sh, "entry_px": op, "peak_px": op}

                p_idx += 1
            elif cur_pos >= 2:
                t_pos = cur_pos - 1
                in_pos = cur_pos

                # 🌟 [R13 P1] 純油氣族群 (G_OIL_REFINING / G_OIL_UPSTREAM) 盤中觸發 S3 實體商品崩跌戰術換馬
                if len(holdings) > 0:
                    to_exit = [
                        c_i for c_i in list(holdings.keys())
                        if veto_s1_arr[t_pos, c_i] and bool(pure_oil_gas_mask[c_i])
                    ]
                    freed_cash = 0.0
                    exited_syms_info = []
                    for c_i in to_exit:
                        if not _can_trade_today(in_pos, c_i):
                            deferred_sells.add(c_i)
                            continue
                        op_out = float(px_open_arr[in_pos, c_i])
                        if not np.isnan(op_out) and op_out > 0:
                            sym_ex = cols[c_i]
                            proceeds = holdings[c_i]["shares"] * op_out * (1.0 - fee_sell_arr[c_i])
                            cash += proceeds
                            freed_cash += proceeds
                            exited_this_period.add(c_i)
                            exited_syms_info.append((sym_ex, op_out))
                            # 同步動態更新當前梯隊紀錄中之出場價與狀態
                            if all_tranche_records and all_tranche_records[-1]["tranche"] == tranche_name:
                                for pk in all_tranche_records[-1]["picks"]:
                                    if pk["ticker"] == sym_ex and pk.get("action", "").find("P1") < 0:
                                        disp_ex_out = op_out
                                        raw_us_df = env.get("raw_px_us", None)
                                        if not sym_ex.endswith(".TW") and raw_us_df is not None and sym_ex in raw_us_df.columns:
                                            rc_v = float(raw_us_df.iloc[in_pos][sym_ex])
                                            ac_v = float(px_adj_arr[in_pos, c_i])
                                            if rc_v > 0 and ac_v > 0 and not np.isnan(rc_v) and not np.isnan(ac_v):
                                                disp_ex_out = op_out * (rc_v / ac_v)
                                        pk["exit_price"] = round(disp_ex_out, 2)
                                        pk["period_ret"] = round((disp_ex_out / pk["entry_price"] - 1.0) * 100.0, 2) if pk["entry_price"] > 0 else 0.0
                                        pk["exit_date"] = str(current_dt)[:10]
                                        pk["is_active"] = False
                                        pk["action"] = f"⚡ {str(current_dt)[5:10].replace('-', '/')} P1油氣S3破線換馬出場"
                            del holdings[c_i]
                            holding_tenure.pop(c_i, None)

                    if freed_cash > 100.0 and float(daily_exp[t_pos]) >= 0.50:
                        s_idx = daily_sorted[t_pos]
                        n_need = len(to_exit)
                        cands_picked = []
                        for cand_i in s_idx[:8]:
                            if len(cands_picked) >= n_need or (len(holdings) + len(cands_picked)) >= 3:
                                break
                            cand_i = int(cand_i)
                            if (
                                cand_i not in holdings
                                and cand_i not in exited_this_period
                                and cand_i not in cands_picked
                                and _can_trade_today(in_pos, cand_i)
                                and not pit_defect_ff[t_pos, cand_i]
                                and not _is_crowded_outflow(t_pos, cand_i)
                                and not _is_overhead_supply_trap(t_pos, cand_i)
                                and float(io20_arr[t_pos, cand_i]) >= 0.0
                            ):
                                cands_picked.append(cand_i)
                        if len(cands_picked) > 0:
                            tot_deploy = min(cash, freed_cash * float(daily_exp[t_pos]))
                            each_cash = tot_deploy / len(cands_picked)
                            for cand_i in cands_picked:
                                op_in = float(px_open_arr[in_pos, cand_i])
                                if not np.isnan(op_in) and op_in > 0:
                                    sh_new = (each_cash * (1.0 - fee_buy_arr[cand_i])) / op_in
                                    cash -= each_cash
                                    holdings[cand_i] = {"shares": sh_new, "entry_px": op_in, "peak_px": op_in}
                                    holding_tenure[cand_i] = 1
                                    # 同步動態寫入當前梯隊紀錄之新換入標的
                                    if all_tranche_records and all_tranche_records[-1]["tranche"] == tranche_name:
                                        rec_last = all_tranche_records[-1]
                                        sym_new = cols[cand_i]
                                        end_p_pos = len(dates_idx) - 1 if rec_last["is_active"] else dt_to_pos.get(pd.Timestamp(rec_last["exit_date"]), in_pos)
                                        p_end_v = float(px_adj_arr[end_p_pos, cand_i]) if rec_last["is_active"] else float(px_open_arr[end_p_pos, cand_i])
                                        p_ret_sw = ((p_end_v / op_in) - 1.0) * 100.0 if (op_in > 0 and p_end_v > 0 and not np.isnan(p_end_v)) else 0.0
                                        disp_sw_in = op_in
                                        raw_us_df = env.get("raw_px_us", None)
                                        if not sym_new.endswith(".TW") and raw_us_df is not None and sym_new in raw_us_df.columns:
                                            rc_v = float(raw_us_df.iloc[in_pos][sym_new])
                                            ac_v = float(px_adj_arr[in_pos, cand_i])
                                            if rc_v > 0 and ac_v > 0 and not np.isnan(rc_v) and not np.isnan(ac_v):
                                                disp_sw_in = op_in * (rc_v / ac_v)
                                        disp_sw_out = disp_sw_in * (1.0 + p_ret_sw / 100.0)
                                        ex_from = exited_syms_info[0][0] if exited_syms_info else "油氣股"
                                        rec_last["picks"].append({
                                            "rank": len(rec_last["picks"]) + 1,
                                            "ticker": sym_new,
                                            "name": get_stock_name(sym_new),
                                            "market": "TW" if sym_new.endswith(".TW") else "US",
                                            "weight": round(25.0 / len(cands_picked), 1),
                                            "entry_date": str(current_dt)[:10],
                                            "entry_price": round(disp_sw_in, 2),
                                            "exit_price": round(disp_sw_out, 2),
                                            "period_ret": round(p_ret_sw, 2),
                                            "is_active": bool(rec_last["is_active"]),
                                            "action": f"持有中 (⚡{str(current_dt)[5:10].replace('-', '/')} P1換馬自{ex_from})" if rec_last["is_active"] else f"⚡{str(current_dt)[5:10].replace('-', '/')} P1盤中換馬建倉",
                                            "tenure_months": 1
                                        })

                # 🌟 市場狀態轉換閘門 (Cooper 2004 JF) + [R13 P2] 恐慌修復盤中進場閘門 (Post-Shock Exposure Recovery Gate)
                sorted_indices = daily_sorted[t_pos]
                exposure = float(daily_exp[t_pos])
                # [R28 M0_FIX_PFTD_SHOCK] 月內重檢 PF-TD 高檔未破月線頂背離護盾
                if (0.40 < exposure <= 0.65) and (float(qqq_p_arr[t_pos]) >= float(qqq_m20_arr[t_pos])):
                    exposure = 0.0 if float(daily_top5_io20[t_pos]) <= -0.10 else 0.16
                sc_row = score_arr[t_pos]
                if exposure > 0 and len(sorted_indices) > 0:
                    cur_stk_val = sum(holdings[c_i]["shares"] * float(px_open_arr[in_pos, c_i]) for c_i in holdings if not np.isnan(px_open_arr[in_pos, c_i]))
                    cur_tot_val = cash + cur_stk_val
                    cur_exp_ratio = cur_stk_val / cur_tot_val if cur_tot_val > 0 else 0.0
                    cooper_ok = (
                        ((exposure - cur_exp_ratio) >= 0.15)
                        and (last_rebal_br < 0.50)
                        and (float(br_arr[t_pos]) >= 0.50)
                        and (float(qqq_p_arr[t_pos]) > float(qqq_m20_arr[t_pos]))
                    )
                    shock_ok = (
                        (not last_rebal_c20)
                        and (not last_rebal_td)
                        and (last_rebal_exp <= 0.60)
                        and (exposure >= 0.85)
                        and ((exposure - cur_exp_ratio) >= 0.25)
                        and (float(br_arr[t_pos]) >= 0.55)
                        and (float(qqq_p_arr[t_pos]) > float(qqq_m20_arr[t_pos]))
                        and (float(spy_p_arr[t_pos]) > float(spy_ma20_arr[t_pos]))
                        and (float(daily_top5_io20[t_pos]) > 0.01)
                    )
                    if cooper_ok or shock_ok:
                        selected_stks = list(holdings.keys())
                        for c_i in sorted_indices:
                            if len(selected_stks) >= 3: break
                            c_i = int(c_i)
                            if c_i not in selected_stks:
                                if not _can_trade_today(in_pos, c_i):
                                    continue
                                # 🌟 [R14 P1: CIE-1] 盤中回補乾淨進場衛生鎖：過濾當期財報瑕疵、族群高潮派發、52W上方套牢與機構出貨股
                                if (
                                    pit_defect_ff[t_pos, c_i]
                                    or _is_crowded_outflow(t_pos, c_i)
                                    or _is_overhead_supply_trap(t_pos, c_i)
                                    or float(io20_arr[t_pos, c_i]) < -0.02
                                ):
                                    continue
                                selected_stks.append(c_i)
                                holding_tenure[c_i] = 1
                        n = min(3, len(selected_stks))
                        selected_stks = selected_stks[:n]
                        if n > 0:
                            if n == 3:
                                s0 = max(float(sc_row[selected_stks[0]]), 0.05)
                                s1 = max(float(sc_row[selected_stks[1]]), 0.05)
                                s2 = max(float(sc_row[selected_stks[2]]), 0.05)
                                dv0 = max(float(down_vol20_arr[t_pos, selected_stks[0]]), 0.12)
                                dv1 = max(float(down_vol20_arr[t_pos, selected_stks[1]]), 0.12)
                                dv2 = max(float(down_vol20_arr[t_pos, selected_stks[2]]), 0.12)
                                ratio_01 = s0 / (s1 + 1e-6)
                                w0 = float(np.clip(0.52 + 0.20 * (ratio_01 - 1.08) - 0.25 * (dv0 - 0.25), 0.45, 0.60))
                                rem = 1.0 - w0
                                k1 = s1 / (dv1 ** 0.35)
                                k2 = s2 / (dv2 ** 0.35)
                                norm_weights = [w0, rem * (k1 / (k1 + k2 + 1e-9)), rem * (k2 / (k1 + k2 + 1e-9))]
                            else:
                                bw_slice = base_weights[:n]
                                tot_bw = sum(bw_slice)
                                norm_weights = [w / tot_bw for w in bw_slice]
                            target_alloc = {selected_stks[idx_s]: norm_weights[idx_s] * exposure for idx_s in range(n)}
                            did_intraday_ramp = False
                            for c_i, tgt_w in target_alloc.items():
                                if not _can_trade_today(in_pos, c_i):
                                    continue
                                op = float(px_open_arr[in_pos, c_i])
                                cur_sh = holdings[c_i]["shares"] if c_i in holdings else 0.0
                                diff_val = (cur_tot_val * tgt_w) - (cur_sh * op)
                                if diff_val > (cur_tot_val * 0.05) and op > 0 and cash > 0:
                                    actual_buy = min(cash, diff_val)
                                    sh = (actual_buy * (1.0 - fee_buy_arr[c_i])) / op
                                    cash -= actual_buy
                                    did_intraday_ramp = True
                                    if c_i in holdings:
                                        holdings[c_i]["shares"] += sh
                                    else:
                                        holdings[c_i] = {"shares": sh, "entry_px": op, "peak_px": op}
                                        # 若盤中加碼新增了原本未在調倉首日名單內的標的，同步補入明細確保 100% 透明可核對
                                        if all_tranche_records and all_tranche_records[-1]["tranche"] == tranche_name:
                                            rec_last = all_tranche_records[-1]
                                            sym_r = cols[c_i]
                                            if not any(pk["ticker"] == sym_r for pk in rec_last["picks"]):
                                                end_p_pos = len(dates_idx) - 1 if rec_last["is_active"] else dt_to_pos.get(pd.Timestamp(rec_last["exit_date"]), in_pos)
                                                p_end_v = float(px_adj_arr[end_p_pos, c_i]) if rec_last["is_active"] else float(px_open_arr[end_p_pos, c_i])
                                                p_ret_r = ((p_end_v / op) - 1.0) * 100.0 if (op > 0 and p_end_v > 0 and not np.isnan(p_end_v)) else 0.0
                                                disp_r_in = op
                                                raw_us_df = env.get("raw_px_us", None)
                                                if not sym_r.endswith(".TW") and raw_us_df is not None and sym_r in raw_us_df.columns:
                                                    rc_v = float(raw_us_df.iloc[in_pos][sym_r])
                                                    ac_v = float(px_adj_arr[in_pos, c_i])
                                                    if rc_v > 0 and ac_v > 0 and not np.isnan(rc_v) and not np.isnan(ac_v):
                                                        disp_r_in = op * (rc_v / ac_v)
                                                disp_r_out = disp_r_in * (1.0 + p_ret_r / 100.0)
                                                rec_last["picks"].append({
                                                    "rank": len(rec_last["picks"]) + 1,
                                                    "ticker": sym_r,
                                                    "name": get_stock_name(sym_r),
                                                    "market": "TW" if sym_r.endswith(".TW") else "US",
                                                    "weight": round(tgt_w * 100.0, 1),
                                                    "entry_date": str(current_dt)[:10],
                                                    "entry_price": round(disp_r_in, 2),
                                                    "exit_price": round(disp_r_out, 2),
                                                    "period_ret": round(p_ret_r, 2),
                                                    "is_active": bool(rec_last["is_active"]),
                                                    "action": f"持有中 (⚡{str(current_dt)[5:10].replace('-', '/')} P2盤中修復加碼)" if rec_last["is_active"] else f"⚡{str(current_dt)[5:10].replace('-', '/')} P2盤中修復加碼",
                                                    "tenure_months": 1
                                                })
                            if did_intraday_ramp and all_tranche_records and all_tranche_records[-1]["tranche"] == tranche_name:
                                rec_last = all_tranche_records[-1]
                                gate_lbl = "P2恐慌修復閘門" if shock_ok else "Cooper狀態轉換閘門"
                                tag_str = f"；⚡ {str(current_dt)[5:10].replace('-', '/')} 觸發 {gate_lbl} 動態回補至 {exposure*100:.0f}%"
                                if tag_str not in rec_last["defense_reason"]:
                                    rec_last["defense_reason"] += tag_str

            # [R13 P4] 處理待成交之 -2% 低接限價單 (未成交期間保留資金享短債生息，3 日到期若仍站穩月線且主力吸籌則補齊，否則保留現金)
            if pending_orders:
                still_p = []
                for od in pending_orders:
                    c_i = od["c_i"]
                    r_cash = od["reserved_cash"]
                    lim = od["limit_px"]
                    op_today = float(px_open_arr[cur_pos, c_i])
                    low_today = float(px_low_arr[cur_pos, c_i])
                    tradable_now = _can_trade_today(cur_pos, c_i)
                    if tradable_now and (not np.isnan(low_today)) and low_today <= lim:
                        fill_px = min(op_today, lim) if (not np.isnan(op_today) and op_today > 0) else lim
                        sh = (r_cash * (1.0 - fee_buy_arr[c_i])) / fill_px
                        if c_i in holdings:
                            holdings[c_i]["shares"] += sh
                        else:
                            holdings[c_i] = {"shares": sh, "entry_px": fill_px, "peak_px": fill_px}
                    elif cur_pos >= od["expire_pos"]:
                        c_td = float(px_adj_arr[cur_pos, c_i])
                        if tradable_now and (not np.isnan(c_td)) and c_td > float(ma20_arr[cur_pos, c_i]) and float(io20_arr[cur_pos, c_i]) > 0.01:
                            sh = (r_cash * (1.0 - fee_buy_arr[c_i])) / c_td
                            if c_i in holdings:
                                holdings[c_i]["shares"] += sh
                            else:
                                holdings[c_i] = {"shares": sh, "entry_px": c_td, "peak_px": c_td}
                        else:
                            cash += r_cash
                    else:
                        od["reserved_cash"] *= 1.0 + float(safe_cash_ret.iloc[cur_pos])
                        still_p.append(od)
                pending_orders = still_p

            # 下市 / 併購終止交易強制結算鎖：若持倉標的到達資料庫最後一個真實交易日且非全市場最新日，當日收盤強制結算為現金 (禁留殭屍持倉)
            for c_dl in list(holdings.keys()):
                lv_pos = int(last_valid_pos_arr[c_dl])
                if 0 <= lv_pos < N_DATES - 1 and cur_pos >= lv_pos:
                    dl_px = float(px_adj_arr[lv_pos, c_dl])
                    if not np.isnan(dl_px) and dl_px > 0:
                        cash += holdings[c_dl]["shares"] * dl_px * (1.0 - fee_sell_arr[c_dl])
                    del holdings[c_dl]
                    holding_tenure.pop(c_dl, None)
                    deferred_sells.discard(c_dl)
                    exited_this_period.add(c_dl)
                    if all_tranche_records and all_tranche_records[-1]["tranche"] == tranche_name:
                        sym_dl = cols[c_dl]
                        dl_dt_str = str(dates_idx[lv_pos])[:10]
                        for pk in all_tranche_records[-1]["picks"]:
                            if pk["ticker"] == sym_dl and ("P1" not in pk.get("action", "")) and ("終止上市" not in pk.get("action", "")):
                                if not np.isnan(dl_px) and dl_px > 0:
                                    disp_dl = dl_px
                                    raw_us_df = env.get("raw_px_us", None)
                                    raw_tw_df = env.get("raw_px_tw", None)
                                    if sym_dl.endswith(".TW") and raw_tw_df is not None and sym_dl in raw_tw_df.columns:
                                        rc_v = float(raw_tw_df.iloc[lv_pos][sym_dl])
                                        ac_v = float(px_adj_arr[lv_pos, c_dl])
                                        if rc_v > 0 and ac_v > 0 and not np.isnan(rc_v) and not np.isnan(ac_v):
                                            disp_dl = dl_px * (rc_v / ac_v)
                                    elif not sym_dl.endswith(".TW") and raw_us_df is not None and sym_dl in raw_us_df.columns:
                                        rc_v = float(raw_us_df.iloc[lv_pos][sym_dl])
                                        ac_v = float(px_adj_arr[lv_pos, c_dl])
                                        if rc_v > 0 and ac_v > 0 and not np.isnan(rc_v) and not np.isnan(ac_v):
                                            disp_dl = dl_px * (rc_v / ac_v)
                                    pk["exit_price"] = round(disp_dl, 2)
                                    pk["period_ret"] = round((disp_dl / pk["entry_price"] - 1.0) * 100.0, 2) if pk["entry_price"] > 0 else 0.0
                                pk["exit_date"] = dl_dt_str
                                pk["is_active"] = False
                                pk["action"] = f"🔚 {dl_dt_str[5:10].replace('-', '/')} 終止上市/併購結算"

            # 收盤後對真正留存隔夜之未投資現金結算每日 1x 避險資產報酬 (徹底消除盤前/買入當日雙重計息)
            if cash > 0:
                cash *= 1.0 + float(safe_cash_ret.iloc[cur_pos])

            reserved_total = sum(od["reserved_cash"] for od in pending_orders)
            val = cash + reserved_total
            for c_i, hinfo in holdings.items():
                if not np.isnan(px_adj_arr[cur_pos, c_i]):
                    val += hinfo["shares"] * float(px_adj_arr[cur_pos, c_i])
            daily_equity.loc[current_dt] = val
            eq_hist.append(val)

        if len(pending_rebal_dates) > 0:
            t_date = pending_rebal_dates[-1]
            t_pos = dt_to_pos[t_date]
            sorted_indices = daily_sorted[t_pos]
            exposure = float(daily_exp[t_pos])
            sc_row = score_arr[t_pos]
            br = float(br_arr[t_pos])
            q_ge20 = float(qqq_p_arr[t_pos]) >= float(qqq_m20_arr[t_pos])
            t5_io = float(daily_top5_io20[t_pos])
            td_triggered = False
            if (0.40 < exposure <= 0.65) and q_ge20:
                td_triggered = True
                exposure = 0.0 if t5_io <= -0.10 else 0.16
            if exposure > 0 and len(eq_hist) >= 63:
                _pk_eq = max(eq_hist[-63:])
                if _pk_eq > 0 and (eq_hist[-1] / _pk_eq - 1.0) <= -0.13:
                    exposure = min(exposure, 0.60)

            cand_entry = t_date + pd.Timedelta(days=1)
            while cand_entry.weekday() >= 5 or (cand_entry.month == 1 and cand_entry.day == 1):
                cand_entry += pd.Timedelta(days=1)
            ny, nm_m = (t_date.year + 1, 1) if t_date.month == 12 else (t_date.year, t_date.month + 1)
            cand_nxt = pd.Timestamp(year=ny, month=nm_m, day=day_target)
            while cand_nxt.weekday() >= 5 or (cand_nxt.month == 1 and cand_nxt.day == 1):
                cand_nxt += pd.Timedelta(days=1)

            tr_recs_here = [lg for lg in all_tranche_records if lg["tranche"] == tranche_name]
            prev_rec = tr_recs_here[-1] if tr_recs_here else None
            prev_syms = " / ".join(x["ticker"] for x in (prev_rec.get("picks", []) if prev_rec else [])) if prev_rec else "無"
            prev_rebal_dt_str = prev_rec["rebal_date"] if prev_rec else "-"
            is_a = (day_target == 1)
            tr_key = "tranche_a" if is_a else "tranche_b"
            out_picks = []

            if exposure > 0 and sorted_indices is not None and len(sorted_indices) > 0:
                old_holdings_set = set(holdings.keys())
                ticker_rank = {int(c_i): rk + 1 for rk, c_i in enumerate(sorted_indices)}
                selected_stks = []
                for c_i in list(holdings.keys()):
                    if 0 <= last_valid_pos_arr[c_i] < N_DATES - 1 and t_pos >= last_valid_pos_arr[c_i]:
                        continue
                    if veto_s1_arr[t_pos, c_i]:
                        continue
                    if float(sc_row[c_i]) < min_score_thr:
                        continue
                    tenure = holding_tenure.get(c_i, 0)
                    rk = ticker_rank.get(c_i, None)
                    cur_c = float(px_adj_arr[t_pos, c_i])
                    m20_c = float(ma20_arr[t_pos, c_i])
                    if rk is not None and tenure < 4:
                        if rk <= 4 or (rk == 5 and float(io20_arr[t_pos, c_i]) > 0.0 and not (cur_c < m20_c and float(io5_arr[t_pos, c_i]) <= -0.015)):
                            if _gok(selected_stks, c_i):
                                selected_stks.append(c_i)

                top5_cands = list(sorted_indices[:pool_k])
                has_star_45 = any(_is_pit_fund_star(t_pos, int(x)) and int(x) not in selected_stks for x in top5_cands[3:pool_k]) if len(top5_cands) > 3 else False
                has_sw_45 = any(_is_super_winner(t_pos, int(x)) and int(x) not in selected_stks for x in top5_cands[3:pool_k]) if len(top5_cands) > 3 else False
                has_rgl_45 = any(_is_resilient_group_leader(t_pos, int(x)) and int(x) not in selected_stks for x in top5_cands[3:pool_k]) if len(top5_cands) > 3 else False
                for c_i in top5_cands:
                    if len(selected_stks) >= 3:
                        break
                    c_i = int(c_i)
                    if (c_i not in old_holdings_set) and (not _can_trade_today(t_pos, c_i)):
                        continue
                    tenure = holding_tenure.get(c_i, 0)
                    if c_i not in selected_stks and tenure < 4:
                        if c_i == int(sorted_indices[0]):
                            if float(bias60_arr[t_pos, c_i]) > 0.45 and float(io20_arr[t_pos, c_i]) <= 0.005 and (has_star_45 or has_sw_45 or has_rgl_45):
                                continue
                            if _gok(selected_stks, c_i):
                                selected_stks.append(c_i)
                        else:
                            io_ok = float(io20_arr[t_pos, c_i]) >= -0.025
                            fund_ok = not (has_star_45 and _is_pit_fund_defect(t_pos, c_i))
                            if has_sw_45 and float(rmom5_arr[t_pos, c_i]) >= 0.06 and float(io20_arr[t_pos, c_i]) < 0.0:
                                fund_ok = False
                            if (has_sw_45 or has_star_45 or has_rgl_45) and _is_crowded_outflow(t_pos, c_i):
                                fund_ok = False
                            if (has_sw_45 or has_star_45 or has_rgl_45) and _is_overhead_supply_trap(t_pos, c_i):
                                fund_ok = False
                            if float(bias60_arr[t_pos, c_i]) > 0.45 and float(io20_arr[t_pos, c_i]) <= 0.01 and (has_star_45 or has_sw_45 or has_rgl_45):
                                fund_ok = False
                            if io_ok and fund_ok and _gok(selected_stks, c_i):
                                selected_stks.append(c_i)

                for c_i in sorted_indices:
                    if len(selected_stks) >= 3:
                        break
                    c_i = int(c_i)
                    if (c_i not in old_holdings_set) and (not _can_trade_today(t_pos, c_i)):
                        continue
                    if c_i not in selected_stks and holding_tenure.get(c_i, 0) < 4 and _gok(selected_stks, c_i):
                        selected_stks.append(c_i)

                for c_i in sorted_indices:
                    if len(selected_stks) >= 3:
                        break
                    c_i = int(c_i)
                    if (c_i not in old_holdings_set) and (not _can_trade_today(t_pos, c_i)):
                        continue
                    if c_i not in selected_stks:
                        selected_stks.append(c_i)

                n = min(3, len(selected_stks))
                selected_stks = selected_stks[:n]
                if n == 3:
                    old_s0 = selected_stks[0]
                    s0_bad = (
                        _is_crowded_outflow(t_pos, old_s0)
                        or _is_pit_fund_defect(t_pos, old_s0)
                        or (float(io20_arr[t_pos, old_s0]) < 0.0 and ticker_rank.get(old_s0, 99) >= 3)
                        or (_is_overhead_supply_trap(t_pos, old_s0) and ticker_rank.get(old_s0, 99) >= 2)
                    )
                    if s0_bad:
                        for idx_k in [1, 2]:
                            ck = selected_stks[idx_k]
                            if (_is_super_winner(t_pos, ck) or _is_resilient_group_leader(t_pos, ck) or _is_pit_fund_star(t_pos, ck)) and not _is_crowded_outflow(t_pos, ck):
                                selected_stks[0], selected_stks[idx_k] = selected_stks[idx_k], selected_stks[0]
                                break

                if n == 3:
                    s0 = max(float(sc_row[selected_stks[0]]), 0.05)
                    s1 = max(float(sc_row[selected_stks[1]]), 0.05)
                    s2 = max(float(sc_row[selected_stks[2]]), 0.05)
                    dv0 = max(float(down_vol20_arr[t_pos, selected_stks[0]]), 0.12)
                    dv1 = max(float(down_vol20_arr[t_pos, selected_stks[1]]), 0.12)
                    dv2 = max(float(down_vol20_arr[t_pos, selected_stks[2]]), 0.12)
                    io0, io1, io2 = float(io20_arr[t_pos, selected_stks[0]]), float(io20_arr[t_pos, selected_stks[1]]), float(io20_arr[t_pos, selected_stks[2]])
                    fs0 = float(f_score_mat[t_pos, selected_stks[0]]) if not np.isnan(f_score_mat[t_pos, selected_stks[0]]) else 0.0
                    fs1 = float(f_score_mat[t_pos, selected_stks[1]]) if not np.isnan(f_score_mat[t_pos, selected_stks[1]]) else 0.0
                    fs2 = float(f_score_mat[t_pos, selected_stks[2]]) if not np.isnan(f_score_mat[t_pos, selected_stks[2]]) else 0.0

                    def _get_b_bonus_p(ci_x):
                        b_val = 0.09 if (_is_super_winner(t_pos, ci_x) or _is_resilient_group_leader(t_pos, ci_x)) else 0.0
                        if float(good_bad_vol_ratio_arr[t_pos, ci_x]) >= 1.55 and float(prox_52w_arr[t_pos, ci_x]) >= 0.94 and float(io20_arr[t_pos, ci_x]) >= 0.02:
                            b_val += 0.05
                        return b_val

                    b0, b1, b2 = _get_b_bonus_p(selected_stks[0]), _get_b_bonus_p(selected_stks[1]), _get_b_bonus_p(selected_stks[2])
                    ratio_01 = s0 / (s1 + 1e-6)
                    cur_w0_cap = 0.65 if (b0 >= 0.09 and float(prox_52w_arr[t_pos, selected_stks[0]]) >= 0.92 and not _is_crowded_outflow(t_pos, selected_stks[0])) else 0.62
                    w0 = float(np.clip(
                        0.52 + 0.20 * (ratio_01 - 1.08) - 0.25 * (dv0 - 0.25)
                        + 0.20 * np.clip(io0, -0.10, 0.15) + 0.08 * np.clip(fs0, -0.15, 0.30) + b0,
                        0.45, cur_w0_cap
                    ))
                    rem = 1.0 - w0
                    k1 = (s1 * (1.0 + 0.20 * np.clip(io1, -0.10, 0.15) + 0.08 * np.clip(fs1, -0.15, 0.30) + b1)) / (dv1 ** 0.35)
                    k2 = (s2 * (1.0 + 0.20 * np.clip(io2, -0.10, 0.15) + 0.08 * np.clip(fs2, -0.15, 0.30) + b2)) / (dv2 ** 0.35)
                    if (_is_crowded_outflow(t_pos, selected_stks[2]) or _is_pit_fund_defect(t_pos, selected_stks[2])) and not _is_crowded_outflow(t_pos, selected_stks[1]):
                        k2 *= 0.60
                    norm_weights = [w0, rem * (k1 / (k1 + k2 + 1e-9)), rem * (k2 / (k1 + k2 + 1e-9))]
                elif n > 0:
                    bw_slice = base_weights[:n]
                    tot_bw = sum(bw_slice)
                    norm_weights = [w / tot_bw for w in bw_slice]
                else:
                    norm_weights = []

                adj_weights = list(norm_weights)
                oh_flags, oh_retains = [], []
                for i in range(n):
                    ci = selected_stks[i]
                    b60 = float(bias60_arr[t_pos, ci])
                    r5 = float(rmom5_arr[t_pos, ci])
                    is_oh = (b60 > 0.25 and r5 > 0.05)
                    retain_mult = 0.65
                    if is_oh and (_is_super_winner(t_pos, ci) or (float(io20_arr[t_pos, ci]) >= 0.03 and not _is_pit_fund_defect(t_pos, ci))) and b60 <= 0.45:
                        retain_mult = 0.85
                    oh_flags.append(is_oh)
                    oh_retains.append(retain_mult)
                non_oh_idx = [i for i in range(n) if not oh_flags[i]]
                if len(non_oh_idx) > 0 and any(oh_flags):
                    cut_sum = 0.0
                    for i in range(n):
                        if oh_flags[i]:
                            c_w = adj_weights[i] * (1.0 - oh_retains[i])
                            adj_weights[i] -= c_w
                            cut_sum += c_w
                    add_each = cut_sum / len(non_oh_idx)
                    for i in non_oh_idx:
                        adj_weights[i] += add_each

                raw_tw_df = env.get("raw_px_tw", None)
                raw_us_df = env.get("raw_px_us", None)
                for idx_s, c_i in enumerate(selected_stks):
                    sym = cols[c_i]
                    disp_in = float(px_adj_arr[t_pos, c_i])
                    if sym.endswith(".TW") and raw_tw_df is not None and sym in raw_tw_df.columns:
                        raw_c = float(raw_tw_df.iloc[t_pos][sym])
                        if raw_c > 0 and not np.isnan(raw_c):
                            disp_in = raw_c
                    elif (not sym.endswith(".TW")) and raw_us_df is not None and sym in raw_us_df.columns:
                        raw_c = float(raw_us_df.iloc[t_pos][sym])
                        if raw_c > 0 and not np.isnan(raw_c):
                            disp_in = raw_c
                    disp_in = round(disp_in, 2)
                    w_tr = round(adj_weights[idx_s] * exposure * 100.0, 1)
                    is_retained = c_i in old_holdings_set
                    out_picks.append({
                        "rank": idx_s + 1,
                        "ticker": sym,
                        "name": get_stock_name(sym),
                        "market": "TW" if sym.endswith(".TW") else "US",
                        "sector": "🇹🇼 台股 0050∪0051 領頭羊" if sym.endswith(".TW") else "🇺🇸 S&P 500 領頭羊",
                        "tranche_weight_pct": w_tr,
                        "total_portfolio_weight_pct": round(w_tr * 0.5, 2),
                        "entry_date": cand_entry.strftime("%Y-%m-%d"),
                        "entry_price": disp_in,
                        "current_price": disp_in,
                        "period_ret_pct": 0.0,
                        "stop_loss_price": round(disp_in * 0.85, 2),
                        "action": "⏳ T+1開盤續抱" if is_retained else "🟢 T+1開盤待買進",
                    })
                cur_syms = " / ".join(f"{x['ticker']} ({x['tranche_weight_pct']}%)" for x in out_picks)
                prev_note = (
                    f"上一期 ({prev_rebal_dt_str}) 持倉 {prev_syms} 將於 {cand_entry.strftime('%Y-%m-%d')} (T+1開盤) 期滿換倉；"
                    f"本期 ({str(t_date)[:10]} 收盤訊號) 預計建倉 {cur_syms}"
                )
            else:
                prev_note = (
                    f"上一期 ({prev_rebal_dt_str}) 持倉 {prev_syms} 將於 {cand_entry.strftime('%Y-%m-%d')} (T+1開盤) 期滿出清；"
                    f"本期 ({str(t_date)[:10]} 收盤訊號) 轉入 100% 純現金防守 (0% 利率・不配置 GLD/IEF/TBF/BIL)"
                )

            pending_next_open_rebalances[tr_key] = {
                "tranche_id": "A" if is_a else "B",
                "tranche_name": "🅰️ A 梯隊 (每月 1 號調倉・佔總資金 50%)" if is_a else "🅱️ B 梯隊 (每月 22 號調倉・佔總資金 50%)",
                "rebal_schedule": "每月 1 號 (遇假日順延)" if is_a else "每月 22 號 (遇假日順延)",
                "capital_share_pct": 50.0,
                "rebal_date": str(t_date)[:10],
                "entry_date": cand_entry.strftime("%Y-%m-%d"),
                "next_rebal_date": cand_nxt.strftime("%Y-%m-%d"),
                "exposure_pct": round(max(0.0, exposure) * 100.0, 1),
                "defense_reason": build_exposure_reason(round(max(0.0, exposure) * 100.0, 1), round(br, 2), td_triggered=td_triggered),
                "previous_rebal_note": prev_note,
                "pending_t1_execution": True,
                "picks": out_picks,
            }

        return daily_equity

    eq_a = sim_tranche(1, "A梯隊 (月初調倉)")
    eq_b = sim_tranche(22, "B梯隊 (月下旬調倉)")

    common_idx = eq_a.dropna().index.intersection(eq_b.dropna().index)
    common_idx = common_idx[common_idx >= pd.Timestamp("2005-01-03")]
    eq_d = (eq_a.loc[common_idx] + eq_b.loc[common_idx]) / 1000000.0
    eq_d = eq_d / float(eq_d.iloc[0])

    # 計算各年度績效與 SPY (完整涵蓋 2005–2026 共 22 個年度)
    spy_p = data4["px_adj"]["SPY"].loc[common_idx]
    yr_eq = eq_d.resample("YE").last()
    spy_yr = spy_p.resample("YE").last()
    all_yr_rets = yr_eq.pct_change()
    all_yr_rets.iloc[0] = (float(yr_eq.iloc[0]) / float(eq_d.iloc[0])) - 1.0
    all_spy_rets = spy_yr.pct_change()
    all_spy_rets.iloc[0] = (float(spy_yr.iloc[0]) / float(spy_p.iloc[0])) - 1.0

    yearly_mdd_map = {}
    for y, sub_eq in eq_d.groupby(eq_d.index.year):
        prev_eq = eq_d[eq_d.index < sub_eq.index[0]]
        p_start = prev_eq.iloc[-1] if len(prev_eq) > 0 else sub_eq.iloc[0]
        c_curve = pd.concat([pd.Series([p_start], index=[sub_eq.index[0] - pd.Timedelta(days=1)]), sub_eq])
        peak = c_curve.cummax()
        dd = (c_curve / peak - 1.0) * 100.0
        yearly_mdd_map[y] = round(float(dd.min()), 2)

    yearly_summary = []
    win_years_cnt = 0

    # 建立股票代號反查索引
    all_trades_lookup = {}

    for dt_idx, ret_val in all_yr_rets.items():
        y = int(dt_idx.year)
        if float(ret_val) > 0: win_years_cnt += 1
        spy_r = float(all_spy_rets.loc[dt_idx]) * 100.0 if dt_idx in all_spy_rets.index else 0.0
        cap_mult = float(yr_eq.loc[dt_idx])
        
        # 該年所有調倉記錄 (按日期倒序排列，最新在最上面)
        logs_y = [lg for lg in all_tranche_records if lg["year"] == y]
        logs_y_sorted = sorted(logs_y, key=lambda x: (x["rebal_date"], x["tranche"]), reverse=True)

        us_slot_cnt = 0
        tw_slot_cnt = 0
        cash_periods = 0
        ticker_stats = {}
        avg_exp_list = []

        for lg in logs_y:
            avg_exp_list.append(lg["exposure_pct"])
            if lg["exposure_pct"] <= 0 or len(lg["picks"]) == 0:
                cash_periods += 1
            for p in lg["picks"]:
                tk = p["ticker"]
                mkt = p["market"]
                if mkt == "US": us_slot_cnt += 1
                else: tw_slot_cnt += 1

                if tk not in ticker_stats:
                    ticker_stats[tk] = {
                        "ticker": tk,
                        "name": p["name"],
                        "market": mkt,
                        "count": 0,
                        "sum_ret": 0.0,
                        "max_ret": -999.0,
                        "total_weight": 0.0
                    }
                ticker_stats[tk]["count"] += 1
                ticker_stats[tk]["sum_ret"] += p["period_ret"]
                ticker_stats[tk]["max_ret"] = max(ticker_stats[tk]["max_ret"], p["period_ret"])
                ticker_stats[tk]["total_weight"] += p["weight"]

                # 加入全歷史代號查詢索引
                clean_sym = tk.replace(".TW", "")
                if clean_sym not in all_trades_lookup:
                    all_trades_lookup[clean_sym] = []
                all_trades_lookup[clean_sym].append({
                    "date": lg["rebal_date"],
                    "entry_date": lg["entry_date"],
                    "exit_date": lg["exit_date"],
                    "tranche": lg["tranche"],
                    "ticker": tk,
                    "name": p["name"],
                    "market": mkt,
                    "weight_pct": p["weight"],
                    "entry_price": p["entry_price"],
                    "exit_price": p["exit_price"],
                    "period_ret_pct": p["period_ret"],
                    "is_active": p["is_active"],
                    "action": p["action"]
                })

        total_slots = us_slot_cnt + tw_slot_cnt
        us_pct = round(us_slot_cnt / total_slots * 100.0, 1) if total_slots > 0 else 0.0
        tw_pct = round(tw_slot_cnt / total_slots * 100.0, 1) if total_slots > 0 else 0.0

        sorted_tks = sorted(ticker_stats.values(), key=lambda x: (x["count"], x["sum_ret"]), reverse=True)
        us_tks = [x for x in sorted_tks if x["market"] == "US"]
        tw_tks = [x for x in sorted_tks if x["market"] == "TW"]

        yearly_summary.append({
            "year": y,
            "return_pct": round(float(ret_val) * 100.0, 2),
            "spy_ret_pct": round(spy_r, 2),
            "alpha_pct": round(float(ret_val) * 100.0 - spy_r, 2),
            "cum_mult": round(cap_mult, 2),
            "capital_twd": round(cap_mult * 1000000.0, 0),
            "yearly_mdd_pct": yearly_mdd_map.get(y, 0.0),
            "avg_exposure_pct": round(float(np.mean(avg_exp_list)) if avg_exp_list else 0.0, 1),
            "total_rebal_slots": total_slots,
            "us_slots": us_slot_cnt,
            "tw_slots": tw_slot_cnt,
            "us_share_pct": us_pct,
            "tw_share_pct": tw_pct,
            "cash_defense_periods": cash_periods,
            "unique_stocks_count": len(sorted_tks),
            "unique_us_count": len(us_tks),
            "unique_tw_count": len(tw_tks),
            "top_stocks": [
                {
                    "ticker": x["ticker"],
                    "name": x["name"],
                    "market": x["market"],
                    "count": x["count"],
                    "cum_period_ret": round(x["sum_ret"], 1),
                }
                for x in sorted_tks[:8]
            ],
            "us_stocks": [
                {
                    "ticker": x["ticker"],
                    "name": x["name"],
                    "count": x["count"],
                    "cum_period_ret": round(x["sum_ret"], 1),
                }
                for x in us_tks[:6]
            ],
            "tw_stocks": [
                {
                    "ticker": x["ticker"],
                    "name": x["name"],
                    "count": x["count"],
                    "cum_period_ret": round(x["sum_ret"], 1),
                }
                for x in tw_tks[:6]
            ],
            # 🌟 核心新功能：每一期調倉的詳細進出明細
            "rebalances": logs_y_sorted
        })

    try:
        _r_s = conn_twse.execute("SELECT date, close, volume FROM global_stock_daily WHERE ticker='SPY' ORDER BY date DESC LIMIT 1").fetchone()
        _r_t = conn_twse.execute("SELECT date, closing_price, trade_volume FROM daily_stock WHERE stock_id='2330' ORDER BY date DESC LIMIT 1").fetchone()
        _tw_d_fmt = f"{_r_t[0][:4]}-{_r_t[0][4:6]}-{_r_t[0][6:8]}" if (_r_t and len(str(_r_t[0])) == 8) else str(_r_t[0] if _r_t else "")
        _source_db_fp = f"{_tw_d_fmt}|{round(float(_r_t[1] or 0), 2)}|{_r_s[0]}|{round(float(_r_s[1] or 0), 4)}|{int(float(_r_s[2] or 0))}" if (_r_s and _r_t) else ""
    except Exception:
        _source_db_fp = ""

    conn_twse.close()

    _yrs = (eq_d.index[-1] - eq_d.index[0]).days / 365.25
    _cagr = (float(eq_d.iloc[-1]) / float(eq_d.iloc[0])) ** (1 / _yrs) - 1
    _daily_mdd = float((eq_d / eq_d.cummax() - 1).min())
    _m_eq = eq_d.resample("ME").last()
    _monthly_mdd = float((_m_eq / _m_eq.cummax() - 1).min())
    _r = eq_d.pct_change().dropna()
    _sharpe = float(_r.mean() * 252 / (_r.std() * np.sqrt(252) + 1e-12))

    def _cg(e):
        e = e.dropna()
        y = (e.index[-1] - e.index[0]).days / 365.25
        return (float(e.iloc[-1]) / float(e.iloc[0])) ** (1 / y) - 1

    _tr_a_cagr, _tr_b_cagr = _cg(eq_a.loc[common_idx]), _cg(eq_b.loc[common_idx])
    _g1 = _cg(eq_d[eq_d.index <= "2015-12-31"])
    _g2 = _cg(eq_d[eq_d.index >= "2016-01-01"])
    _sortino = float(_r.mean() * 252 / (np.sqrt((np.minimum(_r, 0) ** 2).mean()) * np.sqrt(252) + 1e-12))
    _e8 = eq_d.loc[eq_d.index[-1] - pd.DateOffset(years=8):]
    _recent8 = (float(_e8.iloc[-1]) / float(_e8.iloc[0])) ** (365.25 / max((_e8.index[-1] - _e8.index[0]).days, 1)) - 1
    _hm = eq_d.groupby([eq_d.index.year, eq_d.index.month, (eq_d.index.day >= 16).astype(int)]).last().pct_change().dropna()
    _semi_win = float((_hm > 0).mean() * 100)
    _big_loss = float((_hm < -0.05).mean() * 100)

    # 取得 2026 年最新所有調倉明細 (按時間倒序)
    recent_2026_rebalances = [lg for lg in all_tranche_records if lg["year"] == 2026]
    recent_2026_rebalances.sort(key=lambda x: (x["rebal_date"], x["tranche"]), reverse=True)

    # 官方當前 A / B 梯隊獨立標準持倉：100% 由全成分 PIT 矩陣動態模擬結果自動組裝，絕無人工硬編碼！
    act_a_list = [lg for lg in all_tranche_records if lg.get("is_active") and lg["tranche"].startswith("A梯隊")]
    act_b_list = [lg for lg in all_tranche_records if lg.get("is_active") and lg["tranche"].startswith("B梯隊")]
    prev_a_list = [lg for lg in all_tranche_records if (not lg.get("is_active")) and lg["tranche"].startswith("A梯隊")]
    prev_b_list = [lg for lg in all_tranche_records if (not lg.get("is_active")) and lg["tranche"].startswith("B梯隊")]

    def _build_official_tranche_obj(act_lg, prev_lg, tid: str):
        is_a = (tid == "A")
        active_picks = [p for p in act_lg.get("picks", []) if p.get("is_active", True)]
        exited_mid_picks = [p for p in act_lg.get("picks", []) if not p.get("is_active", True)]
        out_picks = []
        for idx_p, p in enumerate(active_picks, 1):
            ep = float(p["entry_price"])
            cp = float(p["exit_price"])
            w_tr = float(p["weight"])
            out_picks.append({
                "rank": idx_p,
                "ticker": p["ticker"],
                "name": p["name"],
                "market": p["market"],
                "sector": "🇹🇼 台股 0050∪0051 領頭羊" if p["market"] == "TW" else "🇺🇸 S&P 500 領頭羊",
                "tranche_weight_pct": round(w_tr, 1),
                "total_portfolio_weight_pct": round(w_tr * 0.5, 2),
                "entry_date": p.get("entry_date", act_lg["entry_date"]),
                "entry_price": ep,
                "current_price": cp,
                "period_ret_pct": round(float(p["period_ret"]), 2),
                "stop_loss_price": round(ep * 0.85, 2),
                "action": p.get("action", "持有中 (續抱)")
            })
        prev_syms = " / ".join([x["ticker"] for x in prev_lg.get("picks", [])]) if prev_lg else "無"
        cur_syms = " / ".join([f"{x['ticker']} ({x['tranche_weight_pct']}%)" for x in out_picks]) if out_picks else "100% 純現金防守 (0% 利率・不配置 GLD/IEF/TBF/BIL)"
        if exited_mid_picks:
            ex_str = "、".join([f"{x['ticker']} ({x['action']})" for x in exited_mid_picks])
            prev_note = f"本期 ({act_lg['rebal_date']}) 動態模擬持倉，盤中已執行戰術換馬：{ex_str} ➔ 現持有 {cur_syms}"
        else:
            prev_note = f"上一期 ({prev_lg['rebal_date'] if prev_lg else ''}) 持倉 {prev_syms} 已於 {act_lg['entry_date']} 開盤期滿換倉；本期全成分 PIT 動態建倉 {cur_syms}"
        nxt_d = act_lg["exit_date"].replace("持有中 (預計 ", "").replace(" 換倉)", "").strip()[:10]
        rb_ts = pd.Timestamp(act_lg["rebal_date"])
        try:
            nxt_ts = pd.Timestamp(nxt_d) if len(nxt_d) == 10 else None
        except Exception:
            nxt_ts = None
        if nxt_ts is None or nxt_ts <= rb_ts:
            ny, nm = (rb_ts.year + 1, 1) if rb_ts.month == 12 else (rb_ts.year, rb_ts.month + 1)
            nxt_ts = pd.Timestamp(year=ny, month=nm, day=(1 if is_a else 22))
            while nxt_ts.weekday() >= 5 or (nxt_ts.month == 1 and nxt_ts.day == 1):
                nxt_ts += pd.Timedelta(days=1)
            nxt_d = nxt_ts.strftime("%Y-%m-%d")
        exec_ts = nxt_ts + pd.Timedelta(days=1)
        while exec_ts.weekday() >= 5 or (exec_ts.month == 1 and exec_ts.day == 1):
            exec_ts += pd.Timedelta(days=1)
        exec_d = exec_ts.strftime("%Y-%m-%d")
        return {
            "tranche_id": tid,
            "tranche_name": "🅰️ A 梯隊 (每月 1 號調倉・佔總資金 50%)" if is_a else "🅱️ B 梯隊 (每月 22 號調倉・佔總資金 50%)",
            "rebal_schedule": "每月 1 號 (遇假日順延)" if is_a else "每月 22 號 (遇假日順延)",
            "capital_share_pct": 50.0,
            "rebal_date": act_lg["rebal_date"],
            "entry_date": act_lg["entry_date"],
            "next_rebal_date": nxt_d,
            "expected_exec_date": exec_d,
            "exposure_pct": act_lg["exposure_pct"],
            "defense_reason": act_lg["defense_reason"],
            "previous_rebal_note": prev_note,
            "picks": out_picks,
        }

    official_active_tranches = {
        "updated_at": str(eq_d.index[-1])[:10],
        "source_db_fingerprint": _source_db_fp,
        "tranche_a": _build_official_tranche_obj(act_a_list[-1], prev_a_list[-1] if prev_a_list else None, "A") if act_a_list else {},
        "tranche_b": _build_official_tranche_obj(act_b_list[-1], prev_b_list[-1] if prev_b_list else None, "B") if act_b_list else {},
    }

    # 強制執行匯出前逐筆交易 PIT、零缺失價格、零提前截斷與零硬編碼守門員 (任一違規直接 raise 拒絕匯出 JSON)
    from pit_integrity_gatekeeper import assert_post_backtest_trade_and_equity_integrity
    assert_post_backtest_trade_and_equity_integrity(
        all_tranche_records=all_tranche_records,
        eq_d=eq_d,
        env=env,
        in_0050_0051_pit=tw_zero["in_0050_0051_pit"],
        official_active_tranches=official_active_tranches,
        verbose=True,
    )

    print(f"\n[HEADLINE] CAGR {_cagr*100:.2f}% | mult {float(eq_d.iloc[-1]):.1f} | monthlyMDD {_monthly_mdd*100:.2f}% | dailyMDD {_daily_mdd*100:.2f}% | Calmar {_cagr/abs(_monthly_mdd):.2f} | Sharpe {_sharpe:.2f} | Sortino {_sortino:.2f} | SemiWin {_semi_win:.1f}% | G1 {_g1*100:.2f}% / G2 {_g2*100:.2f}% | WinYrs {win_years_cnt}/{len(yearly_summary)}")

    out_path = "frontend/src/data/g11_pit_yearly_history.json"
    output_data = {
        "strategy_version": "G12-PIT Sovereign R29-CASH0 (R29-Sovereign 純現金 0% 防守版・無 GLD/IEF/TBF/BIL｜9/9 全閘門認證 R29 四核正交升級[EXV_DAMP超額波動阻尼 + GRP_CAP_2同族上限2檔 + NB20_CALIB領頭羊破月線60% + ENDO_DD_13內生63D回撤60%] × R28三核[VF_DN主排×0.85 + PF-TD月內狀態鎖 + 拔除L05] × 5 大族群微結構正交支柱 · 2005-2026)",
        "universe_total_count": int(len(us_tickers) + tw_zero["adj_close"].shape[1]),
        "universe_desc": f"{len(us_tickers) + tw_zero['adj_close'].shape[1]:,} 檔真實無生存者偏誤池 ({len(us_tickers)} 檔 S&P 500 官方入選日 PIT [現任 503/503 檔 100% 覆蓋] + {tw_zero['adj_close'].shape[1]} 檔台股 0050∪0051 純上市 PIT 2005-2026 零遺漏池)",
        "cagr": round(_cagr * 100.0, 2),
        "mult": round(float(eq_d.iloc[-1]), 1),
        "monthly_mdd": round(_monthly_mdd * 100.0, 2),
        "daily_mdd": round(_daily_mdd * 100.0, 2),
        "calmar": round(_cagr / abs(_monthly_mdd), 2),
        "sharpe": round(_sharpe, 2),
        "total_ret_pct": round((float(eq_d.iloc[-1]) - 1.0) * 100.0, 1),
        "sortino": round(_sortino, 2),
        "daily_calmar": round(_cagr / abs(_daily_mdd), 2),
        "recent_8y_cagr": round(_recent8 * 100, 2),
        "semi_monthly_win_rate": round(_semi_win, 1),
        "big_loss_rate": round(_big_loss, 1),
        "g1_cagr": round(_g1 * 100.0, 2),
        "g2_cagr": round(_g2 * 100.0, 2),
        "tranche_a_cagr": round(_tr_a_cagr * 100.0, 2),
        "tranche_b_cagr": round(_tr_b_cagr * 100.0, 2),
        "winning_years": f"{win_years_cnt}/{len(yearly_summary)} ({win_years_cnt/max(1,len(yearly_summary))*100:.1f}%)",
        "yearly_history": yearly_summary,
        "recent_2026_rebalances": recent_2026_rebalances,
        "official_active_tranches": official_active_tranches,
        "pending_next_open_rebalances": pending_next_open_rebalances,
        "all_trades_lookup": all_trades_lookup
    }

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(output_data, f, ensure_ascii=False, indent=2)

    # 同步至 defaultGlobalSovereignData.json 的 recent_2026_rebalances 與 official_active_tranches
    default_gov_path = "frontend/src/data/defaultGlobalSovereignData.json"
    if os.path.exists(default_gov_path):
        with open(default_gov_path, "r", encoding="utf-8") as f:
            d_gov = json.load(f)
        d_gov["recent_2026_rebalances"] = recent_2026_rebalances
        d_gov["official_active_tranches"] = official_active_tranches
        d_gov["pending_next_open_rebalances"] = pending_next_open_rebalances
        with open(default_gov_path, "w", encoding="utf-8") as f:
            json.dump(d_gov, f, ensure_ascii=False, indent=2)
        print(f"✅ 已同步 2026 最新調倉明細與官方 AB 梯隊持倉至 {default_gov_path}")

    print(f"✅ 成功寫入完整逐筆進出歷史至 {out_path}！")
    print(f"  - 2026 年調倉次數: {len(recent_2026_rebalances)} 期")
    print(f"  - 可核對股票總數: {len(all_trades_lookup)} 檔")

if __name__ == "__main__":
    main()
