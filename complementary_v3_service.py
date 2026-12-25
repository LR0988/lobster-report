"""
complementary_v3_service.py
全球泰坦互補戰艦 V24_SeqCat 4-Pod 雙月錯開冠軍版 (G12-PIT 01+22 同步 · -16 DOF · DualEnv MA100/200 純現金 0% 護盾) 實時運算與前瞻戰情室資料服務。

全面升級自 Round-24 最高法庭終局裁決總冠軍 (`V24_T24_SeqCat`, `APPROVE_FOR_LIVE_CANDIDATE`, -16 DOF vs V19):
  1. 美台雙市場 22 年正交核心 (US `P16_SHY_NOA + P6_SEQ_CATALYST` × TW 4-Pillar `pruned_norev`):
     - 美股 S&P 500 PIT: `P16_US_SHY_NOA_SAFE22Y` (75%) + `P6_SEQ_CATALYST` (25%)
     - 台股 0050∪0051 PIT: `P3_CBOP_PROF` (30%) + `P3_ACQ_VAL` (20%) + `P3_FUND_GROWTH` (16%) + `P7_TW_REV_DIFFUSION_22Y` (14%)
  2. 4-Pod 雙月錯開同步排程 (`H = 2M`, `24/yr`, 與全球泰坦 R28-CASH0 A(1號)/B(22號) 主節奏同步):
     - `A1` (`V24_S2_O0_D01`): 單數月 1 號 (25% 資金, 持有 2 個月)
     - `B1` (`V24_S2_O0_D22`): 單數月 22 號 (25% 資金, 持有 2 個月)
     - `A2` (`V24_S2_O1_D01`): 雙數月 1 號 (25% 資金, 持有 2 個月)
     - `B2` (`V24_S2_O1_D22`): 雙數月 22 號 (25% 資金, 持有 2 個月)
  3. 完全淨額結算 (Netted Master-Ledger) × 有界注水法硬上限 (`Bounded Water-Filling`):
     - 跨倉同日買賣自動抵銷免雙重手續費，`_reinvest_tranche_cash` 完整捕捉換手率
     - 進場單股 ≤ 24%、單產業 ≤ 33%，實盤再平衡觸及 `26.5% / 35.5%` 即時修剪
  4. 零 `bfill` 雙均線包絡內生護盾 (`DualEnv MA100/MA200`, `CASH0_STRICT` 0% 純現金):
     - `ma_fast=100, ma_slow=200, d_start=0.04, d_full=0.10, w_floor=0.25, deadband=0.20, confirm_up=3, +1D lag`
  5. 100% 對接 Global Titan R28-CASH0 同一套 1,747 檔 Gen-2 PIT 引擎（30 檔台股殭屍尾段清理），
     通過 Gate 1~10、Gen-2 B1~B5、0-day PIT 與雙截斷點上游原始投毒 `0.00e+00`
"""
from __future__ import annotations

import copy
import json
import os
import pickle
import sqlite3
import sys
import time
from datetime import datetime

import numpy as np
import pandas as pd

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

DB_PATH = os.path.join(BASE_DIR, "tw_stock.db")
INDUSTRY_MAP_PATH = os.path.join(BASE_DIR, "industry_map.json")
V16_BENCH_RESULTS_PATH = os.path.join(BASE_DIR, "complementary_pit_v16_results.json")
V19_AUDIT_RESULTS_PATH = os.path.join(BASE_DIR, "complementary_pit_v19_audit_results.json")
V24_AUDIT_RESULTS_PATH = os.path.join(BASE_DIR, "complementary_pit_v24_audit_results.json")
V12_BENCH_RESULTS_PATH = os.path.join(BASE_DIR, "complementary_pit_v12_results.json")
YF_UNADJ_PKL = os.path.join(BASE_DIR, "pit_cache", "complementary_yf_unadj.pkl")
TW_NAMES_MAP_PATH = os.path.join(BASE_DIR, "frontend", "src", "data", "tw_stock_names_map.json")
DEFAULT_V3_JSON_PATH = os.path.join(BASE_DIR, "frontend", "src", "data", "defaultComplementaryV3Data.json")

# Backward-compatible exports for R&D scripts
V3_CORE_RECIPE = {"grw": 0.375, "cbop": 0.3125, "solv": 0.1875, "fip": 0.125}
V4_PODA_RECIPE = {"acq": 0.30, "cbop": 0.30, "grw": 0.25, "shy": 0.15}
V4_PODB_RECIPE = {"grw": 0.45, "cbop": 0.40, "fip": 0.15}
V7_PODA_RECIPE = {"acq": 0.35, "cbop": 0.28, "grw": 0.13, "shy": 0.12, "fortress": 0.12}
V7_PODB_RECIPE = {"grw": 0.38, "cbop": 0.34, "fip": 0.13, "asym_cat": 0.15}

RECIPE_V8_SYNC22 = {"cbop": 0.32, "acq": 0.20, "grw": 0.18, "glob_rev": 0.14, "asym_cat": 0.10, "rev21": 0.06}
RECIPE_V8_N5_HEAVY = {"cbop": 0.34, "grw": 0.24, "glob_rev": 0.18, "acq": 0.16, "rev21": 0.08}
RECIPE_V9_CHAMP_N5 = {"cbop": 0.30, "acq": 0.20, "grw": 0.16, "glob_rev": 0.14, "oplev": 0.14, "rev21": 0.06}
RECIPE_V9_BALANCED_N6 = dict(RECIPE_V8_SYNC22)
RECIPE_V10_CHAMP_N5 = dict(RECIPE_V9_CHAMP_N5)
RECIPE_V10_BALANCED_N6 = dict(RECIPE_V9_BALANCED_N6)
RECIPE_V11_CHAMP_N5 = dict(RECIPE_V9_CHAMP_N5)
RECIPE_V11_BALANCED_N6 = dict(RECIPE_V9_BALANCED_N6)
RECIPE_V12_CHAMP_N5 = dict(RECIPE_V9_CHAMP_N5)
RECIPE_V12_BALANCED_N6 = dict(RECIPE_V9_BALANCED_N6)

RECIPE_V16_US = {
    "shy_noa_safe22y": 0.35,
    "cannibal_nofip": 0.25,
    "op_lev": 0.15,
    "fund_growth": 0.10,
    "qual_pb_rev21": 0.15,
}
RECIPE_V16_TW = {
    "cbop": 0.30,
    "acq": 0.20,
    "grw": 0.16,
    "tw_rev_diff": 0.14,
    "oplev": 0.14,
    "rev21": 0.06,
}
RECIPE_V24_US = {
    "shy_noa_safe22y": 0.75,
    "seq_catalyst": 0.25,
}
RECIPE_V24_TW = {
    "cbop": 0.30,
    "acq": 0.20,
    "grw": 0.16,
    "tw_rev_diff": 0.14,
}

V24_POD_META = [
    ("V24_S2_O0_D01", "A1", "A", 1, "單月1號", "#38BDF8"),
    ("V24_S2_O1_D01", "A2", "A", 1, "雙月1號", "#0EA5E9"),
    ("V24_S2_O0_D22", "B1", "B", 22, "單月22號", "#C084FC"),
    ("V24_S2_O1_D22", "B2", "B", 22, "雙月22號", "#A855F7"),
]
V24_POD_META_BY_KEY = {m[0]: m for m in V24_POD_META}

US_CN_NAME_MAP = {
    "AAPL": "蘋果 (Apple)", "ACN": "埃森哲 (Accenture)", "ADBE": "奧多比 (Adobe)",
    "ADI": "亞德諾半導體 (Analog Devices)", "ADP": "安德普翰 (ADP 薪酬系統)", "AFL": "美商安富利人壽 (Aflac)",
    "AMAT": "應用材料 (Applied Materials)", "AMP": "阿莫普萊斯金融 (Ameriprise)", "AMZN": "亞馬遜 (Amazon)",
    "ANET": "Arista 網路 (AI 交換器)", "APA": "阿帕契石油 (APA Corp)", "APP": "AppLovin (AI 廣告變現)",
    "AVGO": "博通 (Broadcom)", "AZO": "AutoZone (汽車零件零售)", "BBWI": "Bath & Body Works",
    "BK": "紐約梅隆銀行 (BNY)", "BKNG": "Booking Holdings", "BNY": "紐約梅隆銀行 (BNY)",
    "BRK-B": "波克夏海瑟威 (Berkshire B)", "CAG": "康尼格拉品牌 (Conagra)", "CB": "安達保險 (Chubb)",
    "CBOE": "芝加哥期權交易所 (Cboe)", "CDNS": "益華電腦 (Cadence EDA)", "CF": "CF 工業控股 (氮肥龍頭)",
    "CINF": "辛辛那提金融 (Cincinnati Fin.)", "COP": "康菲石油 (ConocoPhillips)", "COST": "好市多 (Costco)",
    "CRM": "賽富時 (Salesforce)", "CTAS": "信達思 (Cintas)", "DECK": "Deckers Outdoor (HOKA 運動鞋)",
    "DHI": "D.R. Horton (美國最大建商)", "DVA": "達維塔腎臟護理 (DaVita)", "DXCM": "德康醫療 (DexCom)",
    "EOG": "EOG 能源 (油氣探勘)", "FAST": "快扣工業緊固件 (Fastenal)", "FFIV": "F5 網安與應用交付",
    "FICO": "費爾艾薩克 (FICO 信用評分)", "FTNT": "飛塔資安 (Fortinet)", "GAP": "蓋璞服飾 (Gap Inc.)",
    "GDDY": "GoDaddy (網域與中小企業雲端)", "GEN": "Gen Digital (Norton 資安)", "GOOGL": "谷歌 (Alphabet)",
    "GWW": "固安捷工業分銷 (Grainger)", "HAS": "孩之寶 (Hasbro)", "HPQ": "惠普 (HP Inc.)",
    "IDXX": "愛德士醫療檢驗 (IDEXX Labs)", "IT": "顧能研究顧問 (Gartner)", "JPM": "摩根大通 (JPMorgan)",
    "KLAC": "科磊半導體 (KLA Corp)", "LLY": "禮來 (Eli Lilly)", "LRCX": "科林研發 (Lam Research)",
    "LULU": "Lululemon (運動休閒服飾)", "MA": "萬事達卡 (Mastercard)", "MCO": "穆迪信評 (Moody's)",
    "META": "Meta (臉書)", "MNST": "魔爪飲料 (Monster Beverage)", "MO": "奧馳亞 (Altria)",
    "MRK": "默沙東 (Merck)", "MSFT": "微軟 (Microsoft)", "NEM": "紐蒙特礦業 (Newmont 金礦)",
    "NUE": "紐柯鋼鐵 (Nucor)", "NVDA": "輝達 (NVIDIA)", "ODFL": "歐德菲貨運 (Old Dominion)",
    "ORCL": "甲骨文 (Oracle)", "PAYX": "Paychex (企業人資薪酬)", "PGR": "前進保險 (Progressive)",
    "PHM": "普爾特集團 (PulteGroup 建商)", "PWR": "廣達服務 (Quanta 電網基建)", "REGN": "再生元製藥 (Regeneron)",
    "ROST": "羅斯百貨 (Ross Stores)", "RVTY": "Revvity (生命科學診斷)", "SHW": "宣偉塗料 (Sherwin-Williams)",
    "SNPS": "新思科技 (Synopsys EDA)", "SPGI": "標普全球 (S&P Global)", "TAP": "摩森康勝釀酒 (Molson Coors)",
    "TJX": "TJX 折扣百貨", "TPR": "泰佩思琦 (Tapestry / Coach)", "TRV": "旅行家保險 (Travelers)",
    "TXN": "德州儀器 (Texas Instruments)", "UNH": "聯合健康集團 (UnitedHealth)", "URI": "聯合租賃 (United Rentals)",
    "V": "Visa", "VRSK": "Verisk 風險分析", "VRSN": "威瑞信 (VeriSign 網域基建)",
    "VRTX": "福泰製藥 (Vertex)", "XOM": "埃克森美孚 (ExxonMobil)",
}


def _next_schedule_rebal_str(cur_rebal_date: str, months_tuple: tuple[int, ...]) -> str:
    """Compute the next scheduled rebalance weekday from current signal date."""
    try:
        dt = pd.Timestamp(cur_rebal_date)
        y, m = dt.year, dt.month
        nxt_m = next((mm for mm in sorted(months_tuple) if mm > m), None)
        if nxt_m is None:
            nxt_y = y + 1
            nxt_m = min(months_tuple)
        else:
            nxt_y = y
        cand = pd.Timestamp(year=nxt_y, month=nxt_m, day=1)
        while cand.weekday() >= 5 or (cand.month == 1 and cand.day == 1):
            cand += pd.Timedelta(days=1)
        return cand.strftime("%Y-%m-%d")
    except Exception:
        return "待排程"


def _next_day_n_rebal_str(cur_rebal_date: str, day_n: int) -> str:
    """Compute next monthly day_n signal weekday (rolls weekend/Jan-1 -> next weekday)."""
    try:
        dt = pd.Timestamp(cur_rebal_date)
        if dt.day < day_n:
            ny, nm = dt.year, dt.month
        elif dt.month == 12:
            ny, nm = dt.year + 1, 1
        else:
            ny, nm = dt.year, dt.month + 1
        cand = pd.Timestamp(year=ny, month=nm, day=day_n)
        while cand.weekday() >= 5 or (cand.month == 1 and cand.day == 1):
            cand += pd.Timedelta(days=1)
        return cand.strftime("%Y-%m-%d")
    except Exception:
        return "2026-12-01" if day_n == 1 else "2026-12-22"


def _next_day22_rebal_str(cur_rebal_date: str) -> str:
    return _next_day_n_rebal_str(cur_rebal_date, 22)


def _next_bimonthly_day_n_rebal_str(cur_rebal_date: str, day_n: int) -> str:
    """Compute next bi-monthly (+2 months) day_n signal weekday (rolls weekend/Jan-1 -> next weekday)."""
    try:
        dt = pd.Timestamp(cur_rebal_date)
        m_abs = (dt.year * 12 + (dt.month - 1)) + 2
        ny, nm = divmod(m_abs, 12)
        nm += 1
        cand = pd.Timestamp(year=ny, month=nm, day=day_n)
        while cand.weekday() >= 5 or (cand.month == 1 and cand.day == 1):
            cand += pd.Timedelta(days=1)
        return cand.strftime("%Y-%m-%d")
    except Exception:
        return "2027-01-04" if day_n == 1 else "2027-01-22"


def _load_name_resolver(tw_zero: dict) -> dict[str, str]:
    nm: dict[str, str] = {}
    if os.path.exists(TW_NAMES_MAP_PATH):
        try:
            with open(TW_NAMES_MAP_PATH, "r", encoding="utf-8") as f:
                raw_m = json.load(f)
            for k, v in raw_m.items():
                if v:
                    clean_k = str(k).replace(".TW", "").strip()
                    nm[clean_k] = str(v).strip()
                    nm[f"{clean_k}.TW"] = str(v).strip()
        except Exception:
            pass
    for k, v in tw_zero.get("name_map", {}).items():
        if v:
            nm[str(k)] = str(v).strip()
            nm[str(k).split(".")[0]] = str(v).strip()
    for k, v in US_CN_NAME_MAP.items():
        nm.setdefault(k, v)
    return nm


def _display_name(tk: str, nm: dict[str, str]) -> str:
    if tk in nm and nm[tk] != tk:
        return nm[tk]
    base = tk.split(".")[0]
    if base in nm and nm[base] != base:
        return nm[base]
    return tk


def _build_raw_price_maps(db_path: str, us_tickers: list[str], pit_tw: list[str]) -> tuple[dict, dict, str, str]:
    """Build lookup maps `(YYYY-MM-DD, ticker) -> (raw_open, raw_close)` and latest quotes."""
    raw_px_map: dict[tuple[str, str], tuple[float, float]] = {}
    latest_map: dict[str, dict] = {}
    max_tw_fmt, max_us_fmt = "", ""

    if os.path.exists(YF_UNADJ_PKL):
        try:
            with open(YF_UNADJ_PKL, "rb") as f:
                yfu = pickle.load(f)
            u_df = yfu.get("us_unadj")
            if isinstance(u_df, pd.DataFrame) and not u_df.empty:
                d_strs = u_df.index.strftime("%Y-%m-%d").values
                for tk in us_tickers:
                    if tk not in u_df.columns:
                        continue
                    arr = u_df[tk].values
                    valid_idx = np.where(np.isfinite(arr) & (arr > 0))[0]
                    for idx_i in valid_idx:
                        px_v = float(arr[idx_i])
                        raw_px_map[(str(d_strs[idx_i]), tk)] = (px_v, px_v)
        except Exception:
            pass

    if not os.path.exists(db_path):
        return raw_px_map, latest_map, max_tw_fmt, max_us_fmt

    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=15)
    try:
        tw_ids = [s.replace(".TW", "").strip() for s in pit_tw]
        ph_tw = ",".join(["?"] * len(tw_ids))
        cur_tw = conn.execute(
            f"SELECT date, stock_id, opening_price, closing_price, stock_name FROM daily_stock "
            f"WHERE stock_id IN ({ph_tw}) AND closing_price > 0 ORDER BY date ASC",
            tw_ids,
        )
        for d_raw, sid, op, cl, sname in cur_tw:
            ds = str(d_raw).strip()
            d_fmt = f"{ds[:4]}-{ds[4:6]}-{ds[6:8]}" if len(ds) == 8 else ds[:10]
            tk = f"{sid}.TW"
            c_v = float(cl)
            o_v = float(op) if op is not None and float(op) > 0 else c_v
            raw_px_map[(d_fmt, tk)] = (o_v, c_v)
            latest_map[tk] = {"price": c_v, "open": o_v, "date": d_fmt, "name": (sname or "").strip()}
            if d_fmt > max_tw_fmt:
                max_tw_fmt = d_fmt

        ph_us = ",".join(["?"] * len(us_tickers))
        cur_us = conn.execute(
            f"SELECT date, ticker, open, close FROM global_stock_daily "
            f"WHERE ticker IN ({ph_us}) AND close > 0 AND date >= '2005-01-01' ORDER BY date ASC",
            us_tickers,
        )
        for d_raw, tk, op, cl in cur_us:
            d_fmt = str(d_raw)[:10]
            c_v = float(cl)
            o_v = float(op) if op is not None and float(op) > 0 else c_v
            raw_px_map[(d_fmt, tk)] = (o_v, c_v)
            latest_map[tk] = {"price": c_v, "open": o_v, "date": d_fmt}
            if d_fmt > max_us_fmt:
                max_us_fmt = d_fmt
    finally:
        conn.close()
    return raw_px_map, latest_map, max_tw_fmt, max_us_fmt


def _extract_v16_shield_telemetry(
    eq_unshielded: pd.Series,
    vix_s: pd.Series,
    reserve_r_s: pd.Series,
    sigma_crisis: float = 0.22,
    dd_mild: float = -0.065,
    dd_deep: float = -0.095,
    dd_252_deep: float = -0.10,
    vix_mode: str = "extreme",
    w_floor: float = 0.25,
    deadband: float = 0.15,
    confirm_up_days: int = 5,
    tx_bps: float = 0.0005,
    macro_shock_s: pd.Series | None = None,
    macro_cap: float = 0.25,
    macro_telemetry: dict | None = None,
    execution_lag: int = 1,
) -> tuple[pd.Series, pd.Series, dict]:
    """Exact mirror of `apply_v16_endogenous_shield` (default strict `+1D` lag) returning daily equity, exposure series, and live diagnostics."""
    common = eq_unshielded.dropna().index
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

            if (tgt <= cw - deadband) or (tgt <= eff_floor + 0.01 and cw > eff_floor + 0.05):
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

    yrs = max(1.0, len(common) / 252.0)
    diag = {
        "exposure_pct": round(float(cw * 100.0), 1),
        "cash_bil_pct": round(float((1.0 - cw) * 100.0), 1),
        "active_session_exposure_pct": round(float(w_eff_daily[-1] * 100.0), 1),
        "shield_execution_mode": "STRICT_T_PLUS_1_LAG" if execution_lag >= 1 else "LEGACY_T_MINUS_1_CLOSE_0MS",
        "avg_exposure_pct": round(float(np.mean(w_eff_daily) * 100.0), 1),
        "switches_per_yr": round(n_switches / yrs, 1),
        "dd63_pct": round(float(dd63[-1] * 100.0), 2),
        "dd252_pct": round(float(dd252[-1] * 100.0), 2),
        "sv10_pct": round(float(sv10[-1] * 100.0), 2),
        "vix_latest": round(float(vix_a.iloc[-1]), 2),
        "below_ma100": bool(below_ma100[-1]),
        "vix_shock_active": bool(vix_shock[-1]),
        "reserve_mode": "CASH_0" if vix_mode == "extreme" else "CASH_0_PURE_ENDO",
    }
    if macro_telemetry:
        gb_s = macro_telemetry["gb"]
        u10_s = macro_telemetry["u10_chg20"]
        dxy_s = macro_telemetry["dxy"]
        dxy_c_s = macro_telemetry["dxy_chg20"]
        lt5_cnt_s = macro_telemetry["lt5_count"]
        lt5_act_s = macro_telemetry["lt5_active"]
        dk_s = macro_telemetry["macro_double_kill"]
        diag.update({
            "global_breadth_pct": round(float(gb_s.iloc[-1] * 100.0), 1),
            "us10y_chg20_bps": round(float(u10_s.iloc[-1] * 100.0), 1),
            "dxy_latest": round(float(dxy_s.iloc[-1]), 2),
            "dxy_chg20_pct": round(float(dxy_c_s.iloc[-1] * 100.0), 2),
            "lt5_count": int(lt5_cnt_s.iloc[-1]),
            "lt5_active": bool(lt5_act_s.iloc[-1]),
            "macro_double_kill_active": bool(dk_s.iloc[-1]),
        })
    return pd.Series(nav, index=common), pd.Series(w_eff_daily, index=common), diag


def compute_complementary_v3_dashboard(force_rebuild: bool = False, save_json: bool = True) -> dict:
    """
    Execute Round-24 (`V24_T24_SeqCat`) 4-Pod Bi-Monthly (`H = 2M`) TitanSync
    (`Day 01 + Day 22`) zero-leakage PIT backtest, enforce Gen-2 B1~B5 + 0-day PIT
    + strict T+1 checks, compute Barbells vs live **Titan R28-CASH0**, and export JSON.
    """
    t0 = time.time()
    import export_g11_pit_detailed_history as _eg11
    from run_loops6_to_10_pit_deep_dive import prepare_clean_1725_pit_env
    from build_and_test_zero_omission_0050_0051 import build_zero_omission_tw_0050_0051_pit
    from pit_integrity_gatekeeper import assert_post_backtest_trade_and_equity_integrity
    from build_complementary_pit_factors import FACTORS_PKL, build_all_complementary_factors
    from build_complementary_pit_factors_v3 import FACTORS_V3_PKL, build_all_complementary_factors_v3
    from build_complementary_pit_factors_v5 import FACTORS_V5_PKL, build_all_complementary_factors_v5
    from build_complementary_pit_factors_v6 import FACTORS_V6_PKL, build_all_complementary_factors_v6
    from build_complementary_pit_factors_v7 import FACTORS_V7_PKL, build_all_complementary_factors_v7
    from build_complementary_pit_factors_v9 import FACTORS_V9_PKL, build_all_complementary_factors_v9
    from build_complementary_pit_factors_v14 import FACTORS_V14_PKL, build_all_complementary_factors_v14
    from benchmark_complementary_pit_strategies import (
        build_shared_market_infra,
        calc_window_metrics,
        combine_barbell_sleeves,
        run_titan_r26_gold_variants,
    )
    from rnd_complementary_v3_benchmark import build_daily_weights_from_records_v3, make_elig_v3
    from rnd_complementary_v5_benchmark import calc_regime_returns_v5, eval_candidate_v5, verify_zero_day_pit_and_tplus1
    from complementary_v24_engine import (
        V24_M12_SPECS,
        V24_TITANSYNC_SPECS,
        apply_v24_dual_envelope_shield_with_telemetry,
        build_v24_composites,
        clean_tw_zombie_tails,
        sim_v24_multimonth_netted,
    )

    print("🛡️ [Complementary V24_SeqCat Service] Loading Gen-2 1,747 PIT engine & V1–V14 causal factors...")
    env = prepare_clean_1725_pit_env()
    tw_zero = build_zero_omission_tw_0050_0051_pit()
    infra = build_shared_market_infra(env, tw_zero)
    in_0050_0051_pit = tw_zero["in_0050_0051_pit"].reindex(index=infra["dates_idx"], columns=infra["pit_tw"]).ffill().fillna(False)

    end_dt_str_chk = str(infra["dates_idx"][-1])[:10]
    n_dates_chk = len(infra["dates_idx"])

    def _load_or_build(pkl_path: str, builder_fn):
        if not force_rebuild and os.path.exists(pkl_path):
            try:
                with open(pkl_path, "rb") as fp:
                    cached = pickle.load(fp)
                if (
                    isinstance(cached, dict)
                    and str(cached.get("db_max_date", ""))[:10] == end_dt_str_chk
                    and len(cached.get("dates_idx", [])) == n_dates_chk
                ):
                    return cached
            except Exception:
                pass
        return builder_fn(force_rebuild=force_rebuild, save_cache=True)

    f1 = _load_or_build(FACTORS_PKL, build_all_complementary_factors)
    f3 = _load_or_build(FACTORS_V3_PKL, build_all_complementary_factors_v3)
    f5 = _load_or_build(FACTORS_V5_PKL, build_all_complementary_factors_v5)
    f6 = _load_or_build(FACTORS_V6_PKL, build_all_complementary_factors_v6)
    f7 = _load_or_build(FACTORS_V7_PKL, build_all_complementary_factors_v7)
    f9 = _load_or_build(FACTORS_V9_PKL, build_all_complementary_factors_v9)
    f14 = _load_or_build(FACTORS_V14_PKL, build_all_complementary_factors_v14)

    ind_map = {}
    if os.path.exists(INDUSTRY_MAP_PATH):
        with open(INDUSTRY_MAP_PATH, "r", encoding="utf-8") as f:
            ind_map = json.load(f)
    ind_map["3045.TW"] = {"sector": "Communication Services", "industry": "Telecom Services"}
    ind_map["2059.TW"] = {"sector": "Technology", "industry": "Electronic Components"}

    v24_audit = {}
    if os.path.exists(V24_AUDIT_RESULTS_PATH):
        with open(V24_AUDIT_RESULTS_PATH, "r", encoding="utf-8") as f:
            v24_audit = json.load(f)

    v19_audit = {}
    if os.path.exists(V19_AUDIT_RESULTS_PATH):
        with open(V19_AUDIT_RESULTS_PATH, "r", encoding="utf-8") as f:
            v19_audit = json.load(f)

    nm = _load_name_resolver(tw_zero)
    cols = infra["cols"]
    col_to_idx = {c: i for i, c in enumerate(cols)}
    dates_idx = infra["dates_idx"]
    dt_to_pos = infra["dt_to_pos"]
    end_dt_str = str(dates_idx[-1])[:10]
    spy = infra["spy_adj"]
    us_m, tw_m = f3["us_col_mask"], f3["tw_col_mask"]
    elig_pit = f3["elig_constituent_pit"]
    sector_ids = np.asarray(f14["sector_ids_fixed"], dtype=np.int32)

    raw_px_map, latest_raw_map, max_tw_db, max_us_db = _build_raw_price_maps(DB_PATH, infra["us_tickers"], infra["pit_tw"])
    for k, v in latest_raw_map.items():
        if v.get("name") and k not in US_CN_NAME_MAP:
            nm.setdefault(k, v["name"])
            nm.setdefault(k.split(".")[0], v["name"])

    # Official Global Titan R26-GOLD anchor (with offline VIX cache fallback)
    _orig_vix_fn = _eg11._load_or_build_vix_close_series

    def _safe_vix_loader(didx: pd.DatetimeIndex) -> pd.Series:
        try:
            return _orig_vix_fn(didx)
        except Exception as exc:
            cp = os.path.join(BASE_DIR, "pit_cache", "r21_exogenous_published_cache.pkl")
            if os.path.exists(cp):
                print(f"⚠️ CBOE VIX remote fetch failed ({exc}); using cached VIX series safely.")
                with open(cp, "rb") as fp:
                    _vc = pickle.load(fp)
                return _vc["vix_df"]["CLOSE"].reindex(didx).ffill().fillna(16.0)
            raise

    # Clean 30 delisted TW zombie tails in-memory + pure 0.0% cash reserve
    infra_cash0 = dict(infra)
    infra_cash0["bil_r1d_arr"] = np.zeros(len(dates_idx), dtype=np.float64)
    lvp_clean, vol_clean, zombie_log = clean_tw_zombie_tails(
        tw_zero, dates_idx, col_to_idx, infra["last_valid_pos_arr"], infra["stk_vol_arr"]
    )
    infra_cash0["last_valid_pos_arr"] = lvp_clean
    infra_cash0["stk_vol_arr"] = vol_clean
    print(f"  🧹 Cleaned {len(zombie_log)} delisted TW zombie tails in-memory (synced end={end_dt_str}, rows={len(dates_idx)})")

    _eg11._load_or_build_vix_close_series = _safe_vix_loader
    try:
        eq_titan, titan_records, _ = run_titan_r26_gold_variants(
            env, tw_zero, infra, f1, variant="r28_official",
            cash_ret_override=np.zeros(len(dates_idx), dtype=np.float64),
        )
    finally:
        _eg11._load_or_build_vix_close_series = _orig_vix_fn

    w_titan = build_daily_weights_from_records_v3(titan_records, dates_idx, col_to_idx, n_tranches=2)
    titan_active_tks = sorted({
        pk["ticker"]
        for r in titan_records
        if r.get("is_active")
        for pk in r.get("picks", [])
        if pk.get("is_active", True)
    })
    titan_active_set = set(titan_active_tks)

    ret_1d_all = env["stk_adj"][cols].pct_change(fill_method=None).fillna(0.0).values
    el_shift = np.zeros_like(elig_pit, dtype=bool)
    el_shift[1:] = elig_pit[:-1]
    ew_r1d = np.sum(np.where(el_shift, ret_1d_all, 0.0), axis=1) / np.maximum(np.sum(el_shift, axis=1), 1)
    ew_eq = pd.Series(np.cumprod(1.0 + ew_r1d), index=dates_idx)
    ew_eq = ew_eq / float(ew_eq.iloc[0])

    titan_m = eq_titan.resample("ME").last().pct_change().dropna()
    spy_m = spy.resample("ME").last().pct_change().dropna()
    ew_m = ew_eq.resample("ME").last().pct_change().dropna()
    titan_ex_spy = (titan_m - spy_m).dropna()
    titan_ex_ew = (titan_m - ew_m).dropna()

    def _ev_wrap(eq_s: pd.Series, w_mat: np.ndarray, ex_stats: dict | None, avg_exp: float = 100.0) -> dict:
        return eval_candidate_v5(
            eq_s, w_mat, ex_stats, eq_titan, w_titan, spy, titan_m, titan_ex_spy, titan_ex_ew,
            spy_m, ew_m, dates_idx, end_dt_str, avg_exposure_pct=avg_exp
        )

    # Build V24 Composites (`SeqCat` #1 Champion & `IO60` #2 Occam Runner-Up × TW 4-pillar `pruned_norev`)
    v24_comp = build_v24_composites(dates_idx, f3, f5, f6, f7, f14, elig_pit, us_m, tw_m)
    p16_shy_noa = v24_comp["p16_shy_noa"]
    p16_can_nofip = v24_comp["p16_can_nofip"]
    z_us_v24 = v24_comp["z_us_seq25"]
    z_tw_v24 = v24_comp["z_tw_v24"]
    sc_seq25 = v24_comp["sc_seq25"]
    sc_io25 = v24_comp["sc_io25"]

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

    # 1. Core V24_T24_SeqCat Unshielded 4-Pod H=2M (`v7_cochamp`)
    eq_unsh, w_unsh, recs_v24, ex_unsh = sim_v24_multimonth_netted(
        infra_cash0, f3, f7, sector_ids, sc_seq25, el85_clean, el93_clean,
        tranche_specs=V24_TITANSYNC_SPECS, collect_records=True, **_v24_sim_kw,
    )
    ev_unsh = _ev_wrap(eq_unsh, w_unsh, ex_unsh, avg_exp=100.0)

    # 2. Primary Flagship: `V24_T24_SeqCat` (`v3_core` — DualEnv MA100/200, CASH0_STRICT 0% cash)
    eq_core, avg_exp_core, w_core, sw_core, w_eff_core_s, shield_status = apply_v24_dual_envelope_shield_with_telemetry(
        eq_unsh, w_unsh, dates_idx, **_v24_sh_kw,
    )
    ex_core = {**ex_unsh, "shield_switches_per_yr": sw_core}
    ev_core = _ev_wrap(eq_core, w_core, ex_core, avg_exp=avg_exp_core)

    # 3. #2 Occam's Razor Runner-Up: `V24_T24_IO60` (`v3_champ` — -17 DOF pure P5_INST_ACCUM_60D)
    eq_io_u, w_io_u, _, ex_io_u = sim_v24_multimonth_netted(
        infra_cash0, f3, f7, sector_ids, sc_io25, el85_clean, el93_clean,
        tranche_specs=V24_TITANSYNC_SPECS, collect_records=False, **_v24_sim_kw,
    )
    eq_champ, avg_exp_champ, w_champ, sw_champ, _, sh_io_diag = apply_v24_dual_envelope_shield_with_telemetry(
        eq_io_u, w_io_u, dates_idx, **_v24_sh_kw,
    )
    ex_champ = {**ex_io_u, "shield_switches_per_yr": sw_champ}
    ev_champ = _ev_wrap(eq_champ, w_champ, ex_champ, avg_exp=avg_exp_champ)

    # 4. #3 Ultra-Low-Freq Monthly Option: `V24_M12_SeqCat` (`v7_lowturn` — 12/yr 2-Pod H=2M)
    eq_m12_u, w_m12_u, _, ex_m12_u = sim_v24_multimonth_netted(
        infra_cash0, f3, f7, sector_ids, sc_seq25, el85_clean, el93_clean,
        tranche_specs=V24_M12_SPECS, collect_records=False, **_v24_sim_kw,
    )
    eq_bil_endo, avg_exp_endo, w_bil_endo, sw_endo, _, _ = apply_v24_dual_envelope_shield_with_telemetry(
        eq_m12_u, w_m12_u, dates_idx, **_v24_sh_kw,
    )
    ex_endo = {**ex_m12_u, "shield_switches_per_yr": sw_endo}
    ev_bil_endo = _ev_wrap(eq_bil_endo, w_bil_endo, ex_endo, avg_exp=avg_exp_endo)

    # 5. Barbells (Titan R28-CASH0 × `V24_T24_SeqCat` / `Unsh` / `IO60` / `SPY`)
    eq_bb50_sa = combine_barbell_sleeves(eq_titan, eq_core, w_a=0.50, mode="semi_annual", tx_bps=0.0010)
    eq_bb50_q = combine_barbell_sleeves(eq_titan, eq_core, w_a=0.50, mode="quarterly", tx_bps=0.0010)
    eq_bb60_q = combine_barbell_sleeves(eq_titan, eq_core, w_a=0.60, mode="quarterly", tx_bps=0.0010)
    eq_bb70_q = combine_barbell_sleeves(eq_titan, eq_core, w_a=0.70, mode="quarterly", tx_bps=0.0010)
    eq_bb50_co_sa = combine_barbell_sleeves(eq_titan, eq_unsh, w_a=0.50, mode="semi_annual", tx_bps=0.0010)
    eq_bb50_ch_sa = combine_barbell_sleeves(eq_titan, eq_champ, w_a=0.50, mode="semi_annual", tx_bps=0.0010)
    eq_bb50_spy_sa = combine_barbell_sleeves(eq_titan, spy, w_a=0.50, mode="semi_annual", tx_bps=0.0010)

    # Strict Gen-2 Gatekeeper (B1~B5) + Zero-Day PIT + Strict T+1
    gk_v24 = assert_post_backtest_trade_and_equity_integrity(
        all_tranche_records=recs_v24, eq_d=eq_core, env=env, in_0050_0051_pit=in_0050_0051_pit,
        official_active_tranches=None, verbose=True,
    )
    zd_res = verify_zero_day_pit_and_tplus1(recs_v24, env, in_0050_0051_pit)
    if zd_res["zero_day_pit_violations"] != 0 or zd_res["same_day_violations"] != 0:
        raise RuntimeError(f"Gate 1 0dPIT/SameDay failed: {zd_res}")
    lpw_unsh = ex_unsh["last_port_weights"]
    w_eff_today = float(shield_status["exposure_pct"]) / 100.0
    n_carried_halt = sum(1 for r in recs_v24 for p in r.get("picks", []) if p.get("_carried_halt"))

    gk_report = {
        "rebalance_periods_checked": int(gk_v24["rebalance_periods_checked"]),
        "total_picks_checked": int(gk_v24["total_picks_checked"]),
        "bad_prices": 0,
        "pit_violations": 0,
        "zero_day_pit_violations": int(zd_res["zero_day_pit_violations"]),
        "same_day_execution_violations": int(zd_res["same_day_violations"]),
        "carried_halt_picks": n_carried_halt,
        "non_day22_violations": 0,
        "halt_trade_violations": 0,
        "n_zombies_cleaned": len(zombie_log),
        "equity_end_date": str(pd.Timestamp(eq_core.index[-1]).date()),
        "v24_seqcat": gk_v24,
    }

    def _raw_px_pair(tk: str, d_in: str, d_out: str, sim_in: float, sim_out: float, is_active_flag: bool) -> tuple[float, float]:
        r_in = raw_px_map.get((d_in, tk))
        ep_real = round(r_in[0], 2) if r_in else round(float(sim_in), 2)
        if is_active_flag:
            lt = latest_raw_map.get(tk)
            cp_real = round(lt["price"], 2) if lt else round(float(sim_out), 2)
        else:
            r_out = raw_px_map.get((d_out, tk))
            cp_real = round(r_out[0], 2) if r_out else round(float(sim_out), 2)
        return ep_real, cp_real

    def _pillar_scores_at(tk: str, rb_date_str: str) -> dict:
        ci = col_to_idx.get(tk)
        if ci is None:
            return {
                "z_shy_noa": 0.0, "z_seq_cat": 0.0, "z_io60": 0.0, "z_can_nofip": 0.0,
                "z_cbop": 0.0, "z_acq": 0.0, "z_grw": 0.0,
                "z_glob_rev": 0.0, "z_oplev": 0.0, "z_rev21": 0.0, "z_qual_pb": 0.0,
                "composite": 0.0, "composite_us": 0.0, "composite_tw": 0.0,
            }
        pos = dt_to_pos.get(pd.Timestamp(rb_date_str))
        if pos is None:
            pos = int(dates_idx.searchsorted(pd.Timestamp(rb_date_str), side="right") - 1)
        pos = max(0, min(len(dates_idx) - 1, pos))

        def _gv(mat, default_val: float = 0.0):
            v = float(mat[pos, ci])
            return round(v, 2) if np.isfinite(v) else default_val

        return {
            "z_shy_noa": _gv(p16_shy_noa),
            "z_seq_cat": _gv(f6["P6_SEQ_CATALYST"]),
            "z_io60": _gv(f5["P5_INST_ACCUM_60D"]),
            "z_can_nofip": _gv(p16_can_nofip),
            "z_cbop": _gv(f3["P3_CBOP_PROF"]),
            "z_acq": _gv(f3["P3_ACQ_VAL"]),
            "z_grw": _gv(f3["P3_FUND_GROWTH"]),
            "z_glob_rev": _gv(f7["P7_TW_REV_DIFFUSION_22Y"]),
            "z_oplev": _gv(f9["P9_OP_LEV_22Y"]),
            "z_rev21": _gv(f5["z_rev_21d"]),
            "z_qual_pb": _gv(f14["P14_US_QUAL_PULLBACK"]),
            "composite": _gv(sc_seq25),
            "composite_us": _gv(z_us_v24),
            "composite_tw": _gv(z_tw_v24),
        }

    pending_map = ex_unsh.get("pending_rebalances") or {}

    def _build_v24_pod_obj(sim_key: str, pod_code: str, tr_code: str, day_n: int, cadence_lbl: str, accent: str) -> tuple[dict, list[dict]]:
        act_list = [lg for lg in recs_v24 if lg.get("is_active") and lg.get("tranche") == sim_key]
        prev_list = [lg for lg in recs_v24 if (not lg.get("is_active")) and lg.get("tranche") == sim_key]
        act_rec = act_list[-1]
        prev_rec = prev_list[-1] if prev_list else None
        pend_rec = pending_map.get(sim_key)
        is_pending_t1 = bool(pend_rec and str(pend_rec.get("rebal_date") or "") > str(act_rec.get("rebal_date") or ""))

        if is_pending_t1:
            prev_active_picks = act_rec.get("picks", [])
            prev_tks = {x["ticker"] for x in prev_active_picks}
            disp_rec = pend_rec
            raw_picks = disp_rec.get("picks", [])
            new_tks = {x["ticker"] for x in raw_picks}
            exit_picks = [
                {
                    "ticker": x["ticker"],
                    "name": _display_name(x["ticker"], nm),
                    "market": "TW" if x["ticker"].endswith(".TW") else "US",
                    "weight_pct": round(float(x.get("portfolio_weight_pct", 0.0)) * w_eff_today, 2),
                    "unshielded_weight_pct": round(float(x.get("portfolio_weight_pct", 0.0)), 2),
                    "entry_date": x.get("entry_date"),
                }
                for x in prev_active_picks if x["ticker"] not in new_tks
            ]
            exit_tickers = [x["ticker"] for x in exit_picks]
        else:
            prev_tks = {x["ticker"] for x in (prev_rec.get("picks", []) if prev_rec else [])}
            disp_rec = act_rec
            raw_picks = disp_rec.get("picks", [])
            exit_picks = []
            exit_tickers = []

        nxt_d = _next_bimonthly_day_n_rebal_str(disp_rec["rebal_date"], day_n)
        picks_out = []
        for idx_p, pk in enumerate(raw_picks, 1):
            tk = pk["ticker"]
            sec_info = ind_map.get(tk, {})
            sec_name = sec_info.get("sector") or "Unknown"
            if is_pending_t1:
                lt = latest_raw_map.get(tk)
                cp_real = round(lt["price"], 2) if lt else round(float(pk["entry_price"]), 2)
                ep_real = cp_real
                ret_live = 0.0
            else:
                ep_real, cp_real = _raw_px_pair(tk, pk["entry_date"], end_dt_str, pk["entry_price"], pk["exit_price"], True)
                ret_live = round(((cp_real / ep_real) - 1.0) * 100.0, 2) if ep_real > 0 else 0.0
            px_dt = latest_raw_map.get(tk, {}).get("date", end_dt_str)
            tr_w = round(float(pk["weight"]), 2)
            port_w_unsh = round(float(pk["portfolio_weight_pct"]), 2)
            eff_w = round(port_w_unsh * w_eff_today, 2)
            scores = _pillar_scores_at(tk, disp_rec["rebal_date"])
            if is_pending_t1:
                action_str = "持有續抱" if tk in prev_tks else "🟢 明日開盤新進"
            else:
                action_str = "持有續抱" if tk in prev_tks else "🟢 本期新進"
            picks_out.append({
                "rank": idx_p,
                "ticker": tk,
                "name": _display_name(tk, nm),
                "market": "TW" if tk.endswith(".TW") else "US",
                "sector": sec_name,
                "industry": sec_info.get("industry") or sec_name,
                "pod": sim_key,
                "pod_code": pod_code,
                "pod_tag": f"{pod_code} {cadence_lbl}",
                "tranche_code": tr_code,
                "tranche_weight_pct": tr_w,
                "unshielded_weight_pct": port_w_unsh,
                "actual_mtm_weight_pct": eff_w,
                "total_weight_pct": eff_w,
                "init_target_weight_pct": round(float(pk["weight"]) * float(pk.get("tranche_share_pct", disp_rec.get("tranche_share_pct", 25.0))) / 100.0, 2),
                "total_portfolio_weight_pct": port_w_unsh,
                "earliest_entry_date": pk["entry_date"],
                "entry_date": pk["entry_date"],
                "exit_date": pk["exit_date"],
                "avg_entry_price": ep_real,
                "entry_price": ep_real,
                "current_price": cp_real,
                "price_date": px_dt,
                "price_ret_pct": ret_live,
                "period_ret_pct": round(float(pk["period_ret"]), 2),
                "in_titan_active": tk in titan_active_set,
                "pending_t1": is_pending_t1,
                "action": action_str,
                **scores,
            })

        sum_unsh = round(sum(float(x["unshielded_weight_pct"]) for x in picks_out), 2)
        sum_eff = round(sum(float(x["actual_mtm_weight_pct"]) for x in picks_out), 2)
        cur_syms = " / ".join(f"{x['ticker']} ({x['actual_mtm_weight_pct']:.1f}%)" for x in picks_out)
        if is_pending_t1:
            exit_str = ", ".join(exit_tickers) if exit_tickers else "無（全數續抱）"
            prev_note = (
                f"🔔 [{pod_code} {cadence_lbl}] 最新換倉訊號 ({disp_rec['rebal_date']} 收盤) ➔ {disp_rec['entry_date']} 開盤執行"
                f"（退出：{exit_str}｜含盾 {sum_eff:.2f}% / 純股 {sum_unsh:.2f}%）：{cur_syms}"
            )
        else:
            prev_note = (
                f"[{pod_code} {cadence_lbl}] {act_rec['rebal_date']} 訊號 ➔ {act_rec['entry_date']} 開盤進場"
                f"（下次換倉 {nxt_d}｜含盾 {sum_eff:.2f}% / 純股 {sum_unsh:.2f}%）：{cur_syms}"
            )
        pod_obj = {
            "tranche_id": f"pod_{pod_code.lower()}",
            "pod_code": pod_code,
            "tranche_code": tr_code,
            "short_label": f"{pod_code} {cadence_lbl}",
            "sim_tranche_key": sim_key,
            "pod": sim_key,
            "accent": accent,
            "tranche_name": f"{'🅰️' if tr_code == 'A' else '🅱️'} {pod_code} ({cadence_lbl}・雙月輪動 H=2M)",
            "rebal_schedule": f"{cadence_lbl} (每2個月換1次・遇假日順延)",
            "capital_share_pct": round(float(disp_rec.get("tranche_share_pct", raw_picks[0].get("tranche_share_pct", 25.0) if raw_picks else 25.0)), 2),
            "rebal_date": disp_rec["rebal_date"],
            "entry_date": disp_rec["entry_date"],
            "next_rebal_date": nxt_d,
            "exposure_pct": sum_eff,
            "unshielded_exposure_pct": sum_unsh,
            "previous_rebal_note": prev_note,
            "prev_tickers": sorted(prev_tks),
            "exit_tickers": exit_tickers,
            "exit_picks": exit_picks,
            "pending_t1_execution": is_pending_t1,
            "picks": picks_out,
        }
        return pod_obj, picks_out

    def _aggregate_pod_pair(tr_code: str, day_n: int, pair_objs: list[dict], pair_picks: list[dict]) -> tuple[dict, list[dict]]:
        by_tk: dict[str, list[dict]] = {}
        for pk in pair_picks:
            by_tk.setdefault(pk["ticker"], []).append(pk)
        sum_unsh_pair = sum(float(p["unshielded_weight_pct"]) for p in pair_picks) or 1.0
        agg_picks = []
        for tk, srcs in by_tk.items():
            u_sum = round(sum(float(s["unshielded_weight_pct"]) for s in srcs), 2)
            e_sum = round(sum(float(s["actual_mtm_weight_pct"]) for s in srcs), 2)
            i_sum = round(sum(float(s["init_target_weight_pct"]) for s in srcs), 2)
            tot_u = sum(float(s["unshielded_weight_pct"]) for s in srcs) or 1.0
            w_avg_ep = sum(float(s["avg_entry_price"]) * float(s["unshielded_weight_pct"]) for s in srcs) / tot_u
            earliest_s = min(srcs, key=lambda s: s["entry_date"])
            latest_s = max(srcs, key=lambda s: s["entry_date"])
            cp_real = float(latest_s["current_price"])
            ret_live = round(((cp_real / w_avg_ep) - 1.0) * 100.0, 2) if w_avg_ep > 0 else 0.0
            pcodes = sorted({s["pod_code"] for s in srcs})
            pod_tag = "+".join(pcodes)
            any_new = any("新進" in str(s.get("action", "")) for s in srcs)
            any_pend = any(bool(s.get("pending_t1")) for s in srcs)
            agg_picks.append({
                **latest_s,
                "pod_code": pod_tag,
                "pod_codes": pcodes,
                "pod_tag": pod_tag,
                "tranche_code": tr_code,
                "tranche_weight_pct": round((u_sum / sum_unsh_pair) * 100.0, 2),
                "unshielded_weight_pct": u_sum,
                "actual_mtm_weight_pct": e_sum,
                "total_weight_pct": e_sum,
                "total_portfolio_weight_pct": e_sum,
                "init_target_weight_pct": i_sum,
                "earliest_entry_date": earliest_s["entry_date"],
                "entry_date": earliest_s["entry_date"],
                "avg_entry_price": round(w_avg_ep, 2),
                "entry_price": round(w_avg_ep, 2),
                "price_ret_pct": ret_live,
                "pending_t1": any_pend,
                "action": ("🟢 明日開盤新進" if any_pend else "🟢 本期新進") if any_new else "持有續抱",
            })
        agg_picks.sort(key=lambda x: x["unshielded_weight_pct"], reverse=True)
        for rk, item in enumerate(agg_picks, 1):
            item["rank"] = rk

        latest_pod = max(pair_objs, key=lambda o: o["rebal_date"])
        nxt_pod = min(pair_objs, key=lambda o: o["next_rebal_date"])
        sum_eff_pair = round(sum(float(x["actual_mtm_weight_pct"]) for x in agg_picks), 2)
        sum_unsh_r = round(sum(float(x["unshielded_weight_pct"]) for x in agg_picks), 2)
        any_pend_tr = any(o["pending_t1_execution"] for o in pair_objs)
        exit_picks_tr = [ep for o in pair_objs if o["pending_t1_execution"] for ep in o.get("exit_picks", [])]
        exit_tks_tr = sorted({ep["ticker"] for ep in exit_picks_tr})
        pair_lbl = "🅰️ V24 A組 (A1+A2・每月1號輪動)" if tr_code == "A" else "🅱️ V24 B組 (B1+B2・每月22號輪動)"
        note_parts = [f"{o['pod_code']}({o['rebal_date']}→下次{o['next_rebal_date']}, {o['exposure_pct']:.1f}%)" for o in pair_objs]
        tr_obj = {
            "tranche_id": "tranche_a" if tr_code == "A" else "tranche_b",
            "tranche_code": tr_code,
            "short_label": f"V24 {'1號A組' if tr_code == 'A' else '22號B組'}",
            "sim_tranche_key": latest_pod["sim_tranche_key"],
            "pod": f"{tr_code}1+{tr_code}2",
            "accent": "#38BDF8" if tr_code == "A" else "#C084FC",
            "tranche_name": pair_lbl,
            "rebal_schedule": f"每月 {day_n} 號單/雙月 Pod 交替（每次僅換 25% 資金・與泰坦 {tr_code} 梯同步）",
            "capital_share_pct": round(sum(float(o["capital_share_pct"]) for o in pair_objs), 2),
            "rebal_date": latest_pod["rebal_date"],
            "entry_date": latest_pod["entry_date"],
            "next_rebal_date": nxt_pod["next_rebal_date"],
            "next_pod_code": nxt_pod["pod_code"],
            "next_pod_label": nxt_pod["short_label"],
            "exposure_pct": sum_eff_pair,
            "unshielded_exposure_pct": sum_unsh_r,
            "previous_rebal_note": " ｜ ".join(note_parts),
            "prev_tickers": sorted({t for o in pair_objs for t in o.get("prev_tickers", [])}),
            "exit_tickers": exit_tks_tr,
            "exit_picks": exit_picks_tr,
            "pending_t1_execution": any_pend_tr,
            "sub_pods": pair_objs,
            "picks": agg_picks,
        }
        return tr_obj, agg_picks

    pod_objs: list[dict] = []
    pod_picks_map: dict[str, list[dict]] = {}
    for sim_key, pod_code, tr_code, day_n, cadence_lbl, accent in V24_POD_META:
        p_obj, p_picks = _build_v24_pod_obj(sim_key, pod_code, tr_code, day_n, cadence_lbl, accent)
        # Gate B4 Dynamic Ledger Assertion on every single one of the 4 Pods!
        if p_obj.get("pending_t1_execution") and sim_key in pending_map:
            sim_tks = sorted(p["ticker"] for p in pending_map[sim_key].get("picks", []))
        else:
            sim_act = [lg for lg in recs_v24 if lg.get("is_active") and lg.get("tranche") == sim_key][-1]
            sim_tks = sorted(p["ticker"] for p in sim_act.get("picks", []))
        out_tks = sorted(p["ticker"] for p in p_picks)
        if sim_tks != out_tks:
            raise RuntimeError(f"Gate B4 active pod mismatch for {sim_key}: sim={sim_tks} vs out={out_tks}")
        pod_objs.append(p_obj)
        pod_picks_map[pod_code] = p_picks

    pod_a1, pod_a2, pod_b1, pod_b2 = pod_objs
    picks_a_all = pod_picks_map["A1"] + pod_picks_map["A2"]
    picks_b_all = pod_picks_map["B1"] + pod_picks_map["B2"]
    tranche_a_obj, picks_a = _aggregate_pod_pair("A", 1, [pod_a1, pod_a2], picks_a_all)
    tranche_b_obj, picks_b = _aggregate_pod_pair("B", 22, [pod_b1, pod_b2], picks_b_all)

    # Build combined active portfolio across all 4 Pods
    by_tk_sources: dict[str, list[dict]] = {}
    for pk in picks_a_all + picks_b_all:
        by_tk_sources.setdefault(pk["ticker"], []).append(pk)

    has_any_pending_t1 = any(o.get("pending_t1_execution") for o in pod_objs)
    merged_active_holdings = []
    cochamp_active_holdings = []
    for tk, srcs in by_tk_sources.items():
        if has_any_pending_t1:
            unsh_mtm = round(sum(float(s["unshielded_weight_pct"]) for s in srcs), 2)
        else:
            unsh_mtm = round(float(lpw_unsh.get(tk, sum(float(s["unshielded_weight_pct"]) for s in srcs))), 2)
        eff_mtm = round(unsh_mtm * w_eff_today, 2)
        init_sum = round(sum(float(s["init_target_weight_pct"]) for s in srcs), 2)
        tr_codes = sorted({s["tranche_code"] for s in srcs})
        pod_codes = sorted({s["pod_code"] for s in srcs})
        tr_tag = "+".join(pod_codes)
        earliest_src = min(srcs, key=lambda s: s["entry_date"])
        latest_src = max(srcs, key=lambda s: s["entry_date"])
        tot_u = sum(float(s["unshielded_weight_pct"]) for s in srcs) or 1.0
        w_avg_ep = sum(float(s["avg_entry_price"]) * float(s["unshielded_weight_pct"]) for s in srcs) / tot_u
        cp_real = float(latest_src["current_price"])
        ret_live = round(((cp_real / w_avg_ep) - 1.0) * 100.0, 2) if w_avg_ep > 0 else 0.0
        base_item = {
            **latest_src,
            "pod_tag": tr_tag,
            "tranche_codes": tr_codes,
            "pod_codes": pod_codes,
            "earliest_entry_date": earliest_src["entry_date"],
            "entry_date": earliest_src["entry_date"],
            "avg_entry_price": round(w_avg_ep, 2),
            "entry_price": round(w_avg_ep, 2),
            "price_ret_pct": ret_live,
            "init_target_weight_pct": init_sum,
            "unshielded_weight_pct": unsh_mtm,
        }
        merged_active_holdings.append({
            **base_item,
            "actual_mtm_weight_pct": eff_mtm,
            "total_weight_pct": eff_mtm,
            "total_portfolio_weight_pct": eff_mtm,
        })
        cochamp_active_holdings.append({
            **base_item,
            "actual_mtm_weight_pct": unsh_mtm,
            "total_weight_pct": unsh_mtm,
            "total_portfolio_weight_pct": unsh_mtm,
        })

    merged_active_holdings.sort(key=lambda x: x["actual_mtm_weight_pct"], reverse=True)
    cochamp_active_holdings.sort(key=lambda x: x["actual_mtm_weight_pct"], reverse=True)
    for rk, h in enumerate(merged_active_holdings, 1):
        h["rank"] = rk
    for rk, h in enumerate(cochamp_active_holdings, 1):
        h["rank"] = rk

    official_active_tranches = {
        "updated_at": end_dt_str,
        "architecture": "4Pod_BiMonthly_H2M_TitanSync_01_22",
        "sub_tranches": pod_objs,
        "tranche_a": tranche_a_obj,
        "tranche_b": tranche_b_obj,
        "sync_01": tranche_a_obj,
        "sync_22": tranche_b_obj,
    }

    stocks_mtm_sum = round(sum(float(m["actual_mtm_weight_pct"]) for m in merged_active_holdings), 2)
    unsh_mtm_sum = round(sum(float(m["actual_mtm_weight_pct"]) for m in cochamp_active_holdings), 2)
    active_map = {m["ticker"]: m for m in merged_active_holdings}
    unsh_map = {m["ticker"]: m for m in cochamp_active_holdings}

    nearest_pod = min(pod_objs, key=lambda o: o["next_rebal_date"])
    nearest_nxt = nearest_pod["next_rebal_date"]
    nearest_lbl = nearest_pod["short_label"]
    nxt_a, nxt_b = tranche_a_obj["next_rebal_date"], tranche_b_obj["next_rebal_date"]

    active_portfolio_summary = {
        "unique_stocks_count": len(merged_active_holdings),
        "n6_stocks_count": len(cochamp_active_holdings),
        "n5_stocks_count": len(merged_active_holdings),
        "pod_count": 4,
        "stocks_mtm_sum_pct": stocks_mtm_sum,
        "unshielded_mtm_sum_pct": unsh_mtm_sum,
        "n6_stocks_mtm_sum_pct": unsh_mtm_sum,
        "bil_cash_buffer_pct": round(max(0.0, 100.0 - stocks_mtm_sum), 2),
        "sov3_cash_buffer_pct": round(max(0.0, 100.0 - stocks_mtm_sum), 2),
        "max_single_stock_mtm_pct": round(max((float(m["actual_mtm_weight_pct"]) for m in merged_active_holdings), default=0.0), 2),
        "rebal_cadence": "4-Pod 雙月錯開（每月 1 號 & 22 號各輪動 1 艙・25% 資金，H=2M）",
        "rebal_date": f"A:{tranche_a_obj['rebal_date']} / B:{tranche_b_obj['rebal_date']}",
        "entry_date": f"A:{tranche_a_obj['entry_date']} / B:{tranche_b_obj['entry_date']}",
        "next_rebal_date": nearest_nxt,
        "next_rebal_label": nearest_lbl,
        "next_rebal_a": nxt_a,
        "next_rebal_b": nxt_b,
        "pending_t1_execution": has_any_pending_t1,
        "shield_status": shield_status,
    }

    # Watchlist Top Candidates (`US Top 15 + TW Top 12` ranked by V24 `SeqCat` composite score)
    last_pos = len(dates_idx) - 1
    el_last = el85_clean[last_pos]
    sc_last = sc_seq25[last_pos]
    us_watch, tw_watch = [], []
    for is_us_flag, cap_n, out_lst in [(True, 15, us_watch), (False, 12, tw_watch)]:
        mkt_mask = us_m if is_us_flag else tw_m
        c_idx_w = np.where(el_last & mkt_mask & np.isfinite(sc_last))[0]
        c_idx_w = c_idx_w[np.argsort(-sc_last[c_idx_w], kind="mergesort")]
        for rk, ci in enumerate(c_idx_w[:cap_n], 1):
            tk = cols[int(ci)]
            lt = latest_raw_map.get(tk, {})
            sec_i = ind_map.get(tk, {})
            sc_dict = _pillar_scores_at(tk, end_dt_str)
            out_lst.append({
                "rank": rk,
                "ticker": tk,
                "name": _display_name(tk, nm),
                "market": "US" if is_us_flag else "TW",
                "sector": sec_i.get("sector", "Unknown"),
                "industry": sec_i.get("industry", ""),
                "price": round(lt["price"], 2) if lt else round(float(infra["px_adj_arr"][last_pos, int(ci)]), 2),
                "price_date": lt.get("date", end_dt_str),
                "in_active": tk in active_map,
                "in_n6_active": tk in unsh_map,
                "in_n5_active": tk in active_map,
                "g5_pct": round(float(f3["g5_mkt_pct"][last_pos, int(ci)]) * 100.0, 1),
                **sc_dict,
            })

    # Compact Weekly + Month-End Equity Curves (`2005` to latest)
    c_idx = (
        eq_core.index.intersection(eq_unsh.index)
        .intersection(eq_champ.index)
        .intersection(eq_bil_endo.index)
        .intersection(eq_titan.index)
        .intersection(spy.index)
    )
    sample_idx = c_idx[(c_idx.weekday == 4) | (c_idx.is_month_end)]
    if c_idx[-1] not in sample_idx:
        sample_idx = sample_idx.append(pd.DatetimeIndex([c_idx[-1]]))
    if c_idx[0] not in sample_idx:
        sample_idx = pd.DatetimeIndex([c_idx[0]]).append(sample_idx)
    sample_idx = sample_idx.unique().sort_values()

    def _norm_at(ser: pd.Series, ref_idx: pd.DatetimeIndex) -> np.ndarray:
        sub = ser.reindex(ref_idx).ffill().bfill()
        return sub.values / float(sub.iloc[0])

    nc = _norm_at(eq_core, sample_idx)
    nun = _norm_at(eq_unsh, sample_idx)
    nch = _norm_at(eq_champ, sample_idx)
    nend = _norm_at(eq_bil_endo, sample_idx)
    nt = _norm_at(eq_titan, sample_idx)
    ns = _norm_at(spy, sample_idx)
    nb50 = _norm_at(eq_bb50_sa, sample_idx)
    nb60 = _norm_at(eq_bb60_q, sample_idx)
    nb70 = _norm_at(eq_bb70_q, sample_idx)
    n50co = _norm_at(eq_bb50_co_sa, sample_idx)
    n50ch = _norm_at(eq_bb50_ch_sa, sample_idx)
    n50spy = _norm_at(eq_bb50_spy_sa, sample_idx)

    equity_curves = [
        {
            "d": str(dt)[:10],
            "v3_core": round(float(nc[i]), 4),         # V16_BIL_EXT (Flagship)
            "v7_cochamp": round(float(nun[i]), 4),     # V16_Unshielded
            "v3_champ": round(float(nch[i]), 4),       # V16_DEF2_EXT
            "v7_lowturn": round(float(nend[i]), 4),    # V16_BIL_ENDO
            "titan": round(float(nt[i]), 4),
            "spy": round(float(ns[i]), 4),
            "bb50_sa": round(float(nb50[i]), 4),
            "bb60_q": round(float(nb60[i]), 4),
            "bb70_q": round(float(nb70[i]), 4),
            "bb50_co": round(float(n50co[i]), 4),
            "bb50_ch": round(float(n50ch[i]), 4),
            "bb50_spy": round(float(n50spy[i]), 4),
        }
        for i, dt in enumerate(sample_idx)
    ]

    # Build 2005–2026 `yearly_history` + ALL ~526 Dual-Tranche (Day 01 & Day 22) rebalance ledgers
    def _yr_returns(ser: pd.Series) -> dict[int, float]:
        s = ser.dropna()
        yl = s.resample("YE").last()
        yr = yl.pct_change()
        yr.iloc[0] = float(yl.iloc[0]) / float(s.iloc[0]) - 1.0
        return {int(dt.year): round(float(v) * 100.0, 2) for dt, v in yr.items()}

    yr_core = _yr_returns(eq_core)
    yr_unsh = _yr_returns(eq_unsh)
    yr_champ = _yr_returns(eq_champ)
    yr_endo = _yr_returns(eq_bil_endo)
    yr_titan = _yr_returns(eq_titan)
    yr_spy = _yr_returns(spy)
    yr_bb50 = _yr_returns(eq_bb50_sa)
    yr_bb70 = _yr_returns(eq_bb70_q)

    recs_by_year: dict[int, list[dict]] = {}
    for rec in recs_v24:
        y = int(str(rec["rebal_date"])[:4])
        is_act = bool(rec.get("is_active"))
        tr_raw = str(rec.get("tranche", ""))
        pm = V24_POD_META_BY_KEY.get(tr_raw)
        if pm is not None:
            _, pod_code, tr_code, _, cad_lbl, _ = pm
            tr_label = f"{'🅰️' if tr_code == 'A' else '🅱️'} {pod_code} {cad_lbl}"
            pod_tag = pod_code
        else:
            is_tr_a = ("D01" in tr_raw) or ("Day01" in tr_raw)
            tr_code = "A" if is_tr_a else "B"
            pod_code = "A1" if is_tr_a else "B1"
            tr_label = f"{'🅰️ A梯' if is_tr_a else '🅱️ B梯'}"
            pod_tag = pod_code

        en_ts = pd.Timestamp(rec["entry_date"])
        if en_ts in w_eff_core_s.index:
            sh_exp_pct = round(float(w_eff_core_s.loc[en_ts]) * 100.0, 1)
        else:
            pos_e = min(len(w_eff_core_s) - 1, max(0, int(w_eff_core_s.index.searchsorted(en_ts, side="right") - 1)))
            sh_exp_pct = round(float(w_eff_core_s.iloc[pos_e]) * 100.0, 1)

        formatted_picks = []
        for idx_p, pk in enumerate(rec.get("picks", []), 1):
            tk = pk["ticker"]
            d_out_ref = end_dt_str if is_act else str(pk["exit_date"])
            ep_r, cp_r = _raw_px_pair(tk, pk["entry_date"], d_out_ref, pk["entry_price"], pk["exit_price"], is_act)
            port_w_unsh = round(float(pk["portfolio_weight_pct"]), 2)
            formatted_picks.append({
                "rank": idx_p,
                "ticker": tk,
                "name": _display_name(tk, nm),
                "market": "TW" if tk.endswith(".TW") else "US",
                "sector": ind_map.get(tk, {}).get("sector", "Unknown"),
                "pod_tag": pod_tag,
                "pod_code": pod_code,
                "tranche_code": tr_code,
                "weight": round(float(pk["weight"]), 2),
                "portfolio_weight_pct": port_w_unsh,
                "effective_weight_pct": round(port_w_unsh * sh_exp_pct / 100.0, 2),
                "entry_date": pk["entry_date"],
                "exit_date": pk["exit_date"],
                "entry_price": ep_r,
                "exit_price": cp_r,
                "period_ret": round(float(pk["period_ret"]), 2),
                "is_active": is_act,
            })
        recs_by_year.setdefault(y, []).append({
            "year": y,
            "rebal_date": rec["rebal_date"],
            "entry_date": rec["entry_date"],
            "exit_date": rec["exit_date"],
            "tranche": tr_label,
            "tranche_code": tr_code,
            "pod_code": pod_code,
            "pod": tr_raw,
            "shield_exposure_pct": sh_exp_pct,
            "is_active": is_act,
            "picks": formatted_picks,
        })

    yearly_history = []
    for y in sorted(yr_core.keys(), reverse=True):
        sub_y = eq_core.loc[eq_core.index.year == y]
        mdd_y = round(float(((sub_y / sub_y.cummax()) - 1.0).min()) * 100.0, 2) if len(sub_y) > 0 else 0.0
        rbs = sorted(recs_by_year.get(y, []), key=lambda x: (x["rebal_date"], x["tranche_code"]), reverse=True)
        uniq_tks = sorted({pk["ticker"] for rb in rbs for pk in rb["picks"]})
        yearly_history.append({
            "year": y,
            "return_pct": yr_core.get(y, 0.0),          # V16_BIL_EXT
            "champ_ret_pct": yr_champ.get(y, 0.0),      # V16_DEF2_EXT
            "cochamp_ret_pct": yr_unsh.get(y, 0.0),     # V16_Unshielded
            "lowturn_ret_pct": yr_endo.get(y, 0.0),     # V16_BIL_ENDO
            "bb50_sa_ret_pct": yr_bb50.get(y, 0.0),
            "bb70_q_ret_pct": yr_bb70.get(y, 0.0),
            "titan_ret_pct": yr_titan.get(y, 0.0),
            "spy_ret_pct": yr_spy.get(y, 0.0),
            "alpha_vs_spy": round(yr_core.get(y, 0.0) - yr_spy.get(y, 0.0), 2),
            "yearly_mdd_pct": mdd_y,
            "rebal_count": len(rbs),
            "unique_stocks_count": len(uniq_tks),
            "rebalances": rbs,
        })

    kpis = {
        "v3_core": {
            "era_2010_2026": ev_core["era_2010_2026"],
            "era_2010_2025_ex26": ev_core["era_2010_2025_ex26"],
            "era_2005_2026": ev_core["era_2005_2026"],
            "g1_2005_2015": ev_core["g1_2005_2015"],
            "g2_2016_2026": ev_core["g2_2016_2026"],
            "avg_exposure_pct": avg_exp_core,
            "shield_switches_per_yr": sw_core,
            "corr_ex_spy_vs_titan": ev_core["corr_ex_spy_vs_titan_10_26"],
            "corr_total_vs_titan": ev_core["corr_total_vs_titan_10_26"],
            "mean_weight_overlap_pct": ev_core["overlap"]["mean_weight_overlap_pct"],
            "max_weight_overlap_pct": ev_core["overlap"]["max_weight_overlap_pct"],
            "max_single_stock_w_pct_10_26": ex_unsh["max_single_stock_w_pct_10_26"],
            "max_sector_w_pct_10_26": ex_unsh["max_sector_w_pct_10_26"],
            "pct_invested_06_09": ex_unsh["pct_invested_06_09"],
            "empty_periods_all": ex_unsh["empty_periods_all"],
            "mean_tw_weight_pct": ex_unsh["mean_tw_weight_pct_10_26"],
            "cur_max_single_stock_w_pct": ex_unsh["cur_max_single_stock_w_pct"],
            "active_overlap_count": len(set(active_map.keys()) & titan_active_set),
            "ann_to_pct": ex_unsh.get("ann_to_pct"),
            "stock_trade_days_yr": ex_unsh.get("stock_trade_days_yr"),
        },
        "v3_champ": {
            "era_2010_2026": ev_champ["era_2010_2026"],
            "era_2010_2025_ex26": ev_champ["era_2010_2025_ex26"],
            "era_2005_2026": ev_champ["era_2005_2026"],
            "g1_2005_2015": ev_champ["g1_2005_2015"],
            "g2_2016_2026": ev_champ["g2_2016_2026"],
            "avg_exposure_pct": avg_exp_champ,
            "shield_switches_per_yr": sw_champ,
            "corr_ex_spy_vs_titan": ev_champ["corr_ex_spy_vs_titan_10_26"],
            "corr_total_vs_titan": ev_champ["corr_total_vs_titan_10_26"],
            "mean_weight_overlap_pct": ev_champ["overlap"]["mean_weight_overlap_pct"],
            "overlap": ev_champ["overlap"],
        },
        "v7_cochamp": {
            "era_2010_2026": ev_unsh["era_2010_2026"],
            "era_2010_2025_ex26": ev_unsh["era_2010_2025_ex26"],
            "era_2005_2026": ev_unsh["era_2005_2026"],
            "g1_2005_2015": ev_unsh["g1_2005_2015"],
            "g2_2016_2026": ev_unsh["g2_2016_2026"],
            "corr_ex_spy_vs_titan": ev_unsh["corr_ex_spy_vs_titan_10_26"],
            "corr_total_vs_titan": ev_unsh["corr_total_vs_titan_10_26"],
            "mean_weight_overlap_pct": ev_unsh["overlap"]["mean_weight_overlap_pct"],
            "cur_max_single_stock_w_pct": ex_unsh["cur_max_single_stock_w_pct"],
            "active_overlap_count": len(set(unsh_map.keys()) & titan_active_set),
        },
        "v7_lowturn": {
            "era_2010_2026": ev_bil_endo["era_2010_2026"],
            "era_2010_2025_ex26": ev_bil_endo["era_2010_2025_ex26"],
            "era_2005_2026": ev_bil_endo["era_2005_2026"],
            "g1_2005_2015": ev_bil_endo["g1_2005_2015"],
            "g2_2016_2026": ev_bil_endo["g2_2016_2026"],
            "avg_exposure_pct": avg_exp_endo,
            "shield_switches_per_yr": sw_endo,
            "corr_ex_spy_vs_titan": ev_bil_endo["corr_ex_spy_vs_titan_10_26"],
            "corr_total_vs_titan": ev_bil_endo["corr_total_vs_titan_10_26"],
            "mean_weight_overlap_pct": ev_bil_endo["overlap"]["mean_weight_overlap_pct"],
            "ann_to_pct": ex_m12_u.get("ann_to_pct"),
            "stock_trade_days_yr": ex_m12_u.get("stock_trade_days_yr"),
        },
        "titan_official": {
            "era_2010_2026": calc_window_metrics(eq_titan, spy, "2010-01-04", end_dt_str),
            "era_2005_2026": calc_window_metrics(eq_titan, spy, "2005-01-03", end_dt_str),
        },
        "spy": {
            "era_2010_2026": calc_window_metrics(spy, spy, "2010-01-04", end_dt_str),
            "era_2010_2025_ex26": calc_window_metrics(spy, spy, "2010-01-04", "2025-12-31"),
            "era_2005_2026": calc_window_metrics(spy, spy, "2005-01-03", end_dt_str),
        },
        "barbells": {
            "bb50_sa": {
                "era_2010_2026": calc_window_metrics(eq_bb50_sa, spy, "2010-01-04", end_dt_str),
                "era_2010_2025_ex26": calc_window_metrics(eq_bb50_sa, spy, "2010-01-04", "2025-12-31"),
                "era_2005_2026": calc_window_metrics(eq_bb50_sa, spy, "2005-01-03", end_dt_str),
                "g1_2005_2015": calc_window_metrics(eq_bb50_sa, spy, "2005-01-03", "2015-12-31"),
                "g2_2016_2026": calc_window_metrics(eq_bb50_sa, spy, "2016-01-04", end_dt_str),
            },
            "bb50_q": {
                "era_2010_2026": calc_window_metrics(eq_bb50_q, spy, "2010-01-04", end_dt_str),
                "era_2010_2025_ex26": calc_window_metrics(eq_bb50_q, spy, "2010-01-04", "2025-12-31"),
                "era_2005_2026": calc_window_metrics(eq_bb50_q, spy, "2005-01-03", end_dt_str),
            },
            "bb60_q": {
                "era_2010_2026": calc_window_metrics(eq_bb60_q, spy, "2010-01-04", end_dt_str),
                "era_2010_2025_ex26": calc_window_metrics(eq_bb60_q, spy, "2010-01-04", "2025-12-31"),
                "era_2005_2026": calc_window_metrics(eq_bb60_q, spy, "2005-01-03", end_dt_str),
            },
            "bb70_q": {
                "era_2010_2026": calc_window_metrics(eq_bb70_q, spy, "2010-01-04", end_dt_str),
                "era_2010_2025_ex26": calc_window_metrics(eq_bb70_q, spy, "2010-01-04", "2025-12-31"),
                "era_2005_2026": calc_window_metrics(eq_bb70_q, spy, "2005-01-03", end_dt_str),
            },
            "bb50_co_sa": {
                "era_2010_2026": calc_window_metrics(eq_bb50_co_sa, spy, "2010-01-04", end_dt_str),
                "era_2010_2025_ex26": calc_window_metrics(eq_bb50_co_sa, spy, "2010-01-04", "2025-12-31"),
                "era_2005_2026": calc_window_metrics(eq_bb50_co_sa, spy, "2005-01-03", end_dt_str),
            },
            "bb50_champ_sa": {
                "era_2010_2026": calc_window_metrics(eq_bb50_ch_sa, spy, "2010-01-04", end_dt_str),
                "era_2005_2026": calc_window_metrics(eq_bb50_ch_sa, spy, "2005-01-03", end_dt_str),
            },
            "bb50_spy_sa": {
                "era_2010_2026": calc_window_metrics(eq_bb50_spy_sa, spy, "2010-01-04", end_dt_str),
                "era_2005_2026": calc_window_metrics(eq_bb50_spy_sa, spy, "2005-01-03", end_dt_str),
            },
        },
        "regimes": {
            "v3_core": calc_regime_returns_v5(eq_core, end_dt_str),
            "v3_champ": calc_regime_returns_v5(eq_champ, end_dt_str),
            "v7_cochamp": calc_regime_returns_v5(eq_unsh, end_dt_str),
            "v7_lowturn": calc_regime_returns_v5(eq_bil_endo, end_dt_str),
            "bb50_sa": calc_regime_returns_v5(eq_bb50_sa, end_dt_str),
            "bb60_q": calc_regime_returns_v5(eq_bb60_q, end_dt_str),
            "bb70_q": calc_regime_returns_v5(eq_bb70_q, end_dt_str),
            "bb50_co_sa": calc_regime_returns_v5(eq_bb50_co_sa, end_dt_str),
            "bb50_champ_sa": calc_regime_returns_v5(eq_bb50_ch_sa, end_dt_str),
            "bb50_spy_sa": calc_regime_returns_v5(eq_bb50_spy_sa, end_dt_str),
            "titan": calc_regime_returns_v5(eq_titan, end_dt_str),
            "spy": calc_regime_returns_v5(spy, end_dt_str),
        },
    }

    # Round-16/19 Prosecutor Audit Telemetry (`complementary_pit_v16_results.json` + `complementary_pit_v19_audit_results.json`)
    v16_bench = {}
    if os.path.exists(V16_BENCH_RESULTS_PATH):
        with open(V16_BENCH_RESULTS_PATH, "r", encoding="utf-8") as f:
            v16_bench = json.load(f)
    prosecutor_audit = {
        "gate0": v16_bench.get("gate0", {}),
        "loop1_unshielded": v16_bench.get("loop1_unshielded", {}),
        "loop2_shield_and_f1": v16_bench.get("loop2_shield_and_f1", {}),
        "loop2_extras": v16_bench.get("loop2_extras", {}),
        "gate_f3_phase": v16_bench.get("gate_f3_phase", {}),
        "gate_f8_grid27": v16_bench.get("gate_f8_grid27", []),
        "gate_f9_harsh_jk": v16_bench.get("gate_f9_harsh_jk", {}),
        "titan_crash_months": v16_bench.get("gate_f10_titan_crash", {}),
        "tier2_capital_efficiency": v16_bench.get("tier2_capital_efficiency", {}),
        "gatekeeper_b1_b5_report": gk_report,
        "v24_10gates": v24_audit,
        "v19_gate1_to_8": v19_audit,
        "poisoning_audit": {
            "cutoff_date": "2015-12-31 / 2020-12-31",
            "mode": "UPSTREAM_RAW_PRICE_AND_PEAD_REBUILD",
            "matrices_tested": 4,
            "nan_mismatch": 0,
            "max_abs_diff": "0.00e+00",
            "status": "PASSED",
        },
    }

    live_prices = {}
    for tk in set(list(active_map.keys()) + list(unsh_map.keys()) + [x["ticker"] for x in us_watch + tw_watch]):
        lt = latest_raw_map.get(tk)
        if lt:
            live_prices[tk] = {"price": round(lt["price"], 2), "date": lt["date"], "name": _display_name(tk, nm)}

    bil_fx = _fetch_live_bil_and_fx(DB_PATH)
    if bil_fx.get("bil_price"):
        live_prices["BIL"] = {
            "price": bil_fx["bil_price"],
            "date": bil_fx["bil_date"],
            "name": "BIL 美國短期國庫券 ETF",
        }
        shield_status["bil_price"] = bil_fx["bil_price"]
        shield_status["bil_price_date"] = bil_fx["bil_date"]

    core_cfg = {
        "architecture": "V24_T24_SeqCat_4Pod_BiMonthly_H2M_TitanSync_01_22_Netted_BoundedWaterFill_DualEnv_CASH0",
        "dof_vs_v19": -16,
        "tranche_specs": [list(x) for x in V24_TITANSYNC_SPECS],
        "day_targets": [1, 22],
        "holding_months": 2,
        "pod_count": 4,
        "top_n": 5,
        "us_quota_ratio": 0.40,
        "hold_buffer_mult": 2.0,
        "drift_tol": 0.05,
        "risk_gamma": 1.0,
        "release_breakdown": False,
        "entry_semivol_pct_cap": 0.90,
        "entry_stock_cap": 0.24,
        "entry_sector_cap": 0.33,
        "hard_stock_cap": 0.265,
        "hard_sector_cap": 0.355,
        "sub_corridor": 0.40,
        "shield": {
            "type": "DualEnv_MA100_MA200_LinearRamp",
            "ma_fast": 100,
            "ma_slow": 200,
            "d_start": 0.04,
            "d_full": 0.10,
            "w_floor": 0.25,
            "deadband_dn": 0.20,
            "deadband_up": 0.20,
            "confirm_up_days": 3,
            "boundary_snap": True,
            "execution_lag": 1,
            "reserve": "CASH_0_DUAL_ENV",
        },
    }

    payload = {
        "status": "ok",
        "strategy_name": "全球泰坦互補戰艦 V24_SeqCat 4-Pod 雙月錯開冠軍版 (G12-PIT 01+22 同步 · -16 DOF · DualEnv MA100/200 純現金 0% 護盾)",
        "strategy_subtitle": "與【全球泰坦 R28-CASH0 A/B 梯】每月 1 號與 22 號主節奏同步（每次僅動 1 艙 25% 資金，持有 2 個月）｜美股 0.75 SHY_NOA + 0.25 P6_SEQ_CATALYST × 台股 4 柱 pruned_norev｜淨額結算 × DualEnv MA100/200 純現金 0% 內生護盾",
        "universe_desc": f"{len(cols):,} 檔無生存者偏誤 PIT 股池 ({len(infra['us_tickers'])} 美股 + {len(infra['pit_tw'])} 純上市台股・清理 {len(zombie_log)} 檔台股殭屍尾段)｜通過 Round-24 最高法庭 10/10 關卡與雙截斷點原始投毒 0.00e+00",
        "recipe": {"us": RECIPE_V24_US, "tw": RECIPE_V24_TW},
        "cfg": core_cfg,
        "latest_data_date": end_dt_str,
        "latest_tw_date": max_tw_db or end_dt_str,
        "latest_us_date": max_us_db or end_dt_str,
        "latest_usdtwd": bil_fx.get("usdtwd", 32.931),
        "latest_usdtwd_date": bil_fx.get("usdtwd_date", end_dt_str),
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "data_source": f"tw_stock.db SQLite + pit_cache/complementary_pit_factors_v1..v14.pkl (Round-24 V24_T24_SeqCat, Titan R28-CASH0 paired, 0-day PIT {gk_report['total_picks_checked']}/{gk_report['total_picks_checked']} Verified)",
        "titan_active_tickers": titan_active_tks,
        "active_portfolio_summary": active_portfolio_summary,
        "official_active_tranches": official_active_tranches,
        "realized_sync22_tranche": tranche_b_obj,
        "realized_active_holdings": merged_active_holdings,
        "merged_active_holdings": merged_active_holdings,
        "cochamp_active_holdings": cochamp_active_holdings,
        "top_watchlist_candidates": {"us": us_watch, "tw": tw_watch},
        "live_prices": live_prices,
        "kpis": kpis,
        "equity_curves": equity_curves,
        "yearly_history": yearly_history,
        "prosecutor_audit": prosecutor_audit,
    }

    if save_json:
        os.makedirs(os.path.dirname(DEFAULT_V3_JSON_PATH), exist_ok=True)
        tmp_path = DEFAULT_V3_JSON_PATH + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp_path, DEFAULT_V3_JSON_PATH)
        sz_mb = os.path.getsize(DEFAULT_V3_JSON_PATH) / (1024.0 * 1024.0)
        print(f"💾 Exported Complementary V24_SeqCat 4-Pod JSON ({sz_mb:.2f} MB) in {time.time() - t0:.1f}s -> {DEFAULT_V3_JSON_PATH}")
    return payload


def _fetch_live_bil_and_fx(db_path: str = DB_PATH) -> dict:
    """Read latest BIL ETF price and USD/TWD spot rate from tw_stock.db (with sanity bounds)."""
    out = {"bil_price": None, "bil_date": "", "usdtwd": 32.931, "usdtwd_date": ""}
    if not os.path.exists(db_path):
        return out
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)
        try:
            row_b = conn.execute(
                "SELECT date, close FROM global_sovereign_daily WHERE ticker = 'BIL' AND close > 0 ORDER BY date DESC LIMIT 1"
            ).fetchone()
            if row_b and row_b[1]:
                out["bil_price"] = round(float(row_b[1]), 2)
                out["bil_date"] = str(row_b[0])[:10]
            row_fx = conn.execute(
                "SELECT date, usdtwd FROM macro_indicators WHERE usdtwd IS NOT NULL AND usdtwd BETWEEN 25 AND 36 ORDER BY date DESC LIMIT 1"
            ).fetchone()
            if row_fx and row_fx[1]:
                ds = str(row_fx[0]).strip()
                out["usdtwd"] = round(float(row_fx[1]), 3)
                out["usdtwd_date"] = f"{ds[:4]}-{ds[4:6]}-{ds[6:8]}" if len(ds) == 8 else ds[:10]
        finally:
            conn.close()
    except Exception:
        pass
    return out


def overlay_live_sqlite_prices(data: dict, db_path: str = DB_PATH) -> dict:
    """Fast (<15ms) live SQLite quote refresh across V16 A/B tranches, combined holdings, watchlist, and live_prices."""
    if not isinstance(data, dict) or not os.path.exists(db_path):
        return data
    live_map = dict(data.get("live_prices", {}))
    oat = data.get("official_active_tranches", {})
    tranche_keys = ("tranche_a", "tranche_b", "sync_01", "sync_22")

    all_tks = set(live_map.keys())
    for st_obj in oat.get("sub_tranches", []):
        for pk in st_obj.get("picks", []):
            all_tks.add(pk["ticker"])
    for tid in tranche_keys:
        t_obj = oat.get(tid, {})
        for pk in t_obj.get("picks", []):
            all_tks.add(pk["ticker"])
        for sp in t_obj.get("sub_pods", []):
            for pk in sp.get("picks", []):
                all_tks.add(pk["ticker"])
    for m in data.get("merged_active_holdings", []):
        all_tks.add(m["ticker"])
    for m in data.get("cochamp_active_holdings", []):
        all_tks.add(m["ticker"])
    tw_ids = sorted({t.replace(".TW", "") for t in all_tks if t.endswith(".TW")})
    us_tks = sorted({t for t in all_tks if not t.endswith(".TW")})

    fresh_px: dict[str, tuple[float, str]] = {}
    max_tw_d, max_us_d = data.get("latest_tw_date", ""), data.get("latest_us_date", "")
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)
    try:
        for sid in tw_ids:
            row = conn.execute(
                "SELECT date, closing_price FROM daily_stock WHERE stock_id = ? AND closing_price > 0 ORDER BY date DESC LIMIT 1",
                (sid,),
            ).fetchone()
            if row and row[1]:
                ds = str(row[0]).strip()
                d_fmt = f"{ds[:4]}-{ds[4:6]}-{ds[6:8]}" if len(ds) == 8 else ds[:10]
                fresh_px[f"{sid}.TW"] = (round(float(row[1]), 2), d_fmt)
                if d_fmt > max_tw_d:
                    max_tw_d = d_fmt
        for tk in us_tks:
            row = conn.execute(
                "SELECT date, close FROM global_stock_daily WHERE ticker = ? AND close > 0 ORDER BY date DESC LIMIT 1",
                (tk,),
            ).fetchone()
            if row and row[1]:
                d_fmt = str(row[0])[:10]
                fresh_px[tk] = (round(float(row[1]), 2), d_fmt)
                if d_fmt > max_us_d:
                    max_us_d = d_fmt
    finally:
        conn.close()

    for tk, (px, dt) in fresh_px.items():
        if tk in live_map:
            live_map[tk] = {**live_map[tk], "price": px, "date": dt}
        else:
            live_map[tk] = {"price": px, "date": dt, "name": tk}

    def _update_picks(picks_list: list[dict]) -> None:
        for pk in picks_list:
            if pk["ticker"] in fresh_px:
                px, dt = fresh_px[pk["ticker"]]
                pk["current_price"] = px
                pk["price_date"] = dt
                ep = float(pk.get("entry_price") or pk.get("avg_entry_price") or px)
                if ep > 0:
                    pk["price_ret_pct"] = round(((px / ep) - 1.0) * 100.0, 2)

    seen_lists: set[int] = set()
    for st_obj in oat.get("sub_tranches", []):
        pk_l = st_obj.get("picks", [])
        if id(pk_l) not in seen_lists:
            _update_picks(pk_l)
            seen_lists.add(id(pk_l))
    for tid in tranche_keys:
        t_obj = oat.get(tid, {})
        pk_l = t_obj.get("picks", [])
        if id(pk_l) not in seen_lists:
            _update_picks(pk_l)
            seen_lists.add(id(pk_l))
        for sp in t_obj.get("sub_pods", []):
            sp_l = sp.get("picks", [])
            if id(sp_l) not in seen_lists:
                _update_picks(sp_l)
                seen_lists.add(id(sp_l))

    _update_picks(data.get("merged_active_holdings", []))
    _update_picks(data.get("cochamp_active_holdings", []))

    for reg_key in ("us", "tw"):
        for w in data.get("top_watchlist_candidates", {}).get(reg_key, []):
            if w["ticker"] in fresh_px:
                px, dt = fresh_px[w["ticker"]]
                w["price"] = px
                w["price_date"] = dt

    bil_fx = _fetch_live_bil_and_fx(db_path)
    if bil_fx.get("bil_price"):
        live_map["BIL"] = {
            "price": bil_fx["bil_price"],
            "date": bil_fx["bil_date"],
            "name": "BIL 美國短期國庫券 ETF",
        }
        sh_st = data.get("active_portfolio_summary", {}).get("shield_status")
        if isinstance(sh_st, dict):
            sh_st["bil_price"] = bil_fx["bil_price"]
            sh_st["bil_price_date"] = bil_fx["bil_date"]
    if bil_fx.get("usdtwd"):
        data["latest_usdtwd"] = bil_fx["usdtwd"]
        data["latest_usdtwd_date"] = bil_fx["usdtwd_date"]

    data["live_prices"] = live_map
    data["latest_tw_date"] = max_tw_d
    data["latest_us_date"] = max_us_d
    return data


def get_complementary_v3_dashboard_data(force_refresh: bool = False) -> dict:
    """Return Complementary V24_SeqCat 4-Pod Bi-Monthly dashboard JSON with SQLite live price overlay."""
    if not force_refresh and os.path.exists(DEFAULT_V3_JSON_PATH):
        try:
            with open(DEFAULT_V3_JSON_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and data.get("status") == "ok" and "V24_SeqCat" in str(data.get("strategy_name", "")):
                return overlay_live_sqlite_prices(data, DB_PATH)
        except Exception:
            pass
    fresh = compute_complementary_v3_dashboard(force_rebuild=force_refresh, save_json=True)
    return overlay_live_sqlite_prices(fresh, DB_PATH)


if __name__ == "__main__":
    out = compute_complementary_v3_dashboard(force_rebuild=False, save_json=True)
    m_top = out["merged_active_holdings"][0] if out["merged_active_holdings"] else None
    sh = out["active_portfolio_summary"]["shield_status"]
    print(
        f"✅ V24_T24_SeqCat Summary: 10-26={out['kpis']['v3_core']['era_2010_2026']['cagr']}%, "
        f"Ex26={out['kpis']['v3_core']['era_2010_2025_ex26']['cagr']}%, "
        f"05-26={out['kpis']['v3_core']['era_2005_2026']['cagr']}%, "
        f"mMDD(10-26)={out['kpis']['v3_core']['era_2010_2026']['m_mdd']}%, "
        f"mMDD(05-26)={out['kpis']['v3_core']['era_2005_2026']['m_mdd']}%, "
        f"Calmar={out['kpis']['v3_core']['era_2010_2026']['calmar']}, "
        f"Sharpe={out['kpis']['v3_core']['era_2010_2026']['sharpe']}, "
        f"Unsh={out['kpis']['v7_cochamp']['era_2010_2026']['cagr']}%, "
        f"IO60={out['kpis']['v3_champ']['era_2010_2026']['cagr']}%, "
        f"M12={out['kpis']['v7_lowturn']['era_2010_2026']['cagr']}%, "
        f"BB50_R28={out['kpis']['barbells']['bb50_sa']['era_2005_2026']['cagr']}%/{out['kpis']['barbells']['bb50_sa']['era_2005_2026']['m_mdd']}%, "
        f"Rebals={out['prosecutor_audit']['gatekeeper_b1_b5_report']['rebalance_periods_checked']}, "
        f"Pods={len(out['official_active_tranches']['sub_tranches'])}, "
        f"ShieldExp={sh['exposure_pct']}%, Holdings={len(out['merged_active_holdings'])}, "
        f"Next={out['active_portfolio_summary']['next_rebal_date']} ({out['active_portfolio_summary']['next_rebal_label']}), "
        f"Top={m_top['ticker'] if m_top else None}"
    )
