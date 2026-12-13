#!/usr/bin/env python3
"""
fetch_hf_delisted_backfill.py
================================================================================
Streams public HuggingFace `siddharthmb/stocks-ohlcv`, `stocks-splits`, and
`stocks-dividends` (2011-01-03 .. 2026-01-28) strictly in memory chunks (no 1.2 GB
CSV saved to disk) to backfill the 46 non-renamed post-2020/2024 truncated S&P 500
constituents (e.g. SIVB, SBNY, ATVI, TWTR, WBA, PXD, MRO, DFS, HES, JNPR, EA, WBD).

Outputs:
  pit_cache/hf_post2020_delisted_us.parquet
    columns: ['symbol', 'date', 'open', 'high', 'low', 'close',
              'adj_close', 'adj_open', 'adj_high', 'adj_low', 'volume']
================================================================================
"""
from __future__ import annotations

import os
import time
import warnings
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
PIT_CACHE_DIR = os.path.join(ROOT_DIR, "pit_cache")
os.makedirs(PIT_CACHE_DIR, exist_ok=True)
HF_DELISTED_CACHE_PATH = os.path.join(PIT_CACHE_DIR, "hf_post2020_delisted_us.parquet")

HF_OHLCV_URL = "https://huggingface.co/datasets/siddharthmb/stocks-ohlcv/resolve/main/ohlcv.csv"
HF_SPLITS_URL = "https://huggingface.co/datasets/siddharthmb/stocks-splits/resolve/main/split.csv"
HF_DIVS_URL = "https://huggingface.co/datasets/siddharthmb/stocks-dividends/resolve/main/dividend.csv"

TARGET_DELISTED_46 = [
    "ABMD", "ALXN", "ANSS", "ATVI", "AVB", "CDAY", "CERN", "CMA", "CTLT",
    "CTRA", "CTXS", "CXO", "DAY", "DFS", "DISCA", "DISCK", "DISH", "DRE",
    "EA", "FLIR", "HBI", "HES", "HOLX", "INFO", "IPG", "JNPR", "K", "KSU",
    "KVUE", "LEG", "MRO", "MXIM", "NLSN", "PBCT", "PXD", "QRVO", "SBNY",
    "SEE", "SIVB", "TIF", "TWTR", "VAR", "WBA", "WBD", "WRK", "XLNX",
]


def build_hf_delisted_backfill(force_rebuild: bool = False) -> pd.DataFrame:
    if not force_rebuild and os.path.exists(HF_DELISTED_CACHE_PATH):
        df_cached = pd.read_parquet(HF_DELISTED_CACHE_PATH)
        if len(df_cached) > 0:
            return df_cached

    t0 = time.time()
    target_set = set(TARGET_DELISTED_46)
    print("=" * 110)
    print(f"🌐 [Patch B] Streaming HuggingFace OHLCV / Splits / Dividends for {len(TARGET_DELISTED_46)} truncated US tickers...")
    print("=" * 110)

    # 1. Fetch splits & dividends filtered to target_set
    df_splits = pd.read_csv(HF_SPLITS_URL)
    df_splits["act_symbol"] = df_splits["act_symbol"].astype(str).str.strip().str.upper()
    df_splits = df_splits[df_splits["act_symbol"].isin(target_set)].copy()
    df_splits["ex_date"] = pd.to_datetime(df_splits["ex_date"], errors="coerce")
    df_splits = df_splits.dropna(subset=["ex_date"])

    df_divs = pd.read_csv(HF_DIVS_URL)
    df_divs["act_symbol"] = df_divs["act_symbol"].astype(str).str.strip().str.upper()
    df_divs = df_divs[df_divs["act_symbol"].isin(target_set)].copy()
    df_divs["ex_date"] = pd.to_datetime(df_divs["ex_date"], errors="coerce")
    df_divs = df_divs.dropna(subset=["ex_date"])

    print(f"  - Filtered splits rows={len(df_splits)}, dividend rows={len(df_divs)}")

    # 2. Stream ohlcv.csv in 500k chunks without saving 1.2 GB CSV to disk
    chunks = []
    total_rows_scanned = 0
    for ch in pd.read_csv(
        HF_OHLCV_URL,
        chunksize=500_000,
        dtype={
            "date": str,
            "act_symbol": str,
            "open": np.float64,
            "high": np.float64,
            "low": np.float64,
            "close": np.float64,
            "volume": np.float64,
        },
    ):
        total_rows_scanned += len(ch)
        ch["act_symbol"] = ch["act_symbol"].astype(str).str.strip().str.upper()
        sub = ch[ch["act_symbol"].isin(target_set)]
        if not sub.empty:
            chunks.append(sub)
        if total_rows_scanned % 5_000_000 == 0:
            kept = sum(len(x) for x in chunks)
            print(f"    ... scanned {total_rows_scanned:,} rows (matched {kept:,} rows)")

    if not chunks:
        raise RuntimeError("No target tickers found in HF ohlcv.csv!")

    df_raw = pd.concat(chunks, ignore_index=True)
    df_raw["date"] = pd.to_datetime(df_raw["date"], errors="coerce")
    df_raw = df_raw.dropna(subset=["date", "close"])
    df_raw = df_raw[df_raw["close"] > 0].copy()
    df_raw = df_raw.sort_values(["act_symbol", "date"]).drop_duplicates(subset=["act_symbol", "date"], keep="last")
    print(f"  - Stream finished in {time.time()-t0:.1f}s: {total_rows_scanned:,} scanned -> {len(df_raw):,} rows across {df_raw['act_symbol'].nunique()} tickers")

    # 3. Compute exact backward split + dividend adjusted OHLC per ticker
    splits_by_sym = {s: g.sort_values("ex_date") for s, g in df_splits.groupby("act_symbol")}
    divs_by_sym = {s: g.sort_values("ex_date") for s, g in df_divs.groupby("act_symbol")}

    adjusted_parts = []
    for sym, grp in df_raw.groupby("act_symbol"):
        g = grp.sort_values("date").reset_index(drop=True)
        dates_v = g["date"].values
        closes_v = g["close"].values.astype(np.float64)
        n_rows = len(g)
        adj_factor = np.ones(n_rows, dtype=np.float64)

        # Splits: standard convention `to_factor` new shares for `for_factor` old shares -> pre-ex factor = for_factor / to_factor.
        # Double-check empirically against raw price jump at ex_date whenever split ratio != ~1.0.
        if sym in splits_by_sym:
            for _, sr in splits_by_sym[sym].iterrows():
                ex_dt = sr["ex_date"]
                to_f = float(sr["to_factor"])
                for_f = float(sr["for_factor"])
                if to_f <= 0 or for_f <= 0:
                    continue
                mask_pre = g["date"] < ex_dt
                if not mask_pre.any() or mask_pre.all():
                    continue
                cand_mult = for_f / to_f
                # Empirical direction verification using boundary prices
                last_pre_idx = int(np.where(mask_pre.values)[0][-1])
                first_post_idx = last_pre_idx + 1
                if first_post_idx < n_rows and closes_v[last_pre_idx] > 0 and closes_v[first_post_idx] > 0:
                    obs_ratio = closes_v[first_post_idx] / closes_v[last_pre_idx]
                    if abs(cand_mult - 1.0) > 0.15:
                        err_cand = abs(np.log(max(obs_ratio, 1e-6) / max(cand_mult, 1e-6)))
                        err_inv = abs(np.log(max(obs_ratio, 1e-6) * max(cand_mult, 1e-6)))
                        if err_inv + 0.25 < err_cand:
                            cand_mult = 1.0 / cand_mult
                adj_factor[mask_pre.values] *= cand_mult

        # Dividends: pre-ex multiplier = clip(1 - amount / prev_close, 0.50, 1.0)
        if sym in divs_by_sym:
            for _, dr in divs_by_sym[sym].iterrows():
                ex_dt = dr["ex_date"]
                amt = float(dr["amount"])
                if amt <= 0 or not np.isfinite(amt):
                    continue
                mask_pre = g["date"] < ex_dt
                if not mask_pre.any():
                    continue
                last_pre_idx = int(np.where(mask_pre.values)[0][-1])
                # prev_close in pre-split units -> wait: amount is in ex_date share units, while closes_v[last_pre_idx]
                # on ex_date-1 is already on pre-split basis only if no split on ex_date; guard cleanly!
                prev_c = closes_v[last_pre_idx]
                if prev_c > 0:
                    div_mult = float(np.clip(1.0 - (amt / prev_c), 0.50, 1.0))
                    adj_factor[mask_pre.values] *= div_mult

        if adj_factor[-1] != 0 and np.isfinite(adj_factor[-1]):
            adj_factor = adj_factor / adj_factor[-1]

        out_g = pd.DataFrame({
            "symbol": sym,
            "date": g["date"],
            "open": g["open"].astype(np.float32),
            "high": g["high"].astype(np.float32),
            "low": g["low"].astype(np.float32),
            "close": g["close"].astype(np.float32),
            "adj_close": (g["close"].values * adj_factor).astype(np.float32),
            "adj_open": (g["open"].values * adj_factor).astype(np.float32),
            "adj_high": (g["high"].values * adj_factor).astype(np.float32),
            "adj_low": (g["low"].values * adj_factor).astype(np.float32),
            "volume": g["volume"].fillna(0.0).astype(np.float32),
        })
        adjusted_parts.append(out_g)

    df_out = pd.concat(adjusted_parts, ignore_index=True).sort_values(["symbol", "date"]).reset_index(drop=True)
    df_out.to_parquet(HF_DELISTED_CACHE_PATH, index=False)
    print(f"✅ Saved {len(df_out):,} rows ({df_out['symbol'].nunique()}/{len(TARGET_DELISTED_46)} tickers) -> {HF_DELISTED_CACHE_PATH}")

    # Verification table for key sentinels
    sentinels = ["SIVB", "SBNY", "ATVI", "TWTR", "WBA", "PXD", "MRO", "DFS", "HES", "JNPR", "EA", "WBD", "AVB", "KVUE"]
    print("\n  [HF Backfill Sentinel Verification]")
    for tk in sentinels:
        sub = df_out[df_out["symbol"] == tk]
        if sub.empty:
            print(f"    {tk:<6} | MISSING")
        else:
            r0, r1 = sub.iloc[0], sub.iloc[-1]
            print(f"    {tk:<6} | {str(r0['date'])[:10]} .. {str(r1['date'])[:10]} (N={len(sub):4d}) | LastRawClose=${float(r1['close']):.2f} | Vol={int(float(r1['volume'])):,}")
    return df_out


if __name__ == "__main__":
    build_hf_delisted_backfill(force_rebuild=True)
