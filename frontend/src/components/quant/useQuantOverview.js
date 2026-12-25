import { useState, useEffect, useMemo, useCallback } from 'react';
import {
  apiGetGlobalSovereignDashboard,
  apiGetComplementaryV3Dashboard,
  apiGetCausalTitanDashboard,
  apiGetCommodityCtaDashboard,
  apiGetOversoldSniperDashboard,
  apiGetTwAsymmetricAlphaDashboard,
} from '../../api';

import defaultGlobalSovereignData from '../../data/defaultGlobalSovereignData.json';
import defaultComplementaryV3Data from '../../data/defaultComplementaryV3Data.json';
import defaultTaiwanCausalTitanData from '../../data/taiwan_causal_titan_data.json';
import defaultCommodityCtaData from '../../data/defaultCommodityCtaData.json';
import defaultOversoldSniperData from '../../data/defaultOversoldSniperData.json';
import defaultTwAsymmetricAlphaData from '../../data/defaultTwAsymmetricAlphaData.json';
import twStockNamesMap from '../../data/tw_stock_names_map.json';

function cleanTickerName(ticker, fallbackName) {
  const tk = String(ticker || '').trim();
  const baseTw = tk.endsWith('.TW') ? tk.replace('.TW', '') : tk;
  if (twStockNamesMap && (twStockNamesMap[tk] || twStockNamesMap[baseTw])) {
    return twStockNamesMap[tk] || twStockNamesMap[baseTw];
  }
  if (fallbackName && fallbackName !== tk) return fallbackName;
  return '';
}

function normDateStr(raw) {
  const s = String(raw || '').trim();
  if (/^\d{8}$/.test(s)) return `${s.slice(0, 4)}-${s.slice(4, 6)}-${s.slice(6, 8)}`;
  if (s.length >= 10 && /^\d{4}-\d{2}-\d{2}/.test(s)) return s.slice(0, 10);
  return '';
}

function calcDaysLeft(targetDateStr, refDateStr) {
  const t = normDateStr(targetDateStr);
  if (!t) return null;
  const r = normDateStr(refDateStr) || new Date().toISOString().slice(0, 10);
  const dtT = new Date(`${t}T00:00:00`);
  const dtR = new Date(`${r}T00:00:00`);
  if (Number.isNaN(dtT.getTime()) || Number.isNaN(dtR.getTime())) return null;
  return Math.round((dtT - dtR) / 86400000);
}

function normalizeStrategies(bundle) {
  const { gs, v19, tw, cta, osn, cb } = bundle;

  const dates = [
    normDateStr(v19?.latest_data_date),
    normDateStr(gs?.official_active_tranches?.updated_at || gs?.latest_data_date),
    normDateStr(cta?.market_date),
    normDateStr(osn?.market_date),
    normDateStr(cb?.latest_data_date),
    normDateStr(tw?.curve?.[tw.curve.length - 1]?.date),
  ].filter(Boolean);
  const latestDate = dates.length > 0 ? dates.sort().slice(-1)[0] : '--';

  // 1. Complementary V24_SeqCat (泰坦互補 V24_SeqCat 4-Pod H=2M)
  const v19Oat = v19?.official_active_tranches || {};
  const v19TrA = v19Oat.tranche_a || v19Oat.sync_01 || {};
  const v19TrB = v19Oat.tranche_b || v19Oat.sync_22 || {};
  const v19Pods = Array.isArray(v19Oat.sub_tranches) ? v19Oat.sub_tranches : [];
  const v19ExpA = Number(v19TrA.exposure_pct ?? 0);
  const v19ExpB = Number(v19TrB.exposure_pct ?? 0);
  const v19TotalExp = Number(
    v19?.active_portfolio_summary?.stocks_mtm_sum_pct ?? (v19ExpA + v19ExpB)
  );
  const v19Merged = Array.isArray(v19?.merged_active_holdings) ? v19.merged_active_holdings : [];
  const v19PicksRaw =
    v19Merged.length > 0
      ? v19Merged
      : [...(v19TrB.picks || []), ...(v19TrA.picks || [])];
  const v19Picks = v19PicksRaw.slice(0, 6).map((p) => {
    const tk = p.ticker || p.stock_id || '';
    const w = Number(p.actual_mtm_weight_pct ?? p.portfolio_weight_pct ?? p.weight_pct ?? 0);
    return {
      ticker: tk,
      name: cleanTickerName(tk, p.name),
      weightPct: Number.isFinite(w) ? Number(w.toFixed(1)) : 0,
      action: p.action_badge || p.pod_tag || '續抱',
    };
  });
  const v19NextDates = (
    v19Pods.length > 0
      ? v19Pods.map((pod) => normDateStr(pod.next_rebal_date))
      : [normDateStr(v19TrA.next_rebal_date), normDateStr(v19TrB.next_rebal_date)]
  )
    .filter((d) => d && d >= latestDate)
    .sort();
  const v19NextRebal =
    v19NextDates[0] ||
    normDateStr(v19?.active_portfolio_summary?.next_rebal_date) ||
    normDateStr(v19TrB.next_rebal_date) ||
    normDateStr(v19TrA.next_rebal_date) ||
    '';
  const v19IsOffense = v19TotalExp > 0.5 && v19Picks.length > 0;
  const v19Era = v19?.kpis?.v3_core?.era_2005_2026 || v19?.kpis?.v3_core?.era_2010_2026 || {};

  const sV19 = {
    id: 'complementary_v3',
    shortName: '泰坦互補 V24',
    fullName: '全球泰坦互補 V24_SeqCat',
    status: v19IsOffense ? 'offense' : 'shield',
    dotColor: v19IsOffense ? 'emerald' : 'amber',
    statusBadge: v19IsOffense
      ? `4-Pod 進攻・曝險 ${v19TotalExp.toFixed(1)}%`
      : 'DualEnv 護盾・100% 現金',
    summaryLine: v19IsOffense
      ? `DualEnv MA100/200 內生護盾正常，4-Pod 雙月錯開精選 ${v19Merged.length || v19Picks.length} 檔（A組 ${v19ExpA.toFixed(1)}% · B組 ${v19ExpB.toFixed(1)}%）`
      : 'DualEnv MA100/200 護盾啟動，保留純現金待機',
    exposurePct: v19TotalExp,
    cashPct: Math.max(0, 100 - v19TotalExp),
    picks: v19IsOffense ? v19Picks : [],
    emptyMessage: '目前無買進標的 · 資金保留純現金 0% 曝險',
    footerLeft: v19NextRebal ? `下次換倉 ${v19NextRebal}` : '每月 1 號 / 22 號 4-Pod 輪動',
    nextRebalDate: v19NextRebal,
    nextRebalLabel: 'V24 4-Pod 雙月輪動',
    kpis: [
      { label: '22Y CAGR', value: v19Era.cagr != null ? `${v19Era.cagr}%` : '--' },
      { label: '最大回撤', value: v19Era.m_mdd != null ? `${v19Era.m_mdd}%` : '--' },
      { label: 'Calmar', value: v19Era.calmar != null ? `${v19Era.calmar}` : '--' },
    ],
    raw: v19,
  };

  // 2. Global Sovereign Titan (全球主權泰坦)
  const gsOat = gs?.official_active_tranches || {};
  const gsTrA = gsOat.tranche_a || {};
  const gsTrB = gsOat.tranche_b || {};
  const gsExpA = Number(gsTrA.exposure_pct ?? 0);
  const gsExpB = Number(gsTrB.exposure_pct ?? 0);
  const gsTotalExp = Number(((gsExpA + gsExpB) / 2).toFixed(1));
  const gsAllPicks = [...(gsTrA.picks || []), ...(gsTrB.picks || [])];
  const gsPicksMap = new Map();
  gsAllPicks.forEach((p) => {
    const tk = p.ticker || '';
    if (!tk) return;
    const w = Number(p.portfolio_weight_pct ?? p.weight_pct ?? 0);
    const prev = gsPicksMap.get(tk);
    if (!prev || w > prev.weightPct) {
      gsPicksMap.set(tk, {
        ticker: tk,
        name: cleanTickerName(tk, p.name),
        weightPct: Number(w.toFixed(1)),
        action: p.action || '續抱',
      });
    }
  });
  const gsPicks = Array.from(gsPicksMap.values()).slice(0, 6);
  const gsIsOffense = gsTotalExp > 0.5 && gsPicks.length > 0;
  const gsDefenseReason =
    gsTrB.defense_reason ||
    gsTrA.defense_reason ||
    '市場寬幅與趨勢濾網觸發，A/B 雙梯全數空倉待機';
  const gsNextDates = [normDateStr(gsTrA.next_rebal_date), normDateStr(gsTrB.next_rebal_date)]
    .filter((d) => d && d >= latestDate)
    .sort();
  const gsNextRebal = gsNextDates[0] || normDateStr(gsTrB.next_rebal_date) || '';
  const gsKpi = gs?.kpi?.scheme_a || {};

  const sGs = {
    id: 'global_sovereign',
    shortName: '全球主權泰坦',
    fullName: '全球主權泰坦',
    status: gsIsOffense ? 'offense' : 'shield',
    dotColor: gsIsOffense ? 'emerald' : 'amber',
    statusBadge: gsIsOffense
      ? `進攻模式・曝險 ${gsTotalExp.toFixed(1)}%`
      : '護盾啟動・100% 現金',
    summaryLine: gsIsOffense
      ? `A/B 雙梯動能健康，當前配置 ${gsPicks.length} 檔全球主權旗艦股`
      : gsDefenseReason,
    exposurePct: gsTotalExp,
    cashPct: Math.max(0, 100 - gsTotalExp),
    picks: gsIsOffense ? gsPicks : [],
    emptyMessage: '目前無買進標的 · 資金保留純現金 0% 曝險',
    footerLeft: gsNextRebal ? `下次檢查 ${gsNextRebal}` : '持續監控美台收盤',
    nextRebalDate: gsNextRebal,
    nextRebalLabel: '全球主權泰坦調倉',
    kpis: [
      { label: '22Y CAGR', value: gsKpi.cagr != null ? `${gsKpi.cagr}%` : '--' },
      { label: '最大回撤', value: gsKpi.mdd != null ? `${gsKpi.mdd}%` : '--' },
      { label: '勝年', value: gsKpi.winning_years || '--' },
    ],
    raw: gs,
  };

  // 3. Taiwan Causal Titan (台股因果泰坦)
  const twSig = tw?.live_signal || {};
  const twExp = Number(twSig.exposure_pct ?? 0);
  const twPos = Array.isArray(tw?.current_positions) ? tw.current_positions : [];
  const twPicks = twPos.slice(0, 5).map((p) => {
    const tk = p.stock_id || p.ticker || '';
    return {
      ticker: tk,
      name: p.name || cleanTickerName(tk),
      weightPct: Number(Number(p.weight_pct ?? p.target_weight_pct ?? 0).toFixed(1)),
      action: '續抱',
    };
  });
  const twIsOffense = twExp > 0.5 && twPicks.length > 0;
  const twShieldText =
    twSig.global_regime ||
    twSig.shield ||
    '全球寬幅或台股瀑布護盾觸發，0050 母艦與子艦全數退場';

  const sTw = {
    id: 'taiwan_causal_titan',
    shortName: '台股因果泰坦',
    fullName: '台股因果泰坦',
    status: twIsOffense ? 'offense' : 'shield',
    dotColor: twIsOffense ? 'emerald' : 'amber',
    statusBadge: twIsOffense
      ? `進攻持股・曝險 ${twExp.toFixed(0)}%`
      : '瀑布護盾啟動・0% 曝險',
    summaryLine: twIsOffense
      ? `雙引擎動能鎖碼運作中，當前配置 ${twPicks.length} 檔標的`
      : twShieldText.replace(/^🛡️\s*/, ''),
    exposurePct: twExp,
    cashPct: Math.max(0, 100 - twExp),
    picks: twIsOffense ? twPicks : [],
    emptyMessage: '明日 09:00 動作：維持空倉觀望 (0 檔)',
    footerLeft: '每日 13:30 收盤掃描',
    nextRebalDate: '',
    nextRebalLabel: '',
    kpis: [
      { label: 'CAGR', value: tw?.kpis?.cagr != null ? `${tw.kpis.cagr}%` : '--' },
      { label: '最大回撤', value: tw?.kpis?.max_drawdown != null ? `${tw.kpis.max_drawdown}%` : '--' },
      { label: 'Calmar', value: tw?.kpis?.calmar != null ? `${tw.kpis.calmar}` : '--' },
    ],
    raw: tw,
  };

  // 4. Commodity CTA (全球原物料期貨 CTA)
  const ctaRegime = cta?.macro_regime || {};
  const ctaActiveW = Number(ctaRegime.active_futures_weight_pct ?? 0);
  const ctaBilW = Number(ctaRegime.bil_shield_weight_pct ?? 100);
  const ctaIsShield = ctaActiveW <= 0.5 || ctaBilW >= 99;
  const ctaRawPos = Array.isArray(cta?.official_active_positions) ? cta.official_active_positions : [];
  const ctaPicks = ctaIsShield
    ? []
    : ctaRawPos.slice(0, 5).map((p) => ({
        ticker: p.ticker || '',
        name: p.name_zh || p.name || '',
        weightPct: Number(Number(p.target_weight_pct ?? p.weight_pct ?? 0).toFixed(1)),
        action: p.direction_label || p.direction || '持有',
      }));
  const ctaFlag = cta?.flagship_summary || {};

  const sCta = {
    id: 'commodity_cta',
    shortName: '全球原物料 CTA',
    fullName: '全球原物料期貨 CTA',
    status: ctaIsShield ? 'shield' : 'offense',
    dotColor: ctaIsShield ? 'amber' : 'emerald',
    statusBadge: ctaIsShield
      ? `防禦空倉・${ctaBilW.toFixed(0)}% BIL`
      : `趨勢進攻・曝險 ${ctaActiveW.toFixed(0)}%`,
    summaryLine: ctaIsShield
      ? (ctaRegime.regime_title || '商品動能廣度不足，資金轉入美元短債 BIL 生息').replace(/^🛡️\s*/, '')
      : `19 大原物料多空合約趨勢啟動，配置 ${ctaPicks.length} 口策略部位`,
    exposurePct: ctaIsShield ? 0 : ctaActiveW,
    cashPct: ctaBilW,
    picks: ctaPicks,
    emptyMessage: `0 口期貨部位 · ${ctaBilW.toFixed(0)}% BIL 美元短債生息防禦`,
    footerLeft: '19 大合約每日追蹤',
    nextRebalDate: '',
    nextRebalLabel: '',
    kpis: [
      { label: '22Y CAGR', value: ctaFlag.cagr_pct != null ? `${ctaFlag.cagr_pct}%` : '--' },
      { label: '月 MDD', value: ctaFlag.mdd_monthly_pct != null ? `${ctaFlag.mdd_monthly_pct}%` : '--' },
      { label: 'Sharpe', value: ctaFlag.sharpe != null ? `${ctaFlag.sharpe}` : '--' },
    ],
    raw: cta,
  };

  // 5. Oversold Sniper 4.1 (台股恐慌快打 4.1)
  const osnTriggers =
    osn?.radar?.strict_buy_triggers || osn?.radar?.triggers || [];
  const osnHoldings = Array.isArray(osn?.active_holdings) ? osn.active_holdings : [];
  const osnHasSignals = osnTriggers.length > 0;
  const osnPicks = osnTriggers.slice(0, 5).map((p) => ({
    ticker: p.ticker || p.stock_id || '',
    name: p.name || cleanTickerName(p.ticker || p.stock_id),
    weightPct: Number(Number(p.target_weight_pct ?? 33.3).toFixed(1)),
    action: '今晚 20:00 掛單',
  }));
  const osnSum = osn?.strategy_summary || {};

  const sOsn = {
    id: 'oversold_sniper',
    shortName: '恐慌快打 4.1',
    fullName: '台股恐慌快打 4.1',
    status: osnHasSignals ? 'offense' : 'idle',
    dotColor: osnHasSignals ? 'emerald' : 'slate',
    statusBadge: osnHasSignals
      ? `觸發買點・${osnTriggers.length} 檔訊號`
      : '今日休兵・0 訊號',
    summaryLine: osnHasSignals
      ? `偵測到 ${osnTriggers.length} 檔極端超賣標的，請於 20:00 預約 ROD 限價單`
      : `目前無符合極端超賣與 20MA 條件之個股（進行中跟單 ${osnHoldings.length} 檔）`,
    exposurePct: osnHasSignals ? Math.min(100, osnTriggers.length * 33.3) : 0,
    cashPct: osnHasSignals ? Math.max(0, 100 - osnTriggers.length * 33.3) : 100,
    picks: osnPicks,
    emptyMessage: '20:00 無需掛單 · 保留子彈等待恐慌買點',
    footerLeft: '每日 20:00 零盯盤',
    nextRebalDate: '',
    nextRebalLabel: '',
    kpis: [
      { label: '22Y 勝率', value: osnSum.win_rate != null ? `${osnSum.win_rate}%` : '--' },
      { label: 'CAGR', value: osnSum.yuanta_28_cagr != null ? `${osnSum.yuanta_28_cagr}%` : (osnSum.cagr != null ? `${osnSum.cagr}%` : '--') },
      { label: '總交易', value: osnSum.total_trades != null ? `${osnSum.total_trades} 筆` : '--' },
    ],
    raw: osn,
  };

  // 6. Tw Asymmetric Alpha (可轉債暴擊 CB/CBAS)
  const cbBoom = Array.isArray(cb?.cbas_boom_picks) ? cb.cbas_boom_picks : [];
  const cbHoldings = Array.isArray(cb?.active_holdings) ? cb.active_holdings : [];
  const cbKpi = cb?.summary_kpi || {};
  const cbTopPicks = cbBoom.slice(0, 4).map((p) => ({
    ticker: p.cb_code || p.stock_id || '',
    name: p.cb_name || p.stock_name || '',
    weightPct: p.cb_price != null ? Number(p.cb_price) : null,
    unit: '元',
    action: '好球帶',
  }));

  const sCb = {
    id: 'asymmetric_alpha',
    shortName: '可轉債暴擊',
    fullName: '可轉債暴擊 (CB/CBAS)',
    status: 'radar',
    dotColor: 'cyan',
    statusBadge: `好球帶雷達・${cbBoom.length} 檔候選`,
    summaryLine: '追蹤落難天使高勝率區間，28 天週期輪動與 3 槽位控管',
    exposurePct: Math.round((cbHoldings.length / 3) * 100),
    cashPct: Math.max(0, 100 - Math.round((cbHoldings.length / 3) * 100)),
    picks: cbTopPicks,
    emptyMessage: `進行中持倉 ${cbHoldings.length} / 3 槽位 · 候選雷達已更新`,
    footerLeft: `持倉 ${cbHoldings.length} / 3 槽位`,
    nextRebalDate: '',
    nextRebalLabel: '',
    kpis: [
      { label: 'CBAS CAGR', value: cbKpi.cbas_backtest_cagr_pct != null ? `${cbKpi.cbas_backtest_cagr_pct}%` : '--' },
      { label: '勝率', value: cbKpi.cbas_win_rate_pct != null ? `${cbKpi.cbas_win_rate_pct}%` : '--' },
      { label: '盈虧比', value: cbKpi.cbas_payoff_ratio != null ? `${cbKpi.cbas_payoff_ratio}x` : '--' },
    ],
    raw: cb,
  };

  const strategies = [sV19, sGs, sTw, sCta, sOsn, sCb];
  const byId = {};
  strategies.forEach((s) => {
    byId[s.id] = s;
  });

  const shieldCount = strategies.filter((s) => s.status === 'shield').length;
  const offenseCount = strategies.filter((s) => s.status === 'offense').length;

  const upcomingRebals = strategies
    .filter((s) => s.nextRebalDate)
    .map((s) => ({
      date: s.nextRebalDate,
      daysLeft: calcDaysLeft(s.nextRebalDate, latestDate),
      label: s.nextRebalLabel || s.shortName,
    }))
    .filter((r) => r.daysLeft !== null && r.daysLeft >= 0)
    .sort((a, b) => a.daysLeft - b.daysLeft);

  const nearestRebal = upcomingRebals[0] || {
    date: v19NextRebal || '--',
    daysLeft: calcDaysLeft(v19NextRebal, latestDate),
    label: '下次定期調倉',
  };

  return {
    latestDate,
    shieldCount,
    offenseCount,
    totalStrategies: strategies.length,
    nearestRebal,
    strategies,
    byId,
  };
}

export default function useQuantOverview() {
  const [bundle, setBundle] = useState({
    gs: defaultGlobalSovereignData,
    v19: defaultComplementaryV3Data,
    tw: defaultTaiwanCausalTitanData,
    cta: defaultCommodityCtaData,
    osn: defaultOversoldSniperData,
    cb: defaultTwAsymmetricAlphaData,
  });

  const refreshAll = useCallback(async () => {
    const results = await Promise.allSettled([
      apiGetGlobalSovereignDashboard(),
      apiGetComplementaryV3Dashboard(false),
      apiGetCausalTitanDashboard(false),
      apiGetCommodityCtaDashboard(false),
      apiGetOversoldSniperDashboard(),
      apiGetTwAsymmetricAlphaDashboard(),
    ]);

    setBundle((prev) => ({
      gs: results[0].status === 'fulfilled' && results[0].value ? results[0].value : prev.gs,
      v19: results[1].status === 'fulfilled' && results[1].value ? results[1].value : prev.v19,
      tw: results[2].status === 'fulfilled' && results[2].value ? results[2].value : prev.tw,
      cta: results[3].status === 'fulfilled' && results[3].value ? results[3].value : prev.cta,
      osn: results[4].status === 'fulfilled' && results[4].value ? results[4].value : prev.osn,
      cb: results[5].status === 'fulfilled' && results[5].value ? results[5].value : prev.cb,
    }));
  }, []);

  useEffect(() => {
    refreshAll();
    const onUpdated = () => refreshAll();
    window.addEventListener('lobster:data-updated', onUpdated);
    return () => window.removeEventListener('lobster:data-updated', onUpdated);
  }, [refreshAll]);

  const overview = useMemo(() => normalizeStrategies(bundle), [bundle]);

  return { ...overview, refreshAll };
}
