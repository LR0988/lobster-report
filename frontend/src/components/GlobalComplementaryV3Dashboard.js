import React, { useState, useEffect, useMemo, useRef } from 'react';
import defaultData from '../data/defaultComplementaryV3Data.json';
import twStockNamesMap from '../data/tw_stock_names_map.json';
import {
  getCurrentUser,
  apiGetComplementaryV3Dashboard,
  apiGetComplementaryV3Portfolio,
  apiSaveComplementaryV3Portfolio,
} from '../api';
import { StockChartButton } from './StockChart';
import ActionSummaryBanner from './quant/ActionSummaryBanner';
import CollapsibleResearchDrawer from './quant/CollapsibleResearchDrawer';

const STORAGE_PREFIX = 'comp_v3_state_v1';

const getStorageKeys = (username) => ({
  tx: `${STORAGE_PREFIX}_tx_${username}`,
  fx: `${STORAGE_PREFIX}_fx_${username}`,
  dismissed: `${STORAGE_PREFIX}_dismissed_${username}`,
  prefs: `${STORAGE_PREFIX}_prefs_${username}`,
});

const TEMPLATE_INIT_TX = {
  id: 'tx_v3_init_cash',
  date: '2026-01-02',
  action: '投入現金',
  ticker: '-',
  name: 'V24_SeqCat 4-Pod 雙月錯開初始本金',
  currency: 'TWD',
  shares: 0,
  price: 0,
  tax_fee: 0,
  cash_flow_twd: 1000000,
  realized_pnl_twd: null,
  realized_return_pct: null,
  note: '全球泰坦互補戰艦 V24_SeqCat 4-Pod 雙月錯開冠軍版初始入金 NT$ 1,000,000（可在上方隨時存入或調整本金）',
};

const fmtNum = (n, d = 2) => {
  if (n === null || n === undefined || Number.isNaN(Number(n))) return '--';
  return Number(n).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d });
};

const fmtTwd = (n) => {
  if (n === null || n === undefined || Number.isNaN(Number(n))) return 'NT$ --';
  const v = Math.round(Number(n));
  return `${v < 0 ? '-' : ''}NT$ ${Math.abs(v).toLocaleString('en-US')}`;
};

const fmtPct = (v, showPlus = true) => {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return '--';
  const num = Number(v);
  return `${showPlus && num > 0 ? '+' : ''}${num.toFixed(2)}%`;
};

const resolveDisplayName = (ticker, rawName) => {
  if (rawName && rawName !== ticker) return rawName;
  const clean = String(ticker || '').trim();
  const base = clean.split('.')[0];
  if (twStockNamesMap && twStockNamesMap[base]) {
    return `${twStockNamesMap[base]} (${clean})`;
  }
  return clean;
};

const calcFee = (ticker, action, shares, price) => {
  const isTw = String(ticker || '').endsWith('.TW');
  const gross = Number(shares) * Number(price);
  if (!Number.isFinite(gross) || gross <= 0) return 0;
  if (isTw) {
    const comm = Math.max(20, gross * 0.001425 * 0.28);
    const tax = action === '賣出' || action === '減持' ? gross * 0.003 : 0;
    return Math.round(comm + tax);
  }
  return Math.round(gross * 0.0005 * 100) / 100;
};

const daysBetween = (d1, d2) => {
  try {
    const t1 = new Date(d1).getTime();
    const t2 = new Date(d2).getTime();
    if (!Number.isFinite(t1) || !Number.isFinite(t2)) return null;
    return Math.max(0, Math.round((t2 - t1) / 86400000));
  } catch {
    return null;
  }
};

const POD_ORDER = ['A1', 'A2', 'B1', 'B2'];
const POD_META = {
  A1: { code: 'A1', label: 'A1 單月1號', short: 'A1', badge: '🅰️ A1 單月1號', schedule: '單數月 1 號', color: '#38BDF8', bg: 'rgba(56, 189, 248, 0.14)', border: 'rgba(56, 189, 248, 0.45)' },
  A2: { code: 'A2', label: 'A2 雙月1號', short: 'A2', badge: '🅰️ A2 雙月1號', schedule: '雙數月 1 號', color: '#0EA5E9', bg: 'rgba(14, 165, 233, 0.14)', border: 'rgba(14, 165, 233, 0.45)' },
  B1: { code: 'B1', label: 'B1 單月22號', short: 'B1', badge: '🅱️ B1 單月22號', schedule: '單數月 22 號', color: '#C084FC', bg: 'rgba(192, 132, 252, 0.14)', border: 'rgba(192, 132, 252, 0.45)' },
  B2: { code: 'B2', label: 'B2 雙月22號', short: 'B2', badge: '🅱️ B2 雙月22號', schedule: '雙數月 22 號', color: '#A855F7', bg: 'rgba(168, 85, 247, 0.14)', border: 'rgba(168, 85, 247, 0.45)' },
  LEGACY: { code: 'LEGACY', label: 'V19 舊倉', short: '舊倉', badge: '📦 V19 舊倉', schedule: '過渡出場清單', color: '#F59E0B', bg: 'rgba(245, 158, 11, 0.15)', border: 'rgba(245, 158, 11, 0.48)' },
  SHIELD: { code: 'SHIELD', label: 'BIL 護盾', short: 'BIL', badge: '🛡️ BIL 護盾', schedule: '避險短債', color: '#FBBF24', bg: 'rgba(251, 191, 36, 0.14)', border: 'rgba(251, 191, 36, 0.45)' },
  AUTO: { code: 'AUTO', label: '待歸屬', short: '自動', badge: '⚪ 待歸屬', schedule: '未標記歷史紀錄', color: '#94A3B8', bg: 'rgba(148, 163, 184, 0.14)', border: 'rgba(148, 163, 184, 0.38)' },
};

const inferTxPod = (tx) => {
  const explicit = String(tx?.pod || '').trim().toUpperCase();
  if (['A1', 'A2', 'B1', 'B2', 'LEGACY', 'SHIELD'].includes(explicit)) return explicit;
  const tk = String(tx?.ticker || '').trim().toUpperCase();
  const note = String(tx?.note || '');
  if (tk === 'BIL' || note.includes('BIL')) return 'SHIELD';
  if (/\bA1\b/.test(note) || note.includes('A1')) return 'A1';
  if (/\bA2\b/.test(note) || note.includes('A2')) return 'A2';
  if (/\bB1\b/.test(note) || note.includes('B1')) return 'B1';
  if (/\bB2\b/.test(note) || note.includes('B2')) return 'B2';
  if (note.includes('舊倉') || note.includes('V19') || note.includes('V16')) return 'LEGACY';
  return 'AUTO';
};

const quantizeTargetShares = (rawShares, isUsd, usStep, twStep) => {
  if (!Number.isFinite(rawShares) || rawShares <= 0) return 0;
  if (isUsd) {
    return Number(usStep) === 0.01 ? Math.floor(rawShares * 100) / 100 : Math.floor(rawShares);
  }
  const step = Math.max(1, Number(twStep) || 1);
  return Math.floor(rawShares / step) * step;
};

const quantizeDiffShares = (absDiff, isUsd, usStep, twStep) => {
  if (!Number.isFinite(absDiff) || absDiff <= 0) return 0;
  if (isUsd) {
    return Number(usStep) === 0.01 ? Math.round(absDiff * 100) / 100 : Math.round(absDiff);
  }
  const step = Math.max(1, Number(twStep) || 1);
  return Math.round(absDiff / step) * step;
};

const roundSharesClean = (val, isUsd, usStep) => {
  if (!Number.isFinite(val)) return 0;
  return isUsd && Number(usStep) === 0.01 ? Math.round(val * 100) / 100 : Math.round(val);
};

export default function GlobalComplementaryV3Dashboard({ onTriggerScraper, isScraperRunning }) {
  const currentUser = getCurrentUser();
  const username = currentUser?.username || 'hotpotlu';
  const keys = useMemo(() => getStorageKeys(username), [username]);

  const [data, setData] = useState(defaultData);
  const [loading, setLoading] = useState(false);
  const [sourceBadge, setSourceBadge] = useState('snapshot');
  const [feedbackMsg, setFeedbackMsg] = useState('');

  // Navigation & View States
  const [engineLens, setEngineLens] = useState('v3_core'); // 'v3_core' | 'v3_champ' | 'v7_cochamp' | 'barbell_50'
  const [picksTab, setPicksTab] = useState('pods4'); // 'pods4' | 'ab_split' | 'merged' | 'watchlist'
  const [prosecutorTab, setProsecutorTab] = useState('v24_10g'); // 'v24_10g' | 'grid27' | 'gate0' | 'loop1' | 'phase' | 'harsh_jk' | 'tier2'
  const [followPodFilter, setFollowPodFilter] = useState('ALL_4'); // 'ALL_4' | 'NEXT_POD' | 'A1' | 'A2' | 'B1' | 'B2' | 'NETTED'
  const [holdingsPodFilter, setHoldingsPodFilter] = useState('ALL'); // 'ALL' | 'A1' | 'A2' | 'B1' | 'B2' | 'LEGACY'

  // Equity Chart States
  const [chartWindow, setChartWindow] = useState('2010'); // '2010' | '2005' | '5y' | '2022' | '2020' | '2008'
  const [chartLogScale, setChartLogScale] = useState(true);
  const [chartShowTitan, setChartShowTitan] = useState(false);
  const [chartHoverIdx, setChartHoverIdx] = useState(null);
  const svgRef = useRef(null);
  const fileInputRef = useRef(null);
  const ledgerSectionRef = useRef(null);
  const [heroTrancheTab, setHeroTrancheTab] = useState('merged'); // 'merged' | 'A1' | 'A2' | 'B1' | 'B2'

  // History Explorer States
  const [histYearFilter, setHistYearFilter] = useState('ALL');
  const [histTrancheFilter, setHistTrancheFilter] = useState('ALL'); // 'ALL' | 'A' | 'B'
  const [histSearch, setHistSearch] = useState('');
  const [expandedYears, setExpandedYears] = useState({ 2026: true });

  // Follow-Trade Ledger State (Single Source of Truth: txHistory)
  const [usdFx, setUsdFx] = useState(() => {
    try {
      const v = parseFloat(localStorage.getItem(keys.fx));
      if (Number.isFinite(v) && v > 20) return v;
    } catch {}
    return Number(defaultData?.latest_usdtwd) || 32.931;
  });
  const [txHistory, setTxHistory] = useState(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(keys.tx) || 'null');
      if (Array.isArray(saved) && saved.length > 0) return saved;
    } catch {}
    return [TEMPLATE_INIT_TX];
  });
  const [dismissedSuggestions, setDismissedSuggestions] = useState(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(keys.dismissed) || '[]');
      return Array.isArray(saved) ? saved : [];
    } catch {
      return [];
    }
  });
  const [rebalMode, setRebalMode] = useState('shielded'); // 'shielded' (V16 含盾實戰) | 'unshielded' (V16 純股100%)
  const [bilReserveMode, setBilReserveMode] = useState('twd_cash'); // 'twd_cash' (純現金 0% 基準) | 'split_currency' | 'bil_all'
  const [customEdits, setCustomEdits] = useState({});
  const [driftTolerancePct, setDriftTolerancePct] = useState(() => {
    try {
      const p = JSON.parse(localStorage.getItem(keys.prefs) || '{}');
      const v = Number(p.driftTolerancePct);
      if ([0, 3, 5, 10].includes(v)) return v;
    } catch {}
    return 3;
  });
  const [usLotStep, setUsLotStep] = useState(() => {
    try {
      const p = JSON.parse(localStorage.getItem(keys.prefs) || '{}');
      const v = Number(p.usLotStep);
      if ([1, 0.01].includes(v)) return v;
    } catch {}
    return 1;
  });
  const [twLotStep, setTwLotStep] = useState(() => {
    try {
      const p = JSON.parse(localStorage.getItem(keys.prefs) || '{}');
      const v = Number(p.twLotStep);
      if ([1, 10, 100, 1000].includes(v)) return v;
    } catch {}
    return 1;
  });
  const [nettedMarketFilter, setNettedMarketFilter] = useState('ALL'); // 'ALL' | 'US' | 'TW'
  const [wizardOpen, setWizardOpen] = useState(true);
  const [wizardPodCode, setWizardPodCode] = useState('');
  const [wizardSelectedKeys, setWizardSelectedKeys] = useState({});
  const [nettedSelectedKeys, setNettedSelectedKeys] = useState({});
  const [reconcileModal, setReconcileModal] = useState({
    open: false,
    date: '',
    rows: [],
    newTicker: '',
    newShares: '',
    newPrice: '',
    newCurrency: 'USD',
  });
  const [cashModalOpen, setCashModalOpen] = useState(false);
  const [cashAction, setCashAction] = useState('deposit');
  const [cashAmountInput, setCashAmountInput] = useState('');
  const [exitModal, setExitModal] = useState({
    open: false,
    pos: null,
    pod: '',
    shares: '',
    price: '',
    fx_rate: '',
    date: '',
    tax_fee: '0',
    reason: '手動平倉獲利了結',
  });
  const [editTxModal, setEditTxModal] = useState({
    open: false,
    isNew: false,
    id: '',
    pod: 'A1',
    date: '',
    action: '買入',
    ticker: '',
    name: '',
    currency: 'USD',
    shares: '',
    price: '',
    fx_rate: '',
    tax_fee: '0',
    cash_flow_twd: '',
    realized_pnl_twd: '',
    realized_return_pct: '',
    note: '',
  });
  const [hydratedCloud, setHydratedCloud] = useState(false);

  const triggerNotice = (msg) => {
    setFeedbackMsg(msg);
    setTimeout(() => setFeedbackMsg(''), 4500);
  };

  useEffect(() => {
    try {
      localStorage.setItem(keys.tx, JSON.stringify(txHistory));
      localStorage.setItem(keys.fx, String(usdFx));
      localStorage.setItem(keys.dismissed, JSON.stringify(dismissedSuggestions));
    } catch {}
    if (hydratedCloud) {
      apiSaveComplementaryV3Portfolio({
        username,
        usd_fx: usdFx,
        tx_history: txHistory,
        dismissed_suggestions: dismissedSuggestions,
      });
    }
  }, [txHistory, usdFx, dismissedSuggestions, keys, username, hydratedCloud]);

  useEffect(() => {
    try {
      localStorage.setItem(
        keys.prefs,
        JSON.stringify({ driftTolerancePct, usLotStep, twLotStep })
      );
    } catch {}
  }, [driftTolerancePct, usLotStep, twLotStep, keys]);

  const loadDashboard = async (forceRefresh = false) => {
    setLoading(true);
    try {
      const [dash, port] = await Promise.all([
        apiGetComplementaryV3Dashboard(forceRefresh),
        forceRefresh ? Promise.resolve(null) : apiGetComplementaryV3Portfolio(username),
      ]);
      if (dash && dash.status === 'ok') {
        setData(dash);
        setSourceBadge(dash._source || 'local_api');
      } else {
        setSourceBadge('snapshot');
      }
      if (port && port.status === 'ok' && Array.isArray(port.tx_history) && port.tx_history.length > 0) {
        setTxHistory(port.tx_history);
        if (port.usd_fx) setUsdFx(Number(port.usd_fx));
        if (Array.isArray(port.dismissed_suggestions)) setDismissedSuggestions(port.dismissed_suggestions);
      }
    } finally {
      setHydratedCloud(true);
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDashboard(false);
    const onUpdated = () => { loadDashboard(false); };
    window.addEventListener('lobster:data-updated', onUpdated);
    return () => window.removeEventListener('lobster:data-updated', onUpdated);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // Derive Cash, Positions & Realized Stats 100% from txHistory (Single Source of Truth)
  const { idleCash, userPositions } = useMemo(() => {
    let cash = 0;
    const posMap = {};
    const ordered = [...txHistory].reverse();
    for (const tx of ordered) {
      cash += Number(tx.cash_flow_twd || 0);
      const act = tx.action;
      if (['投入現金', '初始入金', '入金', '調整資金', '存入', '提出', '出金'].includes(act)) continue;
      const tk = String(tx.ticker || '').trim();
      if (!tk || tk === '-') continue;
      const sh = Number(tx.shares || 0);
      const px = Number(tx.price || 0);
      const cur = tx.currency || (tk.endsWith('.TW') || tk.endsWith('.TWO') ? 'TWD' : 'USD');
      const fee = Number(tx.tax_fee || 0);
      if (act === '買入' || act === '買進' || act === '加碼') {
        const isUsd = cur === 'USD';
        const grossCur = sh * px + fee;
        const inferredFx =
          !isUsd
            ? 1.0
            : Number(tx.fx_rate) > 15
              ? Number(tx.fx_rate)
              : Math.abs(Number(tx.cash_flow_twd || 0)) > 0 && grossCur > 0
                ? Math.abs(Number(tx.cash_flow_twd)) / grossCur
                : usdFx;
        if (!posMap[tk]) {
          posMap[tk] = {
            ticker: tk,
            name: tx.name || tk,
            market: tk.endsWith('.TW') || tk.endsWith('.TWO') ? 'TW' : 'US',
            currency: cur,
            shares: 0,
            rawCostCur: 0,
            entryFeeCur: 0,
            costTwdHist: 0,
            firstDate: tx.date,
            lastNote: tx.note || '',
            latestBuyTxId: tx.id,
            podLots: { A1: 0, A2: 0, B1: 0, B2: 0, LEGACY: 0, SHIELD: 0, AUTO: 0 },
          };
        }
        const txPod = inferTxPod(tx);
        posMap[tk].podLots[txPod] = (posMap[tk].podLots[txPod] || 0) + sh;
        posMap[tk].shares += sh;
        posMap[tk].rawCostCur += sh * px;
        posMap[tk].entryFeeCur += fee;
        posMap[tk].costTwdHist += grossCur * inferredFx;
        if (tx.date && (!posMap[tk].firstDate || tx.date < posMap[tk].firstDate)) {
          posMap[tk].firstDate = tx.date;
        }
        if (tx.note) posMap[tk].lastNote = tx.note;
        posMap[tk].latestBuyTxId = tx.id;
      } else if (act === '減持' || act === '賣出') {
        if (posMap[tk] && posMap[tk].shares > 0) {
          const sellSh = Math.min(sh, posMap[tk].shares);
          const ratio = sellSh / posMap[tk].shares;
          posMap[tk].rawCostCur *= (1 - ratio);
          posMap[tk].entryFeeCur *= (1 - ratio);
          posMap[tk].costTwdHist *= (1 - ratio);
          posMap[tk].shares -= sellSh;
          // Deduct from matching pod lot first, then spill across LEGACY -> AUTO -> A1/A2/B1/B2
          let rem = sellSh;
          const prefPod = inferTxPod(tx);
          const deductOrder = [prefPod, ...['LEGACY', 'AUTO', 'A1', 'A2', 'B1', 'B2', 'SHIELD'].filter((k) => k !== prefPod)];
          for (const pk of deductOrder) {
            if (rem <= 1e-6) break;
            const avail = posMap[tk].podLots[pk] || 0;
            if (avail > 0) {
              const take = Math.min(rem, avail);
              posMap[tk].podLots[pk] = avail - take;
              rem -= take;
            }
          }
          if (posMap[tk].shares <= 1e-6) {
            delete posMap[tk];
          }
        }
      }
    }

    const liveMap = data?.live_prices || {};
    const subPodList = data?.official_active_tranches?.sub_tranches || [];
    const officialPodMapByTk = {};
    subPodList.forEach((pod) => {
      const pc = pod.pod_code;
      (pod.picks || []).forEach((pk, idx) => {
        if (!officialPodMapByTk[pk.ticker]) officialPodMapByTk[pk.ticker] = {};
        officialPodMapByTk[pk.ticker][pc] = pk.rank || idx + 1;
      });
    });
    const allOfficialPicks = [
      ...subPodList.flatMap((pod) => pod.picks || []),
      ...(data?.merged_active_holdings || []),
      ...(data?.official_active_tranches?.tranche_a?.picks || []),
      ...(data?.official_active_tranches?.tranche_b?.picks || []),
    ];
    const posList = Object.values(posMap).map((p) => {
      const lt = liveMap[p.ticker];
      const matchPick = allOfficialPicks.find((pk) => pk.ticker === p.ticker);
      const avgEntry = p.shares > 0 ? p.rawCostCur / p.shares : 0;
      const livePx = lt
        ? Number(lt.price)
        : Number(matchPick?.current_price || matchPick?.entry_price || avgEntry);
      const isUsd = p.currency === 'USD';
      const fx = isUsd ? usdFx : 1;
      const mvTwd = p.shares * livePx * fx;
      const totalCurCost = p.rawCostCur + p.entryFeeCur;
      const entryFx = isUsd && totalCurCost > 0 ? p.costTwdHist / totalCurCost : 1.0;
      const costTwd = p.costTwdHist > 0 ? p.costTwdHist : totalCurCost * fx;
      const unPnlTwd = mvTwd - costTwd;
      const pricePnlTwd = isUsd ? ((livePx - avgEntry) * p.shares - p.entryFeeCur) * entryFx : unPnlTwd;
      const fxPnlTwd = isUsd ? p.shares * livePx * (usdFx - entryFx) : 0;
      const retPct = costTwd > 0 ? (unPnlTwd / costTwd) * 100 : 0;
      const stockRetPct = avgEntry > 0 ? ((livePx - avgEntry) / avgEntry) * 100 : 0;
      const officialPodRanks = officialPodMapByTk[p.ticker] || {};
      const officialPodCodes = POD_ORDER.filter((pc) => officialPodRanks[pc] !== undefined);
      const isOfficialV24 = officialPodCodes.length > 0;
      const isLegacyHold = !isOfficialV24 && p.ticker !== 'BIL';
      const explicitPods = ['A1', 'A2', 'B1', 'B2', 'LEGACY', 'SHIELD'].filter((k) => (p.podLots[k] || 0) > 1e-4);
      const primaryPod =
        p.ticker === 'BIL'
          ? 'SHIELD'
          : explicitPods.length > 0
            ? explicitPods[0]
            : isLegacyHold
              ? 'LEGACY'
              : officialPodCodes[0] || 'AUTO';
      return {
        ...p,
        name: resolveDisplayName(p.ticker, matchPick?.name || lt?.name || p.name),
        entry_date: p.firstDate,
        entry_price: avgEntry,
        entry_fee: p.entryFeeCur,
        entry_fx: entryFx,
        current_price: livePx,
        price_date: lt?.date || matchPick?.price_date || data?.latest_data_date,
        market_value_twd: mvTwd,
        cost_twd: costTwd,
        unrealized_pnl_twd: unPnlTwd,
        price_pnl_twd: pricePnlTwd,
        fx_pnl_twd: fxPnlTwd,
        unrealized_ret_pct: retPct,
        stock_ret_pct: stockRetPct,
        officialPodRanks,
        officialPodCodes,
        isOfficialV24,
        isLegacyHold,
        explicitPods,
        primaryPod,
      };
    });
    return { idleCash: cash, userPositions: posList };
  }, [txHistory, data, usdFx]);

  const totalMarketValueTwd = useMemo(
    () => userPositions.reduce((s, p) => s + Number(p.market_value_twd || 0), 0),
    [userPositions]
  );
  const totalNetAssetsTwd = idleCash + totalMarketValueTwd;
  const totalInvestedPrincipal = useMemo(
    () =>
      txHistory
        .filter((t) => ['投入現金', '初始入金', '入金', '調整資金', '存入', '提出', '出金'].includes(t.action))
        .reduce((s, t) => s + Number(t.cash_flow_twd || 0), 0),
    [txHistory]
  );
  const totalNetProfitTwd = totalNetAssetsTwd - totalInvestedPrincipal;
  const totalNetProfitPct = totalInvestedPrincipal > 0 ? (totalNetProfitTwd / totalInvestedPrincipal) * 100 : 0;
  const userExposurePct = totalNetAssetsTwd > 0 ? (totalMarketValueTwd / totalNetAssetsTwd) * 100 : 0;

  const { totalRealizedPnlTwd, totalTaxesPaidTwd, winRate } = useMemo(() => {
    let realPnl = 0;
    let taxes = 0;
    let closedCount = 0;
    let winCount = 0;
    txHistory.forEach((tx) => {
      const fx = tx.currency === 'USD' ? usdFx : 1;
      taxes += (Number(tx.tax_fee) || 0) * fx;
      if (tx.realized_pnl_twd !== null && tx.realized_pnl_twd !== undefined) {
        realPnl += Number(tx.realized_pnl_twd);
        closedCount += 1;
        if (Number(tx.realized_pnl_twd) > 0) winCount += 1;
      }
    });
    return {
      totalRealizedPnlTwd: realPnl,
      totalTaxesPaidTwd: taxes,
      winRate: closedCount > 0 ? (winCount / closedCount) * 100 : 0,
    };
  }, [txHistory, usdFx]);

  // V24 4-Pod Bi-Monthly (`H=2M`, TitanSync 01+22) Holdings & DualEnv Shield Status
  const tranches = data?.official_active_tranches || {};
  const trancheA = tranches.tranche_a || tranches.sync_01 || {};
  const trancheB = tranches.tranche_b || tranches.sync_22 || {};
  const subPods = Array.isArray(tranches.sub_tranches) ? tranches.sub_tranches : [];
  const mergedHoldings = data?.merged_active_holdings || [];
  const n6Holdings = data?.cochamp_active_holdings || [];
  const activeSummary = data?.active_portfolio_summary || {};
  const shieldStatus = activeSummary?.shield_status || {};

  const nextRebalCountdown = useMemo(() => {
    const todayStr = data?.latest_tw_date || data?.latest_us_date || data?.latest_data_date || '2026-11-27';
    const nxt = activeSummary?.next_rebal_date || trancheA?.next_rebal_date || '2026-12-01';
    const dLeft = daysBetween(todayStr, nxt) ?? 4;
    return {
      rebalDate: activeSummary?.rebal_date || `${trancheA?.rebal_date || '-'} / ${trancheB?.rebal_date || '-'}`,
      entryDate: activeSummary?.entry_date || `${trancheA?.entry_date || '-'} / ${trancheB?.entry_date || '-'}`,
      trancheLabel: activeSummary?.next_rebal_label || '雙梯調倉',
      nextA: activeSummary?.next_rebal_a || trancheA?.next_rebal_date || '2026-12-01',
      nextB: activeSummary?.next_rebal_b || trancheB?.next_rebal_date || '2026-12-22',
      next: nxt,
      days: dLeft,
    };
  }, [trancheA, trancheB, activeSummary, data]);

  const effectiveRebalMode = rebalMode === 'unshielded' || rebalMode === 'sync22_n6' ? 'unshielded' : 'shielded';

  // True 4-Pod (`A1 / A2 / B1 / B2`) + Cross-Pod Netted Sheet + Legacy V19 Migration Engine
  const separatedTrancheSuggestions = useMemo(() => {
    const baseCapitalTwd = totalNetAssetsTwd > 0 ? totalNetAssetsTwd : 1000000;
    const isShielded = effectiveRebalMode === 'shielded';

    const podList = (subPods.length > 0 ? subPods : []).slice().sort(
      (a, b) => POD_ORDER.indexOf(a.pod_code) - POD_ORDER.indexOf(b.pod_code)
    );
    const nearestDate = podList.reduce((mn, p) => (!mn || (p.next_rebal_date && p.next_rebal_date < mn) ? p.next_rebal_date : mn), null);
    const nearestPodCode = podList.find((p) => p.next_rebal_date === nearestDate)?.pod_code || 'A1';

    const expAPct = isShielded
      ? Number(trancheA?.exposure_pct ?? 50)
      : Number(trancheA?.unshielded_exposure_pct ?? trancheA?.capital_share_pct ?? 50);
    const expBPct = isShielded
      ? Number(trancheB?.exposure_pct ?? 50)
      : Number(trancheB?.unshielded_exposure_pct ?? trancheB?.capital_share_pct ?? 50);
    const bilReservePct = isShielded
      ? Number(shieldStatus?.cash_bil_pct ?? Math.max(0, 100 - expAPct - expBPct))
      : 0;
    const budgetTwdA = baseCapitalTwd * (expAPct / 100.0);
    const budgetTwdB = baseCapitalTwd * (expBPct / 100.0);
    const bilReserveTwd = baseCapitalTwd * (bilReservePct / 100.0);

    // 1. Target shares per Pod & Cross-Pod ticker registry
    const targetByPod = {};
    const podExpByCode = {};
    const podBudgetByCode = {};
    const totalTargetByTk = {};
    const sharedPodsByTk = {};
    const metaPickByTk = {};

    podList.forEach((pod) => {
      const pc = pod.pod_code;
      const pExpPct = isShielded
        ? Number(pod.exposure_pct ?? 25)
        : Number(pod.unshielded_exposure_pct ?? pod.capital_share_pct ?? 25);
      const pBudget = baseCapitalTwd * (pExpPct / 100.0);
      podExpByCode[pc] = pExpPct;
      podBudgetByCode[pc] = pBudget;
      targetByPod[pc] = {};

      (pod.picks || []).forEach((pk) => {
        const tk = pk.ticker;
        const isUsd = pk.market === 'US';
        const fx = isUsd ? usdFx : 1.0;
        const px = Number(pk.current_price || data?.live_prices?.[tk]?.price || pk.entry_price || 1);
        const wPct = Number(pk.tranche_weight_pct || 20);
        const tgtTwd = pBudget * (wPct / 100.0);
        const tgtSh = px > 0 ? quantizeTargetShares((tgtTwd / fx) / px, isUsd, usLotStep, twLotStep) : 0;
        targetByPod[pc][tk] = tgtSh;
        totalTargetByTk[tk] = roundSharesClean((totalTargetByTk[tk] || 0) + tgtSh, isUsd, usLotStep);
        if (!sharedPodsByTk[tk]) sharedPodsByTk[tk] = [];
        if (!sharedPodsByTk[tk].includes(pc)) sharedPodsByTk[tk].push(pc);
        if (!metaPickByTk[tk]) metaPickByTk[tk] = pk;
      });
    });

    // 2. Allocate userPositions across 4 Pods (Zero double-counting) & isolate Legacy V19 holdings
    const heldByPod = { A1: {}, A2: {}, B1: {}, B2: {} };
    const totalHeldByTk = {};
    const legacyExitSuggestions = [];

    userPositions.forEach((pos) => {
      const tk = pos.ticker;
      if (tk === 'BIL') return;
      const totalSh = Number(pos.shares) || 0;
      totalHeldByTk[tk] = totalSh;
      const matchingPods = sharedPodsByTk[tk] || [];

      if (matchingPods.length === 0) {
        // Pure Legacy V19 / off-roster holding
        const isUsd = pos.currency === 'USD';
        const fx = isUsd ? usdFx : 1.0;
        const curPrice = Number(pos.current_price || pos.entry_price || 1);
        const suggKey = `legacy_exit_${tk}`;
        const noteStr = String(pos.lastNote || '');
        const entryDay = pos.entry_date ? parseInt(String(pos.entry_date).split('-')[2], 10) : 1;
        const oldTrancheHint =
          pos.primaryPod && ['A1', 'A2', 'B1', 'B2'].includes(pos.primaryPod)
            ? `${pos.primaryPod} (上期退選)`
            : noteStr.includes('B隊') || noteStr.includes('22號') || entryDay >= 18
              ? 'V19 B梯 (22號舊倉)'
              : 'V19 A梯 (1號舊倉)';
        legacyExitSuggestions.push({
          key: suggKey,
          teamId: 'LEGACY',
          podCode: 'LEGACY',
          rank: 99,
          action: '賣出',
          actionColor: '#EF4444',
          ticker: tk,
          name: pos.name,
          sector: oldTrancheHint,
          market: isUsd ? '美股' : '台股',
          currency: pos.currency,
          trancheWeightPct: 0,
          totalWeightPct: 0,
          targetTwd: 0,
          targetOrig: 0,
          currentShares: totalSh,
          targetShares: 0,
          recShares: totalSh,
          recAmountOrig: totalSh * curPrice,
          recAmountTwd: totalSh * curPrice * fx,
          defaultPrice: curPrice,
          officialEntryPrice: pos.entry_price,
          officialEntryDate: pos.entry_date || '',
          defaultTaxFee: calcFee(tk, '賣出', totalSh, curPrice),
          role: oldTrancheHint,
          heldPos: pos,
          unrealizedPnlTwd: pos.unrealized_pnl_twd,
          unrealizedRetPct: pos.unrealized_ret_pct,
          isBalanced: false,
          isExecuted: dismissedSuggestions.includes(suggKey),
        });
        return;
      }

      // Step A: explicit Pod lots
      POD_ORDER.forEach((pc) => {
        const expSh = Number(pos.podLots?.[pc] || 0);
        if (expSh > 1e-4) {
          heldByPod[pc][tk] = (heldByPod[pc][tk] || 0) + expSh;
        }
      });

      // Step B: untagged AUTO lots distributed across matching Pods preferring Day hint
      let autoRem = Number(pos.podLots?.AUTO || 0);
      if (autoRem > 1e-4) {
        const noteStr = String(pos.lastNote || '');
        const entryDay = pos.entry_date ? parseInt(String(pos.entry_date).split('-')[2], 10) : 1;
        const preferB = noteStr.includes('B隊') || noteStr.includes('22號') || entryDay >= 18;
        const orderedTargets = [...matchingPods].sort((a, b) => {
          const aB = a.startsWith('B');
          const bB = b.startsWith('B');
          if (aB !== bB) return preferB ? (aB ? -1 : 1) : (aB ? 1 : -1);
          return POD_ORDER.indexOf(a) - POD_ORDER.indexOf(b);
        });
        for (const pc of orderedTargets) {
          if (autoRem <= 1e-4) break;
          const gap = Math.max(0, (targetByPod[pc]?.[tk] || 0) - (heldByPod[pc][tk] || 0));
          if (gap > 0) {
            const take = Math.min(autoRem, gap);
            heldByPod[pc][tk] = (heldByPod[pc][tk] || 0) + take;
            autoRem -= take;
          }
        }
        if (autoRem > 1e-4) {
          const fb = orderedTargets[0];
          heldByPod[fb][tk] = (heldByPod[fb][tk] || 0) + autoRem;
        }
      }

      // Step C: if user explicitly tagged shares of a V24 stock as LEGACY, surface them in Legacy Exit card
      const legSh = Number(pos.podLots?.LEGACY || 0);
      if (legSh > 1e-4) {
        const isUsd = pos.currency === 'USD';
        const fx = isUsd ? usdFx : 1.0;
        const curPrice = Number(pos.current_price || pos.entry_price || 1);
        const suggKey = `legacy_tag_${tk}`;
        legacyExitSuggestions.push({
          key: suggKey,
          teamId: 'LEGACY',
          podCode: 'LEGACY',
          rank: 98,
          action: '賣出',
          actionColor: '#F59E0B',
          ticker: tk,
          name: pos.name,
          sector: '手動標記舊倉 (V24 也有持有)',
          market: isUsd ? '美股' : '台股',
          currency: pos.currency,
          trancheWeightPct: 0,
          totalWeightPct: 0,
          targetTwd: 0,
          targetOrig: 0,
          currentShares: legSh,
          targetShares: 0,
          recShares: legSh,
          recAmountOrig: legSh * curPrice,
          recAmountTwd: legSh * curPrice * fx,
          defaultPrice: curPrice,
          officialEntryPrice: pos.entry_price,
          officialEntryDate: pos.entry_date || '',
          defaultTaxFee: calcFee(tk, '賣出', legSh, curPrice),
          role: '📦 標記為舊倉份額（可與 V24 合併抵銷）',
          heldPos: pos,
          unrealizedPnlTwd: pos.unrealized_pnl_twd * (legSh / Math.max(totalSh, 1e-6)),
          unrealizedRetPct: pos.unrealized_ret_pct,
          isBalanced: false,
          isExecuted: dismissedSuggestions.includes(suggKey),
        });
      }
    });

    // 3. Build 4 independent Pod suggestion cards
    const podCards = podList.map((pod) => {
      const pc = pod.pod_code;
      const meta = POD_META[pc] || POD_META.A1;
      const pExpPct = podExpByCode[pc] || 25;
      const pBudget = podBudgetByCode[pc] || baseCapitalTwd * 0.25;
      const isNextPod = pod.next_rebal_date === nearestDate;

      const rows = (pod.picks || []).map((p, idx) => {
        const tk = p.ticker;
        const rank = p.rank || idx + 1;
        const isUsd = p.market === 'US';
        const currency = isUsd ? 'USD' : 'TWD';
        const fx = isUsd ? usdFx : 1.0;
        const price = Number(p.current_price || data?.live_prices?.[tk]?.price || p.entry_price || 1);
        const trancheWeightPct = Number(p.tranche_weight_pct || 20);
        const totalWeightPct = Number((pExpPct * (trancheWeightPct / 100.0)).toFixed(2));
        const targetTwd = pBudget * (trancheWeightPct / 100.0);
        const targetOrig = targetTwd / fx;
        const targetShares = targetByPod[pc][tk] || 0;
        const curShares = Math.round((heldByPod[pc]?.[tk] || 0) * 100) / 100;
        const diffShares = targetShares - curShares;
        const diffValTwd = Math.abs(diffShares) * price * fx;
        const suggKey = `pod_${effectiveRebalMode}_${pc}_${tk}`;
        const isExecuted = dismissedSuggestions.includes(suggKey);
        const heldPos = userPositions.find((up) => up.ticker === tk);
        const sharedPods = sharedPodsByTk[tk] || [pc];

        let action = '續抱';
        let actionColor = '#10B981';
        let recShares = 0;
        let isBalanced = true;
        let isDriftSuppressed = false;
        const driftThresholdTwd =
          driftTolerancePct <= 0
            ? 0
            : Math.max(driftTolerancePct * 1000, targetTwd * (driftTolerancePct / 100.0));
        if (diffShares > 0.001) {
          if (curShares > 0.001 && driftThresholdTwd > 0 && diffValTwd < driftThresholdTwd) {
            isDriftSuppressed = true;
          } else {
            const q = quantizeDiffShares(diffShares, isUsd, usLotStep, twLotStep);
            if (q > 0) {
              action = curShares > 0.001 ? '加碼' : '買入';
              actionColor = curShares > 0.001 ? '#38BDF8' : '#10B981';
              recShares = q;
              isBalanced = false;
            } else if (curShares > 0.001) {
              isDriftSuppressed = true;
            }
          }
        } else if (diffShares < -0.001) {
          if (targetShares > 0.001 && driftThresholdTwd > 0 && diffValTwd < driftThresholdTwd) {
            isDriftSuppressed = true;
          } else {
            const q = quantizeDiffShares(Math.abs(diffShares), isUsd, usLotStep, twLotStep);
            if (q > 0) {
              action = targetShares <= 0.001 ? '賣出' : '減持';
              actionColor = targetShares <= 0.001 ? '#EF4444' : '#F59E0B';
              recShares = q;
              isBalanced = false;
            } else if (targetShares > 0.001) {
              isDriftSuppressed = true;
            }
          }
        }

        return {
          key: suggKey,
          teamId: pc.startsWith('A') ? 'A' : 'B',
          podCode: pc,
          rank,
          action,
          actionColor,
          ticker: tk,
          name: resolveDisplayName(tk, p.name),
          sector: p.sector || '',
          market: isUsd ? '美股' : '台股',
          currency,
          trancheWeightPct,
          totalWeightPct,
          targetTwd,
          targetOrig,
          currentShares: curShares,
          targetShares,
          recShares,
          recAmountOrig: recShares * price,
          recAmountTwd: recShares * price * fx,
          defaultPrice: price,
          officialEntryPrice: Number(p.entry_price || price),
          officialEntryDate: p.entry_date || '',
          pickAction: p.action || '',
          defaultTaxFee: recShares > 0 ? calcFee(tk, action, recShares, price) : 0,
          role: `${meta.badge} #${rank} (${trancheWeightPct}%)`,
          heldPos,
          sharedPods,
          totalTargetAllPods: totalTargetByTk[tk] || targetShares,
          totalHeldAllPods: totalHeldByTk[tk] || 0,
          isBalanced,
          isDriftSuppressed,
          isExecuted,
        };
      });

      const podPending = rows.filter((r) => r.action !== '續抱' && !r.isExecuted && r.recShares > 0).length;
      return {
        podCode: pc,
        pod,
        meta,
        isNextPod,
        podExpPct: pExpPct,
        budgetTwd: pBudget,
        rows,
        pendingCount: podPending,
      };
    });

    // 4. Cross-Pod Netted Master Order Sheet (1 row per unique ticker — zero duplicate broker orders!)
    const nettedSuggestions = [];
    Object.keys(totalTargetByTk).forEach((tk) => {
      const pk = metaPickByTk[tk] || {};
      const isUsd = pk.market === 'US';
      const currency = isUsd ? 'USD' : 'TWD';
      const fx = isUsd ? usdFx : 1.0;
      const price = Number(pk.current_price || data?.live_prices?.[tk]?.price || pk.entry_price || 1);
      const tgtSh = totalTargetByTk[tk] || 0;
      const curSh = Math.round((totalHeldByTk[tk] || 0) * 100) / 100;
      const diffSh = tgtSh - curSh;
      const diffValTwd = Math.abs(diffSh) * price * fx;
      const sharedPods = sharedPodsByTk[tk] || [];
      const primaryTargetPod = sharedPods[0] || 'A1';
      const heldPos = userPositions.find((up) => up.ticker === tk);
      const targetTwd = tgtSh * price * fx;
      const suggKey = `net_${effectiveRebalMode}_${tk}`;

      let action = '續抱';
      let actionColor = '#10B981';
      let recShares = 0;
      let isBalanced = true;
      let isDriftSuppressed = false;
      const driftThresholdTwd =
        driftTolerancePct <= 0
          ? 0
          : Math.max(driftTolerancePct * 1000, targetTwd * (driftTolerancePct / 100.0));
      if (diffSh > 0.001) {
        if (curSh > 0.001 && driftThresholdTwd > 0 && diffValTwd < driftThresholdTwd) {
          isDriftSuppressed = true;
        } else {
          const q = quantizeDiffShares(diffSh, isUsd, usLotStep, twLotStep);
          if (q > 0) {
            action = curSh > 0.001 ? '加碼' : '買入';
            actionColor = curSh > 0.001 ? '#38BDF8' : '#10B981';
            recShares = q;
            isBalanced = false;
          } else if (curSh > 0.001) {
            isDriftSuppressed = true;
          }
        }
      } else if (diffSh < -0.001) {
        if (tgtSh > 0.001 && driftThresholdTwd > 0 && diffValTwd < driftThresholdTwd) {
          isDriftSuppressed = true;
        } else {
          const q = quantizeDiffShares(Math.abs(diffSh), isUsd, usLotStep, twLotStep);
          if (q > 0) {
            action = tgtSh <= 0.001 ? '賣出' : '減持';
            actionColor = tgtSh <= 0.001 ? '#EF4444' : '#F59E0B';
            recShares = q;
            isBalanced = false;
          } else if (tgtSh > 0.001) {
            isDriftSuppressed = true;
          }
        }
      }

      nettedSuggestions.push({
        key: suggKey,
        teamId: primaryTargetPod.startsWith('A') ? 'A' : 'B',
        podCode: primaryTargetPod,
        sharedPods,
        podTagText: sharedPods.join('+'),
        action,
        actionColor,
        ticker: tk,
        name: resolveDisplayName(tk, pk.name),
        market: isUsd ? '美股' : '台股',
        currency,
        totalWeightPct: baseCapitalTwd > 0 ? (targetTwd / baseCapitalTwd) * 100 : 0,
        targetTwd,
        targetOrig: targetTwd / fx,
        currentShares: curSh,
        targetShares: tgtSh,
        recShares,
        recAmountOrig: recShares * price,
        recAmountTwd: recShares * price * fx,
        defaultPrice: price,
        defaultTaxFee: recShares > 0 ? calcFee(tk, action, recShares, price) : 0,
        heldPos,
        isLegacy: false,
        isBalanced,
        isDriftSuppressed,
        isExecuted: dismissedSuggestions.includes(suggKey),
      });
    });

    legacyExitSuggestions.forEach((leg) => {
      if (leg.key.startsWith('legacy_exit_')) {
        nettedSuggestions.push({
          ...leg,
          sharedPods: [],
          podTagText: 'V19 舊倉',
          isLegacy: true,
        });
      }
    });

    const actPriority = { '賣出': 0, '減持': 1, '買入': 2, '加碼': 3, '續抱': 4 };
    nettedSuggestions.sort((a, b) => {
      const pa = actPriority[a.action] ?? 5;
      const pb = actPriority[b.action] ?? 5;
      if (pa !== pb) return pa - pb;
      return (b.recAmountTwd || b.targetTwd || 0) - (a.recAmountTwd || a.targetTwd || 0);
    });

    // 5. BIL Shield Reserve Suggestion
    const bilPrice = Number(data?.live_prices?.BIL?.price || shieldStatus?.bil_price || 91.67);
    const bilDate = data?.live_prices?.BIL?.date || shieldStatus?.bil_price_date || data?.latest_us_date || '';
    const picksA = trancheA?.picks || [];
    const picksB = trancheB?.picks || [];
    const usWeightA = picksA.filter((p) => p.market === 'US').reduce((s, p) => s + Number(p.tranche_weight_pct || 0), 0) / 100.0;
    const usWeightB = picksB.filter((p) => p.market === 'US').reduce((s, p) => s + Number(p.tranche_weight_pct || 0), 0) / 100.0;
    const totalUnshPct = Math.max(0.01, expAPct + expBPct);
    const usShare = (expAPct * usWeightA + expBPct * usWeightB) / totalUnshPct;
    const bilTargetPct =
      !isShielded || bilReserveMode === 'twd_cash'
        ? 0
        : bilReserveMode === 'split_currency'
          ? Number((bilReservePct * (usShare > 0.05 ? usShare : 0.5)).toFixed(1))
          : bilReservePct;
    const bilTargetTwd = baseCapitalTwd * (bilTargetPct / 100.0);
    const bilTargetOrig = bilTargetTwd / usdFx;
    const bilTargetShares = bilPrice > 0 ? Math.floor(bilTargetOrig / bilPrice) : 0;
    const heldBil = userPositions.find((up) => up.ticker === 'BIL');
    const curBilShares = heldBil ? Number(heldBil.shares) || 0 : 0;
    const diffBil = bilTargetShares - curBilShares;
    const bilKey = `sep_${effectiveRebalMode}_${bilReserveMode}_BIL`;
    let bilAction = '續抱';
    let bilColor = '#10B981';
    let bilRecShares = 0;
    let bilBalanced = true;
    if (bilTargetShares === 0 && curBilShares > 0) {
      bilAction = '賣出';
      bilColor = '#EF4444';
      bilRecShares = curBilShares;
      bilBalanced = false;
    } else if (diffBil > 0) {
      bilAction = curBilShares > 0 ? '加碼' : '買入';
      bilColor = curBilShares > 0 ? '#38BDF8' : '#F59E0B';
      bilRecShares = diffBil;
      bilBalanced = false;
    } else if (diffBil < 0 && Math.abs(diffBil) * bilPrice * usdFx > Math.max(3000, baseCapitalTwd * 0.02)) {
      bilAction = '減持';
      bilColor = '#F59E0B';
      bilRecShares = Math.abs(diffBil);
      bilBalanced = false;
    }
    const bilSuggestion = {
      key: bilKey,
      teamId: 'SHIELD',
      podCode: 'SHIELD',
      rank: 0,
      action: bilAction,
      actionColor: bilColor,
      ticker: 'BIL',
      name: 'SPDR 1-3月美國國庫券 ETF (BIL 護盾避險池)',
      sector: 'T-Bill 避險收息',
      market: '美股',
      currency: 'USD',
      trancheWeightPct: bilTargetPct,
      totalWeightPct: bilTargetPct,
      targetTwd: bilTargetTwd,
      targetOrig: bilTargetOrig,
      currentShares: curBilShares,
      targetShares: bilTargetShares,
      recShares: bilRecShares,
      recAmountOrig: bilRecShares * bilPrice,
      recAmountTwd: bilRecShares * bilPrice * usdFx,
      defaultPrice: bilPrice,
      priceDate: bilDate,
      defaultTaxFee: bilRecShares > 0 ? calcFee('BIL', bilAction, bilRecShares, bilPrice) : 0,
      role: '🛡️ DualEnv BIL 短債避險',
      heldPos: heldBil,
      isBalanced: bilBalanced,
      isExecuted: dismissedSuggestions.includes(bilKey),
    };

    const legacyTotalValueTwd = legacyExitSuggestions.reduce((s, x) => s + Number(x.recAmountTwd || 0), 0);
    const legacyTotalPnlTwd = legacyExitSuggestions.reduce((s, x) => s + Number(x.unrealizedPnlTwd || 0), 0);
    const driftSuppressedCount = nettedSuggestions.filter((s) => s.isDriftSuppressed).length;
    const pendingCount = [...nettedSuggestions, ...(bilTargetPct > 0 || curBilShares > 0 ? [bilSuggestion] : [])].filter(
      (s) => s.action !== '續抱' && !s.isExecuted && s.recShares > 0
    ).length;

    return {
      baseCapitalTwd,
      expAPct,
      expBPct,
      bilReservePct,
      bilTargetPct,
      budgetTwdA,
      budgetTwdB,
      bilReserveTwd,
      nearestPodCode,
      podCards,
      nettedSuggestions,
      legacyExitSuggestions,
      legacyTotalValueTwd,
      legacyTotalPnlTwd,
      bilSuggestion,
      pendingCount,
      driftSuppressedCount,
      sharedPodsByTk,
      totalHeldByTk,
      targetByPod,
      heldByPod,
    };
  }, [totalNetAssetsTwd, effectiveRebalMode, bilReserveMode, subPods, trancheA, trancheB, shieldStatus, userPositions, usdFx, dismissedSuggestions, data, driftTolerancePct, usLotStep, twLotStep]);

  const getRowValues = (sugg) => {
    const edits = customEdits[sugg.key] || {};
    return {
      shares: edits.shares !== undefined ? edits.shares : String(sugg.recShares),
      price: edits.price !== undefined ? edits.price : String(sugg.defaultPrice),
      fxRate: edits.fxRate !== undefined ? edits.fxRate : String(sugg.currency === 'USD' ? usdFx : 1),
    };
  };

  const handleUpdateRowInput = (key, field, val) => {
    setCustomEdits((prev) => ({
      ...prev,
      [key]: {
        ...(prev[key] || {}),
        [field]: val,
      },
    }));
  };

  const executeSuggestion = (sugg) => {
    if (sugg.action === '續抱' || sugg.isBalanced) {
      triggerNotice(`✅「${sugg.name}」目前已對齊目標股數，請安心續抱！`);
      return;
    }
    const rowVal = getRowValues(sugg);
    const shares = parseFloat(rowVal.shares);
    const price = parseFloat(rowVal.price);
    const parsedFx = parseFloat(rowVal.fxRate);
    if (!Number.isFinite(shares) || shares <= 0 || !Number.isFinite(price) || price <= 0) {
      alert('請輸入有效股數與成交價格');
      return;
    }
    const isUsd = sugg.currency === 'USD';
    const fx = isUsd ? (Number.isFinite(parsedFx) && parsedFx > 15 ? parsedFx : usdFx) : 1;
    const fee = calcFee(sugg.ticker, sugg.action, shares, price);
    const today = data?.latest_data_date || new Date().toISOString().split('T')[0];
    const podTag =
      sugg.podCode && ['A1', 'A2', 'B1', 'B2', 'LEGACY', 'SHIELD'].includes(sugg.podCode)
        ? sugg.podCode
        : sugg.teamId === 'SHIELD'
          ? 'SHIELD'
          : sugg.teamId === 'LEGACY'
            ? 'LEGACY'
            : sugg.teamId === 'B'
              ? 'B1'
              : 'A1';
    const podInfo = POD_META[podTag] || POD_META.A1;
    const teamTag = `${podInfo.badge} 調倉`;

    if (sugg.action === '買入' || sugg.action === '買進' || sugg.action === '加碼') {
      const totalCostTwd = (shares * price + fee) * fx;
      if (idleCash < totalCostTwd) {
        const ok = window.confirm(
          `提醒：當前閒置現金 (${fmtTwd(idleCash)}) 小於本次成交總額 (${fmtTwd(totalCostTwd)})。\n是否仍要照實際成交價記帳？（可隨時於上方入金調整）`
        );
        if (!ok) return;
      }
      const actName = sugg.action === '加碼' ? '加碼' : '買入';
      setTxHistory((prev) => [
        {
          id: `tx_${Date.now()}_${podTag}_${sugg.ticker}`,
          pod: podTag,
          date: today,
          action: actName,
          ticker: sugg.ticker,
          name: sugg.name,
          currency: sugg.currency,
          shares,
          price,
          fx_rate: fx,
          tax_fee: fee,
          cash_flow_twd: -Math.round(totalCostTwd),
          realized_pnl_twd: null,
          realized_return_pct: null,
          note: `${teamTag}：${actName} ${shares} 股 @ ${price}${isUsd ? ` (匯率 ${fx})` : ''}`,
        },
        ...prev,
      ]);
      triggerNotice(`✅ 已於【${podInfo.label}】${actName} ${sugg.ticker} ${shares} 股 @ ${price}！`);
    } else {
      const grossTwd = shares * price * fx;
      const netCashTwd = grossTwd - fee * fx;
      const ep = sugg.heldPos?.entry_price || price;
      const costTwdBasis =
        sugg.heldPos && sugg.heldPos.shares > 0
          ? (sugg.heldPos.cost_twd || ep * sugg.heldPos.shares * fx) * Math.min(1, shares / sugg.heldPos.shares)
          : ep * shares * fx;
      const netPnlTwd = Math.round(netCashTwd - costTwdBasis);
      const retPct = costTwdBasis > 0 ? Math.round((netPnlTwd / costTwdBasis) * 1000) / 10 : 0;
      setTxHistory((prev) => [
        {
          id: `tx_${Date.now()}_${podTag}_${sugg.ticker}`,
          pod: podTag,
          date: today,
          action: sugg.action,
          ticker: sugg.ticker,
          name: sugg.name,
          currency: sugg.currency,
          shares,
          price,
          fx_rate: fx,
          tax_fee: fee,
          cash_flow_twd: Math.round(netCashTwd),
          realized_pnl_twd: netPnlTwd,
          realized_return_pct: retPct,
          note: `${teamTag}：${sugg.action} ${shares} 股 @ ${price} (含匯差實現 ${fmtTwd(netPnlTwd)})`,
        },
        ...prev,
      ]);
      triggerNotice(`🚪 已於【${podInfo.label}】${sugg.action} ${sugg.ticker} ${shares} 股！`);
    }
    setDismissedSuggestions((prev) => (prev.includes(sugg.key) ? prev : [...prev, sugg.key]));
  };

  const buildTxForSuggestion = (sugg, today, seqIdx = 0) => {
    const rowVal = getRowValues(sugg);
    const shares = parseFloat(rowVal.shares);
    const price = parseFloat(rowVal.price);
    const parsedFx = parseFloat(rowVal.fxRate);
    if (!Number.isFinite(shares) || shares <= 0 || !Number.isFinite(price) || price <= 0) {
      return { error: `「${sugg.ticker} ${sugg.name}」的股數或成交價格無效` };
    }
    const isUsd = sugg.currency === 'USD';
    const fx = isUsd ? (Number.isFinite(parsedFx) && parsedFx > 15 ? parsedFx : usdFx) : 1;
    const fee = calcFee(sugg.ticker, sugg.action, shares, price);
    const podTag =
      sugg.podCode && ['A1', 'A2', 'B1', 'B2', 'LEGACY', 'SHIELD'].includes(sugg.podCode)
        ? sugg.podCode
        : sugg.teamId === 'SHIELD'
          ? 'SHIELD'
          : sugg.teamId === 'LEGACY'
            ? 'LEGACY'
            : sugg.teamId === 'B'
              ? 'B1'
              : 'A1';
    const podInfo = POD_META[podTag] || POD_META.A1;
    const teamTag = `${podInfo.badge} 調倉`;

    if (sugg.action === '買入' || sugg.action === '買進' || sugg.action === '加碼') {
      const totalCostTwd = (shares * price + fee) * fx;
      const actName = sugg.action === '加碼' ? '加碼' : '買入';
      return {
        isBuy: true,
        cashDeltaTwd: -totalCostTwd,
        tx: {
          id: `tx_${Date.now()}_${seqIdx}_${podTag}_${sugg.ticker}`,
          pod: podTag,
          date: today,
          action: actName,
          ticker: sugg.ticker,
          name: sugg.name,
          currency: sugg.currency,
          shares,
          price,
          fx_rate: fx,
          tax_fee: fee,
          cash_flow_twd: -Math.round(totalCostTwd),
          realized_pnl_twd: null,
          realized_return_pct: null,
          note: `${teamTag}：批次${actName} ${shares} 股 @ ${price}${isUsd ? ` (匯率 ${fx})` : ''}`,
        },
      };
    }

    const grossTwd = shares * price * fx;
    const netCashTwd = grossTwd - fee * fx;
    const ep = sugg.heldPos?.entry_price || price;
    const costTwdBasis =
      sugg.heldPos && sugg.heldPos.shares > 0
        ? (sugg.heldPos.cost_twd || ep * sugg.heldPos.shares * fx) * Math.min(1, shares / sugg.heldPos.shares)
        : ep * shares * fx;
    const netPnlTwd = Math.round(netCashTwd - costTwdBasis);
    const retPct = costTwdBasis > 0 ? Math.round((netPnlTwd / costTwdBasis) * 1000) / 10 : 0;
    return {
      isBuy: false,
      cashDeltaTwd: netCashTwd,
      tx: {
        id: `tx_${Date.now()}_${seqIdx}_${podTag}_${sugg.ticker}`,
        pod: podTag,
        date: today,
        action: sugg.action,
        ticker: sugg.ticker,
        name: sugg.name,
        currency: sugg.currency,
        shares,
        price,
        fx_rate: fx,
        tax_fee: fee,
        cash_flow_twd: Math.round(netCashTwd),
        realized_pnl_twd: netPnlTwd,
        realized_return_pct: retPct,
        note: `${teamTag}：批次${sugg.action} ${shares} 股 @ ${price} (含匯差實現 ${fmtTwd(netPnlTwd)})`,
      },
    };
  };

  const handleBatchExecute = (suggList, clearKeysCallback) => {
    const actionable = (suggList || []).filter((s) => s && s.action !== '續抱' && !s.isBalanced && !s.isExecuted);
    if (actionable.length === 0) {
      triggerNotice('ℹ️ 目前沒有已勾選的可執行交易！');
      return;
    }
    const today = data?.latest_data_date || new Date().toISOString().split('T')[0];
    const sellRows = actionable.filter((s) => s.action === '賣出' || s.action === '減持');
    const buyRows = actionable.filter((s) => s.action === '買入' || s.action === '買進' || s.action === '加碼');

    const builtSells = [];
    for (let i = 0; i < sellRows.length; i += 1) {
      const res = buildTxForSuggestion(sellRows[i], today, i);
      if (res.error) {
        alert(res.error);
        return;
      }
      builtSells.push(res);
    }
    const builtBuys = [];
    for (let i = 0; i < buyRows.length; i += 1) {
      const res = buildTxForSuggestion(buyRows[i], today, sellRows.length + i);
      if (res.error) {
        alert(res.error);
        return;
      }
      builtBuys.push(res);
    }

    const sellInflowTwd = builtSells.reduce((sum, x) => sum + x.cashDeltaTwd, 0);
    const buyOutflowTwd = builtBuys.reduce((sum, x) => sum + Math.abs(x.cashDeltaTwd), 0);
    if (idleCash + sellInflowTwd < buyOutflowTwd) {
      const ok = window.confirm(
        `提醒：帳上現金 (${fmtTwd(idleCash)}) ＋ 本批賣出回流 (${fmtTwd(sellInflowTwd)}) 小於本批買入總額 (${fmtTwd(buyOutflowTwd)})，\n` +
          `差額約 ${fmtTwd(buyOutflowTwd - (idleCash + sellInflowTwd))}。是否仍要一次批次寫入帳本？`
      );
      if (!ok) return;
    }

    const newTxs = [...builtBuys.map((x) => x.tx), ...builtSells.map((x) => x.tx)];
    const executedKeys = actionable.map((s) => s.key);
    setTxHistory((prev) => [...newTxs, ...prev]);
    setDismissedSuggestions((prev) => {
      const set = new Set(prev);
      executedKeys.forEach((k) => set.add(k));
      return Array.from(set);
    });
    if (typeof clearKeysCallback === 'function') clearKeysCallback();
    triggerNotice(`✅ 已批次寫入 ${newTxs.length} 筆交易（賣出 ${builtSells.length} 筆・買入 ${builtBuys.length} 筆）！`);
  };

  const handleCopySplitCurrencyOrders = (suggList, titleLabel = 'V24 下單小抄') => {
    const actionable = (suggList || []).filter((s) => s && s.action !== '續抱' && !s.isBalanced && s.recShares > 0);
    if (actionable.length === 0) {
      triggerNotice('ℹ️ 目前沒有需要送出委託的標的！');
      return;
    }
    const fmtSection = (rows, isUsd, heading) => {
      if (rows.length === 0) return '';
      const sorted = [...rows].sort((a, b) => {
        const rank = (x) => (x.action === '賣出' ? 0 : x.action === '減持' ? 1 : x.action === '買入' ? 2 : 3);
        return rank(a) - rank(b);
      });
      let sellSum = 0;
      let buySum = 0;
      const lines = sorted.map((s) => {
        const rv = getRowValues(s);
        const sh = parseFloat(rv.shares) || s.recShares;
        const px = parseFloat(rv.price) || s.defaultPrice;
        const amt = sh * px;
        if (s.action === '賣出' || s.action === '減持') sellSum += amt;
        else buySum += amt;
        const tag = s.podCode === 'SHIELD' ? 'BIL' : s.podCode === 'LEGACY' ? 'V19舊倉' : s.podTagText ? s.podTagText : s.podCode;
        const curPrefix = isUsd ? 'US$' : 'NT$';
        return `  - [${s.action}] ${s.ticker} ${s.name.split(' (')[0]} (${tag})：${sh} 股 @ ${curPrefix}${px}`;
      });
      const net = sellSum - buySum;
      const curPrefix = isUsd ? 'US$' : 'NT$';
      const fmtAmt = (v) => `${curPrefix}${Math.round(Math.abs(v)).toLocaleString('en-US')}`;
      return [
        heading,
        ...lines,
        `  小計｜賣出回流 ${fmtAmt(sellSum)} ／ 買入需 ${fmtAmt(buySum)} ／ 淨額 ${net >= 0 ? `剩 ${fmtAmt(net)}` : `缺 ${fmtAmt(net)}`}`,
      ].join('\n');
    };

    const usRows = actionable.filter((s) => s.currency === 'USD');
    const twRows = actionable.filter((s) => s.currency === 'TWD');
    const blocks = [
      `📋 ${titleLabel} (${data?.latest_data_date || new Date().toISOString().split('T')[0]})`,
      fmtSection(usRows, true, '【🇺🇸 美股下單 (USD)】'),
      fmtSection(twRows, false, '【🇹🇼 台股下單 (TWD)】'),
    ].filter(Boolean);

    navigator.clipboard.writeText(blocks.join('\n\n'));
    triggerNotice(`📋 已複製分幣別下單小抄（美股 ${usRows.length} 筆・台股 ${twRows.length} 筆）！`);
  };

  const handleAutoPairLegacyForPod = (podCode) => {
    const card = separatedTrancheSuggestions.podCards.find((c) => c.podCode === podCode);
    if (!card) return;
    const actionablePodRows = card.rows.filter((r) => r.action !== '續抱' && !r.isBalanced && !r.isExecuted);
    let buyNeedUsd = 0;
    let buyNeedTwd = 0;
    actionablePodRows.forEach((r) => {
      const rv = getRowValues(r);
      const amt = (parseFloat(rv.shares) || r.recShares) * (parseFloat(rv.price) || r.defaultPrice);
      const isBuy = r.action === '買入' || r.action === '加碼';
      if (r.currency === 'USD') buyNeedUsd += isBuy ? amt : -amt;
      else buyNeedTwd += isBuy ? amt : -amt;
    });
    buyNeedUsd = Math.max(0, buyNeedUsd);
    buyNeedTwd = Math.max(0, buyNeedTwd);

    const legacyPool = separatedTrancheSuggestions.legacyExitSuggestions.filter((x) => !x.isExecuted);
    const pickForCurrency = (cands, need) => {
      if (need <= 0 || cands.length === 0) return { picked: [], covered: 0 };
      const getVal = (x) => {
        const rv = getRowValues(x);
        return (parseFloat(rv.shares) || x.recShares) * (parseFloat(rv.price) || x.defaultPrice);
      };
      const remaining = [...cands].sort((a, b) => {
        const aPure = a.key.startsWith('legacy_exit_') ? 0 : 1;
        const bPure = b.key.startsWith('legacy_exit_') ? 0 : 1;
        if (aPure !== bPure) return aPure - bPure;
        return getVal(b) - getVal(a);
      });
      const picked = [];
      let covered = 0;
      while (remaining.length > 0 && covered < need * 0.95) {
        const remNeed = need - covered;
        const fitIdx = remaining.findIndex((x) => getVal(x) <= remNeed * 1.15);
        let chooseIdx = fitIdx;
        if (chooseIdx === -1) {
          let minVal = Infinity;
          remaining.forEach((x, idx) => {
            const v = getVal(x);
            if (v < minVal) {
              minVal = v;
              chooseIdx = idx;
            }
          });
        }
        const [item] = remaining.splice(chooseIdx, 1);
        picked.push(item);
        covered += getVal(item);
      }
      return { picked, covered };
    };

    const usPair = pickForCurrency(legacyPool.filter((x) => x.currency === 'USD'), buyNeedUsd);
    const twPair = pickForCurrency(legacyPool.filter((x) => x.currency === 'TWD'), buyNeedTwd);
    const allPicked = [...usPair.picked, ...twPair.picked];

    const nextSel = {};
    actionablePodRows.forEach((r) => { nextSel[r.key] = true; });
    allPicked.forEach((x) => { nextSel[x.key] = true; });
    setWizardSelectedKeys(nextSel);

    if (allPicked.length === 0) {
      triggerNotice(`ℹ️ ${podCode} 目前無需配對舊倉，已全選本艙待辦 ${actionablePodRows.length} 筆。`);
    } else {
      triggerNotice(
        `🔄 已為 ${podCode} 自動配對 ${allPicked.length} 檔同幣別 V19 舊倉（預計收回 US$${Math.round(usPair.covered).toLocaleString()} / NT$${Math.round(twPair.covered).toLocaleString()}）！`
      );
    }
  };

  const handleOpenReconcileModal = () => {
    const today = data?.latest_data_date || new Date().toISOString().split('T')[0];
    const rowMap = {};
    userPositions.forEach((pos) => {
      rowMap[pos.ticker] = {
        ticker: pos.ticker,
        name: pos.name,
        currency: pos.currency,
        ledgerShares: Number(pos.shares) || 0,
        actualShares: String(Number(pos.shares) || 0),
        price: String(Number(pos.current_price || pos.entry_price || 1)),
        officialPods: pos.officialPodCodes || [],
        isOfficial: pos.isOfficialV24,
        orderGroup: pos.isOfficialV24 ? 0 : pos.ticker === 'BIL' ? 2 : 1,
      };
    });
    separatedTrancheSuggestions.nettedSuggestions.forEach((s) => {
      if (!s.isLegacy && !rowMap[s.ticker]) {
        rowMap[s.ticker] = {
          ticker: s.ticker,
          name: s.name,
          currency: s.currency,
          ledgerShares: 0,
          actualShares: '0',
          price: String(Number(s.defaultPrice || 1)),
          officialPods: s.sharedPods || [],
          isOfficial: true,
          orderGroup: 0,
        };
      }
    });
    const rows = Object.values(rowMap).sort((a, b) => {
      if (a.orderGroup !== b.orderGroup) return a.orderGroup - b.orderGroup;
      return a.ticker.localeCompare(b.ticker);
    });
    setReconcileModal({
      open: true,
      date: today,
      rows,
      newTicker: '',
      newShares: '',
      newPrice: '',
      newCurrency: 'USD',
    });
  };

  const handleUpdateReconcileRow = (ticker, field, value) => {
    setReconcileModal((prev) => ({
      ...prev,
      rows: prev.rows.map((r) => (r.ticker === ticker ? { ...r, [field]: value } : r)),
    }));
  };

  const handleAddReconcileRow = () => {
    const tk = String(reconcileModal.newTicker || '').trim().toUpperCase();
    const sh = parseFloat(reconcileModal.newShares);
    const px = parseFloat(reconcileModal.newPrice);
    if (!tk || !Number.isFinite(sh) || sh < 0 || !Number.isFinite(px) || px <= 0) {
      alert('請填寫有效的股票代碼、實際股數與參考價格');
      return;
    }
    const isTw = tk.endsWith('.TW') || tk.endsWith('.TWO');
    const cur = isTw ? 'TWD' : reconcileModal.newCurrency || 'USD';
    const liveInfo = data?.live_prices?.[tk];
    const officialPods = separatedTrancheSuggestions.sharedPodsByTk[tk] || [];
    setReconcileModal((prev) => {
      const exists = prev.rows.some((r) => r.ticker === tk);
      const nextRows = exists
        ? prev.rows.map((r) => (r.ticker === tk ? { ...r, actualShares: String(sh), price: String(px) } : r))
        : [
            ...prev.rows,
            {
              ticker: tk,
              name: resolveDisplayName(tk, liveInfo?.name || tk),
              currency: cur,
              ledgerShares: 0,
              actualShares: String(sh),
              price: String(px),
              officialPods,
              isOfficial: officialPods.length > 0,
              orderGroup: officialPods.length > 0 ? 0 : tk === 'BIL' ? 2 : 1,
            },
          ];
      return { ...prev, rows: nextRows, newTicker: '', newShares: '', newPrice: '' };
    });
  };

  const handleConfirmReconcile = (e) => {
    e.preventDefault();
    const date = reconcileModal.date || data?.latest_data_date || new Date().toISOString().split('T')[0];
    const newTxs = [];
    const now = Date.now();
    let seq = 0;

    for (const row of reconcileModal.rows) {
      const actual = parseFloat(row.actualShares);
      const px = parseFloat(row.price);
      if (!Number.isFinite(actual) || actual < 0 || !Number.isFinite(px) || px <= 0) {
        alert(`「${row.ticker}」的股數或參考價無效`);
        return;
      }
      const ledger = Number(row.ledgerShares) || 0;
      const diff = actual - ledger;
      if (Math.abs(diff) <= 1e-4) continue;
      const isUsd = row.currency === 'USD';
      const fx = isUsd ? usdFx : 1;

      if (diff > 0) {
        const offPods = (row.officialPods || []).filter((pc) => POD_ORDER.includes(pc));
        if (offPods.length > 0) {
          let rem = diff;
          const orderedPods = [...offPods].sort((a, b) => POD_ORDER.indexOf(a) - POD_ORDER.indexOf(b));
          const allocs = [];
          for (const pc of orderedPods) {
            if (rem <= 1e-4) break;
            const gap = Math.max(
              0,
              (separatedTrancheSuggestions.targetByPod[pc]?.[row.ticker] || 0) -
                (separatedTrancheSuggestions.heldByPod[pc]?.[row.ticker] || 0)
            );
            if (gap > 0) {
              const take = Math.min(rem, gap);
              allocs.push({ pc, sh: take });
              rem -= take;
            }
          }
          if (rem > 1e-4) {
            const first = orderedPods[0];
            const ex = allocs.find((a) => a.pc === first);
            if (ex) ex.sh += rem;
            else allocs.push({ pc: first, sh: rem });
          }
          allocs.forEach(({ pc, sh }) => {
            const cleanSh = roundSharesClean(sh, isUsd, usLotStep);
            if (cleanSh <= 0) return;
            const fee = calcFee(row.ticker, '買入', cleanSh, px);
            const costTwd = Math.round((cleanSh * px + fee) * fx);
            const act = ledger > 1e-4 ? '加碼' : '買入';
            newTxs.push({
              id: `tx_rec_${now}_${seq++}_${pc}_${row.ticker}`,
              pod: pc,
              date,
              action: act,
              ticker: row.ticker,
              name: row.name,
              currency: row.currency,
              shares: cleanSh,
              price: px,
              fx_rate: fx,
              tax_fee: fee,
              cash_flow_twd: -costTwd,
              realized_pnl_twd: null,
              realized_return_pct: null,
              note: `📸 券商總股數快速對帳（自動分艙 ${pc}）`,
            });
          });
        } else {
          const cleanSh = roundSharesClean(diff, isUsd, usLotStep);
          const podTag = row.ticker === 'BIL' ? 'SHIELD' : 'LEGACY';
          const fee = calcFee(row.ticker, '買入', cleanSh, px);
          const costTwd = Math.round((cleanSh * px + fee) * fx);
          newTxs.push({
            id: `tx_rec_${now}_${seq++}_${podTag}_${row.ticker}`,
            pod: podTag,
            date,
            action: ledger > 1e-4 ? '加碼' : '買入',
            ticker: row.ticker,
            name: row.name,
            currency: row.currency,
            shares: cleanSh,
            price: px,
            fx_rate: fx,
            tax_fee: fee,
            cash_flow_twd: -costTwd,
            realized_pnl_twd: null,
            realized_return_pct: null,
            note: `📸 券商總股數快速對帳（${row.ticker === 'BIL' ? '護盾' : '舊倉補登'}）`,
          });
        }
      } else {
        const sellSh = roundSharesClean(Math.abs(diff), isUsd, usLotStep);
        if (sellSh <= 0) continue;
        const act = actual <= 1e-4 ? '賣出' : '減持';
        const pos = userPositions.find((p) => p.ticker === row.ticker);
        const fee = calcFee(row.ticker, act, sellSh, px);
        const netCashTwd = Math.round((sellSh * px - fee) * fx);
        const costBasisTwd =
          pos && pos.shares > 0
            ? (pos.cost_twd || pos.entry_price * pos.shares * fx) * Math.min(1, sellSh / pos.shares)
            : sellSh * px * fx;
        const netPnlTwd = Math.round(netCashTwd - costBasisTwd);
        const retPct = costBasisTwd > 0 ? Math.round((netPnlTwd / costBasisTwd) * 1000) / 10 : 0;
        newTxs.push({
          id: `tx_rec_${now}_${seq++}_sell_${row.ticker}`,
          pod: pos?.primaryPod || 'LEGACY',
          date,
          action: act,
          ticker: row.ticker,
          name: row.name,
          currency: row.currency,
          shares: sellSh,
          price: px,
          fx_rate: fx,
          tax_fee: fee,
          cash_flow_twd: netCashTwd,
          realized_pnl_twd: netPnlTwd,
          realized_return_pct: retPct,
          note: `📸 券商總股數快速對帳調整（帳本 ${ledger} ➔ 實際 ${actual}）`,
        });
      }
    }

    if (newTxs.length === 0) {
      setReconcileModal((p) => ({ ...p, open: false }));
      triggerNotice('✅ 券商股數與帳本完全一致，無需調整！');
      return;
    }
    setTxHistory((prev) => [...newTxs, ...prev]);
    setReconcileModal((p) => ({ ...p, open: false }));
    triggerNotice(`📸 券商快速對帳完成！已自動產生 ${newTxs.length} 筆分艙調整紀錄。`);
  };

  const handleAssignHoldingPod = (ticker, newPod) => {
    const info = POD_META[newPod] || POD_META.AUTO;
    setTxHistory((prev) => {
      // Only reassign open buys/adds after the most recent full sell (if any); otherwise all buy/add rows for this ticker
      return prev.map((tx) => {
        if (tx.ticker === ticker && ['買入', '買進', '加碼'].includes(tx.action)) {
          return { ...tx, pod: newPod };
        }
        return tx;
      });
    });
    triggerNotice(`🏷️ 已將 ${ticker} 歸屬隊伍標記為「${info.label}」！`);
  };

  const handleCopySeparatedOrders = (scope) => {
    let list = [];
    let scopeLabel = scope;
    if (POD_ORDER.includes(scope)) {
      const card = separatedTrancheSuggestions.podCards.find((c) => c.podCode === scope);
      list = card ? card.rows : [];
      scopeLabel = `${scope} 隊伍`;
    } else if (scope === 'LEGACY') {
      list = separatedTrancheSuggestions.legacyExitSuggestions;
      scopeLabel = 'V19 舊倉賣出';
    } else if (scope === 'NETTED') {
      list = separatedTrancheSuggestions.nettedSuggestions;
      scopeLabel = '跨艙淨額總單';
    } else {
      list = [
        ...separatedTrancheSuggestions.nettedSuggestions,
        ...(separatedTrancheSuggestions.bilTargetPct > 0 || separatedTrancheSuggestions.bilSuggestion.currentShares > 0
          ? [separatedTrancheSuggestions.bilSuggestion]
          : []),
      ];
      scopeLabel = 'V24 4-Pod 完整淨額';
    }

    const activeLines = list
      .filter((s) => s.action !== '續抱' && s.recShares > 0)
      .map((s) => {
        const rv = getRowValues(s);
        const curr = s.currency === 'USD' ? 'US$ ' : 'NT$ ';
        const tag = s.podCode === 'SHIELD' ? 'BIL護盾' : s.podCode === 'LEGACY' ? 'V19舊倉' : s.podTagText ? `V24-${s.podTagText}` : `V24-${s.podCode}`;
        return `[${tag}] ${s.ticker} ${s.name}: ${s.action} ${rv.shares} 股 (參考價 ${curr}${rv.price})`;
      });
    if (activeLines.length === 0) {
      triggerNotice(`ℹ️ 目前「${scopeLabel}」持股已對齊目標，無需送出委託！`);
      return;
    }
    navigator.clipboard.writeText(activeLines.join('\n'));
    triggerNotice(`📋 已複製 ${activeLines.length} 筆【${scopeLabel}】跟單委託指令！`);
  };

  const handleSyncSinglePod = (podCode) => {
    const card = separatedTrancheSuggestions.podCards.find((c) => c.podCode === podCode);
    if (!card) return;
    const picks = card.pod?.picks || [];
    const listStr = picks.map((p) => `${p.ticker}(${fmtNum(p.tranche_weight_pct, 1)}%)`).join('、');
    if (
      !window.confirm(
        `確定要將【${card.meta.label}】的 5 檔股票加入實戰帳本嗎？（不會刪除其他艙位或舊倉）\n\n` +
          `・本艙預算：${fmtTwd(card.budgetTwd)}（佔總資產 ${fmtNum(card.podExpPct, 2)}%）\n` +
          `・標的：${listStr}\n` +
          `・參考買價：系統最新收盤參考價（加入後可隨時點 ✏️ 改價）`
      )
    ) {
      return;
    }
    const now = Date.now();
    const newBuys = picks.map((p, idx) => {
      const isUsd = p.market === 'US';
      const fx = isUsd ? usdFx : 1.0;
      const px = Number(p.current_price || data?.live_prices?.[p.ticker]?.price || p.entry_price || 1);
      const wPct = Number(p.tranche_weight_pct || 20);
      const sh = Math.max(1, Math.floor(((card.budgetTwd * (wPct / 100.0)) / fx) / px));
      const fee = calcFee(p.ticker, '買入', sh, px);
      const costTwd = Math.round((sh * px + fee) * fx);
      return {
        id: `tx_v24_${podCode}_${p.ticker}_${now}_${idx}`,
        pod: podCode,
        date: data?.latest_data_date || p.entry_date || new Date().toISOString().split('T')[0],
        action: '買入',
        ticker: p.ticker,
        name: resolveDisplayName(p.ticker, p.name),
        currency: isUsd ? 'USD' : 'TWD',
        shares: sh,
        price: px,
        fx_rate: fx,
        tax_fee: fee,
        cash_flow_twd: -costTwd,
        realized_pnl_twd: null,
        realized_return_pct: null,
        note: `${card.meta.badge}：單艙同步建倉 Rank #${p.rank || idx + 1} (艙內 ${fmtNum(wPct, 1)}%${isUsd ? `・匯率 ${fx}` : ''})`,
      };
    });
    setTxHistory((prev) => [...newBuys, ...prev]);
    triggerNotice(`✅ 已加入【${card.meta.label}】${newBuys.length} 檔股票至帳本！`);
  };

  const handleSyncToOfficialABTranches = () => {
    const baseCap = totalNetAssetsTwd > 0 ? Math.round(totalNetAssetsTwd) : 1000000;
    const isShielded = effectiveRebalMode === 'shielded';
    const bilSugg = separatedTrancheSuggestions.bilSuggestion;
    const summaryLines = separatedTrancheSuggestions.podCards
      .map((c) => `・${c.meta.badge} (${c.pod?.entry_date || '-'}・${fmtNum(c.podExpPct, 2)}%)：${(c.pod?.picks || []).map((p) => p.ticker).join(' / ')}`)
      .join('\n');
    if (
      !window.confirm(
        `確定要依目前總資產 ${fmtTwd(baseCap)}（匯率 ${usdFx}），一鍵重置並同步為「V24_SeqCat 4-Pod 官方持倉」嗎？\n\n` +
          `${summaryLines}\n` +
          (isShielded && bilReserveMode !== 'twd_cash' && bilSugg.targetShares > 0
            ? `・🛡️ BIL 護盾避險 (${fmtNum(bilSugg.trancheWeightPct, 1)}%)：買進 ${bilSugg.targetShares} 股 @ $${bilSugg.defaultPrice}\n\n`
            : '\n') +
          `⚠️ 提示：若您只想保留舊倉並逐艙轉移，請改用每個 Pod 卡片右上角的「⚡ 僅同步此艙」！`
      )
    ) {
      return;
    }

    const newTxList = [];
    const now = Date.now();
    if (isShielded && bilReserveMode !== 'twd_cash' && bilSugg.targetShares > 0) {
      const shB = bilSugg.targetShares;
      const pxB = bilSugg.defaultPrice;
      const feeB = calcFee('BIL', '買入', shB, pxB);
      const costB = Math.round((shB * pxB + feeB) * usdFx);
      newTxList.push({
        id: `tx_v24_BIL_${now}`,
        pod: 'SHIELD',
        date: data?.latest_us_date || trancheB?.entry_date || '2026-12-24',
        action: '買入',
        ticker: 'BIL',
        name: bilSugg.name,
        currency: 'USD',
        shares: shB,
        price: pxB,
        fx_rate: usdFx,
        tax_fee: feeB,
        cash_flow_twd: -costB,
        realized_pnl_twd: null,
        realized_return_pct: null,
        note: `🛡️ DualEnv 護盾 BIL 短債停泊 (${fmtNum(bilSugg.trancheWeightPct, 1)}%・匯率 ${usdFx})`,
      });
    }

    [...separatedTrancheSuggestions.podCards].reverse().forEach((card) => {
      const pc = card.podCode;
      (card.pod?.picks || []).forEach((p, idx) => {
        const isUsd = p.market === 'US';
        const fx = isUsd ? usdFx : 1.0;
        const entryPx = Number(p.entry_price || p.current_price || 1);
        const wPct = Number(p.tranche_weight_pct || 20);
        const allocTwd = card.budgetTwd * (wPct / 100.0);
        const sh = Math.max(1, Math.floor((allocTwd / fx) / entryPx));
        const fee = calcFee(p.ticker, '買入', sh, entryPx);
        const costTwd = Math.round((sh * entryPx + fee) * fx);
        newTxList.push({
          id: `tx_v24_${pc}_${p.ticker}_${now}_${idx}`,
          pod: pc,
          date: p.entry_date || card.pod?.rebal_date || '2026-12-02',
          action: '買入',
          ticker: p.ticker,
          name: resolveDisplayName(p.ticker, p.name),
          currency: isUsd ? 'USD' : 'TWD',
          shares: sh,
          price: entryPx,
          fx_rate: fx,
          tax_fee: fee,
          cash_flow_twd: -costTwd,
          realized_pnl_twd: null,
          realized_return_pct: null,
          note: `${card.meta.badge}：V24_SeqCat 官方建倉 Rank #${p.rank || idx + 1} (艙內 ${fmtNum(wPct, 1)}%${isUsd ? `・匯率 ${fx}` : ''})`,
        });
      });
    });

    newTxList.push({
      id: `tx_v24_init_${now}`,
      pod: 'AUTO',
      date: trancheA?.entry_date || '2026-11-01',
      action: '投入現金',
      ticker: '-',
      name: 'V24_SeqCat 4-Pod 帳戶本金',
      currency: 'TWD',
      shares: 0,
      price: 0,
      fx_rate: 1,
      tax_fee: 0,
      cash_flow_twd: baseCap,
      realized_pnl_twd: null,
      realized_return_pct: null,
      note: `V24_SeqCat 4-Pod 標準本金 ${fmtTwd(baseCap)}（${isShielded ? 'DualEnv 含盾實戰' : '純股 100%'}）`,
    });

    setTxHistory(newTxList);
    setDismissedSuggestions([]);
    setCustomEdits({});
    triggerNotice('✅ 已成功將帳本同步為 V24_SeqCat 4-Pod (A1/A2/B1/B2) 官方持倉！');
  };

  const handleManualCloudSave = async () => {
    try {
      await apiSaveComplementaryV3Portfolio({
        username,
        usd_fx: usdFx,
        tx_history: txHistory,
        dismissed_suggestions: dismissedSuggestions,
      });
      triggerNotice('💾 個人實戰帳本已同步儲存至雲端 Supabase 與本機！');
    } catch {
      triggerNotice('💾 已儲存至本機快取！');
    }
  };

  const handleExportBackup = () => {
    const blob = new Blob(
      [JSON.stringify({ username, usd_fx: usdFx, tx_history: txHistory, dismissed_suggestions: dismissedSuggestions }, null, 2)],
      { type: 'application/json' }
    );
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `v24_portfolio_${username}_${new Date().toISOString().split('T')[0]}.json`;
    a.click();
    URL.revokeObjectURL(url);
    triggerNotice('📤 已匯出 V24_SeqCat 帳本 JSON 備份檔！');
  };

  const handleImportBackup = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = (ev) => {
      try {
        const parsed = JSON.parse(String(ev.target?.result || '{}'));
        if (Array.isArray(parsed.tx_history) && parsed.tx_history.length > 0) {
          setTxHistory(parsed.tx_history);
          if (parsed.usd_fx) setUsdFx(Number(parsed.usd_fx));
          if (Array.isArray(parsed.dismissed_suggestions)) setDismissedSuggestions(parsed.dismissed_suggestions);
          triggerNotice('📥 已成功匯入 V24_SeqCat 歷史交易帳本！');
        } else {
          alert('匯入檔案格式無效：找不到 tx_history');
        }
      } catch {
        alert('JSON 檔案解析失敗');
      }
    };
    reader.readAsText(file);
    e.target.value = '';
  };

  const handleOpenAddPosition = () => {
    const today = data?.latest_data_date || new Date().toISOString().split('T')[0];
    setEditTxModal({
      open: true,
      isNew: true,
      id: `tx_v24_${Date.now()}`,
      pod: separatedTrancheSuggestions.nearestPodCode || 'A1',
      date: today,
      action: '買入',
      ticker: '',
      name: '',
      currency: 'USD',
      shares: '10',
      price: '',
      fx_rate: String(usdFx),
      tax_fee: '0',
      cash_flow_twd: '',
      realized_pnl_twd: '',
      realized_return_pct: '',
      note: `${(POD_META[separatedTrancheSuggestions.nearestPodCode] || POD_META.A1).badge}：手動輸入實戰成交價`,
    });
  };

  const handleOpenAddTx = () => {
    const today = data?.latest_data_date || new Date().toISOString().split('T')[0];
    setEditTxModal({
      open: true,
      isNew: true,
      id: `tx_v24_${Date.now()}`,
      pod: 'A1',
      date: today,
      action: '買入',
      ticker: '',
      name: '',
      currency: 'USD',
      shares: '',
      price: '',
      fx_rate: String(usdFx),
      tax_fee: '0',
      cash_flow_twd: '',
      realized_pnl_twd: '',
      realized_return_pct: '',
      note: '',
    });
  };

  const handleOpenEditTx = (tx) => {
    const isUsd = (tx.currency || 'USD') === 'USD';
    const inferredFx =
      !isUsd
        ? 1
        : Number(tx.fx_rate) > 15
          ? Number(tx.fx_rate)
          : Math.abs(Number(tx.cash_flow_twd || 0)) > 0 && Number(tx.shares) > 0 && Number(tx.price) > 0
            ? Math.round((Math.abs(Number(tx.cash_flow_twd)) / (Number(tx.shares) * Number(tx.price) + Number(tx.tax_fee || 0))) * 1000) / 1000
            : usdFx;
    setEditTxModal({
      open: true,
      isNew: false,
      id: tx.id,
      pod: inferTxPod(tx),
      date: tx.date || '',
      action: tx.action || '買入',
      ticker: tx.ticker || '',
      name: tx.name || '',
      currency: tx.currency || 'USD',
      shares: tx.shares !== undefined && tx.shares !== null ? String(tx.shares) : '',
      price: tx.price !== undefined && tx.price !== null ? String(tx.price) : '',
      fx_rate: String(inferredFx),
      tax_fee: tx.tax_fee !== undefined && tx.tax_fee !== null ? String(tx.tax_fee) : '0',
      cash_flow_twd: tx.cash_flow_twd !== undefined && tx.cash_flow_twd !== null ? String(tx.cash_flow_twd) : '',
      realized_pnl_twd: tx.realized_pnl_twd !== undefined && tx.realized_pnl_twd !== null ? String(tx.realized_pnl_twd) : '',
      realized_return_pct: tx.realized_return_pct !== undefined && tx.realized_return_pct !== null ? String(tx.realized_return_pct) : '',
      note: tx.note || '',
    });
  };

  const handleOpenEditHoldingPrice = (pos) => {
    const matchedTx =
      txHistory.find((t) => t.id === pos.latestBuyTxId) ||
      txHistory.find((t) => t.ticker === pos.ticker && ['買入', '買進', '加碼'].includes(t.action));
    if (matchedTx) {
      handleOpenEditTx(matchedTx);
    } else {
      handleOpenAddTx();
    }
  };

  const handleAutoCalcTx = () => {
    const s = parseFloat(editTxModal.shares) || 0;
    const p = parseFloat(editTxModal.price) || 0;
    const tf = parseFloat(editTxModal.tax_fee) || 0;
    const act = editTxModal.action;
    const isUsd = editTxModal.currency === 'USD';
    const fxIn = parseFloat(editTxModal.fx_rate);
    const fx = isUsd ? (Number.isFinite(fxIn) && fxIn > 15 ? fxIn : usdFx || 32.931) : 1.0;

    let cf = 0;
    if (['買入', '買進', '加碼'].includes(act)) {
      cf = Math.round(-(s * p * fx + (isUsd ? tf * fx : tf)));
      setEditTxModal((prev) => ({ ...prev, cash_flow_twd: String(cf), realized_pnl_twd: '', realized_return_pct: '' }));
    } else if (['賣出', '減持'].includes(act)) {
      cf = Math.round(s * p * fx - (isUsd ? tf * fx : tf));
      setEditTxModal((prev) => ({ ...prev, cash_flow_twd: String(cf) }));
    } else if (['投入現金', '存入', '入金'].includes(act)) {
      cf = Math.round((p > 0 ? p : s > 0 ? s : 0) * (isUsd ? fx : 1.0));
      setEditTxModal((prev) => ({ ...prev, cash_flow_twd: String(cf), realized_pnl_twd: '', realized_return_pct: '' }));
    } else if (['提出', '出金'].includes(act)) {
      cf = -Math.round((p > 0 ? p : s > 0 ? s : 0) * (isUsd ? fx : 1.0));
      setEditTxModal((prev) => ({ ...prev, cash_flow_twd: String(cf), realized_pnl_twd: '', realized_return_pct: '' }));
    }
  };

  const handleSaveTx = (e) => {
    e.preventDefault();
    if (!editTxModal.date || (!editTxModal.ticker && !editTxModal.name)) {
      alert('請填寫日期與標的代碼或名稱');
      return;
    }
    const tk = String(editTxModal.ticker || '-').trim().toUpperCase();
    const sh = parseFloat(editTxModal.shares) || 0;
    const px = parseFloat(editTxModal.price) || 0;
    const tf = parseFloat(editTxModal.tax_fee) || 0;
    const isUsd = editTxModal.currency === 'USD';
    const fxIn = parseFloat(editTxModal.fx_rate);
    const fx = isUsd ? (Number.isFinite(fxIn) && fxIn > 15 ? fxIn : usdFx || 32.931) : 1.0;
    let cf = editTxModal.cash_flow_twd !== '' ? parseFloat(editTxModal.cash_flow_twd) : NaN;
    if (!Number.isFinite(cf)) {
      if (['買入', '買進', '加碼'].includes(editTxModal.action)) {
        cf = -Math.round((sh * px + tf) * fx);
      } else if (['賣出', '減持'].includes(editTxModal.action)) {
        cf = Math.round((sh * px - tf) * fx);
      } else {
        cf = 0;
      }
    }

    const updatedTx = {
      id: editTxModal.id || `tx_v24_${Date.now()}`,
      pod: editTxModal.pod || inferTxPod({ ticker: tk, note: editTxModal.note }),
      date: editTxModal.date,
      action: editTxModal.action,
      ticker: tk || '-',
      name: (editTxModal.name || resolveDisplayName(tk, tk)).trim(),
      currency: editTxModal.currency || (tk.endsWith('.TW') ? 'TWD' : 'USD'),
      shares: sh,
      price: px,
      fx_rate: fx,
      tax_fee: tf,
      cash_flow_twd: cf,
      realized_pnl_twd: editTxModal.realized_pnl_twd !== '' ? parseFloat(editTxModal.realized_pnl_twd) : null,
      realized_return_pct: editTxModal.realized_return_pct !== '' ? parseFloat(editTxModal.realized_return_pct) : null,
      note: editTxModal.note.trim(),
    };

    setTxHistory((prev) =>
      editTxModal.isNew ? [updatedTx, ...prev] : prev.map((item) => (item.id === updatedTx.id ? updatedTx : item))
    );
    setEditTxModal((prev) => ({ ...prev, open: false }));
    triggerNotice(`✅ 已${editTxModal.isNew ? '新增' : '更新'}「${updatedTx.ticker} ${updatedTx.name}」交易明細！`);
  };

  const handleDeleteTx = (txId) => {
    if (!window.confirm('確定刪除此筆交易流水紀錄？刪除後持倉與現金將自動重算。')) return;
    setTxHistory((prev) => prev.filter((t) => t.id !== txId));
    triggerNotice('🗑️ 已刪除交易紀錄，部位已重算！');
  };

  const handleSaveCashModal = (e) => {
    e.preventDefault();
    const amt = parseFloat(cashAmountInput);
    if (!Number.isFinite(amt)) {
      alert('請輸入有效金額');
      return;
    }
    const today = new Date().toISOString().split('T')[0];
    const delta = cashAction === 'deposit' ? amt : amt - idleCash;
    setTxHistory((prev) => [
      {
        id: `tx_cash_${Date.now()}`,
        date: today,
        action: cashAction === 'deposit' ? '投入現金' : '調整資金',
        ticker: '-',
        name: '資金帳戶',
        currency: 'TWD',
        shares: 0,
        price: 0,
        tax_fee: 0,
        cash_flow_twd: Math.round(delta),
        realized_pnl_twd: null,
        realized_return_pct: null,
        note: cashAction === 'deposit' ? `追加投入 ${fmtTwd(amt)}` : `重設可用現金為 ${fmtTwd(amt)}`,
      },
      ...prev,
    ]);
    setCashModalOpen(false);
    setCashAmountInput('');
    triggerNotice('✅ 資金帳戶已更新！');
  };

  const handleConfirmExitModal = (e) => {
    e.preventDefault();
    if (!exitModal.pos) return;
    const pos = exitModal.pos;
    const sh = parseFloat(exitModal.shares);
    const px = parseFloat(exitModal.price);
    const feeInput = parseFloat(exitModal.tax_fee);
    if (!Number.isFinite(sh) || sh <= 0 || sh > pos.shares + 1e-4 || !Number.isFinite(px) || px <= 0) {
      alert('請輸入有效賣出股數與價格');
      return;
    }
    const act = sh >= pos.shares - 1e-4 ? '賣出' : '減持';
    const isUsd = pos.currency === 'USD';
    const fxIn = parseFloat(exitModal.fx_rate);
    const fx = isUsd ? (Number.isFinite(fxIn) && fxIn > 15 ? fxIn : usdFx) : 1;
    const fee = Number.isFinite(feeInput) && feeInput >= 0 ? feeInput : calcFee(pos.ticker, act, sh, px);
    const netCashTwd = Math.round((sh * px - fee) * fx);
    const costBasisTwd = (pos.cost_twd || pos.entry_price * pos.shares * fx) * Math.min(1, sh / Math.max(pos.shares, 1e-6));
    const netPnlTwd = Math.round(netCashTwd - costBasisTwd);
    const retPct = costBasisTwd > 0 ? Math.round((netPnlTwd / costBasisTwd) * 1000) / 10 : 0;
    const exitDate = exitModal.date || data?.latest_data_date || new Date().toISOString().split('T')[0];
    setTxHistory((prev) => [
      {
        id: `tx_sell_${Date.now()}`,
        pod: exitModal.pod || pos.primaryPod || 'LEGACY',
        date: exitDate,
        action: act,
        ticker: pos.ticker,
        name: pos.name,
        currency: pos.currency,
        shares: sh,
        price: px,
        fx_rate: fx,
        tax_fee: fee,
        cash_flow_twd: netCashTwd,
        realized_pnl_twd: netPnlTwd,
        realized_return_pct: retPct,
        note: `${exitModal.reason || `手動${act}`} ${pos.ticker} ${sh} 股${isUsd ? ` @ 匯率 ${fx}` : ''} (含匯差實現 ${fmtTwd(netPnlTwd)})`,
      },
      ...prev,
    ]);
    setExitModal({ open: false, pos: null, pod: '', shares: '', price: '', fx_rate: '', date: '', tax_fee: '0', reason: '手動平倉獲利了結' });
    triggerNotice(`🚪 已${act} ${pos.ticker} ${sh} 股（含匯差實現 ${fmtTwd(netPnlTwd)}）`);
  };

  // Normalized Equity Chart Series
  const chartData = useMemo(() => {
    const raw = data?.equity_curves || [];
    if (raw.length < 5) return { points: [], minY: 0.8, maxY: 2.0 };
    const startCutoffMap = {
      '2010': '2010-01-04',
      '2005': '2005-03-01',
      '5y': '2021-11-18',
      '2022': '2022-01-03',
      '2020': '2020-01-02',
      '2008': '2007-10-01',
    };
    const cut = startCutoffMap[chartWindow] || '2010-01-04';
    const endCut = chartWindow === '2008' ? '2009-12-31' : chartWindow === '2020' ? '2021-12-31' : chartWindow === '2022' ? '2023-06-30' : '2099-12-31';
    const sub = raw.filter((pt) => pt.d >= cut && pt.d <= endCut);
    if (sub.length < 5) return { points: [], minY: 0.8, maxY: 2.0 };

    const base = sub[0];
    const seriesKeys = ['v3_core', 'v7_cochamp', 'v3_champ', 'v7_lowturn', 'bb50_sa', 'bb70_q', 'spy', ...(chartShowTitan ? ['titan'] : [])];
    const pts = sub.map((row) => {
      const out = { d: row.d };
      seriesKeys.forEach((k) => {
        const rawVal = row[k] ?? row.v3_core ?? 1.0;
        const baseVal = base[k] ?? base.v3_core ?? 1.0;
        out[k] = Number(rawVal) / Math.max(Number(baseVal), 1e-6);
      });
      return out;
    });

    let lo = Infinity;
    let hi = -Infinity;
    pts.forEach((p) => {
      seriesKeys.forEach((k) => {
        const val = chartLogScale ? Math.log10(Math.max(p[k], 0.05)) : p[k];
        if (val < lo) lo = val;
        if (val > hi) hi = val;
      });
    });
    const pad = (hi - lo) * 0.08 || 0.1;
    return { points: pts, minY: lo - pad, maxY: hi + pad, keys: seriesKeys };
  }, [data, chartWindow, chartLogScale, chartShowTitan]);

  // Filtered Yearly History (with Tranche A/B filter)
  const filteredYearly = useMemo(() => {
    const yh = data?.yearly_history || [];
    const q = histSearch.trim().toUpperCase();
    const tf = histTrancheFilter || 'ALL';
    return yh
      .filter((row) => histYearFilter === 'ALL' || String(row.year) === String(histYearFilter))
      .map((row) => {
        const rbs = (row.rebalances || []).filter((rb) => {
          if (tf !== 'ALL') {
            const code = String(rb.tranche_code || (String(rb.tranche || '').includes('01') || String(rb.pod || '').includes('01') ? 'A' : 'B'));
            if (code !== tf) return false;
          }
          if (!q) return true;
          return (rb.picks || []).some(
            (pk) =>
              String(pk.ticker).toUpperCase().includes(q) ||
              String(pk.name || '').toUpperCase().includes(q)
          );
        });
        return { ...row, rebalances: rbs };
      })
      .filter((row) => (!q && tf === 'ALL') || (row.rebalances || []).length > 0);
  }, [data, histYearFilter, histSearch, histTrancheFilter]);

  // Active KPI Summary
  const kpis = data?.kpis || {};
  const core10 = kpis.v3_core?.era_2010_2026 || {};
  const coreEx26 = kpis.v3_core?.era_2010_2025_ex26 || {};
  const core05 = kpis.v3_core?.era_2005_2026 || {};
  const coreG1 = kpis.v3_core?.g1_2005_2015 || {};
  const coreG2 = kpis.v3_core?.g2_2016_2026 || {};
  const cochamp10 = kpis.v7_cochamp?.era_2010_2026 || {};
  const cochampEx26 = kpis.v7_cochamp?.era_2010_2025_ex26 || {};
  const cochamp05 = kpis.v7_cochamp?.era_2005_2026 || {};
  const cochampG1 = kpis.v7_cochamp?.g1_2005_2015 || {};
  const cochampG2 = kpis.v7_cochamp?.g2_2016_2026 || {};
  const champ10 = kpis.v3_champ?.era_2010_2026 || {};
  const champEx26 = kpis.v3_champ?.era_2010_2025_ex26 || {};
  const champ05 = kpis.v3_champ?.era_2005_2026 || {};
  const champG1 = kpis.v3_champ?.g1_2005_2015 || {};
  const champG2 = kpis.v3_champ?.g2_2016_2026 || {};
  const bb50sa = kpis.barbells?.bb50_sa?.era_2010_2026 || {};
  const bb50saEx26 = kpis.barbells?.bb50_sa?.era_2010_2025_ex26 || {};
  const bb50sa05 = kpis.barbells?.bb50_sa?.era_2005_2026 || {};
  const bb50co = kpis.barbells?.bb50_co_sa?.era_2010_2026 || {};
  const bb70q = kpis.barbells?.bb70_q?.era_2010_2026 || {};
  const bb50Spy = kpis.barbells?.bb50_spy_sa?.era_2010_2026 || {};
  const bb50Spy05 = kpis.barbells?.bb50_spy_sa?.era_2005_2026 || {};
  const spy10 = kpis.spy?.era_2010_2026 || {};
  const pa = data?.prosecutor_audit || {};
  const crashV16 = pa?.titan_crash_months?.sleeves?.V16_BIL_EXT || {};
  const crashV16Unsh = pa?.titan_crash_months?.sleeves?.V16_Unshld || {};
  const lowturn10 = kpis.v7_lowturn?.era_2010_2026 || {};

  const activeLensCards = useMemo(() => {
    if (engineLens === 'v7_cochamp') {
      return [
        { lbl: 'V24_SeqCat 純股無盾 (10–26)', val: `${cochamp10.cagr ?? 28.0}%`, sub: `${cochamp10.mult ?? '--'}x ｜ Ex26 ${cochampEx26.cagr ?? '--'}% (vs SPY ${spy10.cagr ?? '--'}%)`, col: '#FDE047' },
        { lbl: '05–26 全22年 & G1/G2', val: `${cochamp05.cagr ?? '--'}%`, sub: `G1 ${cochampG1.cagr ?? '--'}% / G2 ${cochampG2.cagr ?? '--'}% (雙世代全穿)`, col: '#38BDF8' },
        { lbl: '無槓桿原生回撤 (10–26)', val: `mMDD ${cochamp10.m_mdd ?? '--'}%`, sub: `dMDD ${cochamp10.d_mdd ?? '--'}% ｜ 4-Pod 雙月錯開 H=2M`, col: '#FBBF24' },
        { lbl: 'Sharpe / Calmar / 槓鈴', val: `${cochamp10.sharpe ?? '--'} / ${cochamp10.calmar ?? '--'}`, sub: `50/50 泰坦 R28 × 純股 ${bb50co.cagr ?? '--'}%`, col: '#A78BFA' },
        { lbl: 'vs 泰坦 R28 正交度', val: `ExSPY +${kpis.v7_cochamp?.corr_ex_spy_vs_titan ?? 0.28}`, sub: `每日重疊 ${kpis.v7_cochamp?.mean_weight_overlap_pct ?? 0.33}% ｜ 當期 ${kpis.v3_core?.active_overlap_count ?? 0} 檔重疊`, col: '#6EE7B7' },
      ];
    }
    if (engineLens === 'v3_champ') {
      return [
        { lbl: 'V24_T24_IO60 備案 (10–26)', val: `${champ10.cagr ?? 24.53}%`, sub: `${champ10.mult ?? '--'}x ｜ Ex26 ${champEx26.cagr ?? 24.16}% (-17 DOF 純籌碼)`, col: '#34D399' },
        { lbl: '05–26 全22年實股年化', val: `${champ05.cagr ?? '--'}%`, sub: `G1 ${champG1.cagr ?? '--'}% / G2 ${champG2.cagr ?? '--'}%`, col: '#38BDF8' },
        { lbl: '10–26 mMDD / dMDD', val: `${champ10.m_mdd ?? -12.33}% / ${champ10.d_mdd ?? '--'}%`, sub: `DualEnv MA100/200 內生護盾`, col: '#FBBF24' },
        { lbl: 'Sharpe / Sortino / Calmar', val: `${champ10.sharpe ?? '--'} / ${champ10.sortino ?? '--'} / ${champ10.calmar ?? '--'}`, sub: `3x 摩擦達 20.74% ｜ Jackknife 最強`, col: '#A78BFA' },
        { lbl: '實股曝險與低重疊', val: `${kpis.v3_champ?.avg_exposure_pct ?? 91.0}% 均曝險`, sub: `均值重疊 ${kpis.v3_champ?.mean_weight_overlap_pct ?? 0.39}%`, col: '#6EE7B7' },
      ];
    }
    if (engineLens === 'barbell_50') {
      return [
        { lbl: '50/50 泰坦 R28×V24 (SA)', val: `${bb50sa.cagr ?? '--'}%`, sub: `${bb50sa.mult ?? '--'}x ｜ Ex26 ${bb50saEx26.cagr ?? '--'}% ｜ 70/30 Q 達 ${bb70q.cagr ?? '--'}%`, col: '#F59E0B' },
        { lbl: '05–26 全22年槓鈴年化', val: `${bb50sa05.cagr ?? 34.01}%`, sub: `mMDD ${bb50sa05.m_mdd ?? -11.99}% ｜ 同比例 Titan+SPY ${bb50Spy05.cagr ?? '--'}%`, col: '#38BDF8' },
        { lbl: '10–26 mMDD / dMDD', val: `${bb50sa.m_mdd ?? '--'}% / ${bb50sa.d_mdd ?? '--'}%`, sub: `遠勝單跑 Titan R28 (${kpis.titan_official?.era_2010_2026?.m_mdd ?? -22.58}%)`, col: '#34D399' },
        { lbl: 'Sharpe / Calmar', val: `${bb50sa.sharpe ?? '--'} / ${bb50sa.calmar ?? '--'}`, sub: `2010–26 ${bb50sa.win_yrs ?? '--'} 勝年`, col: '#A78BFA' },
        { lbl: 'vs 泰坦 R28 互補度', val: `重疊 ${kpis.v3_core?.mean_weight_overlap_pct ?? 0.36}%`, sub: `ExSPY +${kpis.v3_core?.corr_ex_spy_vs_titan ?? 0.26} ｜ 當期 ${kpis.v3_core?.active_overlap_count ?? 0} 檔重疊`, col: '#6EE7B7' },
      ];
    }
    return [
      { lbl: 'V24_SeqCat 純現金含盾 (10–26)', val: `${core10.cagr ?? 25.2}%`, sub: `${core10.mult ?? '--'}x ｜ Ex26 ${coreEx26.cagr ?? 23.35}% (純股 ${cochamp10.cagr ?? '--'}%)`, col: '#34D399' },
      { lbl: '05–26 全22年 & G1/G2', val: `${core05.cagr ?? 23.14}%`, sub: `G1 ${coreG1.cagr ?? '--'}% / G2 ${coreG2.cagr ?? '--'}% (4-Pod H=2M)`, col: '#38BDF8' },
      { lbl: '10–26 mMDD / dMDD', val: `${core10.m_mdd ?? -12.62}% / ${core10.d_mdd ?? '--'}%`, sub: `DualEnv MA100/200 內生純現金 0% 防守 (+1D 延遲)`, col: '#FBBF24' },
      { lbl: 'Sharpe / Calmar & 換倉', val: `${core10.sharpe ?? '--'} / ${core10.calmar ?? '--'}`, sub: `${core10.win_yrs ?? '--'} 正報酬年 ｜ 換護盾 ${kpis.v3_core?.shield_switches_per_yr ?? 5.7} 次/年`, col: '#A78BFA' },
      { lbl: 'vs 泰坦 R28 正交度', val: `ExSPY +${kpis.v3_core?.corr_ex_spy_vs_titan ?? 0.26}`, sub: `每日重疊 ${kpis.v3_core?.mean_weight_overlap_pct ?? 0.36}% ｜ -16 DOF 極簡化`, col: '#6EE7B7' },
    ];
  }, [
    engineLens, core10, coreEx26, core05, coreG1, coreG2, cochamp10, cochampEx26, cochamp05, cochampG1, cochampG2,
    champ10, champEx26, champ05, champG1, champG2, bb50sa, bb50saEx26, bb50sa05, bb50co, bb70q,
    bb50Spy, bb50Spy05, spy10, kpis, crashV16, crashV16Unsh,
  ]);

  const renderSingleHoldingsTable = (rows, options = {}) => {
    const { showBilRow = false, weightField = 'actual_mtm_weight_pct', initField = 'init_target_weight_pct', tableNote = null } = options;
    const usCnt = rows.filter((x) => x.market === 'US').length;
    const twCnt = rows.filter((x) => x.market === 'TW').length;
    const sumMtm = rows.reduce((s, x) => s + Number(x[weightField] ?? x.actual_mtm_weight_pct ?? 0), 0);
    const sumInit = rows.reduce((s, x) => s + Number(x[initField] ?? x.init_target_weight_pct ?? x.tranche_weight_pct ?? 0), 0);
    const bilPct = showBilRow ? Number(shieldStatus.cash_bil_pct ?? Math.max(0, 100 - sumMtm)) : Math.max(0, 100 - sumMtm);
    return (
      <div style={{ overflowX: 'auto' }}>
        <table className="custom-table" style={{ width: '100%', fontSize: '0.8rem' }}>
          <thead>
            <tr>
              <th>#</th>
              <th>標的 &amp; 梯隊</th>
              <th>市場 / 行業</th>
              <th style={{ textAlign: 'right' }}>{showBilRow ? '含盾實重 MtM%' : '純股權重 MtM%'}</th>
              <th style={{ textAlign: 'right' }}>{showBilRow ? '純股基準%' : '梯內初重%'}</th>
              <th style={{ textAlign: 'right' }}>進場開盤日</th>
              <th style={{ textAlign: 'right' }}>進場開盤價</th>
              <th style={{ textAlign: 'right' }}>最新現價</th>
              <th style={{ textAlign: 'right' }}>股價報酬</th>
              <th style={{ textAlign: 'right' }}>V24 合意Z / 正交因子</th>
              <th style={{ textAlign: 'center' }}>泰坦重疊</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((m, idx) => {
              const isUp = Number(m.price_ret_pct) >= 0;
              const podTag = m.pod_tag || (m.tranche_code === 'A' ? '1號A梯' : m.tranche_code === 'B' ? '22號B梯' : '');
              const curW = Number(m[weightField] ?? m.actual_mtm_weight_pct ?? 0);
              const baseW = Number(m[initField] ?? m.init_target_weight_pct ?? m.tranche_weight_pct ?? 0);
              return (
                <tr key={`${m.ticker}_${m.tranche_code || idx}`}>
                  <td><strong>{m.rank ?? idx + 1}</strong></td>
                  <td>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                      <StockChartButton
                        ticker={m.ticker}
                        name={m.name}
                        trade={{ entry_date: m.entry_date || m.earliest_entry_date, entry_price: m.avg_entry_price ?? m.entry_price, exit_date: '持有中', exit_price: m.current_price }}
                      />
                      <div>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '5px', flexWrap: 'wrap' }}>
                          <span style={{ fontWeight: 'bold', fontSize: '0.88rem', color: m.market === 'TW' ? '#FDE047' : '#93C5FD' }}>{m.ticker}</span>
                          {podTag && (
                            <span style={{ fontSize: '0.66rem', color: '#E0F2FE', background: 'rgba(56,189,248,0.16)', border: '1px solid rgba(56,189,248,0.35)', padding: '1px 5px', borderRadius: '4px' }}>
                              {podTag}
                            </span>
                          )}
                          <span style={{ fontSize: '0.66rem', color: String(m.action || '').includes('新進') ? '#34D399' : '#94A3B8', border: `1px solid ${String(m.action || '').includes('新進') ? 'rgba(52,211,153,0.4)' : 'rgba(148,163,184,0.28)'}`, padding: '1px 5px', borderRadius: '4px' }}>
                            {m.action || '持有中'}
                          </span>
                        </div>
                        <div style={{ fontSize: '0.73rem', color: '#CBD5E1' }}>{m.name}</div>
                      </div>
                    </div>
                  </td>
                  <td style={{ fontSize: '0.74rem' }}>{m.market} ・ {m.sector}</td>
                  <td style={{ textAlign: 'right', fontFamily: 'monospace', fontWeight: 'bold', color: '#34D399', fontSize: '0.9rem' }}>
                    {fmtNum(curW, 2)}%
                  </td>
                  <td style={{ textAlign: 'right', fontFamily: 'monospace', color: '#94A3B8' }}>
                    {fmtNum(baseW, 2)}%
                  </td>
                  <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{m.entry_date || m.earliest_entry_date}</td>
                  <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{fmtNum(m.avg_entry_price ?? m.entry_price, 2)}</td>
                  <td style={{ textAlign: 'right', fontFamily: 'monospace', fontWeight: 'bold' }}>{fmtNum(m.current_price, 2)}</td>
                  <td style={{ textAlign: 'right', fontFamily: 'monospace', fontWeight: 'bold', color: isUp ? '#F87171' : '#34D399' }}>
                    {fmtPct(m.price_ret_pct)}
                  </td>
                  <td style={{ textAlign: 'right', fontFamily: 'monospace', fontSize: '0.71rem', color: '#CBD5E1' }}>
                    <strong style={{ color: '#FDE047' }}>{fmtNum(m.composite, 2)}</strong>
                    <div style={{ color: '#94A3B8' }}>
                      {m.market === 'US'
                        ? `SHY${fmtNum(m.z_shy_noa, 1)} Can${fmtNum(m.z_can_nofip, 1)} Acq${fmtNum(m.z_acq, 1)} OpL${fmtNum(m.z_oplev, 1)} Rev${fmtNum(m.z_rev21, 1)}`
                        : `Cb${fmtNum(m.z_cbop, 1)} Acq${fmtNum(m.z_acq, 1)} Grw${fmtNum(m.z_grw, 1)} OpL${fmtNum(m.z_oplev, 1)} Can${fmtNum(m.z_can_nofip, 1)}`}
                    </div>
                  </td>
                  <td style={{ textAlign: 'center', fontWeight: 'bold' }}>{m.in_titan_active ? '⚠️ 重疊' : '✅ 0 重疊'}</td>
                </tr>
              );
            })}
            {showBilRow && bilPct > 0.1 && (
              bilReserveMode === 'twd_cash' ? (
                <tr style={{ background: 'rgba(245,158,11,0.08)' }}>
                  <td>💵</td>
                  <td>
                    <strong style={{ color: '#FDE047' }}>純現金防守 (0%・無 BIL/GLD)</strong>
                    <div style={{ fontSize: '0.71rem', color: '#CBD5E1' }}>
                      dd252 動態護盾避險水位（實股曝險 {fmtNum(shieldStatus.exposure_pct, 1)}% ｜ dd252 {fmtNum(shieldStatus.dd252_pct, 2)}% ｜ sv10 {fmtNum(shieldStatus.sv10_pct, 2)}%）
                    </div>
                  </td>
                  <td style={{ fontSize: '0.74rem', color: '#FDE047' }}>TWD/USD ・ Pure Cash 0%</td>
                  <td style={{ textAlign: 'right', fontFamily: 'monospace', fontWeight: 'bold', color: '#FDE047', fontSize: '0.9rem' }}>
                    {fmtNum(bilPct, 2)}%
                  </td>
                  <td style={{ textAlign: 'right', fontFamily: 'monospace', color: '#94A3B8' }}>0.00%</td>
                  <td colSpan={6} style={{ fontSize: '0.74rem', color: '#FDE047' }}>
                    💵 護盾啟用自動保留純現金防守（0% 利率・不買 BIL/GLD，免換匯摩擦）；待波動/回撤收斂後自動還原至 100% 股票倉位
                  </td>
                </tr>
              ) : (
                <tr style={{ background: 'rgba(245,158,11,0.08)' }}>
                  <td>🛡️</td>
                  <td>
                    <strong style={{ color: '#FBBF24' }}>BIL (美國短期國庫券)</strong>
                    <div style={{ fontSize: '0.71rem', color: '#CBD5E1' }}>
                      dd252 動態護盾避險水位（實股曝險 {fmtNum(shieldStatus.exposure_pct, 1)}% ｜ dd252 {fmtNum(shieldStatus.dd252_pct, 2)}% ｜ sv10 {fmtNum(shieldStatus.sv10_pct, 2)}%）
                    </div>
                  </td>
                  <td style={{ fontSize: '0.74rem', color: '#FDE047' }}>US ・ Cash/T-Bill</td>
                  <td style={{ textAlign: 'right', fontFamily: 'monospace', fontWeight: 'bold', color: '#FBBF24', fontSize: '0.9rem' }}>
                    {fmtNum(bilPct, 2)}%
                  </td>
                  <td style={{ textAlign: 'right', fontFamily: 'monospace', color: '#94A3B8' }}>0.00%</td>
                  <td colSpan={6} style={{ fontSize: '0.74rem', color: '#FDE047' }}>
                    🛡️ 護盾啟用自動停泊 BIL 領息抗震；待波動/回撤收斂後自動還原至 100% 股票倉位
                  </td>
                </tr>
              )
            )}
            <tr style={{ background: 'rgba(16,185,129,0.08)', fontWeight: 'bold' }}>
              <td colSpan={3} style={{ color: '#6EE7B7' }}>合計（{rows.length} 檔雙梯精選：{usCnt} 美股 ＋ {twCnt} 台股）</td>
              <td style={{ textAlign: 'right', fontFamily: 'monospace', color: '#34D399' }}>
                {fmtNum(showBilRow ? sumMtm + bilPct : sumMtm, 2)}%
              </td>
              <td style={{ textAlign: 'right', fontFamily: 'monospace', color: '#94A3B8' }}>{fmtNum(sumInit, 2)}%</td>
              <td colSpan={6} style={{ fontSize: '0.74rem', color: '#94A3B8' }}>
                {tableNote || `🗓️ 雙梯於每月 1 號 (A梯) & 22 號 (B梯) 與泰坦同步調倉${!showBilRow && bilPct > 0.15 ? `（含現金尾差 ${fmtNum(bilPct, 2)}%）` : ''}`}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    );
  };

  // Interactive SVG Polyline Path Generator
  const renderEquitySvg = () => {
    const { points, minY, maxY } = chartData;
    if (!points || points.length < 2) return null;
    const W = 1000;
    const H = 310;
    const padL = 56;
    const padR = 18;
    const padT = 18;
    const padB = 30;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;

    const toX = (i) => padL + (i / (points.length - 1)) * plotW;
    const toY = (v) => {
      const val = chartLogScale ? Math.log10(Math.max(v, 0.05)) : v;
      return padT + (1 - (val - minY) / Math.max(maxY - minY, 1e-6)) * plotH;
    };

    const mkPath = (k) =>
      points.map((pt, i) => `${i === 0 ? 'M' : 'L'}${toX(i).toFixed(1)},${toY(pt[k]).toFixed(1)}`).join(' ');

    const seriesMeta = [
      { key: 'bb70_q', label: `70/30 泰坦 R28×V24 (${bb70q.cagr ?? '--'}%)`, color: '#F59E0B', width: 2.1 },
      { key: 'bb50_sa', label: `50/50 泰坦 R28×V24 (${bb50sa.cagr ?? '--'}%)`, color: '#38BDF8', width: 2.5 },
      { key: 'v3_core', label: `V24_SeqCat 純現金含盾 (${core10.cagr ?? '--'}%)`, color: '#34D399', width: 3.0 },
      { key: 'v7_lowturn', label: `V24_M12 月頻備案 (${lowturn10.cagr ?? '--'}%)`, color: '#FB7185', width: 1.5, dash: '2,2' },
      { key: 'v3_champ', label: `V24_IO60 (-17 DOF ${champ10.cagr ?? '--'}%)`, color: '#A78BFA', width: 1.9 },
      { key: 'v7_cochamp', label: `V24_SeqCat 純股無盾 (${cochamp10.cagr ?? '--'}%)`, color: '#FDE047', width: 2.0, dash: '3,2' },
      { key: 'spy', label: `SPY 大盤 (${spy10.cagr ?? '--'}%)`, color: '#94A3B8', width: 1.5, dash: '4,4' },
      ...(chartShowTitan ? [{ key: 'titan', label: 'Global Titan R28-CASH0 (純現金0%)', color: '#F43F5E', width: 1.8, dash: '6,3' }] : []),
    ];

    const yTicks = [0, 0.25, 0.5, 0.75, 1.0].map((frac) => {
      const yRaw = minY + frac * (maxY - minY);
      const mult = chartLogScale ? Math.pow(10, yRaw) : yRaw;
      return { y: padT + (1 - frac) * plotH, lbl: `${mult >= 10 ? mult.toFixed(0) : mult.toFixed(1)}x` };
    });

    const hoverPt = chartHoverIdx !== null && points[chartHoverIdx] ? points[chartHoverIdx] : points[points.length - 1];

    const handleMouseMove = (e) => {
      if (!svgRef.current) return;
      const rect = svgRef.current.getBoundingClientRect();
      const relX = ((e.clientX - rect.left) / rect.width) * W;
      const frac = Math.max(0, Math.min(1, (relX - padL) / plotW));
      setChartHoverIdx(Math.round(frac * (points.length - 1)));
    };

    return (
      <div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.85rem', fontSize: '0.75rem', marginBottom: '0.5rem', alignItems: 'center' }}>
          <span style={{ color: '#94A3B8' }}>日期：<strong style={{ color: '#F8FAFC' }}>{hoverPt?.d}</strong></span>
          {seriesMeta.map((s) => (
            <span key={s.key} style={{ display: 'inline-flex', alignItems: 'center', gap: '4px', color: s.color, fontWeight: 'bold' }}>
              <span style={{ width: '12px', height: '3px', background: s.color, display: 'inline-block' }} />
              {s.label}: <span style={{ fontFamily: 'monospace' }}>{hoverPt ? `${hoverPt[s.key].toFixed(2)}x (${((hoverPt[s.key] - 1) * 100).toFixed(1)}%)` : '--'}</span>
            </span>
          ))}
        </div>

        <svg
          ref={svgRef}
          viewBox={`0 0 ${W} ${H}`}
          onMouseMove={handleMouseMove}
          onMouseLeave={() => setChartHoverIdx(null)}
          style={{ width: '100%', height: '310px', background: 'rgba(15,23,42,0.55)', borderRadius: '8px', border: '1px solid rgba(255,255,255,0.08)', cursor: 'crosshair' }}
        >
          {yTicks.map((t, i) => (
            <g key={i}>
              <line x1={padL} y1={t.y} x2={W - padR} y2={t.y} stroke="rgba(148,163,184,0.14)" strokeDasharray="3,3" />
              <text x={padL - 6} y={t.y + 4} textAnchor="end" fill="#94A3B8" fontSize="11" fontFamily="monospace">{t.lbl}</text>
            </g>
          ))}
          {[0, 0.25, 0.5, 0.75, 1].map((f, i) => {
            const idxPt = Math.min(points.length - 1, Math.round(f * (points.length - 1)));
            return (
              <text key={i} x={toX(idxPt)} y={H - 8} textAnchor="middle" fill="#94A3B8" fontSize="10" fontFamily="monospace">
                {points[idxPt]?.d?.slice(0, 7)}
              </text>
            );
          })}
          {seriesMeta.map((s) => (
            <path
              key={s.key}
              d={mkPath(s.key)}
              fill="none"
              stroke={s.color}
              strokeWidth={s.width}
              strokeDasharray={s.dash || 'none'}
            />
          ))}
          {chartHoverIdx !== null && (
            <line
              x1={toX(chartHoverIdx)}
              y1={padT}
              x2={toX(chartHoverIdx)}
              y2={H - padB}
              stroke="rgba(248,250,252,0.45)"
              strokeDasharray="3,3"
            />
          )}
        </svg>
      </div>
    );
  };

  return (
    <div className="global-sovereign-dashboard" style={{ paddingBottom: '3rem', display: 'flex', flexDirection: 'column', gap: '1.15rem' }}>
      {feedbackMsg && (
        <div style={{
          position: 'fixed', bottom: '24px', right: '24px', zIndex: 9999,
          background: 'rgba(16, 185, 129, 0.95)', color: '#FFF', padding: '0.75rem 1.2rem',
          borderRadius: '8px', fontWeight: 'bold', boxShadow: '0 8px 25px rgba(0,0,0,0.45)',
        }}>
          {feedbackMsg}
        </div>
      )}

      {/* =================================================================
          Layer 1 — Conclusion-First 5-Second Executive Banner
         ================================================================= */}
      {(() => {
        const expPct = Number(shieldStatus.exposure_pct ?? 100);
        const cashPct = Number(shieldStatus.cash_bil_pct ?? Math.max(0, 100 - expPct));
        const macroKill = Boolean(shieldStatus.macro_double_kill_active);
        const isFullShield = expPct <= 1;
        const heroMode = isFullShield ? 'shield' : 'offense';
        const selectedHeroPod = POD_ORDER.includes(heroTrancheTab)
          ? subPods.find((sp) => sp.pod_code === heroTrancheTab)
          : null;
        const heroPicksRaw = selectedHeroPod ? selectedHeroPod.picks || [] : mergedHoldings;
        const heroPicks = heroPicksRaw.map((p) => {
          const wPct =
            heroTrancheTab === 'merged'
              ? Number(p.actual_mtm_weight_pct ?? p.total_weight_pct ?? 0)
              : Number(p.actual_mtm_weight_pct ?? p.tranche_weight_pct ?? 0);
          return {
            ticker: p.ticker,
            name: resolveDisplayName(p.ticker, p.name),
            weightPct: wPct,
            weightLabel: heroTrancheTab === 'merged' ? `含盾實佔 (${p.pod_tag || 'V24'})` : `${heroTrancheTab} 含盾`,
            entryPrice: p.entry_price ?? p.avg_entry_price,
            currentPrice: p.current_price,
            retPct: p.period_ret_pct ?? p.price_ret_pct,
            badge: p.action || p.pod_tag || heroTrancheTab,
            badgeTone: String(p.action || '').includes('新進') ? 'emerald' : 'cyan',
          };
        });
        const heroBars = [
          ...POD_ORDER.map((pc) => {
            const pObj = subPods.find((sp) => sp.pod_code === pc);
            const meta = POD_META[pc];
            return { label: `${meta.badge}`, pct: Number(pObj?.exposure_pct ?? 0), color: meta.color };
          }),
          ...(cashPct > 0.1 ? [{ label: '💵 純現金護盾', pct: cashPct, color: '#F59E0B' }] : []),
        ];
        return (
          <ActionSummaryBanner
            title="全球互補戰艦 V24_SeqCat"
            statusBadge={
              isFullShield
                ? '🛡️ 護盾全避險 0%'
                : shieldStatus.below_dual_envelope
                ? `⚠️ DualEnv 降倉 · 實股 ${expPct.toFixed(1)}% / 現金 ${cashPct.toFixed(1)}%`
                : `🟢 4-Pod 滿倉運行 · 實股 ${expPct.toFixed(1)}%`
            }
            statusTone={isFullShield ? 'amber' : shieldStatus.below_dual_envelope ? 'amber' : 'emerald'}
            kpis={[
              { label: '最新美/台股', value: `${data?.latest_us_date || '-'} / ${data?.latest_tw_date || '-'}` },
              { label: '實盤帳戶淨值', value: fmtTwd(totalNetAssetsTwd) },
              { label: '累積損益', value: fmtPct(totalNetProfitPct) },
              { label: '10-26 回測 CAGR', value: `${core10.cagr ?? 25.2}%` },
            ]}
            mode={heroMode}
            shieldTitle={
              isFullShield
                ? '🛡️ DualEnv MA100/200 護盾全開 — 0% 持股 / 100% 現金待機'
                : shieldStatus.below_dual_envelope
                ? `⚠️ DualEnv MA100/200 包絡降倉（實股 ${expPct.toFixed(1)}%，保留 ${cashPct.toFixed(1)}% 現金）`
                : `🟢 V24 4-Pod 雙月輪動正常運行中（實股 ${expPct.toFixed(1)}% / 現金 ${cashPct.toFixed(1)}%）`
            }
            shieldSummary={
              `DualEnv MA100(${fmtPct(shieldStatus.ma100_dist_pct ?? 0)}) / MA200(${fmtPct(shieldStatus.ma200_dist_pct ?? 0)}) ・ dd63 ${fmtNum(shieldStatus.dd63_pct, 2)}% ・ dd252 ${fmtNum(shieldStatus.dd252_pct, 2)}% ・ 4-Pod 共 ${mergedHoldings.length} 檔（-16 DOF 純內生零 VIX 開關）。`
            }
            exposurePct={expPct}
            breakdownBars={heroBars}
            diagnostics={[
              { label: 'dd63 / dd252', value: `${fmtNum(shieldStatus.dd63_pct, 1)}% / ${fmtNum(shieldStatus.dd252_pct, 1)}%`, tone: Number(shieldStatus.dd252_pct) < -8 ? 'amber' : 'slate' },
              { label: 'MA100 / MA200', value: `${shieldStatus.below_ma100 ? '破' : '守'} / ${shieldStatus.below_ma200 ? '破' : '守'}`, tone: shieldStatus.below_dual_envelope ? 'amber' : 'emerald' },
              { label: '架構 / 延遲', value: `4-Pod H=2M · +1D`, tone: 'emerald' },
            ]}
            nextRebalText={`下次輪動 ${nextRebalCountdown.trancheLabel} (${nextRebalCountdown.next}) · 倒數 ${nextRebalCountdown.days} 天`}
            picksTitle={
              selectedHeroPod
                ? `${POD_META[heroTrancheTab].badge} 當期 5 檔（${selectedHeroPod.entry_date || '-'} 進場 · 下次 ${selectedHeroPod.next_rebal_date || '-'}）`
                : `目前應買／實戰合併持股清單 (${mergedHoldings.length} 檔)`
            }
            picks={heroPicks}
            rightHeaderExtra={
              <div style={{ display: 'flex', gap: '3px', background: 'rgba(15,23,42,0.75)', padding: '3px', borderRadius: '6px', flexWrap: 'wrap' }}>
                {[
                  { id: 'merged', label: `合併 ${mergedHoldings.length}檔`, color: '#10B981' },
                  ...POD_ORDER.map((pc) => ({ id: pc, label: pc, color: POD_META[pc].color })),
                ].map((t) => (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => setHeroTrancheTab(t.id)}
                    style={{
                      border: 'none',
                      borderRadius: '4px',
                      padding: '3px 8px',
                      fontSize: '0.72rem',
                      fontWeight: 700,
                      cursor: 'pointer',
                      background: heroTrancheTab === t.id ? t.color : 'transparent',
                      color: heroTrancheTab === t.id ? '#0F172A' : '#94A3B8',
                    }}
                  >
                    {t.label}
                  </button>
                ))}
              </div>
            }
            onJumpToExecution={() => ledgerSectionRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })}
          />
        );
      })()}

      {/* =================================================================
          1. 帳戶操作工具與實盤概況 (Strategy Backtest + Live User Account)
         ================================================================= */}
      <div className="glass-card" style={{ padding: '1rem 1.25rem', borderTop: '3px solid #10B981' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '0.8rem', marginBottom: '0.85rem' }}>
          <div style={{ flex: '1 1 520px' }}>
            <h3 style={{ margin: 0, color: '#34D399', fontSize: '1.22rem', display: 'flex', alignItems: 'center', gap: '0.45rem', flexWrap: 'wrap' }}>
              🛡️ {data?.strategy_name}
              <span style={{ fontSize: '0.72rem', background: sourceBadge === 'local_api' ? 'rgba(16,185,129,0.2)' : 'rgba(59,130,246,0.2)', color: sourceBadge === 'local_api' ? '#6EE7B7' : '#93C5FD', padding: '2px 8px', borderRadius: '99px', border: '1px solid rgba(16,185,129,0.35)' }}>
                {sourceBadge === 'local_api' ? '🟢 直連本機 tw_stock.db 實時報價' : sourceBadge === 'supabase_cache' ? '☁️ Supabase 雲端同步快照' : '📦 內建出廠快照'}
              </span>
            </h3>
            <div style={{ fontSize: '0.79rem', color: '#CBD5E1', marginTop: '0.35rem' }}>{data?.strategy_subtitle}</div>
            <div style={{ fontSize: '0.73rem', color: '#94A3B8', marginTop: '0.2rem' }}>
              股池規格：{data?.universe_desc} ｜ 美股最新: <strong>{data?.latest_us_date}</strong> ・ 台股最新: <strong>{data?.latest_tw_date}</strong>
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '0.55rem', flexWrap: 'wrap' }}>
            <div style={{ display: 'inline-flex', alignItems: 'center', gap: '4px', background: 'rgba(0,0,0,0.3)', padding: '0.28rem 0.55rem', borderRadius: '6px' }}>
              <label style={{ fontSize: '0.76rem', color: '#94A3B8', display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
                USD/TWD
                <input
                  type="number"
                  step="0.01"
                  value={usdFx}
                  onChange={(e) => setUsdFx(parseFloat(e.target.value) || 32.931)}
                  style={{ width: '58px', background: 'transparent', border: 'none', color: '#FDE047', fontWeight: 'bold', textAlign: 'right' }}
                />
              </label>
              {data?.latest_usdtwd && Math.abs(Number(data.latest_usdtwd) - Number(usdFx)) > 0.02 && (
                <button
                  type="button"
                  onClick={() => {
                    setUsdFx(Number(data.latest_usdtwd));
                    triggerNotice(`💱 已帶入最新 USD/TWD 匯率 ${data.latest_usdtwd}`);
                  }}
                  style={{ border: '1px solid rgba(56,189,248,0.4)', background: 'rgba(56,189,248,0.16)', color: '#7DD3FC', fontSize: '0.68rem', padding: '1px 5px', borderRadius: '4px', cursor: 'pointer' }}
                  title={`最新市場匯率 (${data.latest_usdtwd_date || ''})`}
                >
                  帶入{data.latest_usdtwd}
                </button>
              )}
            </div>
            <button type="button" className="btn btn-secondary" onClick={() => { setCashAction('deposit'); setCashModalOpen(true); }} style={{ fontSize: '0.78rem', padding: '0.38rem 0.75rem' }}>
              💰 資金存入 / 調整
            </button>
            <button type="button" className="btn" onClick={() => loadDashboard(false)} disabled={loading} style={{ fontSize: '0.78rem', padding: '0.38rem 0.8rem' }}>
              {loading ? <span className="loader" style={{ width: '11px', height: '11px', borderWidth: '2px' }} /> : '🔄 同步最新報價'}
            </button>
            {onTriggerScraper && (
              <button type="button" className="btn btn-secondary" onClick={onTriggerScraper} disabled={isScraperRunning} style={{ fontSize: '0.78rem', padding: '0.38rem 0.75rem' }}>
                {isScraperRunning ? '⏳ 抓盤中...' : '📥 抓取今日收盤'}
              </button>
            )}
          </div>
        </div>

        {/* Engine Lens Switcher */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.6rem', marginBottom: '0.75rem' }}>
          <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap', background: 'rgba(0,0,0,0.35)', padding: '4px', borderRadius: '8px' }}>
            {[
              { id: 'v3_core', label: `🏆 V24_SeqCat 純現金含盾 (${core10.cagr ?? '--'}% / mMDD ${core10.m_mdd ?? '--'}%)` },
              { id: 'v7_cochamp', label: `🚀 V24_SeqCat 純股無盾 (${cochamp10.cagr ?? '--'}% / Cal ${cochamp10.calmar ?? '--'})` },
              { id: 'v3_champ', label: `🧬 V24_IO60 -17 DOF (${champ10.cagr ?? '--'}% / mMDD ${champ10.m_mdd ?? '--'}%)` },
              { id: 'barbell_50', label: `⚡ 50/50 泰坦 R28×V24 (${bb50sa05.cagr ?? '--'}% / mMDD ${bb50sa05.m_mdd ?? '--'}%)` },
            ].map((l) => (
              <button
                key={l.id}
                type="button"
                onClick={() => setEngineLens(l.id)}
                style={{
                  border: 'none',
                  borderRadius: '6px',
                  padding: '0.34rem 0.75rem',
                  fontSize: '0.76rem',
                  fontWeight: 'bold',
                  cursor: 'pointer',
                  background: engineLens === l.id ? 'linear-gradient(135deg, #10B981, #059669)' : 'transparent',
                  color: engineLens === l.id ? '#FFF' : '#94A3B8',
                }}
              >
                {l.label}
              </button>
            ))}
          </div>
          <div style={{ fontSize: '0.74rem', color: '#6EE7B7' }}>
            ✅ Gen-2 守門員 B1~B5 稽核：{pa?.gatekeeper_b1_b5_report?.rebalance_periods_checked ?? 526} 期 / {pa?.gatekeeper_b1_b5_report?.total_picks_checked ?? 2630} 筆選股・0-day PIT 0 違規・停牌日 0 假成交 ｜ 2018 投毒 {pa?.poisoning_audit?.max_abs_diff ?? '0.00e+00'}
          </div>
        </div>

        {/* 5 Strategy KPI Cards + 5 User Live Account Strip */}
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(195px, 1fr))', gap: '0.6rem', marginBottom: '0.7rem' }}>
          {activeLensCards.map((c, idx) => (
            <div key={idx} style={{ background: 'rgba(15,23,42,0.55)', borderRadius: '8px', padding: '0.65rem 0.8rem', border: '1px solid rgba(255,255,255,0.08)' }}>
              <div style={{ fontSize: '0.72rem', color: '#94A3B8' }}>{c.lbl}</div>
              <div style={{ fontSize: '1.15rem', fontWeight: 'bold', color: c.col, fontFamily: 'monospace', marginTop: '2px' }}>{c.val}</div>
              <div style={{ fontSize: '0.69rem', color: '#CBD5E1', marginTop: '2px' }}>{c.sub}</div>
            </div>
          ))}
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(175px, 1fr))', gap: '0.55rem', background: 'rgba(16,185,129,0.06)', border: '1px solid rgba(16,185,129,0.22)', borderRadius: '8px', padding: '0.6rem 0.85rem' }}>
          <div>
            <div style={{ fontSize: '0.69rem', color: '#94A3B8' }}>👤 我的帳戶總淨值 ({username})</div>
            <div style={{ fontSize: '1.05rem', fontWeight: 'bold', color: '#F8FAFC', fontFamily: 'monospace' }}>{fmtTwd(totalNetAssetsTwd)}</div>
          </div>
          <div>
            <div style={{ fontSize: '0.69rem', color: '#94A3B8' }}>💼 持倉總市值 ({userPositions.length} 檔)</div>
            <div style={{ fontSize: '1.05rem', fontWeight: 'bold', color: '#38BDF8', fontFamily: 'monospace' }}>{fmtTwd(totalMarketValueTwd)}</div>
          </div>
          <div>
            <div style={{ fontSize: '0.69rem', color: '#94A3B8' }}>💵 可用閒置現金</div>
            <div style={{ fontSize: '1.05rem', fontWeight: 'bold', color: '#FDE047', fontFamily: 'monospace' }}>{fmtTwd(idleCash)}</div>
          </div>
          <div>
            <div style={{ fontSize: '0.69rem', color: '#94A3B8' }}>📈 累積帳面損益</div>
            <div style={{ fontSize: '1.05rem', fontWeight: 'bold', color: totalNetProfitTwd >= 0 ? '#F87171' : '#34D399', fontFamily: 'monospace' }}>
              {fmtTwd(totalNetProfitTwd)} ({fmtPct(totalNetProfitPct)})
            </div>
          </div>
          <div>
            <div style={{ fontSize: '0.69rem', color: '#94A3B8' }}>⚖️ 實質持股曝險</div>
            <div style={{ fontSize: '1.05rem', fontWeight: 'bold', color: '#A78BFA', fontFamily: 'monospace' }}>{userExposurePct.toFixed(1)}%</div>
          </div>
        </div>
      </div>

      {/* =================================================================
          2. 🗓️ V24_SeqCat 4-Pod 雙月錯開排程與 DualEnv MA100/MA200 內生護盾狀態
         ================================================================= */}
      <div className="glass-card" style={{ padding: '0.9rem 1.2rem', border: '1px solid rgba(56,189,248,0.3)' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.65rem', marginBottom: '0.65rem' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
            <span style={{ fontSize: '0.77rem', color: '#FDE047', background: 'rgba(245,158,11,0.16)', border: '1px solid rgba(245,158,11,0.42)', padding: '0.3rem 0.72rem', borderRadius: '6px', fontWeight: 'bold' }}>
              🗓️ 4-Pod 雙月錯開 (與泰坦 R28 A=1號 / B=22號主節奏同步・每次僅動 25%)｜最近下次輪動：{nextRebalCountdown.trancheLabel} {nextRebalCountdown.next}（倒數 {nextRebalCountdown.days} 天）
            </span>
            <span style={{ fontSize: '0.74rem', color: '#A7F3D0', background: 'rgba(16,185,129,0.12)', border: '1px solid rgba(16,185,129,0.3)', padding: '0.3rem 0.65rem', borderRadius: '6px' }}>
              🌐 DualEnv MA100/200 內生護盾：<strong>實股 {fmtNum(shieldStatus.exposure_pct ?? 100, 1)}%</strong> / <strong>純現金防守 {fmtNum(shieldStatus.cash_bil_pct ?? 0, 1)}%</strong>（dd63 {fmtNum(shieldStatus.dd63_pct, 2)}% ・ dd252 {fmtNum(shieldStatus.dd252_pct, 2)}% ・ MA100 {fmtPct(shieldStatus.ma100_dist_pct ?? 0)} ・ MA200 {fmtPct(shieldStatus.ma200_dist_pct ?? 0)}）
            </span>
            <span
              style={{
                fontSize: '0.73rem',
                color: shieldStatus.below_dual_envelope ? '#FCA5A5' : '#6EE7B7',
                background: shieldStatus.below_dual_envelope ? 'rgba(239,68,68,0.18)' : 'rgba(16,185,129,0.14)',
                border: `1px solid ${shieldStatus.below_dual_envelope ? 'rgba(239,68,68,0.5)' : 'rgba(16,185,129,0.35)'}`,
                padding: '0.3rem 0.65rem',
                borderRadius: '6px',
                fontWeight: 'bold',
              }}
            >
              🛡️ 0 外部 VIX/宏觀開關 (-16 DOF)｜斜坡 4%→10% / 死區 20% / 3日確認 / +1D 延遲｜{shieldStatus.below_dual_envelope ? '⚠️ 包絡線之下控管中' : '🟢 雙均線之上滿倉'}
            </span>
          </div>
        </div>

        {subPods.length > 0 && (
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '0.5rem', marginBottom: '0.55rem' }}>
            {subPods.map((pod) => {
              const isNext = pod.next_rebal_date === nextRebalCountdown.next;
              return (
                <div
                  key={`strip_${pod.pod_code}`}
                  style={{
                    fontSize: '0.72rem',
                    color: '#E2E8F0',
                    background: isNext ? 'rgba(245,158,11,0.14)' : 'rgba(15,23,42,0.6)',
                    border: `1px solid ${isNext ? 'rgba(251,191,36,0.55)' : 'rgba(148,163,184,0.22)'}`,
                    borderLeft: `3px solid ${pod.accent || '#38BDF8'}`,
                    padding: '0.42rem 0.65rem',
                    borderRadius: '5px',
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontWeight: 'bold' }}>
                    <span style={{ color: pod.accent || '#7DD3FC' }}>{pod.short_label}</span>
                    {isNext && <span style={{ color: '#FDE047', fontSize: '0.67rem' }}>⏭️ 下一艙</span>}
                  </div>
                  <div style={{ color: '#94A3B8', marginTop: '2px', fontFamily: 'monospace' }}>
                    上期 {pod.rebal_date} → 下次 <strong style={{ color: isNext ? '#FDE047' : '#F8FAFC' }}>{pod.next_rebal_date}</strong>
                  </div>
                  <div style={{ color: '#CBD5E1', marginTop: '1px' }}>
                    {(pod.picks || []).length} 檔 ｜ 含盾實佔 {fmtNum(pod.exposure_pct, 1)}%（資金配比 {fmtNum(pod.capital_share_pct, 1)}%）
                  </div>
                </div>
              );
            })}
          </div>
        )}

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(360px, 1fr))', gap: '0.5rem' }}>
          {trancheA?.previous_rebal_note && (
            <div style={{ fontSize: '0.72rem', color: '#93C5FD', background: 'rgba(15,23,42,0.55)', padding: '0.42rem 0.7rem', borderRadius: '5px', borderLeft: '3px solid #38BDF8' }}>
              🅰️ {trancheA.previous_rebal_note}
            </div>
          )}
          {trancheB?.previous_rebal_note && (
            <div style={{ fontSize: '0.72rem', color: '#E9D5FF', background: 'rgba(15,23,42,0.55)', padding: '0.42rem 0.7rem', borderRadius: '5px', borderLeft: '3px solid #C084FC' }}>
              🅱️ {trancheB.previous_rebal_note}
            </div>
          )}
        </div>
      </div>

      {(trancheA?.pending_t1_execution || trancheB?.pending_t1_execution) && (
        <div
          className="glass-card"
          style={{
            padding: '0.95rem 1.2rem',
            border: '2px solid rgba(251, 191, 36, 0.7)',
            background: 'linear-gradient(135deg, rgba(245,158,11,0.14), rgba(15,23,42,0.92))',
          }}
        >
          <div style={{ fontSize: '0.98rem', fontWeight: 'bold', color: '#FDE047', marginBottom: '0.45rem' }}>
            🔔 V24_SeqCat 最新調倉訊號已出爐（待 T+1 次一雙開盤交易日執行）
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.45rem', fontSize: '0.8rem', color: '#F8FAFC' }}>
            {[trancheA, trancheB].filter((t) => t?.pending_t1_execution).map((t) => {
              const exList = t.exit_picks || [];
              const newList = (t.picks || []).filter((p) => String(p.action || '').includes('新進'));
              return (
                <div key={`pend_banner_${t.tranche_code}`} style={{ background: 'rgba(0,0,0,0.32)', padding: '0.55rem 0.75rem', borderRadius: '6px', borderLeft: `3px solid ${t.tranche_code === 'A' ? '#38BDF8' : '#10B981'}` }}>
                  <div>
                    <strong style={{ color: '#FDE047' }}>{t.short_label}</strong> ｜ 訊號收盤日 <code>{t.rebal_date}</code> ➔ 預計 <strong style={{ color: '#34D399' }}>{t.entry_date} 開盤執行</strong>（本梯含盾目標 {fmtNum(t.exposure_pct, 2)}% / 純股 {fmtNum(t.unshielded_exposure_pct, 2)}%）
                  </div>
                  <div style={{ marginTop: '0.25rem', color: '#FCA5A5' }}>
                    🔴 <strong>開盤賣出退出</strong>：{exList.length > 0 ? exList.map((e) => `${e.ticker} (${resolveDisplayName(e.ticker, e.name).split(' (')[0]})`).join('、') : '無（全數續抱）'}
                  </div>
                  <div style={{ marginTop: '0.2rem', color: '#6EE7B7' }}>
                    🟢 <strong>開盤新進買入</strong>：{newList.length > 0 ? newList.map((n) => `${n.ticker} ${resolveDisplayName(n.ticker, n.name).split(' (')[0]} (${fmtNum(n.actual_mtm_weight_pct, 2)}%)`).join('、') : '無新進（僅調整現有續抱權重）'}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* =================================================================
          1. 🏛️ V24_SeqCat 當前官方持股（預設 4-Pod 獨立隊伍 A1/A2/B1/B2）
         ================================================================= */}
      <div className="glass-card" style={{ padding: '1.1rem', borderTop: '3px solid #38BDF8' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '0.6rem', marginBottom: '0.75rem' }}>
          <div>
            <h4 style={{ margin: 0, color: '#F8FAFC', fontSize: '1.1rem', display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
              🏛️ 1. V24_SeqCat 當前系統官方持股（🧩 A1 / A2 / B1 / B2 四艙獨立隊伍）
            </h4>
            <p style={{ margin: '0.2rem 0 0 0', color: '#CBD5E1', fontSize: '0.78rem' }}>
              4-Pod 雙月錯開（<strong style={{ color: '#38BDF8' }}>A1 單月1號</strong>・<strong style={{ color: '#0EA5E9' }}>A2 雙月1號</strong>・<strong style={{ color: '#C084FC' }}>B1 單月22號</strong>・<strong style={{ color: '#A855F7' }}>B2 雙月22號</strong>），每艙持 5 檔、持有 2 個月（<strong style={{ color: '#6EE7B7' }}>H=2M</strong>），每次僅動 25% 資金。
            </p>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', flexWrap: 'wrap' }}>
            <span style={{
              fontSize: '0.74rem',
              background: Number(shieldStatus.exposure_pct ?? 100) < 99 ? 'rgba(245, 158, 11, 0.16)' : 'rgba(16, 185, 129, 0.18)',
              border: `1px solid ${Number(shieldStatus.exposure_pct ?? 100) < 99 ? 'rgba(245, 158, 11, 0.45)' : 'rgba(16, 185, 129, 0.5)'}`,
              color: Number(shieldStatus.exposure_pct ?? 100) < 99 ? '#FDE047' : '#6EE7B7',
              padding: '0.24rem 0.62rem',
              borderRadius: '6px',
              fontWeight: 'bold',
            }}>
              🛡️ DualEnv 實股曝險 {fmtNum(shieldStatus.exposure_pct ?? 100, 1)}% ＋ 純現金 {fmtNum(shieldStatus.cash_bil_pct ?? 0, 1)}%
            </span>
            <div style={{ display: 'inline-flex', background: 'rgba(15,23,42,0.85)', border: '1px solid rgba(255,255,255,0.16)', borderRadius: '6px', padding: '2px', flexWrap: 'wrap' }}>
              {[
                { id: 'pods4', label: `🧩 4-Pod 獨立隊伍 (A1/A2/B1/B2)` },
                { id: 'ab_split', label: '🅰️🅱️ A/B 雙組彙整' },
                { id: 'merged', label: `📊 合併總表 (${mergedHoldings.length} 檔)` },
                { id: 'watchlist', label: '📡 非泰坦候補雷達' },
              ].map((tb) => (
                <button
                  key={tb.id}
                  type="button"
                  onClick={() => setPicksTab(tb.id)}
                  style={{
                    border: 'none',
                    borderRadius: '4px',
                    padding: '0.26rem 0.6rem',
                    fontSize: '0.73rem',
                    fontWeight: 'bold',
                    cursor: 'pointer',
                    background: picksTab === tb.id ? '#0EA5E9' : 'transparent',
                    color: picksTab === tb.id ? '#FFF' : '#94A3B8',
                  }}
                >
                  {tb.label}
                </button>
              ))}
            </div>
          </div>
        </div>

        {picksTab === 'ab_split' && (
          <>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(410px, 1fr))', gap: '1rem' }}>
              {[
                {
                  teamId: 'A',
                  tranche: trancheA,
                  title: '🅰️ A隊 當前持股（1號調倉）',
                  accentColor: '#38BDF8',
                  bgTint: 'rgba(14, 165, 233, 0.07)',
                  badgeBg: 'rgba(56, 189, 248, 0.2)',
                  badgeColor: '#7DD3FC',
                  borderColor: 'rgba(56, 189, 248, 0.45)',
                },
                {
                  teamId: 'B',
                  tranche: trancheB,
                  title: '🅱️ B隊 當前持股（22號調倉）',
                  accentColor: '#C084FC',
                  bgTint: 'rgba(168, 85, 247, 0.07)',
                  badgeBg: 'rgba(168, 85, 247, 0.2)',
                  badgeColor: '#E9D5FF',
                  borderColor: 'rgba(192, 132, 252, 0.45)',
                },
              ].map((card) => {
                const tr = card.tranche || {};
                const trPicks = tr.picks || [];
                const teamExp = effectiveRebalMode === 'shielded'
                  ? (tr.exposure_pct ?? (card.teamId === 'A' ? 8.36 : 16.59))
                  : (tr.unshielded_exposure_pct ?? tr.capital_share_pct ?? (card.teamId === 'A' ? 33.48 : 66.35));
                return (
                  <div
                    key={card.teamId}
                    style={{
                      background: card.bgTint,
                      border: `1px solid ${card.borderColor}`,
                      borderTop: `3px solid ${card.accentColor}`,
                      borderRadius: '8px',
                      padding: '0.9rem',
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.4rem', marginBottom: '0.45rem' }}>
                      <div style={{ fontSize: '0.98rem', fontWeight: 'bold', color: card.accentColor }}>
                        {card.title}（實佔總資金 {fmtNum(teamExp, 2)}%）
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem', flexWrap: 'wrap' }}>
                        {tr.pending_t1_execution && (
                          <span style={{
                            fontSize: '0.71rem',
                            background: 'rgba(245, 158, 11, 0.25)',
                            color: '#FDE047',
                            border: '1px solid rgba(251, 191, 36, 0.65)',
                            padding: '2px 7px',
                            borderRadius: '4px',
                            fontWeight: 'bold',
                          }}>
                            ⏳ 待 {tr.entry_date} 開盤執行
                          </span>
                        )}
                        <span style={{
                          fontSize: '0.72rem',
                          background: card.badgeBg,
                          color: card.badgeColor,
                          border: `1px solid ${card.borderColor}`,
                          padding: '2px 7px',
                          borderRadius: '4px',
                          fontWeight: 'bold',
                        }}>
                          調倉日 {tr.rebal_date || '-'} ｜ 下次 {tr.next_rebal_date || '-'}
                        </span>
                      </div>
                    </div>

                    <div style={{
                      fontSize: '0.72rem',
                      color: tr.pending_t1_execution ? '#FDE047' : '#A7F3D0',
                      background: tr.pending_t1_execution ? 'rgba(245, 158, 11, 0.14)' : 'rgba(16, 185, 129, 0.12)',
                      border: `1px solid ${tr.pending_t1_execution ? 'rgba(251, 191, 36, 0.45)' : 'rgba(16, 185, 129, 0.35)'}`,
                      borderRadius: '5px',
                      padding: '0.32rem 0.6rem',
                      marginBottom: '0.5rem',
                      fontWeight: 'bold',
                    }}>
                      📌 {card.teamId}隊含盾 {fmtNum(tr.exposure_pct, 2)}% / 純股 {fmtNum(tr.unshielded_exposure_pct ?? tr.capital_share_pct, 2)}% ｜ {tr.pending_t1_execution ? `⏳ 預計 ${tr.entry_date || '-'} 開盤執行` : `${tr.entry_date || '-'} 開盤建倉`}（{trPicks.length} 檔・泰坦 0 重疊）
                    </div>
                    {tr.pending_t1_execution && (tr.exit_picks || []).length > 0 && (
                      <div style={{
                        fontSize: '0.72rem',
                        color: '#FCA5A5',
                        background: 'rgba(239, 68, 68, 0.14)',
                        border: '1px solid rgba(239, 68, 68, 0.4)',
                        borderRadius: '5px',
                        padding: '0.32rem 0.6rem',
                        marginBottom: '0.55rem',
                      }}>
                        🔴 <strong>明日開盤退出賣出：</strong>{(tr.exit_picks || []).map((ep) => `${ep.ticker} (${resolveDisplayName(ep.ticker, ep.name).split(' (')[0]})`).join('、')}
                      </div>
                    )}

                    <table className="custom-table" style={{ width: '100%', fontSize: '0.79rem' }}>
                      <thead>
                        <tr style={{ background: 'rgba(0,0,0,0.35)' }}>
                          <th>股票</th>
                          <th style={{ textAlign: 'right' }}>權重</th>
                          <th style={{ textAlign: 'right' }}>系統買價</th>
                          <th style={{ textAlign: 'right' }}>現價 (損益)</th>
                          <th style={{ textAlign: 'center' }}>狀態</th>
                        </tr>
                      </thead>
                      <tbody>
                        {trPicks.length === 0 ? (
                          <tr>
                            <td colSpan={5} style={{ textAlign: 'center', padding: '0.85rem 0.6rem', color: '#FDE047', fontWeight: 'bold' }}>
                              💵 本期 0% 股票曝險 — 資金 100% 保留純現金防守（0%・不配置 BIL/GLD）
                            </td>
                          </tr>
                        ) : trPicks.map((p) => {
                          const isPos = Number(p.price_ret_pct ?? p.period_ret_pct ?? 0) >= 0;
                          const retVal = Number(p.price_ret_pct ?? p.period_ret_pct ?? 0);
                          const curr = p.market === 'US' ? '$' : 'NT$';
                          const totW = effectiveRebalMode === 'shielded'
                            ? Number(p.actual_mtm_weight_pct ?? ((teamExp * Number(p.tranche_weight_pct || 0)) / 100))
                            : Number(p.unshielded_weight_pct ?? ((teamExp * Number(p.tranche_weight_pct || 0)) / 100));
                          return (
                            <tr key={`off_${card.teamId}_${p.ticker}`} style={{ background: 'rgba(255,255,255,0.02)' }}>
                              <td>
                                <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem', flexWrap: 'wrap' }}>
                                  <strong style={{ color: p.market === 'TW' ? '#FDE047' : '#F8FAFC', fontSize: '0.85rem' }}>{p.ticker}</strong>
                                  <span style={{ color: '#E2E8F0', fontWeight: 'bold' }}>{resolveDisplayName(p.ticker, p.name).split(' (')[0]}</span>
                                  {p.pod_tag && (
                                    <span style={{ fontSize: '0.64rem', background: `${card.accentColor}22`, color: card.accentColor, border: `1px solid ${card.accentColor}55`, padding: '1px 4px', borderRadius: '3px', fontWeight: 'bold', fontFamily: 'monospace' }}>
                                      {p.pod_tag}
                                    </span>
                                  )}
                                  <StockChartButton ticker={p.ticker} name={p.name} trade={{ entry_date: p.entry_date, entry_price: p.entry_price, exit_date: '持有中', exit_price: p.current_price }} />
                                </div>
                                <div style={{ fontSize: '0.68rem', color: '#94A3B8', marginTop: '1px' }}>
                                  #{p.rank} {p.sector || ''} ｜ V24 合意Z <strong style={{ color: '#FDE047' }}>{fmtNum(p.composite, 2)}</strong>
                                </div>
                              </td>
                              <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>
                                <div style={{ color: card.accentColor, fontWeight: 'bold' }}>{fmtNum(p.tranche_weight_pct, 1)}%</div>
                                <div style={{ fontSize: '0.67rem', color: '#94A3B8' }}>總資金 {fmtNum(totW, 2)}%</div>
                              </td>
                              <td style={{ textAlign: 'right', fontFamily: 'monospace', color: '#CBD5E1' }}>
                                <div>{curr}{fmtNum(p.entry_price, 2)}</div>
                                <div style={{ fontSize: '0.66rem', color: '#94A3B8' }}>{String(p.entry_date || '').slice(5)}</div>
                              </td>
                              <td style={{ textAlign: 'right', fontFamily: 'monospace', fontWeight: 'bold' }}>
                                <div style={{ color: '#F8FAFC' }}>{curr}{fmtNum(p.current_price, 2)}</div>
                                <div style={{ fontSize: '0.71rem', color: isPos ? '#F87171' : '#34D399' }}>
                                  {isPos ? '+' : ''}{retVal.toFixed(2)}%
                                </div>
                              </td>
                              <td style={{ textAlign: 'center' }}>
                                <span style={{
                                  fontSize: '0.69rem',
                                  background: String(p.action || '').includes('新進') ? 'rgba(16, 185, 129, 0.2)' : 'rgba(59, 130, 246, 0.18)',
                                  color: String(p.action || '').includes('新進') ? '#34D399' : '#93C5FD',
                                  border: `1px solid ${String(p.action || '').includes('新進') ? 'rgba(16, 185, 129, 0.4)' : 'rgba(59, 130, 246, 0.35)'}`,
                                  padding: '2px 5px',
                                  borderRadius: '4px',
                                  fontWeight: 'bold',
                                  whiteSpace: 'nowrap',
                                }}>
                                  {p.pending_t1 ? (String(p.action || '').includes('新進') ? '🟢 明日新進' : '⏳ 續抱') : (String(p.action || '').includes('新進') ? '🟢 新進' : '持有中')}
                                </span>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                    {tr.previous_rebal_note && (
                      <div style={{ marginTop: '0.5rem', fontSize: '0.71rem', color: '#94A3B8', background: 'rgba(0,0,0,0.28)', padding: '0.35rem 0.6rem', borderRadius: '5px' }}>
                        💡 {tr.previous_rebal_note}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
            {effectiveRebalMode === 'shielded' && separatedTrancheSuggestions.bilReservePct > 0.1 && (
              <div style={{
                marginTop: '0.75rem',
                background: 'rgba(245, 158, 11, 0.1)',
                border: '1px solid rgba(245, 158, 11, 0.35)',
                borderRadius: '6px',
                padding: '0.5rem 0.8rem',
                fontSize: '0.76rem',
                color: '#FDE047',
                display: 'flex',
                justifyContent: 'space-between',
                flexWrap: 'wrap',
                gap: '0.5rem',
              }}>
                <span>
                  💵 <strong>當期 DualEnv MA100/200 動態護盾防守資金 (純現金 0% 基準)</strong>：佔總資金 <strong>{fmtNum(separatedTrancheSuggestions.bilReservePct, 1)}%</strong>（約 {fmtTwd(separatedTrancheSuggestions.bilReserveTwd)}）
                </span>
                <span style={{ color: '#CBD5E1' }}>
                  目前建議 A隊 {fmtNum(separatedTrancheSuggestions.expAPct, 2)}% ＋ B隊 {fmtNum(separatedTrancheSuggestions.expBPct, 2)}% 股票倉位，其餘保留純現金（或於下方切換停泊 BIL）
                </span>
              </div>
            )}
          </>
        )}

        {picksTab === 'pods4' && (
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(460px, 1fr))', gap: '0.95rem' }}>
            {separatedTrancheSuggestions.podCards.map((pCard) => {
              const pod = pCard.pod || {};
              const pPicks = pod.picks || [];
              const meta = pCard.meta;
              const accent = meta.color;
              const isNext = pCard.isNextPod;
              return (
                <div
                  key={`pod_card_${pod.pod_code}`}
                  style={{
                    background: isNext ? 'rgba(245, 158, 11, 0.06)' : 'rgba(15, 23, 42, 0.58)',
                    border: `1px solid ${isNext ? 'rgba(251, 191, 36, 0.65)' : `${accent}66`}`,
                    borderTop: `3px solid ${isNext ? '#FBBF24' : accent}`,
                    borderRadius: '8px',
                    padding: '0.9rem',
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.4rem', marginBottom: '0.4rem' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', flexWrap: 'wrap' }}>
                      <span style={{ fontWeight: 'bold', color: accent, fontSize: '0.96rem' }}>
                        {meta.badge}（H=2M）
                      </span>
                      {isNext && (
                        <span style={{ fontSize: '0.68rem', background: 'rgba(245, 158, 11, 0.25)', color: '#FDE047', border: '1px solid rgba(251, 191, 36, 0.6)', padding: '1px 6px', borderRadius: '4px', fontWeight: 'bold' }}>
                          🔥 下一輪動艙
                        </span>
                      )}
                      {pod.pending_t1_execution && (
                        <span style={{ fontSize: '0.68rem', background: 'rgba(16, 185, 129, 0.2)', color: '#6EE7B7', border: '1px solid rgba(16, 185, 129, 0.5)', padding: '1px 6px', borderRadius: '4px', fontWeight: 'bold' }}>
                          ⏳ 待 {pod.entry_date} 開盤
                        </span>
                      )}
                    </div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
                      <span style={{ fontSize: '0.71rem', color: isNext ? '#FDE047' : '#CBD5E1', background: 'rgba(245,158,11,0.12)', padding: '2px 7px', borderRadius: '4px', fontFamily: 'monospace' }}>
                        下次 {pod.next_rebal_date}
                      </span>
                      <button
                        type="button"
                        onClick={() => {
                          setFollowPodFilter(pod.pod_code);
                          ledgerSectionRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
                        }}
                        style={{
                          border: `1px solid ${accent}88`,
                          background: `${accent}22`,
                          color: accent,
                          padding: '2px 8px',
                          borderRadius: '4px',
                          fontSize: '0.71rem',
                          fontWeight: 'bold',
                          cursor: 'pointer',
                        }}
                      >
                        🎯 跟單此艙
                      </button>
                    </div>
                  </div>
                  <div style={{ fontSize: '0.72rem', color: '#94A3B8', marginBottom: '0.5rem', display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: '0.3rem' }}>
                    <span>訊號 <code>{pod.rebal_date}</code> ➔ <code>{pod.entry_date}</code> 開盤進場（{meta.schedule}）</span>
                    <span>
                      含盾實佔 <strong style={{ color: '#34D399' }}>{fmtNum(pod.exposure_pct, 2)}%</strong>（純股 {fmtNum(pod.unshielded_exposure_pct, 2)}%｜目標 {fmtTwd(pCard.budgetTwd)}）
                    </span>
                  </div>
                  <table className="custom-table" style={{ width: '100%', fontSize: '0.77rem' }}>
                    <thead>
                      <tr style={{ background: 'rgba(0,0,0,0.35)' }}>
                        <th>股票 / 跨艙共享</th>
                        <th style={{ textAlign: 'right' }}>艙內% / 總%</th>
                        <th style={{ textAlign: 'right' }}>買價</th>
                        <th style={{ textAlign: 'right' }}>現價 (損益)</th>
                        <th style={{ textAlign: 'center' }}>狀態 / 我持</th>
                      </tr>
                    </thead>
                    <tbody>
                      {pPicks.map((p) => {
                        const curr = p.market === 'US' ? '$' : 'NT$';
                        const rv = Number(p.price_ret_pct ?? p.period_ret_pct ?? 0);
                        const shared = separatedTrancheSuggestions.sharedPodsByTk[p.ticker] || [pod.pod_code];
                        const myTotalSh = separatedTrancheSuggestions.totalHeldByTk[p.ticker] || 0;
                        const isNew = String(p.action || '').includes('新進');
                        return (
                          <tr key={`pod_${pod.pod_code}_${p.ticker}`} style={{ background: isNew ? 'rgba(16,185,129,0.04)' : 'transparent' }}>
                            <td>
                              <div style={{ display: 'flex', alignItems: 'center', gap: '0.3rem', flexWrap: 'wrap' }}>
                                <span style={{ color: '#64748B', fontSize: '0.68rem', fontFamily: 'monospace' }}>#{p.rank}</span>
                                <strong style={{ color: p.market === 'TW' ? '#FDE047' : '#F8FAFC', fontSize: '0.83rem' }}>{p.ticker}</strong>
                                <span style={{ color: '#E2E8F0', fontSize: '0.74rem' }}>{resolveDisplayName(p.ticker, p.name).split(' (')[0]}</span>
                                <StockChartButton ticker={p.ticker} name={p.name} trade={{ entry_date: p.entry_date, entry_price: p.entry_price, exit_date: '持有中', exit_price: p.current_price }} />
                              </div>
                              <div style={{ display: 'flex', alignItems: 'center', gap: '0.3rem', marginTop: '2px', flexWrap: 'wrap' }}>
                                <span style={{ fontSize: '0.65rem', color: '#94A3B8' }}>{p.sector || ''}</span>
                                {shared.length > 1 && (
                                  <span style={{ fontSize: '0.63rem', background: 'rgba(14,165,233,0.18)', color: '#7DD3FC', border: '1px solid rgba(56,189,248,0.4)', padding: '0 4px', borderRadius: '3px', fontWeight: 'bold' }}>
                                    🔗 共用 {shared.join('+')}
                                  </span>
                                )}
                              </div>
                            </td>
                            <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>
                              <div style={{ color: accent, fontWeight: 'bold' }}>{fmtNum(p.tranche_weight_pct, 1)}%</div>
                              <div style={{ fontSize: '0.66rem', color: '#94A3B8' }}>總 {fmtNum(p.actual_mtm_weight_pct, 2)}%</div>
                            </td>
                            <td style={{ textAlign: 'right', fontFamily: 'monospace', color: '#CBD5E1' }}>
                              <div>{curr}{fmtNum(p.entry_price, 2)}</div>
                              <div style={{ fontSize: '0.64rem', color: '#64748B' }}>{String(p.entry_date || '').slice(5)}</div>
                            </td>
                            <td style={{ textAlign: 'right', fontFamily: 'monospace', fontWeight: 'bold' }}>
                              <div style={{ color: '#F8FAFC' }}>{curr}{fmtNum(p.current_price, 2)}</div>
                              <div style={{ fontSize: '0.68rem', color: rv >= 0 ? '#F87171' : '#34D399' }}>
                                {rv >= 0 ? '+' : ''}{rv.toFixed(1)}%
                              </div>
                            </td>
                            <td style={{ textAlign: 'center', whiteSpace: 'nowrap' }}>
                              <div style={{
                                display: 'inline-block',
                                fontSize: '0.66rem',
                                background: isNew ? 'rgba(16,185,129,0.2)' : 'rgba(59,130,246,0.16)',
                                color: isNew ? '#34D399' : '#93C5FD',
                                border: `1px solid ${isNew ? 'rgba(16,185,129,0.4)' : 'rgba(59,130,246,0.3)'}`,
                                padding: '1px 5px',
                                borderRadius: '3px',
                                fontWeight: 'bold',
                              }}>
                                {isNew ? '🟢 新進' : '續抱'}
                              </div>
                              <div style={{ fontSize: '0.64rem', color: myTotalSh > 0 ? '#6EE7B7' : '#64748B', marginTop: '2px', fontFamily: 'monospace' }}>
                                {myTotalSh > 0 ? `持 ${fmtNum(myTotalSh, p.market === 'TW' ? 0 : 1)}股` : '未持有'}
                              </div>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              );
            })}
          </div>
        )}

        {picksTab === 'merged' && renderSingleHoldingsTable(effectiveRebalMode === 'shielded' ? mergedHoldings : n6Holdings, {
          showBilRow: effectiveRebalMode === 'shielded',
          weightField: 'actual_mtm_weight_pct',
          initField: effectiveRebalMode === 'shielded' ? 'unshielded_weight_pct' : 'init_target_weight_pct',
          tableNote: effectiveRebalMode === 'shielded'
            ? `🛡️ 實戰含盾：股票實重合計 ${fmtNum(activeSummary.stocks_mtm_sum_pct, 2)}% ＋ 純現金防守 ${fmtNum(shieldStatus.cash_bil_pct, 2)}% = 100.00%`
            : '🚀 V24_SeqCat 純股無盾 100% 合併檢視（不含 DualEnv 護盾現金保留折減）',
        })}

        {picksTab === 'watchlist' && (
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(430px, 1fr))', gap: '1rem' }}>
            {[
              { title: '🇺🇸 美股 S&P 500 PIT 候補 Top 15 (非泰坦・V24 SHY+SeqCat)', list: data?.top_watchlist_candidates?.us || [] },
              { title: '🇹🇼 台股純上市 0050∪0051 PIT 候補 Top 12 (非泰坦・V24 4柱)', list: data?.top_watchlist_candidates?.tw || [] },
            ].map((grp) => (
              <div key={grp.title}>
                <div style={{ fontWeight: 'bold', color: '#93C5FD', marginBottom: '0.45rem', fontSize: '0.88rem' }}>{grp.title}</div>
                <table className="custom-table" style={{ width: '100%', fontSize: '0.75rem' }}>
                  <thead>
                    <tr>
                      <th>#</th>
                      <th>標的</th>
                      <th>行業</th>
                      <th style={{ textAlign: 'right' }}>現價</th>
                      <th style={{ textAlign: 'right' }}>G5分位</th>
                      <th style={{ textAlign: 'right' }}>核心 Z 因子明細</th>
                      <th style={{ textAlign: 'right' }}>合意Z</th>
                      <th style={{ textAlign: 'center' }}>狀態</th>
                    </tr>
                  </thead>
                  <tbody>
                    {grp.list.map((w) => (
                      <tr key={w.ticker}>
                        <td>{w.rank}</td>
                        <td>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                            <StockChartButton ticker={w.ticker} name={w.name} />
                            <div>
                              <strong style={{ color: w.market === 'TW' ? '#FDE047' : '#93C5FD' }}>{w.ticker}</strong>
                              <span style={{ fontSize: '0.69rem', color: '#94A3B8', marginLeft: '5px' }}>{w.name}</span>
                            </div>
                          </div>
                        </td>
                        <td style={{ fontSize: '0.7rem' }}>{w.sector}</td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{fmtNum(w.price, 2)}</td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace', color: '#94A3B8' }}>{fmtNum(w.g5_pct, 1)}%</td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace', fontSize: '0.7rem', color: '#CBD5E1' }}>
                          {w.market === 'US'
                            ? `SHY ${fmtNum(w.z_shy_noa, 1)} / Seq ${fmtNum(w.z_seq_cat, 1)} / IO ${fmtNum(w.z_io60, 1)}`
                            : `Cb ${fmtNum(w.z_cbop, 1)} / Acq ${fmtNum(w.z_acq, 1)} / Grw ${fmtNum(w.z_grw, 1)} / Rd ${fmtNum(w.z_glob_rev, 1)}`}
                        </td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace', fontWeight: 'bold', color: '#34D399' }}>{fmtNum(w.composite, 2)}</td>
                        <td style={{ textAlign: 'center' }}>{w.in_active ? '🟢 雙梯持倉' : '⚪ 觀察中'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* =================================================================
          🎯 2. 您的 4-Pod 跟單買賣建議（A1/A2/B1/B2 獨立分艙 × V19 舊倉過渡 × 淨額總單）
         ================================================================= */}
      <div
        ref={ledgerSectionRef}
        className="glass-card"
        style={{
          padding: '1.1rem',
          borderTop: '4px solid #10B981',
          background: 'linear-gradient(135deg, rgba(15, 23, 42, 0.95), rgba(6, 78, 59, 0.18))',
          border: '1px solid rgba(16, 185, 129, 0.4)',
        }}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '0.65rem', marginBottom: '0.75rem' }}>
          <div>
            <h4 style={{ margin: 0, color: '#34D399', fontSize: '1.1rem', display: 'flex', alignItems: 'center', gap: '0.45rem', flexWrap: 'wrap' }}>
              🎯 2. 您的 4-Pod 跟單買賣建議（A1 / A2 / B1 / B2 獨立分艙 × 舊倉過渡）
              <span style={{ fontSize: '0.72rem', background: 'rgba(16,185,129,0.2)', color: '#6EE7B7', padding: '2px 7px', borderRadius: '99px', border: '1px solid rgba(16,185,129,0.35)' }}>
                {separatedTrancheSuggestions.pendingCount > 0 ? `淨額待執行 ${separatedTrancheSuggestions.pendingCount} 筆` : '已全數對齊'}
              </span>
              {separatedTrancheSuggestions.legacyExitSuggestions.length > 0 && (
                <span style={{ fontSize: '0.72rem', background: 'rgba(245,158,11,0.2)', color: '#FDE047', padding: '2px 7px', borderRadius: '99px', border: '1px solid rgba(245,158,11,0.45)' }}>
                  📦 V19 舊倉待轉 {separatedTrancheSuggestions.legacyExitSuggestions.length} 筆
                </span>
              )}
            </h4>
            <div style={{ margin: '0.3rem 0 0 0', color: '#CBD5E1', fontSize: '0.76rem', display: 'flex', flexWrap: 'wrap', gap: '0.4rem 0.7rem', alignItems: 'center' }}>
              <span>總資產 <strong style={{ color: '#FDE047' }}>{fmtTwd(separatedTrancheSuggestions.baseCapitalTwd)}</strong> 拆為 4 艙：</span>
              {separatedTrancheSuggestions.podCards.map((c) => (
                <span key={`bud_${c.podCode}`} style={{ color: c.meta.color, fontFamily: 'monospace' }}>
                  <strong>{c.podCode}</strong> ({fmtNum(c.podExpPct, 1)}%) ≈ {fmtTwd(c.budgetTwd)}
                </span>
              ))}
              {effectiveRebalMode === 'shielded' && separatedTrancheSuggestions.bilReservePct > 0.1 && (
                <strong style={{ color: '#FBBF24' }}>
                  💵 純現金保留 ({fmtNum(separatedTrancheSuggestions.bilReservePct, 1)}%) ≈ {fmtTwd(separatedTrancheSuggestions.bilReserveTwd)}
                </strong>
              )}
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '0.42rem', flexWrap: 'wrap' }}>
            <select
              value={effectiveRebalMode}
              onChange={(e) => setRebalMode(e.target.value)}
              style={{ background: 'rgba(15,23,42,0.9)', color: '#FDE047', border: '1px solid rgba(253,224,71,0.4)', borderRadius: '6px', padding: '0.3rem 0.55rem', fontSize: '0.74rem', fontWeight: 'bold' }}
            >
              <option value="shielded">{`🛡️ 含盾實戰 (${fmtNum(shieldStatus.exposure_pct ?? 100, 1)}%股 + ${fmtNum(shieldStatus.cash_bil_pct ?? 0, 1)}%現金)`}</option>
              <option value="unshielded">{`🚀 純股無盾 100%`}</option>
            </select>
            <button
              type="button"
              onClick={handleOpenAddPosition}
              style={{
                background: 'linear-gradient(135deg, #3B82F6, #2563EB)',
                border: '1px solid #60A5FA',
                color: '#FFF',
                padding: '0.32rem 0.72rem',
                borderRadius: '6px',
                fontSize: '0.75rem',
                fontWeight: 'bold',
                cursor: 'pointer',
              }}
            >
              ➕ 新增持股
            </button>
            <button
              type="button"
              onClick={handleSyncToOfficialABTranches}
              style={{
                background: 'linear-gradient(135deg, #10B981, #059669)',
                border: '1px solid #34D399',
                color: '#FFF',
                padding: '0.32rem 0.72rem',
                borderRadius: '6px',
                fontSize: '0.75rem',
                fontWeight: 'bold',
                cursor: 'pointer',
              }}
            >
              ⚡ 一鍵重置同步 4-Pod
            </button>
            <button
              type="button"
              onClick={() => handleCopySeparatedOrders('NETTED')}
              style={{
                background: 'rgba(16, 185, 129, 0.18)',
                border: '1px solid #34D399',
                color: '#6EE7B7',
                padding: '0.3rem 0.62rem',
                borderRadius: '6px',
                fontSize: '0.73rem',
                fontWeight: 'bold',
                cursor: 'pointer',
              }}
            >
              📋 複製淨額總單
            </button>
            {dismissedSuggestions.length > 0 && (
              <button
                type="button"
                onClick={() => {
                  setDismissedSuggestions([]);
                  triggerNotice('✓ 已重設調倉跟單標記！');
                }}
                style={{
                  background: 'rgba(239, 68, 68, 0.18)',
                  border: '1px solid #EF4444',
                  color: '#FCA5A5',
                  padding: '0.3rem 0.58rem',
                  borderRadius: '6px',
                  fontSize: '0.73rem',
                  fontWeight: 'bold',
                  cursor: 'pointer',
                }}
              >
                ↺ 重設 ({dismissedSuggestions.length})
              </button>
            )}
          </div>
        </div>

        {/* Quick Preferences Bar (#1 Drift Tolerance + #4 Lot Rounding + #5 Broker Reconcile) */}
        <div style={{
          display: 'flex',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: '0.5rem 0.75rem',
          background: 'rgba(15, 23, 42, 0.7)',
          border: '1px solid rgba(148, 163, 184, 0.22)',
          borderRadius: '8px',
          padding: '0.5rem 0.75rem',
          marginBottom: '0.75rem',
          fontSize: '0.74rem',
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
            <span style={{ color: '#94A3B8', fontWeight: 'bold' }}>免動容忍帶</span>
            <select
              value={driftTolerancePct}
              onChange={(e) => setDriftTolerancePct(Number(e.target.value))}
              style={{ background: 'rgba(0,0,0,0.55)', color: '#6EE7B7', border: '1px solid rgba(16,185,129,0.45)', borderRadius: '5px', padding: '0.2rem 0.45rem', fontSize: '0.73rem', fontWeight: 'bold' }}
            >
              <option value={0}>0% 嚴格對齊</option>
              <option value={3}>±3% 推薦</option>
              <option value={5}>±5% 極簡</option>
              <option value={10}>±10% 僅大換倉</option>
            </select>
            {separatedTrancheSuggestions.driftSuppressedCount > 0 && (
              <span style={{ fontSize: '0.69rem', background: 'rgba(16,185,129,0.16)', color: '#6EE7B7', border: '1px solid rgba(16,185,129,0.35)', padding: '2px 6px', borderRadius: '99px', fontWeight: 'bold' }}>
                ✨ 已濾除 {separatedTrancheSuggestions.driftSuppressedCount} 筆零碎微調
              </span>
            )}
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
            <span style={{ color: '#94A3B8', fontWeight: 'bold' }}>🇺🇸 美股單位</span>
            <select
              value={usLotStep}
              onChange={(e) => setUsLotStep(Number(e.target.value))}
              style={{ background: 'rgba(0,0,0,0.55)', color: '#93C5FD', border: '1px solid rgba(59,130,246,0.4)', borderRadius: '5px', padding: '0.2rem 0.45rem', fontSize: '0.73rem', fontWeight: 'bold' }}
            >
              <option value={1}>整股</option>
              <option value={0.01}>碎股 0.01</option>
            </select>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
            <span style={{ color: '#94A3B8', fontWeight: 'bold' }}>🇹🇼 台股單位</span>
            <select
              value={twLotStep}
              onChange={(e) => setTwLotStep(Number(e.target.value))}
              style={{ background: 'rgba(0,0,0,0.55)', color: '#FDE047', border: '1px solid rgba(253,224,71,0.4)', borderRadius: '5px', padding: '0.2rem 0.45rem', fontSize: '0.73rem', fontWeight: 'bold' }}
            >
              <option value={1}>1股 (零股精確)</option>
              <option value={10}>10股</option>
              <option value={100}>100股</option>
              <option value={1000}>整張 1000股</option>
            </select>
          </div>
          <button
            type="button"
            onClick={handleOpenReconcileModal}
            style={{
              marginLeft: 'auto',
              background: 'linear-gradient(135deg, #0EA5E9, #6366F1)',
              border: '1px solid rgba(125,211,252,0.55)',
              color: '#FFF',
              padding: '0.26rem 0.7rem',
              borderRadius: '6px',
              fontSize: '0.73rem',
              fontWeight: 'bold',
              cursor: 'pointer',
            }}
          >
            📸 券商總股數對帳
          </button>
        </div>

        {/* 🚀 本次換倉 3 步精靈 (#2 Wizard + #3 V19 Same-Currency Cash-Neutral Pairing + #4 Currency Pools) */}
        {(() => {
          const activeCode = POD_ORDER.includes(wizardPodCode)
            ? wizardPodCode
            : separatedTrancheSuggestions.nearestPodCode || 'A1';
          const activeCard =
            separatedTrancheSuggestions.podCards.find((c) => c.podCode === activeCode) ||
            separatedTrancheSuggestions.podCards[0];
          if (!activeCard) return null;

          const podSellRows = activeCard.rows.filter(
            (r) => (r.action === '賣出' || r.action === '減持') && !r.isBalanced && !r.isExecuted
          );
          const legacyOpenRows = separatedTrancheSuggestions.legacyExitSuggestions.filter((x) => !x.isExecuted);
          const step1Rows = [...podSellRows, ...legacyOpenRows];
          const step2BuyRows = activeCard.rows.filter(
            (r) => (r.action === '買入' || r.action === '加碼') && !r.isBalanced && !r.isExecuted
          );
          const holdCount = activeCard.rows.filter((r) => r.action === '續抱').length;
          const allWizardRows = [...step1Rows, ...step2BuyRows];
          const checkedWizardSuggs = allWizardRows.filter((r) => !!wizardSelectedKeys[r.key]);

          const calcPool = (isUsd) => {
            let sellSum = 0;
            let buySum = 0;
            checkedWizardSuggs.forEach((s) => {
              if ((s.currency === 'USD') !== isUsd) return;
              const rv = getRowValues(s);
              const amt = (parseFloat(rv.shares) || s.recShares) * (parseFloat(rv.price) || s.defaultPrice);
              if (s.action === '賣出' || s.action === '減持') sellSum += amt;
              else buySum += amt;
            });
            return { sellSum, buySum, net: sellSum - buySum };
          };
          const usPool = calcPool(true);
          const twPool = calcPool(false);

          const toggleKey = (key) => {
            setWizardSelectedKeys((prev) => ({ ...prev, [key]: !prev[key] }));
          };
          const selectAllPod = () => {
            const next = {};
            podSellRows.forEach((r) => { next[r.key] = true; });
            step2BuyRows.forEach((r) => { next[r.key] = true; });
            setWizardSelectedKeys(next);
          };

          const renderPoolPill = (label, pool, isUsd) => {
            const pfx = isUsd ? 'US$' : 'NT$';
            const fAmt = (v) => `${pfx}${Math.round(Math.abs(v)).toLocaleString('en-US')}`;
            const isEnough = pool.net >= -1;
            return (
              <div style={{
                flex: '1 1 260px',
                background: isEnough ? 'rgba(16,185,129,0.08)' : 'rgba(245,158,11,0.1)',
                border: `1px solid ${isEnough ? 'rgba(16,185,129,0.45)' : 'rgba(245,158,11,0.5)'}`,
                borderRadius: '7px',
                padding: '0.45rem 0.68rem',
                fontSize: '0.73rem',
                display: 'flex',
                flexDirection: 'column',
                gap: '2px',
              }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <strong style={{ color: isUsd ? '#93C5FD' : '#FDE047' }}>{label}</strong>
                  <strong style={{ color: isEnough ? '#34D399' : '#FBBF24', fontFamily: 'monospace' }}>
                    {pool.buySum === 0 && pool.sellSum === 0 ? '尚未勾選' : isEnough ? `淨剩 ${fAmt(pool.net)}` : `淨缺 ${fAmt(pool.net)}`}
                  </strong>
                </div>
                <div style={{ color: '#CBD5E1', fontFamily: 'monospace', fontSize: '0.7rem' }}>
                  賣出回流 {fAmt(pool.sellSum)} ／ 買入需 {fAmt(pool.buySum)}
                  {!isUsd && <span style={{ color: '#94A3B8' }}> ｜ 帳上閒置 {fmtTwd(idleCash)}</span>}
                </div>
              </div>
            );
          };

          return (
            <div style={{
              marginBottom: '0.9rem',
              background: 'linear-gradient(135deg, rgba(30, 41, 59, 0.92), rgba(15, 23, 42, 0.95))',
              border: '1px solid rgba(251, 191, 36, 0.5)',
              borderTop: '3px solid #FBBF24',
              borderRadius: '9px',
              padding: '0.85rem',
            }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', flexWrap: 'wrap' }}>
                  <strong style={{ color: '#FDE047', fontSize: '0.98rem' }}>🚀 本次換倉 3 步精靈</strong>
                  <select
                    value={activeCode}
                    onChange={(e) => {
                      setWizardPodCode(e.target.value);
                      setWizardSelectedKeys({});
                    }}
                    style={{ background: 'rgba(15,23,42,0.9)', color: '#F8FAFC', border: '1px solid rgba(251,191,36,0.5)', borderRadius: '5px', padding: '0.2rem 0.5rem', fontSize: '0.74rem', fontWeight: 'bold' }}
                  >
                    {separatedTrancheSuggestions.podCards.map((c) => (
                      <option key={`wiz_opt_${c.podCode}`} value={c.podCode}>
                        {`${c.podCode} (${c.isNextPod ? '🔥下次輪動 ' : ''}${c.pod?.next_rebal_date || '-'})`}
                      </option>
                    ))}
                  </select>
                  <span style={{ fontSize: '0.71rem', color: '#94A3B8' }}>
                    {activeCard.isNextPod ? `🔥 下一輪動艙 ${activeCard.pod?.next_rebal_date || ''}` : `預定輪動 ${activeCard.pod?.next_rebal_date || ''}`}
                  </span>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', flexWrap: 'wrap' }}>
                  {legacyOpenRows.length > 0 && (
                    <button
                      type="button"
                      onClick={() => handleAutoPairLegacyForPod(activeCode)}
                      style={{
                        background: 'rgba(245, 158, 11, 0.2)',
                        border: '1px solid rgba(251, 191, 36, 0.65)',
                        color: '#FDE047',
                        padding: '0.26rem 0.62rem',
                        borderRadius: '6px',
                        fontSize: '0.72rem',
                        fontWeight: 'bold',
                        cursor: 'pointer',
                      }}
                    >
                      🔄 自動勾選 V19 同幣別換血配對
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => setWizardOpen((v) => !v)}
                    style={{
                      background: 'rgba(255,255,255,0.08)',
                      border: '1px solid rgba(255,255,255,0.2)',
                      color: '#E2E8F0',
                      padding: '0.26rem 0.6rem',
                      borderRadius: '6px',
                      fontSize: '0.72rem',
                      fontWeight: 'bold',
                      cursor: 'pointer',
                    }}
                  >
                    {wizardOpen ? '🔼 收合精靈' : '🔽 展開精靈'}
                  </button>
                </div>
              </div>

              {wizardOpen && (
                <div style={{ marginTop: '0.75rem', display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
                  {/* Step 1: 先賣 */}
                  <div style={{ background: 'rgba(0,0,0,0.26)', borderRadius: '7px', padding: '0.6rem 0.7rem', border: '1px solid rgba(239,68,68,0.28)' }}>
                    <div style={{ fontSize: '0.8rem', fontWeight: 'bold', color: '#FCA5A5', marginBottom: '0.35rem' }}>
                      Step 1 先賣出／減持（{activeCode} 退出 {podSellRows.length} 筆 ＋ V19 舊倉待轉 {legacyOpenRows.length} 筆）
                    </div>
                    {step1Rows.length === 0 ? (
                      <div style={{ fontSize: '0.73rem', color: '#6EE7B7' }}>✅ 目前無需賣出任何股票，可直接跳至 Step 2。</div>
                    ) : (
                      <div style={{ overflowX: 'auto' }}>
                        <table className="custom-table" style={{ width: '100%', fontSize: '0.74rem' }}>
                          <tbody>
                            {step1Rows.map((s) => {
                              const rv = getRowValues(s);
                              const isUsd = s.currency === 'USD';
                              const checked = !!wizardSelectedKeys[s.key];
                              const est = (parseFloat(rv.shares) || s.recShares) * (parseFloat(rv.price) || s.defaultPrice);
                              return (
                                <tr key={`w1_${s.key}`} style={{ background: checked ? 'rgba(239,68,68,0.08)' : 'transparent' }}>
                                  <td style={{ width: '28px', textAlign: 'center' }}>
                                    <input type="checkbox" checked={checked} onChange={() => toggleKey(s.key)} />
                                  </td>
                                  <td style={{ width: '52px', textAlign: 'center' }}>
                                    <span style={{ fontSize: '0.66rem', padding: '1px 5px', borderRadius: '3px', fontWeight: 'bold', background: `${s.actionColor}25`, color: s.actionColor }}>
                                      {s.action}
                                    </span>
                                  </td>
                                  <td>
                                    <span style={{ fontSize: '0.66rem', marginRight: '4px' }}>{isUsd ? '🇺🇸 USD' : '🇹🇼 TWD'}</span>
                                    <strong style={{ color: isUsd ? '#F8FAFC' : '#FDE047' }}>{s.ticker}</strong>{' '}
                                    <span style={{ color: '#CBD5E1' }}>{s.name.split(' (')[0]}</span>
                                    {s.podCode === 'LEGACY' && (
                                      <span style={{ marginLeft: '5px', fontSize: '0.63rem', color: '#FDE047', background: 'rgba(245,158,11,0.18)', padding: '0 4px', borderRadius: '3px' }}>
                                        V19舊倉
                                      </span>
                                    )}
                                  </td>
                                  <td style={{ textAlign: 'right', fontFamily: 'monospace', color: '#6EE7B7', whiteSpace: 'nowrap' }}>
                                    +{isUsd ? `US$${Math.round(est).toLocaleString()}` : `NT$${Math.round(est).toLocaleString()}`}
                                  </td>
                                  <td style={{ textAlign: 'right', width: '165px', whiteSpace: 'nowrap' }}>
                                    <input type="number" step="any" value={rv.shares} onChange={(e) => handleUpdateRowInput(s.key, 'shares', e.target.value)} style={{ width: '44px', padding: '1px 3px', borderRadius: '3px', background: 'rgba(0,0,0,0.65)', border: '1px solid #F59E0B', color: '#FDE047', textAlign: 'right', fontFamily: 'monospace', fontSize: '0.72rem', marginRight: '3px' }} />
                                    <input type="number" step="0.01" value={rv.price} onChange={(e) => handleUpdateRowInput(s.key, 'price', e.target.value)} style={{ width: '54px', padding: '1px 3px', borderRadius: '3px', background: 'rgba(0,0,0,0.65)', border: '1px solid rgba(255,255,255,0.28)', color: '#F8FAFC', textAlign: 'right', fontFamily: 'monospace', fontSize: '0.72rem', marginRight: '3px' }} />
                                    {isUsd && (
                                      <input type="number" step="0.01" value={rv.fxRate} onChange={(e) => handleUpdateRowInput(s.key, 'fxRate', e.target.value)} style={{ width: '44px', padding: '1px 2px', borderRadius: '3px', background: 'rgba(0,0,0,0.65)', border: '1px solid rgba(56,189,248,0.4)', color: '#7DD3FC', textAlign: 'right', fontFamily: 'monospace', fontSize: '0.7rem' }} />
                                    )}
                                  </td>
                                </tr>
                              );
                            })}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </div>

                  {/* Dual Currency Pools */}
                  <div style={{ display: 'flex', gap: '0.6rem', flexWrap: 'wrap' }}>
                    {renderPoolPill('🇺🇸 美股資金池', usPool, true)}
                    {renderPoolPill('🇹🇼 台股資金池', twPool, false)}
                  </div>

                  {/* Step 2: 再買 */}
                  <div style={{ background: 'rgba(0,0,0,0.26)', borderRadius: '7px', padding: '0.6rem 0.7rem', border: '1px solid rgba(16,185,129,0.28)' }}>
                    <div style={{ fontSize: '0.8rem', fontWeight: 'bold', color: '#6EE7B7', marginBottom: '0.35rem' }}>
                      Step 2 再買入／加碼（{activeCode} 待買 {step2BuyRows.length} 筆｜續抱免動 {holdCount} 檔）
                    </div>
                    {step2BuyRows.length === 0 ? (
                      <div style={{ fontSize: '0.73rem', color: '#6EE7B7' }}>✅ {activeCode} 所有標的皆已達標或落入免動容忍帶。</div>
                    ) : (
                      <div style={{ overflowX: 'auto' }}>
                        <table className="custom-table" style={{ width: '100%', fontSize: '0.74rem' }}>
                          <tbody>
                            {step2BuyRows.map((s) => {
                              const rv = getRowValues(s);
                              const isUsd = s.currency === 'USD';
                              const checked = !!wizardSelectedKeys[s.key];
                              const est = (parseFloat(rv.shares) || s.recShares) * (parseFloat(rv.price) || s.defaultPrice);
                              return (
                                <tr key={`w2_${s.key}`} style={{ background: checked ? 'rgba(16,185,129,0.08)' : 'transparent' }}>
                                  <td style={{ width: '28px', textAlign: 'center' }}>
                                    <input type="checkbox" checked={checked} onChange={() => toggleKey(s.key)} />
                                  </td>
                                  <td style={{ width: '52px', textAlign: 'center' }}>
                                    <span style={{ fontSize: '0.66rem', padding: '1px 5px', borderRadius: '3px', fontWeight: 'bold', background: `${s.actionColor}25`, color: s.actionColor }}>
                                      {s.action}
                                    </span>
                                  </td>
                                  <td>
                                    <span style={{ fontSize: '0.66rem', marginRight: '4px' }}>{isUsd ? '🇺🇸 USD' : '🇹🇼 TWD'}</span>
                                    <strong style={{ color: isUsd ? '#F8FAFC' : '#FDE047' }}>{s.ticker}</strong>{' '}
                                    <span style={{ color: '#CBD5E1' }}>{s.name.split(' (')[0]}</span>
                                    {s.sharedPods?.length > 1 && (
                                      <span style={{ marginLeft: '5px', fontSize: '0.63rem', color: '#7DD3FC', background: 'rgba(14,165,233,0.18)', padding: '0 4px', borderRadius: '3px' }}>
                                        🔗 共用 {s.sharedPods.join('+')}
                                      </span>
                                    )}
                                  </td>
                                  <td style={{ textAlign: 'right', fontFamily: 'monospace', color: '#FDE047', whiteSpace: 'nowrap' }}>
                                    -{isUsd ? `US$${Math.round(est).toLocaleString()}` : `NT$${Math.round(est).toLocaleString()}`}
                                  </td>
                                  <td style={{ textAlign: 'right', width: '165px', whiteSpace: 'nowrap' }}>
                                    <input type="number" step="any" value={rv.shares} onChange={(e) => handleUpdateRowInput(s.key, 'shares', e.target.value)} style={{ width: '44px', padding: '1px 3px', borderRadius: '3px', background: 'rgba(0,0,0,0.65)', border: '1px solid #34D399', color: '#FDE047', textAlign: 'right', fontFamily: 'monospace', fontSize: '0.72rem', marginRight: '3px' }} />
                                    <input type="number" step="0.01" value={rv.price} onChange={(e) => handleUpdateRowInput(s.key, 'price', e.target.value)} style={{ width: '54px', padding: '1px 3px', borderRadius: '3px', background: 'rgba(0,0,0,0.65)', border: '1px solid rgba(255,255,255,0.28)', color: '#F8FAFC', textAlign: 'right', fontFamily: 'monospace', fontSize: '0.72rem', marginRight: '3px' }} />
                                    {isUsd && (
                                      <input type="number" step="0.01" value={rv.fxRate} onChange={(e) => handleUpdateRowInput(s.key, 'fxRate', e.target.value)} style={{ width: '44px', padding: '1px 2px', borderRadius: '3px', background: 'rgba(0,0,0,0.65)', border: '1px solid rgba(56,189,248,0.4)', color: '#7DD3FC', textAlign: 'right', fontFamily: 'monospace', fontSize: '0.7rem' }} />
                                    )}
                                  </td>
                                </tr>
                              );
                            })}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </div>

                  {/* Step 3: 批次入帳 */}
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', flexWrap: 'wrap' }}>
                      <span style={{ fontSize: '0.76rem', color: '#CBD5E1', fontWeight: 'bold' }}>Step 3 執行與批次入帳：</span>
                      <button type="button" onClick={selectAllPod} style={{ background: 'rgba(255,255,255,0.08)', border: '1px solid rgba(255,255,255,0.2)', color: '#E2E8F0', padding: '0.24rem 0.55rem', borderRadius: '5px', fontSize: '0.71rem', cursor: 'pointer' }}>
                        全選本艙待辦
                      </button>
                      <button type="button" onClick={() => setWizardSelectedKeys({})} style={{ background: 'rgba(255,255,255,0.05)', border: '1px solid rgba(255,255,255,0.16)', color: '#94A3B8', padding: '0.24rem 0.55rem', borderRadius: '5px', fontSize: '0.71rem', cursor: 'pointer' }}>
                        清空勾選
                      </button>
                    </div>
                    <div style={{ display: 'flex', gap: '0.45rem', flexWrap: 'wrap' }}>
                      <button
                        type="button"
                        onClick={() => handleCopySplitCurrencyOrders(checkedWizardSuggs, `V24 ${activeCode} 換倉精靈`)}
                        style={{
                          background: 'rgba(99,102,241,0.2)',
                          border: '1px solid #818CF8',
                          color: '#C7D2FE',
                          padding: '0.32rem 0.72rem',
                          borderRadius: '6px',
                          fontSize: '0.74rem',
                          fontWeight: 'bold',
                          cursor: 'pointer',
                        }}
                      >
                        📋 複製已勾選分幣別小抄 ({checkedWizardSuggs.length} 筆)
                      </button>
                      <button
                        type="button"
                        onClick={() => handleBatchExecute(checkedWizardSuggs, () => setWizardSelectedKeys({}))}
                        style={{
                          background: checkedWizardSuggs.length > 0 ? 'linear-gradient(135deg, #10B981, #059669)' : 'rgba(148,163,184,0.2)',
                          border: `1px solid ${checkedWizardSuggs.length > 0 ? '#34D399' : 'rgba(148,163,184,0.3)'}`,
                          color: '#FFF',
                          padding: '0.32rem 0.8rem',
                          borderRadius: '6px',
                          fontSize: '0.74rem',
                          fontWeight: 'bold',
                          cursor: 'pointer',
                        }}
                      >
                        ✅ 批次寫入已勾選的 {checkedWizardSuggs.length} 筆交易
                      </button>
                    </div>
                  </div>
                </div>
              )}
            </div>
          );
        })()}

        {/* 4-Pod Filter Bar */}
        <div style={{ display: 'flex', gap: '0.38rem', flexWrap: 'wrap', marginBottom: '0.85rem', background: 'rgba(0,0,0,0.32)', padding: '5px', borderRadius: '8px', alignItems: 'center' }}>
          {[
            { id: 'ALL_4', label: '🧩 全部 4 艙 (2×2)', color: '#10B981' },
            { id: 'NEXT_POD', label: `🔥 只看下期 (${separatedTrancheSuggestions.nearestPodCode})`, color: '#F59E0B' },
            ...separatedTrancheSuggestions.podCards.map((c) => ({
              id: c.podCode,
              label: `${c.podCode} (${c.pendingCount})`,
              color: c.meta.color,
            })),
            { id: 'NETTED', label: `🔗 淨額合併下單總表 (${separatedTrancheSuggestions.nettedSuggestions.filter((r) => r.action !== '續抱').length})`, color: '#6366F1' },
          ].map((btn) => {
            const active = followPodFilter === btn.id;
            return (
              <button
                key={`ff_${btn.id}`}
                type="button"
                onClick={() => setFollowPodFilter(btn.id)}
                style={{
                  border: `1px solid ${active ? btn.color : 'rgba(255,255,255,0.08)'}`,
                  borderRadius: '6px',
                  padding: '0.3rem 0.68rem',
                  fontSize: '0.74rem',
                  fontWeight: 'bold',
                  cursor: 'pointer',
                  background: active ? `${btn.color}30` : 'transparent',
                  color: active ? '#FFF' : '#94A3B8',
                }}
              >
                {btn.label}
              </button>
            );
          })}
          <span style={{ marginLeft: 'auto', fontSize: '0.7rem', color: '#94A3B8', paddingRight: '4px' }}>
            💡 下券商單建議切到「🔗 淨額合併下單總表」，自動抵銷跨艙重疊！
          </span>
        </div>

        {/* 4-Pod Independent Follow-Trade Cards */}
        {followPodFilter !== 'NETTED' && (
          <div style={{ display: 'grid', gridTemplateColumns: followPodFilter === 'ALL_4' ? 'repeat(auto-fit, minmax(470px, 1fr))' : '1fr', gap: '0.95rem' }}>
            {separatedTrancheSuggestions.podCards
              .filter((c) => {
                if (followPodFilter === 'ALL_4') return true;
                if (followPodFilter === 'NEXT_POD') return c.isNextPod;
                return c.podCode === followPodFilter;
              })
              .map((card) => {
                const { podCode, meta, isNextPod, podExpPct, budgetTwd, pod, rows } = card;
                return (
                  <div
                    key={`follow_pod_${podCode}`}
                    style={{
                      background: isNextPod ? 'rgba(245, 158, 11, 0.05)' : `${meta.color}0D`,
                      border: `1px solid ${isNextPod ? 'rgba(251, 191, 36, 0.6)' : `${meta.color}66`}`,
                      borderTop: `3px solid ${isNextPod ? '#FBBF24' : meta.color}`,
                      borderRadius: '8px',
                      padding: '0.85rem',
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.4rem', marginBottom: '0.45rem' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', flexWrap: 'wrap' }}>
                        <span style={{ fontSize: '0.95rem', fontWeight: 'bold', color: meta.color }}>
                          {meta.badge}（預算 {fmtNum(podExpPct, 2)}% ≈ {fmtTwd(budgetTwd)}）
                        </span>
                        {isNextPod && (
                          <span style={{ fontSize: '0.67rem', background: 'rgba(245,158,11,0.25)', color: '#FDE047', border: '1px solid rgba(251,191,36,0.6)', padding: '1px 6px', borderRadius: '4px', fontWeight: 'bold' }}>
                            🔥 下次輪動
                          </span>
                        )}
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem', flexWrap: 'wrap' }}>
                        <span style={{ fontSize: '0.69rem', color: '#94A3B8', fontFamily: 'monospace' }}>
                          下次 {pod?.next_rebal_date || '-'}
                        </span>
                        <button
                          type="button"
                          onClick={() => handleCopySeparatedOrders(podCode)}
                          style={{ border: `1px solid ${meta.color}88`, background: `${meta.color}20`, color: meta.color, padding: '2px 6px', borderRadius: '4px', fontSize: '0.7rem', fontWeight: 'bold', cursor: 'pointer' }}
                        >
                          📋 複製 {podCode}
                        </button>
                        <button
                          type="button"
                          onClick={() => handleSyncSinglePod(podCode)}
                          style={{ border: '1px solid rgba(16,185,129,0.55)', background: 'rgba(16,185,129,0.18)', color: '#6EE7B7', padding: '2px 6px', borderRadius: '4px', fontSize: '0.7rem', fontWeight: 'bold', cursor: 'pointer' }}
                        >
                          ⚡ 僅同步此艙
                        </button>
                      </div>
                    </div>

                    <div style={{ overflowX: 'auto' }}>
                      <table className="custom-table" style={{ width: '100%', fontSize: '0.77rem' }}>
                        <thead>
                          <tr style={{ background: 'rgba(0,0,0,0.35)' }}>
                            <th style={{ width: '50px', textAlign: 'center' }}>動作</th>
                            <th>股票 / 共享</th>
                            <th style={{ textAlign: 'right' }}>艙內% (目標額)</th>
                            <th style={{ textAlign: 'right' }}>本艙 應/現</th>
                            <th style={{ textAlign: 'right', color: '#FDE047' }}>建議買賣</th>
                            <th style={{ textAlign: 'center', width: '215px' }}>記帳 (股數 / 我買的價 / 匯率)</th>
                          </tr>
                        </thead>
                        <tbody>
                          {rows.map((sugg) => {
                            const rowVal = getRowValues(sugg);
                            const isUsd = sugg.currency === 'USD';
                            const isBuySide = sugg.action === '買入' || sugg.action === '加碼';
                            return (
                              <tr key={sugg.key} style={{ background: isBuySide ? 'rgba(16, 185, 129, 0.05)' : 'rgba(255,255,255,0.015)' }}>
                                <td style={{ textAlign: 'center' }}>
                                  <span style={{
                                    padding: '2px 5px',
                                    borderRadius: '4px',
                                    fontWeight: 'bold',
                                    fontSize: '0.69rem',
                                    background: `${sugg.actionColor}25`,
                                    color: sugg.actionColor,
                                    border: `1px solid ${sugg.actionColor}60`,
                                    whiteSpace: 'nowrap',
                                  }}>
                                    {sugg.action}
                                  </span>
                                </td>
                                <td>
                                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.28rem', flexWrap: 'wrap' }}>
                                    <strong style={{ color: sugg.currency === 'TWD' ? '#FDE047' : '#F8FAFC', fontSize: '0.82rem' }}>{sugg.ticker}</strong>
                                    <span style={{ color: '#E2E8F0', fontSize: '0.73rem' }}>{sugg.name.split(' (')[0]}</span>
                                    <StockChartButton ticker={sugg.ticker} name={sugg.name} />
                                  </div>
                                  {sugg.sharedPods.length > 1 && (
                                    <div style={{ fontSize: '0.63rem', color: '#7DD3FC', marginTop: '1px' }}>
                                      🔗 共用 {sugg.sharedPods.join('+')} (總應 {sugg.totalTargetAllPods} / 總現 {sugg.totalHeldAllPods})
                                    </div>
                                  )}
                                </td>
                                <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>
                                  <div style={{ color: meta.color, fontWeight: 'bold' }}>{fmtNum(sugg.trancheWeightPct, 1)}%</div>
                                  <div style={{ fontSize: '0.65rem', color: '#94A3B8' }}>
                                    {isUsd ? `$${Math.round(sugg.targetOrig).toLocaleString()}` : `NT$${Math.round(sugg.targetTwd).toLocaleString()}`}
                                  </div>
                                </td>
                                <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>
                                  <div style={{ color: '#F8FAFC', fontWeight: 'bold' }}>應 {sugg.targetShares}</div>
                                  <div style={{ fontSize: '0.66rem', color: sugg.currentShares > 0 ? '#34D399' : '#94A3B8' }}>現 {sugg.currentShares}</div>
                                </td>
                                <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>
                                  {sugg.action === '續抱' ? (
                                    <span style={{ color: '#34D399', fontWeight: 'bold', fontSize: '0.71rem' }}>已齊</span>
                                  ) : (
                                    <div>
                                      <div style={{ fontSize: '0.8rem', fontWeight: 'bold', color: isBuySide ? '#FDE047' : '#FCA5A5' }}>
                                        {isBuySide ? `+${sugg.recShares}` : `-${sugg.recShares}`} 股
                                      </div>
                                      <div style={{ fontSize: '0.65rem', color: '#CBD5E1' }}>
                                        {isUsd ? `$${Math.round(sugg.recAmountOrig).toLocaleString()}` : `NT$${Math.round(sugg.recAmountTwd).toLocaleString()}`}
                                      </div>
                                    </div>
                                  )}
                                </td>
                                <td style={{ textAlign: 'center' }}>
                                  {sugg.isExecuted ? (
                                    <button
                                      type="button"
                                      onClick={() => setDismissedSuggestions((prev) => prev.filter((k) => k !== sugg.key))}
                                      style={{ padding: '2px 6px', fontSize: '0.69rem', background: 'rgba(59, 130, 246, 0.2)', color: '#93C5FD', border: '1px solid rgba(59, 130, 246, 0.4)', borderRadius: '4px', cursor: 'pointer' }}
                                    >
                                      ✅已記帳(重算)
                                    </button>
                                  ) : sugg.action === '續抱' ? (
                                    <span style={{ fontSize: '0.7rem', color: '#34D399' }}>✅ 達標</span>
                                  ) : (
                                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '3px' }}>
                                      <input
                                        type="number"
                                        value={rowVal.shares}
                                        onChange={(e) => handleUpdateRowInput(sugg.key, 'shares', e.target.value)}
                                        title="成交股數"
                                        style={{ width: '44px', padding: '2px 3px', borderRadius: '3px', background: 'rgba(0,0,0,0.65)', border: `1px solid ${meta.color}`, color: '#FDE047', fontWeight: 'bold', textAlign: 'right', fontFamily: 'monospace', fontSize: '0.73rem' }}
                                      />
                                      <input
                                        type="number"
                                        step="0.01"
                                        value={rowVal.price}
                                        onChange={(e) => handleUpdateRowInput(sugg.key, 'price', e.target.value)}
                                        title="我實際買進/成交價位"
                                        style={{ width: '54px', padding: '2px 3px', borderRadius: '3px', background: 'rgba(0,0,0,0.65)', border: '1px solid rgba(255,255,255,0.28)', color: '#F8FAFC', textAlign: 'right', fontFamily: 'monospace', fontSize: '0.73rem' }}
                                      />
                                      {isUsd && (
                                        <input
                                          type="number"
                                          step="0.01"
                                          value={rowVal.fxRate}
                                          onChange={(e) => handleUpdateRowInput(sugg.key, 'fxRate', e.target.value)}
                                          title="USD/TWD 匯率"
                                          style={{ width: '45px', padding: '2px 2px', borderRadius: '3px', background: 'rgba(0,0,0,0.65)', border: '1px solid rgba(56,189,248,0.4)', color: '#7DD3FC', textAlign: 'right', fontFamily: 'monospace', fontSize: '0.71rem' }}
                                        />
                                      )}
                                      <button
                                        type="button"
                                        onClick={() => executeSuggestion(sugg)}
                                        style={{ padding: '2px 6px', fontSize: '0.71rem', background: `linear-gradient(135deg, ${sugg.actionColor}, #0284C7)`, color: '#FFF', border: 'none', borderRadius: '4px', fontWeight: 'bold', cursor: 'pointer', whiteSpace: 'nowrap' }}
                                      >
                                        送出
                                      </button>
                                    </div>
                                  )}
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  </div>
                );
              })}
          </div>
        )}

        {/* 🔗 Cross-Pod Netted Master Order Sheet */}
        {followPodFilter === 'NETTED' && (() => {
          const allNetted = separatedTrancheSuggestions.nettedSuggestions;
          const visibleNetted = allNetted.filter((s) => {
            if (nettedMarketFilter === 'US') return s.currency === 'USD';
            if (nettedMarketFilter === 'TW') return s.currency === 'TWD';
            return true;
          });
          const calcNetPool = (isUsd) => {
            let sellSum = 0;
            let buySum = 0;
            allNetted.forEach((s) => {
              if (s.action === '續抱' || s.isBalanced || s.isExecuted) return;
              if ((s.currency === 'USD') !== isUsd) return;
              const rv = getRowValues(s);
              const amt = (parseFloat(rv.shares) || s.recShares) * (parseFloat(rv.price) || s.defaultPrice);
              if (s.action === '賣出' || s.action === '減持') sellSum += amt;
              else buySum += amt;
            });
            return { sellSum, buySum, net: sellSum - buySum };
          };
          const usNet = calcNetPool(true);
          const twNet = calcNetPool(false);
          const checkedNetted = visibleNetted.filter((s) => !!nettedSelectedKeys[s.key] && s.action !== '續抱' && !s.isBalanced && !s.isExecuted);
          const fmtNetCard = (title, pool, isUsd) => {
            const pfx = isUsd ? 'US$' : 'NT$';
            const fA = (v) => `${pfx}${Math.round(Math.abs(v)).toLocaleString('en-US')}`;
            const ok = pool.net >= -1;
            return (
              <div style={{ flex: '1 1 250px', background: ok ? 'rgba(16,185,129,0.08)' : 'rgba(245,158,11,0.09)', border: `1px solid ${ok ? 'rgba(16,185,129,0.4)' : 'rgba(245,158,11,0.45)'}`, borderRadius: '7px', padding: '0.45rem 0.65rem', fontSize: '0.73rem' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <strong style={{ color: isUsd ? '#93C5FD' : '#FDE047' }}>{title}</strong>
                  <strong style={{ color: ok ? '#34D399' : '#FBBF24', fontFamily: 'monospace' }}>
                    {pool.buySum === 0 && pool.sellSum === 0 ? '無需換匯/動用' : ok ? `淨剩 ${fA(pool.net)}` : `淨缺 ${fA(pool.net)}`}
                  </strong>
                </div>
                <div style={{ color: '#CBD5E1', fontFamily: 'monospace', fontSize: '0.69rem' }}>
                  賣出回流 {fA(pool.sellSum)} ／ 買入需 {fA(pool.buySum)}
                </div>
              </div>
            );
          };
          return (
          <div style={{ background: 'rgba(99,102,241,0.06)', border: '1px solid rgba(99,102,241,0.45)', borderTop: '3px solid #6366F1', borderRadius: '8px', padding: '0.9rem' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem', marginBottom: '0.55rem' }}>
              <div>
                <div style={{ fontSize: '0.98rem', fontWeight: 'bold', color: '#A5B4FC' }}>
                  🔗 淨額合併下單總表（{visibleNetted.length} 檔・自動抵銷跨艙重疊）
                </div>
                <div style={{ fontSize: '0.73rem', color: '#CBD5E1', marginTop: '2px' }}>
                  同檔股票在多個 Pod 重複持有時，此表直接算出券商實際只需買賣的「淨額股數」，並支援美股/台股分幣別下單與批次記帳。
                </div>
              </div>
              <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap' }}>
                <button
                  type="button"
                  onClick={() => handleCopySplitCurrencyOrders(visibleNetted, 'V24 淨額合併下單總表')}
                  style={{ border: '1px solid #818CF8', background: 'rgba(99,102,241,0.22)', color: '#C7D2FE', padding: '0.28rem 0.65rem', borderRadius: '6px', fontSize: '0.73rem', fontWeight: 'bold', cursor: 'pointer' }}
                >
                  📋 複製分幣別下單小抄
                </button>
                <button
                  type="button"
                  onClick={() => handleBatchExecute(checkedNetted, () => setNettedSelectedKeys({}))}
                  style={{
                    border: `1px solid ${checkedNetted.length > 0 ? '#34D399' : 'rgba(148,163,184,0.3)'}`,
                    background: checkedNetted.length > 0 ? 'linear-gradient(135deg, #10B981, #059669)' : 'rgba(148,163,184,0.18)',
                    color: '#FFF',
                    padding: '0.28rem 0.68rem',
                    borderRadius: '6px',
                    fontSize: '0.73rem',
                    fontWeight: 'bold',
                    cursor: 'pointer',
                  }}
                >
                  ✅ 批次寫入已勾選 ({checkedNetted.length} 筆)
                </button>
              </div>
            </div>

            <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', marginBottom: '0.55rem' }}>
              {fmtNetCard('🇺🇸 美股資金池', usNet, true)}
              {fmtNetCard('🇹🇼 台股資金池', twNet, false)}
            </div>

            <div style={{ display: 'flex', gap: '0.35rem', flexWrap: 'wrap', alignItems: 'center', marginBottom: '0.55rem' }}>
              {[
                { id: 'ALL', label: `全部 (${allNetted.length})` },
                { id: 'US', label: `🇺🇸 美股 USD (${allNetted.filter((s) => s.currency === 'USD').length})` },
                { id: 'TW', label: `🇹🇼 台股 TWD (${allNetted.filter((s) => s.currency === 'TWD').length})` },
              ].map((m) => (
                <button
                  key={`nm_${m.id}`}
                  type="button"
                  onClick={() => setNettedMarketFilter(m.id)}
                  style={{
                    border: `1px solid ${nettedMarketFilter === m.id ? '#818CF8' : 'rgba(255,255,255,0.14)'}`,
                    background: nettedMarketFilter === m.id ? 'rgba(99,102,241,0.32)' : 'rgba(0,0,0,0.22)',
                    color: nettedMarketFilter === m.id ? '#FFF' : '#94A3B8',
                    borderRadius: '5px',
                    padding: '0.2rem 0.58rem',
                    fontSize: '0.72rem',
                    fontWeight: 'bold',
                    cursor: 'pointer',
                  }}
                >
                  {m.label}
                </button>
              ))}
              <button
                type="button"
                onClick={() => {
                  const next = {};
                  visibleNetted.forEach((s) => {
                    if (s.action !== '續抱' && !s.isBalanced && !s.isExecuted) next[s.key] = true;
                  });
                  setNettedSelectedKeys(next);
                }}
                style={{ marginLeft: 'auto', border: '1px solid rgba(255,255,255,0.18)', background: 'rgba(255,255,255,0.06)', color: '#CBD5E1', borderRadius: '5px', padding: '0.2rem 0.52rem', fontSize: '0.7rem', cursor: 'pointer' }}
              >
                全選待執行
              </button>
              <button
                type="button"
                onClick={() => setNettedSelectedKeys({})}
                style={{ border: '1px solid rgba(255,255,255,0.14)', background: 'transparent', color: '#94A3B8', borderRadius: '5px', padding: '0.2rem 0.52rem', fontSize: '0.7rem', cursor: 'pointer' }}
              >
                清空
              </button>
            </div>

            <div style={{ overflowX: 'auto' }}>
              <table className="custom-table" style={{ width: '100%', fontSize: '0.79rem' }}>
                <thead>
                  <tr style={{ background: 'rgba(0,0,0,0.35)' }}>
                    <th style={{ width: '32px', textAlign: 'center' }}>選</th>
                    <th style={{ width: '58px', textAlign: 'center' }}>動作</th>
                    <th>股票</th>
                    <th style={{ textAlign: 'center' }}>所屬 Pod / 來源</th>
                    <th style={{ textAlign: 'right' }}>總目標% (金額)</th>
                    <th style={{ textAlign: 'right' }}>總應有 / 現有</th>
                    <th style={{ textAlign: 'right', color: '#FDE047' }}>淨額買賣</th>
                    <th style={{ textAlign: 'center', width: '220px' }}>記帳 (股數 / 我買的價 / 匯率)</th>
                  </tr>
                </thead>
                <tbody>
                  {visibleNetted.map((sugg) => {
                    const rowVal = getRowValues(sugg);
                    const isUsd = sugg.currency === 'USD';
                    const isBuySide = sugg.action === '買入' || sugg.action === '加碼';
                    const canCheck = sugg.action !== '續抱' && !sugg.isBalanced && !sugg.isExecuted;
                    return (
                      <tr key={sugg.key} style={{ background: sugg.isLegacy ? 'rgba(245,158,11,0.06)' : isBuySide ? 'rgba(16,185,129,0.04)' : 'transparent' }}>
                        <td style={{ textAlign: 'center' }}>
                          {canCheck ? (
                            <input
                              type="checkbox"
                              checked={!!nettedSelectedKeys[sugg.key]}
                              onChange={() => setNettedSelectedKeys((p) => ({ ...p, [sugg.key]: !p[sugg.key] }))}
                            />
                          ) : '-'}
                        </td>
                        <td style={{ textAlign: 'center' }}>
                          <span style={{ padding: '2px 6px', borderRadius: '4px', fontWeight: 'bold', fontSize: '0.7rem', background: `${sugg.actionColor}25`, color: sugg.actionColor, border: `1px solid ${sugg.actionColor}60` }}>
                            {sugg.action}
                          </span>
                        </td>
                        <td>
                          <strong style={{ color: sugg.currency === 'TWD' ? '#FDE047' : '#F8FAFC' }}>{sugg.ticker}</strong>{' '}
                          <span style={{ color: '#CBD5E1' }}>{sugg.name.split(' (')[0]}</span>
                        </td>
                        <td style={{ textAlign: 'center' }}>
                          <span style={{
                            fontSize: '0.68rem',
                            fontWeight: 'bold',
                            fontFamily: 'monospace',
                            padding: '2px 6px',
                            borderRadius: '4px',
                            background: sugg.isLegacy ? 'rgba(245,158,11,0.2)' : 'rgba(56,189,248,0.16)',
                            color: sugg.isLegacy ? '#FDE047' : '#7DD3FC',
                            border: `1px solid ${sugg.isLegacy ? 'rgba(245,158,11,0.45)' : 'rgba(56,189,248,0.35)'}`,
                          }}>
                            {sugg.isLegacy ? '📦 V19 舊倉' : sugg.podTagText}
                          </span>
                        </td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>
                          <div>{fmtNum(sugg.totalWeightPct, 2)}%</div>
                          <div style={{ fontSize: '0.66rem', color: '#94A3B8' }}>{fmtTwd(sugg.targetTwd)}</div>
                        </td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>
                          <strong>應 {sugg.targetShares}</strong> / <span style={{ color: sugg.currentShares > 0 ? '#34D399' : '#94A3B8' }}>現 {sugg.currentShares}</span>
                        </td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>
                          {sugg.action === '續抱' ? (
                            <div>
                              <span style={{ color: '#34D399', fontWeight: 'bold' }}>0 股 (已齊)</span>
                              {sugg.isDriftSuppressed && (
                                <div style={{ fontSize: '0.62rem', color: '#6EE7B7' }}>免動 (±{driftTolerancePct}%)</div>
                              )}
                            </div>
                          ) : (
                            <div>
                              <strong style={{ color: isBuySide ? '#FDE047' : '#FCA5A5' }}>{isBuySide ? `+${sugg.recShares}` : `-${sugg.recShares}`} 股</strong>
                              <div style={{ fontSize: '0.66rem', color: '#CBD5E1' }}>
                                {isUsd ? `≈$${Math.round(sugg.recAmountOrig).toLocaleString()}` : `≈NT$${Math.round(sugg.recAmountTwd).toLocaleString()}`}
                              </div>
                            </div>
                          )}
                        </td>
                        <td style={{ textAlign: 'center' }}>
                          {sugg.isExecuted ? (
                            <button type="button" onClick={() => setDismissedSuggestions((p) => p.filter((k) => k !== sugg.key))} style={{ padding: '2px 6px', fontSize: '0.69rem', background: 'rgba(59,130,246,0.2)', color: '#93C5FD', border: '1px solid rgba(59,130,246,0.4)', borderRadius: '4px', cursor: 'pointer' }}>
                              ✅已記帳(重算)
                            </button>
                          ) : sugg.action === '續抱' ? (
                            <span style={{ fontSize: '0.7rem', color: '#34D399' }}>{sugg.isDriftSuppressed ? `免動 (±${driftTolerancePct}%)` : '✅ 達標'}</span>
                          ) : (
                            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '3px' }}>
                              <input type="number" step="any" value={rowVal.shares} onChange={(e) => handleUpdateRowInput(sugg.key, 'shares', e.target.value)} style={{ width: '44px', padding: '2px 3px', borderRadius: '3px', background: 'rgba(0,0,0,0.65)', border: '1px solid #818CF8', color: '#FDE047', fontWeight: 'bold', textAlign: 'right', fontFamily: 'monospace', fontSize: '0.73rem' }} />
                              <input type="number" step="0.01" value={rowVal.price} onChange={(e) => handleUpdateRowInput(sugg.key, 'price', e.target.value)} style={{ width: '54px', padding: '2px 3px', borderRadius: '3px', background: 'rgba(0,0,0,0.65)', border: '1px solid rgba(255,255,255,0.28)', color: '#F8FAFC', textAlign: 'right', fontFamily: 'monospace', fontSize: '0.73rem' }} />
                              {isUsd && (
                                <input type="number" step="0.01" value={rowVal.fxRate} onChange={(e) => handleUpdateRowInput(sugg.key, 'fxRate', e.target.value)} style={{ width: '45px', padding: '2px 2px', borderRadius: '3px', background: 'rgba(0,0,0,0.65)', border: '1px solid rgba(56,189,248,0.4)', color: '#7DD3FC', textAlign: 'right', fontFamily: 'monospace', fontSize: '0.71rem' }} />
                              )}
                              <button type="button" onClick={() => executeSuggestion(sugg)} style={{ padding: '2px 6px', fontSize: '0.71rem', background: `linear-gradient(135deg, ${sugg.actionColor}, #4F46E5)`, color: '#FFF', border: 'none', borderRadius: '4px', fontWeight: 'bold', cursor: 'pointer' }}>
                                送出
                              </button>
                            </div>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
          );
        })()}

        {/* 📦 上一版舊倉 (V19) 過渡清單 — 自動偵測非 V24 當期標的 */}
        {separatedTrancheSuggestions.legacyExitSuggestions.length > 0 && (
          <div style={{
            marginTop: '0.95rem',
            background: 'rgba(245, 158, 11, 0.08)',
            border: '1px solid rgba(245, 158, 11, 0.5)',
            borderTop: '3px solid #F59E0B',
            borderRadius: '8px',
            padding: '0.88rem',
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem', marginBottom: '0.55rem' }}>
              <div>
                <div style={{ fontSize: '0.96rem', fontWeight: 'bold', color: '#FDE047' }}>
                  📦 上一版舊倉 (V19) 過渡清單（共 {separatedTrancheSuggestions.legacyExitSuggestions.length} 筆・合計市值 {fmtTwd(separatedTrancheSuggestions.legacyTotalValueTwd)}・未實現 {separatedTrancheSuggestions.legacyTotalPnlTwd >= 0 ? '+' : ''}{fmtTwd(separatedTrancheSuggestions.legacyTotalPnlTwd)}）
                </div>
                <div style={{ fontSize: '0.72rem', color: '#CBD5E1', marginTop: '2px' }}>
                  這些股票不在 V24_SeqCat 當期 4-Pod 官方名單中。您可選擇<strong>分批隨下次輪動日 (`{nextRebalCountdown.next}`) 出場轉進 {separatedTrancheSuggestions.nearestPodCode}</strong>，或於下方直接賣出釋出資金；亦可到「3. 我的目前持股」調整歸屬標記。
                </div>
              </div>
              <button
                type="button"
                onClick={() => handleCopySeparatedOrders('LEGACY')}
                style={{ border: '1px solid #F59E0B', background: 'rgba(245,158,11,0.2)', color: '#FDE047', padding: '0.28rem 0.65rem', borderRadius: '6px', fontSize: '0.73rem', fontWeight: 'bold', cursor: 'pointer' }}
              >
                📋 複製舊倉賣單
              </button>
            </div>
            <div style={{ overflowX: 'auto' }}>
              <table className="custom-table" style={{ width: '100%', fontSize: '0.78rem' }}>
                <thead>
                  <tr style={{ background: 'rgba(0,0,0,0.35)' }}>
                    <th>舊倉標的</th>
                    <th style={{ textAlign: 'center' }}>原屬判斷</th>
                    <th style={{ textAlign: 'right' }}>持有股數</th>
                    <th style={{ textAlign: 'right' }}>成本 / 現價</th>
                    <th style={{ textAlign: 'right' }}>估計市值 (損益)</th>
                    <th style={{ textAlign: 'center', width: '220px' }}>出場記帳 (股數 / 成交價 / 匯率)</th>
                  </tr>
                </thead>
                <tbody>
                  {separatedTrancheSuggestions.legacyExitSuggestions.map((sugg) => {
                    const rv = getRowValues(sugg);
                    const isUsd = sugg.currency === 'USD';
                    const curr = isUsd ? '$' : 'NT$';
                    const pnlPos = Number(sugg.unrealizedPnlTwd || 0) >= 0;
                    return (
                      <tr key={sugg.key}>
                        <td>
                          <strong style={{ color: sugg.currency === 'TWD' ? '#FDE047' : '#F8FAFC' }}>{sugg.ticker}</strong>{' '}
                          <span style={{ color: '#E2E8F0' }}>{sugg.name.split(' (')[0]}</span>
                        </td>
                        <td style={{ textAlign: 'center' }}>
                          <span style={{ fontSize: '0.68rem', color: '#FDE047', background: 'rgba(245,158,11,0.16)', border: '1px solid rgba(245,158,11,0.4)', padding: '1px 6px', borderRadius: '4px' }}>
                            {sugg.sector}
                          </span>
                        </td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace', fontWeight: 'bold' }}>{fmtNum(sugg.currentShares, isUsd ? 2 : 0)} 股</td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace', color: '#CBD5E1' }}>
                          {curr}{fmtNum(sugg.officialEntryPrice, 2)} / <strong style={{ color: '#F8FAFC' }}>{curr}{fmtNum(sugg.defaultPrice, 2)}</strong>
                        </td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>
                          <div style={{ color: '#67E8F9', fontWeight: 'bold' }}>{fmtTwd(sugg.recAmountTwd)}</div>
                          <div style={{ fontSize: '0.67rem', color: pnlPos ? '#F87171' : '#34D399' }}>
                            {pnlPos ? '+' : ''}{fmtTwd(sugg.unrealizedPnlTwd)} ({fmtPct(sugg.unrealizedRetPct)})
                          </div>
                        </td>
                        <td style={{ textAlign: 'center' }}>
                          {sugg.isExecuted ? (
                            <button type="button" onClick={() => setDismissedSuggestions((p) => p.filter((k) => k !== sugg.key))} style={{ padding: '2px 6px', fontSize: '0.69rem', background: 'rgba(59,130,246,0.2)', color: '#93C5FD', border: '1px solid rgba(59,130,246,0.4)', borderRadius: '4px', cursor: 'pointer' }}>
                              ✅已記帳(重算)
                            </button>
                          ) : (
                            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '3px' }}>
                              <input type="number" value={rv.shares} onChange={(e) => handleUpdateRowInput(sugg.key, 'shares', e.target.value)} style={{ width: '44px', padding: '2px 3px', borderRadius: '3px', background: 'rgba(0,0,0,0.65)', border: '1px solid #F59E0B', color: '#FDE047', fontWeight: 'bold', textAlign: 'right', fontFamily: 'monospace', fontSize: '0.73rem' }} />
                              <input type="number" step="0.01" value={rv.price} onChange={(e) => handleUpdateRowInput(sugg.key, 'price', e.target.value)} style={{ width: '54px', padding: '2px 3px', borderRadius: '3px', background: 'rgba(0,0,0,0.65)', border: '1px solid rgba(255,255,255,0.28)', color: '#F8FAFC', textAlign: 'right', fontFamily: 'monospace', fontSize: '0.73rem' }} />
                              {isUsd && (
                                <input type="number" step="0.01" value={rv.fxRate} onChange={(e) => handleUpdateRowInput(sugg.key, 'fxRate', e.target.value)} style={{ width: '45px', padding: '2px 2px', borderRadius: '3px', background: 'rgba(0,0,0,0.65)', border: '1px solid rgba(56,189,248,0.4)', color: '#7DD3FC', textAlign: 'right', fontFamily: 'monospace', fontSize: '0.71rem' }} />
                              )}
                              <button type="button" onClick={() => executeSuggestion(sugg)} style={{ padding: '2px 6px', fontSize: '0.71rem', background: 'linear-gradient(135deg, #EF4444, #B91C1C)', color: '#FFF', border: 'none', borderRadius: '4px', fontWeight: 'bold', cursor: 'pointer' }}>
                                賣出
                              </button>
                            </div>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* 🛡️ BIL 護盾避險倉獨立跟單列 (僅在現金避險水位 > 0 或已持有 BIL 時顯示) */}
        {(separatedTrancheSuggestions.bilReservePct > 0.1 || separatedTrancheSuggestions.bilSuggestion.currentShares > 0) && (() => {
          const bilSugg = separatedTrancheSuggestions.bilSuggestion;
          const rv = getRowValues(bilSugg);
          const isBuySide = bilSugg.action === '買入' || bilSugg.action === '加碼';
          return (
            <div style={{
              marginTop: '0.9rem',
              background: 'rgba(245, 158, 11, 0.08)',
              border: '1px solid rgba(245, 158, 11, 0.45)',
              borderTop: '3px solid #F59E0B',
              borderRadius: '8px',
              padding: '0.85rem',
            }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem', marginBottom: '0.55rem' }}>
                <div>
                  <span style={{ fontSize: '0.95rem', fontWeight: 'bold', color: '#FDE047' }}>
                    🛡️ BIL 護盾避險倉跟單建議（當期防禦避險水位 {fmtNum(separatedTrancheSuggestions.bilReservePct, 1)}% ｜ 現價 US$ {fmtNum(bilSugg.defaultPrice, 2)} {bilSugg.priceDate ? `(${bilSugg.priceDate})` : ''}）
                  </span>
                  <div style={{ fontSize: '0.72rem', color: '#CBD5E1', marginTop: '2px' }}>
                    {bilReserveMode === 'split_currency'
                      ? '⚖️ 分幣別泊車：僅美股護盾份額停泊美元 BIL，台股部分留台幣現金避險，大幅降低雙向結匯匯差與手續費。'
                      : bilReserveMode === 'twd_cash'
                        ? '💵 純現金 0% 模式（與回測基準一致：0% 美元 BIL 曝險，免換匯摩擦與匯損，22Y 僅差 0.18%/年）。'
                        : '💵 100% 依模型買進 BIL（美元短債避險領息，含 USD/TWD 匯率追蹤，待護盾解除自動提醒賣出）。'}
                  </div>
                </div>
                <select
                  value={bilReserveMode}
                  onChange={(e) => setBilReserveMode(e.target.value)}
                  style={{ background: 'rgba(15,23,42,0.9)', color: '#FDE047', border: '1px solid rgba(245,158,11,0.45)', borderRadius: '6px', padding: '0.28rem 0.55rem', fontSize: '0.74rem', fontWeight: 'bold' }}
                >
                  <option value="twd_cash">💵 純現金 0% 防守 (預設・0% BIL)</option>
                  <option value="bil_all">{`💵 全買 BIL (${fmtNum(separatedTrancheSuggestions.bilReservePct, 1)}%)`}</option>
                  <option value="split_currency">{`⚖️ 分幣別泊車 (僅美股部分買 BIL ${fmtNum(bilSugg.trancheWeightPct, 1)}%)`}</option>
                </select>
              </div>
              <div style={{ overflowX: 'auto' }}>
                <table className="custom-table" style={{ width: '100%', fontSize: '0.79rem' }}>
                  <thead>
                    <tr style={{ background: 'rgba(0,0,0,0.35)' }}>
                      <th style={{ width: '60px', textAlign: 'center' }}>動作</th>
                      <th>避險標的</th>
                      <th style={{ textAlign: 'right' }}>目標比率 (金額)</th>
                      <th style={{ textAlign: 'right' }}>應有 / 現有股數</th>
                      <th style={{ textAlign: 'right', color: '#FDE047' }}>建議買賣</th>
                      <th style={{ textAlign: 'center', width: '220px' }}>記帳 (股數 / 我買的價 / 匯率)</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      <td style={{ textAlign: 'center' }}>
                        <span style={{ padding: '2px 6px', borderRadius: '4px', fontWeight: 'bold', fontSize: '0.71rem', background: `${bilSugg.actionColor}25`, color: bilSugg.actionColor, border: `1px solid ${bilSugg.actionColor}60` }}>
                          {bilSugg.action}
                        </span>
                      </td>
                      <td>
                        <strong style={{ color: '#FDE047' }}>BIL</strong> <span style={{ color: '#E2E8F0' }}>{bilSugg.name}</span>
                      </td>
                      <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>
                        <strong style={{ color: '#FBBF24' }}>{fmtNum(bilSugg.trancheWeightPct, 1)}%</strong>
                        <div style={{ fontSize: '0.67rem', color: '#94A3B8' }}>
                          ${Math.round(bilSugg.targetOrig).toLocaleString()} ({fmtTwd(bilSugg.targetTwd)})
                        </div>
                      </td>
                      <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>
                        <strong style={{ color: '#F8FAFC' }}>應 {bilSugg.targetShares} 股</strong>
                        <div style={{ fontSize: '0.68rem', color: bilSugg.currentShares > 0 ? '#34D399' : '#94A3B8' }}>現 {bilSugg.currentShares} 股</div>
                      </td>
                      <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>
                        {bilSugg.action === '續抱' ? (
                          <span style={{ color: '#34D399', fontWeight: 'bold' }}>0 股 (已齊)</span>
                        ) : (
                          <div>
                            <strong style={{ color: isBuySide ? '#FDE047' : '#FCA5A5' }}>{isBuySide ? `+${bilSugg.recShares} 股` : `-${bilSugg.recShares} 股`}</strong>
                            <div style={{ fontSize: '0.67rem', color: '#CBD5E1' }}>≈${Math.round(bilSugg.recAmountOrig).toLocaleString()}</div>
                          </div>
                        )}
                      </td>
                      <td style={{ textAlign: 'center' }}>
                        {bilSugg.isExecuted ? (
                          <button type="button" onClick={() => setDismissedSuggestions((p) => p.filter((k) => k !== bilSugg.key))} style={{ padding: '2px 6px', fontSize: '0.7rem', background: 'rgba(59, 130, 246, 0.2)', color: '#93C5FD', border: '1px solid rgba(59, 130, 246, 0.4)', borderRadius: '4px', cursor: 'pointer' }}>
                            ✅已記帳(重算)
                          </button>
                        ) : bilSugg.action === '續抱' ? (
                          <span style={{ fontSize: '0.72rem', color: '#34D399' }}>✅ 達標</span>
                        ) : (
                          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '3px' }}>
                            <input type="number" value={rv.shares} onChange={(e) => handleUpdateRowInput(bilSugg.key, 'shares', e.target.value)} title="BIL 成交股數" style={{ width: '48px', padding: '2px 3px', borderRadius: '3px', background: 'rgba(0,0,0,0.65)', border: '1px solid #F59E0B', color: '#FDE047', fontWeight: 'bold', textAlign: 'right', fontFamily: 'monospace', fontSize: '0.74rem' }} />
                            <input type="number" step="0.01" value={rv.price} onChange={(e) => handleUpdateRowInput(bilSugg.key, 'price', e.target.value)} title="BIL 我實際成交價 (USD)" style={{ width: '54px', padding: '2px 3px', borderRadius: '3px', background: 'rgba(0,0,0,0.65)', border: '1px solid rgba(255,255,255,0.28)', color: '#F8FAFC', textAlign: 'right', fontFamily: 'monospace', fontSize: '0.74rem' }} />
                            <input type="number" step="0.01" value={rv.fxRate} onChange={(e) => handleUpdateRowInput(bilSugg.key, 'fxRate', e.target.value)} title="當下 USD/TWD 匯率" style={{ width: '48px', padding: '2px 2px', borderRadius: '3px', background: 'rgba(0,0,0,0.65)', border: '1px solid rgba(56,189,248,0.4)', color: '#7DD3FC', textAlign: 'right', fontFamily: 'monospace', fontSize: '0.72rem' }} />
                            <button type="button" onClick={() => executeSuggestion(bilSugg)} style={{ padding: '2px 6px', fontSize: '0.72rem', background: `linear-gradient(135deg, ${bilSugg.actionColor}, #D97706)`, color: '#FFF', border: 'none', borderRadius: '4px', fontWeight: 'bold', cursor: 'pointer' }}>
                              送出
                            </button>
                          </div>
                        )}
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          );
        })()}
      </div>

      {/* =================================================================
          💼 3. 我的目前持股 (Current Live Holdings — Full Width，完全對齊全球泰坦格式)
         ================================================================= */}
      <div className="glass-card" style={{ padding: '1.1rem', borderTop: '3px solid #38BDF8' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.8rem', flexWrap: 'wrap', gap: '0.6rem' }}>
          <div>
            <h4 style={{ margin: 0, color: '#38BDF8', fontSize: '1.08rem', display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
              💼 3. 我的目前持股 ({userPositions.length} 檔)
            </h4>
            <p style={{ margin: '0.2rem 0 0 0', color: '#94A3B8', fontSize: '0.75rem' }}>
              由下方「4. 交易流水帳」即時推導；可用各列「歸屬」下拉將舊有持股精準分配到 <code>A1/A2/B1/B2</code> 或 <code>V19 舊倉</code>。
            </p>
          </div>
          <div style={{ display: 'flex', gap: '0.45rem', alignItems: 'center', flexWrap: 'wrap' }}>
            <button
              type="button"
              onClick={handleSyncToOfficialABTranches}
              style={{
                background: 'linear-gradient(135deg, #0EA5E9, #2563EB)',
                border: 'none',
                color: '#FFF',
                padding: '0.28rem 0.7rem',
                borderRadius: '5px',
                fontSize: '0.75rem',
                fontWeight: 'bold',
                cursor: 'pointer',
              }}
            >
              ⚡ 重置對齊 4-Pod 官方持倉
            </button>
            <button
              type="button"
              onClick={handleOpenAddPosition}
              style={{
                background: 'linear-gradient(135deg, #10B981, #059669)',
                border: 'none',
                color: '#FFF',
                padding: '0.28rem 0.7rem',
                borderRadius: '5px',
                fontSize: '0.75rem',
                fontWeight: 'bold',
                cursor: 'pointer',
              }}
            >
              ➕ 新增持股
            </button>
            <button
              type="button"
              onClick={handleOpenReconcileModal}
              style={{
                background: 'linear-gradient(135deg, #0EA5E9, #6366F1)',
                border: '1px solid rgba(125,211,252,0.5)',
                color: '#FFF',
                padding: '0.28rem 0.7rem',
                borderRadius: '5px',
                fontSize: '0.75rem',
                fontWeight: 'bold',
                cursor: 'pointer',
              }}
            >
              📸 券商總股數對帳
            </button>
            <button
              type="button"
              onClick={handleManualCloudSave}
              style={{
                background: 'rgba(99, 102, 241, 0.2)',
                border: '1px solid rgba(99, 102, 241, 0.5)',
                color: '#A5B4FC',
                padding: '0.28rem 0.7rem',
                borderRadius: '5px',
                fontSize: '0.75rem',
                fontWeight: 'bold',
                cursor: 'pointer',
              }}
            >
              💾 儲存帳本
            </button>
            <button
              type="button"
              onClick={handleExportBackup}
              style={{
                background: 'rgba(56, 189, 248, 0.15)',
                border: '1px solid rgba(56, 189, 248, 0.4)',
                color: '#7DD3FC',
                padding: '0.28rem 0.6rem',
                borderRadius: '5px',
                fontSize: '0.75rem',
                fontWeight: 'bold',
                cursor: 'pointer',
              }}
            >
              📤 匯出
            </button>
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              style={{
                background: 'rgba(234, 179, 8, 0.15)',
                border: '1px solid rgba(234, 179, 8, 0.4)',
                color: '#FDE047',
                padding: '0.28rem 0.6rem',
                borderRadius: '5px',
                fontSize: '0.75rem',
                fontWeight: 'bold',
                cursor: 'pointer',
              }}
            >
              📥 匯入
            </button>
            <input type="file" ref={fileInputRef} onChange={handleImportBackup} accept=".json" style={{ display: 'none' }} />
          </div>
        </div>

        {userPositions.length === 0 ? (
          <div style={{ padding: '1.6rem', textAlign: 'center', color: '#94A3B8', fontSize: '0.86rem', background: 'rgba(0,0,0,0.2)', borderRadius: '6px' }}>
            目前尚無任何實戰持股（可用現金 {fmtTwd(idleCash)} 待命）。請在上方「🎯 2. 您的 4-Pod 跟單買賣建議」按「⚡ 僅同步此艙」或輸入實際買價送出。
          </div>
        ) : (() => {
          const matchPodFilter = (pos, f) => {
            if (f === 'ALL') return true;
            if (f === 'LEGACY') return pos.isLegacyHold || (pos.podLots?.LEGACY || 0) > 1e-4;
            return (pos.podLots?.[f] || 0) > 1e-4 || (pos.officialPodCodes || []).includes(f);
          };
          const filteredPositions = userPositions.filter((pos) => matchPodFilter(pos, holdingsPodFilter));
          return (
            <>
              <div style={{ display: 'flex', gap: '0.35rem', flexWrap: 'wrap', marginBottom: '0.65rem', background: 'rgba(0,0,0,0.28)', padding: '4px', borderRadius: '7px' }}>
                {[
                  { id: 'ALL', label: `全部 (${userPositions.length})`, color: '#38BDF8' },
                  ...POD_ORDER.map((pc) => ({
                    id: pc,
                    label: `${pc} (${userPositions.filter((p) => matchPodFilter(p, pc)).length})`,
                    color: POD_META[pc].color,
                  })),
                  { id: 'LEGACY', label: `📦 V19 舊倉 (${userPositions.filter((p) => matchPodFilter(p, 'LEGACY')).length})`, color: '#F59E0B' },
                ].map((f) => {
                  const active = holdingsPodFilter === f.id;
                  return (
                    <button
                      key={`hf_${f.id}`}
                      type="button"
                      onClick={() => setHoldingsPodFilter(f.id)}
                      style={{
                        border: `1px solid ${active ? f.color : 'rgba(255,255,255,0.08)'}`,
                        borderRadius: '5px',
                        padding: '0.22rem 0.6rem',
                        fontSize: '0.72rem',
                        fontWeight: 'bold',
                        cursor: 'pointer',
                        background: active ? `${f.color}2B` : 'transparent',
                        color: active ? '#FFF' : '#94A3B8',
                      }}
                    >
                      {f.label}
                    </button>
                  );
                })}
              </div>
              <div style={{ overflowX: 'auto' }}>
                <table className="custom-table" style={{ width: '100%', fontSize: '0.82rem' }}>
                  <thead>
                    <tr style={{ background: 'rgba(255,255,255,0.03)' }}>
                      <th>標的名稱與代碼</th>
                      <th style={{ textAlign: 'center', minWidth: '145px' }}>所屬 Pod / 歸屬</th>
                      <th style={{ textAlign: 'center' }}>V24 官方核對狀態</th>
                      <th style={{ textAlign: 'center' }}>建倉日期</th>
                      <th style={{ textAlign: 'right' }}>持有股數</th>
                      <th style={{ textAlign: 'right' }}>我的成本均價</th>
                      <th style={{ textAlign: 'right' }}>最新現價 (報價日)</th>
                      <th style={{ textAlign: 'right' }}>目前市值 (NT$)</th>
                      <th style={{ textAlign: 'right' }}>未實現損益</th>
                      <th style={{ textAlign: 'right' }}>佔總淨值</th>
                      <th style={{ textAlign: 'center', minWidth: '125px' }}>操作</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredPositions.map((pos) => {
                      const isUsd = pos.currency === 'USD';
                      const curr = isUsd ? 'US$ ' : 'NT$ ';
                      const allocPct = totalNetAssetsTwd > 0 ? (pos.market_value_twd / totalNetAssetsTwd) * 100 : 0;
                      const isWin = pos.unrealized_pnl_twd >= 0;
                      const offPods = pos.officialPodCodes || [];
                      const offRankStr = offPods.map((pc) => `${pc}#${pos.officialPodRanks[pc]}`).join('+');
                      const lotBadges = ['A1', 'A2', 'B1', 'B2', 'LEGACY', 'SHIELD'].filter((k) => (pos.podLots?.[k] || 0) > 1e-4);
                      const selectVal = pos.explicitPods.length === 1 ? pos.explicitPods[0] : pos.primaryPod || 'AUTO';
                      return (
                        <tr key={pos.ticker}>
                          <td>
                            <strong style={{ color: '#F8FAFC' }}>{pos.name}</strong>
                            <div style={{ fontSize: '0.72rem', color: '#94A3B8', fontFamily: 'monospace', display: 'flex', alignItems: 'center', gap: '4px' }}>
                              {pos.ticker} ({pos.market})
                              <StockChartButton ticker={pos.ticker} name={pos.name} trade={{ entry_date: pos.entry_date, entry_price: pos.entry_price, exit_date: '持有中', exit_price: pos.current_price }} />
                            </div>
                          </td>
                          <td style={{ textAlign: 'center' }}>
                            <div style={{ display: 'flex', justifyContent: 'center', gap: '3px', flexWrap: 'wrap', marginBottom: '3px' }}>
                              {(lotBadges.length > 0 ? lotBadges : [pos.primaryPod]).map((pk) => {
                                const pm = POD_META[pk] || POD_META.AUTO;
                                const lotSh = pos.podLots?.[pk] || 0;
                                return (
                                  <span key={`${pos.ticker}_${pk}`} style={{ fontSize: '0.66rem', fontWeight: 'bold', padding: '1px 5px', borderRadius: '3px', background: pm.bg, color: pm.color, border: `1px solid ${pm.border}`, fontFamily: 'monospace' }}>
                                    {pm.short}{lotBadges.length > 1 && lotSh > 0 ? `:${fmtNum(lotSh, isUsd ? 1 : 0)}` : ''}
                                  </span>
                                );
                              })}
                            </div>
                            <select
                              value={selectVal}
                              onChange={(e) => handleAssignHoldingPod(pos.ticker, e.target.value)}
                              title="歸屬調整：更改此檔所有買進紀錄的所屬隊伍"
                              style={{ background: 'rgba(15,23,42,0.9)', color: '#CBD5E1', border: '1px solid rgba(148,163,184,0.35)', borderRadius: '4px', padding: '1px 4px', fontSize: '0.68rem' }}
                            >
                              <option value="A1">歸屬: A1 單月1號</option>
                              <option value="A2">歸屬: A2 雙月1號</option>
                              <option value="B1">歸屬: B1 單月22號</option>
                              <option value="B2">歸屬: B2 雙月22號</option>
                              <option value="LEGACY">歸屬: V19 舊倉</option>
                              <option value="SHIELD">歸屬: BIL 護盾</option>
                              <option value="AUTO">歸屬: 自動分配</option>
                            </select>
                          </td>
                          <td style={{ textAlign: 'center' }}>
                            {offPods.length > 0 ? (
                              <span style={{
                                fontSize: '0.7rem',
                                padding: '2px 6px',
                                borderRadius: '4px',
                                fontWeight: 'bold',
                                background: 'rgba(16, 185, 129, 0.2)',
                                color: '#34D399',
                                border: '1px solid rgba(16, 185, 129, 0.4)',
                                whiteSpace: 'nowrap',
                              }}>
                                ✅ V24 正選 ({offRankStr})
                              </span>
                            ) : pos.ticker === 'BIL' && effectiveRebalMode === 'shielded' ? (
                              <span style={{ fontSize: '0.7rem', padding: '2px 6px', borderRadius: '4px', fontWeight: 'bold', background: 'rgba(245, 158, 11, 0.2)', color: '#FDE047', border: '1px solid rgba(245, 158, 11, 0.4)' }}>
                                🛡️ 護盾停泊正選
                              </span>
                            ) : (
                              <span style={{
                                fontSize: '0.7rem',
                                padding: '2px 6px',
                                borderRadius: '4px',
                                fontWeight: 'bold',
                                background: 'rgba(245, 158, 11, 0.18)',
                                color: '#FDE047',
                                border: '1px solid rgba(245, 158, 11, 0.48)',
                                whiteSpace: 'nowrap',
                              }}>
                                📦 上一版舊倉 (V19 過渡中)
                              </span>
                            )}
                          </td>
                          <td style={{ textAlign: 'center', color: '#94A3B8', fontSize: '0.77rem', fontFamily: 'monospace' }}>{pos.entry_date || '-'}</td>
                          <td style={{ textAlign: 'right', fontWeight: 'bold', fontFamily: 'monospace', color: '#F1F5F9' }}>
                            {fmtNum(pos.shares, pos.currency === 'TWD' ? 0 : 2)} 股
                          </td>
                          <td style={{ textAlign: 'right', fontFamily: 'monospace', color: '#FDE047', fontWeight: 'bold' }}>
                            <div>{curr}{fmtNum(pos.entry_price, 2)}</div>
                            {isUsd && <div style={{ fontSize: '0.67rem', color: '#94A3B8' }}>@匯率 {fmtNum(pos.entry_fx, 2)}</div>}
                          </td>
                          <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>
                            <div style={{ fontWeight: 'bold', color: '#F8FAFC' }}>{curr}{fmtNum(pos.current_price, 2)}</div>
                            <div style={{ fontSize: '0.67rem', color: '#94A3B8' }}>{String(pos.price_date || '').slice(5)}</div>
                          </td>
                          <td style={{ textAlign: 'right', fontFamily: 'monospace', fontWeight: 'bold', color: '#67E8F9' }}>
                            {fmtTwd(pos.market_value_twd)}
                          </td>
                          <td style={{ textAlign: 'right', fontWeight: 'bold', fontFamily: 'monospace', color: isWin ? '#F87171' : '#34D399' }}>
                            <div>{isWin ? '+' : ''}{fmtTwd(pos.unrealized_pnl_twd)} ({fmtPct(pos.unrealized_ret_pct)})</div>
                            {isUsd && (
                              <div style={{ fontSize: '0.66rem', color: '#CBD5E1', fontWeight: 'normal' }}>
                                股價 {fmtTwd(pos.price_pnl_twd)} ｜ 匯差 {pos.fx_pnl_twd >= 0 ? '+' : ''}{fmtTwd(pos.fx_pnl_twd)}
                              </div>
                            )}
                          </td>
                          <td style={{ textAlign: 'right', fontFamily: 'monospace', color: '#CBD5E1', fontWeight: 'bold' }}>
                            {allocPct.toFixed(1)}%
                          </td>
                          <td style={{ textAlign: 'center', whiteSpace: 'nowrap' }}>
                            <button
                              type="button"
                              onClick={() => handleOpenEditHoldingPrice(pos)}
                              style={{ padding: '2px 7px', fontSize: '0.71rem', background: 'rgba(56, 189, 248, 0.16)', color: '#7DD3FC', border: '1px solid rgba(56, 189, 248, 0.4)', borderRadius: '4px', cursor: 'pointer', marginRight: '4px' }}
                            >
                              ✏️ 改價
                            </button>
                            <button
                              type="button"
                              onClick={() => setExitModal({
                                open: true,
                                pos,
                                pod: pos.primaryPod || 'LEGACY',
                                shares: String(pos.shares),
                                price: String(pos.current_price),
                                fx_rate: String(usdFx),
                                date: data?.latest_data_date || new Date().toISOString().split('T')[0],
                                tax_fee: String(calcFee(pos.ticker, '賣出', pos.shares, pos.current_price)),
                                reason: pos.isLegacyHold ? 'V19 舊倉轉移出場' : '手動平倉獲利了結',
                              })}
                              style={{ padding: '2px 7px', fontSize: '0.71rem', background: 'rgba(239, 68, 68, 0.18)', color: '#FCA5A5', border: '1px solid rgba(239, 68, 68, 0.4)', borderRadius: '4px', cursor: 'pointer' }}
                            >
                              賣出
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </>
          );
        })()}
      </div>

      {/* =================================================================
          📜 4. 我的實戰全進出交易流水帳 (Full Transaction Ledger — Full Width)
         ================================================================= */}
      <div className="glass-card" style={{ padding: '1.1rem', borderTop: '3px solid #6366F1' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.6rem', marginBottom: '0.8rem' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.7rem', flexWrap: 'wrap' }}>
            <h4 style={{ margin: 0, color: '#A5B4FC', fontSize: '1.08rem' }}>
              📜 4. 我的實戰全進出交易流水帳 ({txHistory.length} 筆)
            </h4>
            <button
              type="button"
              onClick={handleOpenAddTx}
              style={{
                background: 'linear-gradient(135deg, #6366F1, #4F46E5)',
                border: '1px solid #818CF8',
                color: '#FFF',
                padding: '0.26rem 0.7rem',
                borderRadius: '6px',
                fontSize: '0.74rem',
                fontWeight: 'bold',
                cursor: 'pointer',
              }}
            >
              ➕ 新增交易紀錄
            </button>
          </div>
          <div style={{ fontSize: '0.76rem', color: '#CBD5E1', display: 'flex', gap: '0.55rem', flexWrap: 'wrap' }}>
            <span style={{ background: 'rgba(255,255,255,0.06)', padding: '0.22rem 0.55rem', borderRadius: '4px' }}>
              已實現獲利: <strong style={{ color: totalRealizedPnlTwd >= 0 ? '#34D399' : '#F87171' }}>{totalRealizedPnlTwd >= 0 ? '+' : ''}{fmtTwd(totalRealizedPnlTwd)}</strong>
            </span>
            <span style={{ background: 'rgba(255,255,255,0.06)', padding: '0.22rem 0.55rem', borderRadius: '4px' }}>
              累計稅費: <strong style={{ color: '#FCA5A5' }}>{fmtTwd(totalTaxesPaidTwd)}</strong>
            </span>
            <span style={{ background: 'rgba(255,255,255,0.06)', padding: '0.22rem 0.55rem', borderRadius: '4px' }}>
              平倉勝率: <strong style={{ color: '#FBBF24' }}>{winRate.toFixed(1)}%</strong>
            </span>
          </div>
        </div>

        <div style={{ overflowX: 'auto', maxHeight: '340px', overflowY: 'auto' }}>
          <table className="custom-table" style={{ width: '100%', fontSize: '0.8rem' }}>
            <thead>
              <tr style={{ background: 'rgba(255,255,255,0.03)' }}>
                <th style={{ textAlign: 'center', width: '95px' }}>日期</th>
                <th style={{ textAlign: 'center', width: '68px' }}>隊伍</th>
                <th style={{ textAlign: 'center', width: '76px' }}>動作</th>
                <th>標的代碼與名稱</th>
                <th style={{ textAlign: 'right' }}>成交股數</th>
                <th style={{ textAlign: 'right' }}>成交價格</th>
                <th style={{ textAlign: 'right' }}>稅金/手續費</th>
                <th style={{ textAlign: 'right' }}>現金流變動 (NT$)</th>
                <th style={{ textAlign: 'right' }}>實現淨損益</th>
                <th>備註原因</th>
                <th style={{ textAlign: 'center', width: '110px' }}>操作</th>
              </tr>
            </thead>
            <tbody>
              {txHistory.map((tx) => {
                const isUsd = tx.currency === 'USD';
                const curr = isUsd ? 'US$ ' : 'NT$ ';
                const isWin = tx.realized_pnl_twd !== null && tx.realized_pnl_twd !== undefined && Number(tx.realized_pnl_twd) >= 0;
                const isBuy = tx.action === '買入' || tx.action === '買進';
                const txPod = inferTxPod(tx);
                const pm = POD_META[txPod] || POD_META.AUTO;
                return (
                  <tr key={tx.id} style={{ background: 'rgba(255,255,255,0.015)' }}>
                    <td style={{ textAlign: 'center', color: '#94A3B8', fontFamily: 'monospace' }}>{tx.date}</td>
                    <td style={{ textAlign: 'center' }}>
                      <span style={{ fontSize: '0.67rem', padding: '1px 5px', borderRadius: '3px', fontWeight: 'bold', fontFamily: 'monospace', background: pm.bg, color: pm.color, border: `1px solid ${pm.border}` }}>
                        {tx.ticker === '-' ? '-' : pm.short}
                      </span>
                    </td>
                    <td style={{ textAlign: 'center' }}>
                      <span style={{
                        fontSize: '0.71rem',
                        padding: '0.15rem 0.4rem',
                        borderRadius: '3px',
                        fontWeight: 'bold',
                        background: isBuy ? 'rgba(16, 185, 129, 0.2)' : tx.action === '加碼' ? 'rgba(56, 189, 248, 0.2)' : tx.action === '減持' ? 'rgba(245, 158, 11, 0.2)' : tx.action === '賣出' ? 'rgba(239, 68, 68, 0.2)' : 'rgba(168, 85, 247, 0.2)',
                        color: isBuy ? '#34D399' : tx.action === '加碼' ? '#38BDF8' : tx.action === '減持' ? '#FBBF24' : tx.action === '賣出' ? '#F87171' : '#C084FC',
                      }}>
                        {tx.action}
                      </span>
                    </td>
                    <td>
                      <strong style={{ color: '#F1F5F9' }}>{tx.name || tx.ticker}</strong>
                      {tx.ticker && tx.ticker !== '-' && (
                        <span style={{ fontSize: '0.71rem', color: '#94A3B8', marginLeft: '0.3rem', fontFamily: 'monospace' }}>({tx.ticker})</span>
                      )}
                    </td>
                    <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>
                      {Number(tx.shares) > 0 ? `${fmtNum(tx.shares, tx.currency === 'TWD' ? 0 : 2)} 股` : '-'}
                    </td>
                    <td style={{ textAlign: 'right', fontFamily: 'monospace', color: '#FDE047' }}>
                      {Number(tx.price) > 0 ? `${curr}${fmtNum(tx.price, 2)}` : '-'}
                    </td>
                    <td style={{ textAlign: 'right', fontFamily: 'monospace', color: '#FCA5A5' }}>
                      {Number(tx.tax_fee) > 0 ? `${curr}${fmtNum(tx.tax_fee, 2)}` : '-'}
                    </td>
                    <td style={{ textAlign: 'right', fontFamily: 'monospace', fontWeight: 'bold', color: Number(tx.cash_flow_twd) >= 0 ? '#34D399' : '#F87171' }}>
                      {Number(tx.cash_flow_twd) >= 0 ? '+' : ''}{fmtTwd(tx.cash_flow_twd)}
                    </td>
                    <td style={{ textAlign: 'right', fontFamily: 'monospace', fontWeight: 'bold', color: isWin ? '#34D399' : '#F87171' }}>
                      {tx.realized_pnl_twd !== null && tx.realized_pnl_twd !== undefined ? (
                        <span>
                          {Number(tx.realized_pnl_twd) >= 0 ? '+' : ''}{fmtTwd(tx.realized_pnl_twd)}
                          {tx.realized_return_pct !== null && tx.realized_return_pct !== undefined && (
                            <span style={{ fontSize: '0.69rem', display: 'block', color: isWin ? '#6EE7B7' : '#FCA5A5' }}>
                              ({Number(tx.realized_return_pct) >= 0 ? '+' : ''}{Number(tx.realized_return_pct).toFixed(1)}%)
                            </span>
                          )}
                        </span>
                      ) : '-'}
                    </td>
                    <td style={{ color: '#94A3B8', fontSize: '0.73rem' }}>{tx.note}</td>
                    <td style={{ textAlign: 'center', whiteSpace: 'nowrap' }}>
                      <button
                        type="button"
                        onClick={() => handleOpenEditTx(tx)}
                        style={{ padding: '2px 6px', fontSize: '0.7rem', background: 'rgba(56, 189, 248, 0.16)', color: '#7DD3FC', border: '1px solid rgba(56, 189, 248, 0.35)', borderRadius: '4px', cursor: 'pointer', marginRight: '4px' }}
                      >
                        ✏️
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDeleteTx(tx.id)}
                        style={{ padding: '2px 6px', fontSize: '0.7rem', background: 'rgba(239, 68, 68, 0.16)', color: '#FCA5A5', border: '1px solid rgba(239, 68, 68, 0.35)', borderRadius: '4px', cursor: 'pointer' }}
                      >
                        🗑️
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* =================================================================
          Layer 3 — 深度研究、策略介紹與 22 年歷史回測（預設收合）
         ================================================================= */}
      <CollapsibleResearchDrawer
        title="深度研究、策略原理與 22 年歷史回測"
        subtitle="包含 V24_SeqCat 四大核心架構、互動式淨值曲線、4-Pod 雙月輪動帳本與最高法庭 10 道關卡審計"
        badges={['-16 DOF 極簡架構', '22 年淨值曲線', `${pa?.gatekeeper_b1_b5_report?.rebalance_periods_checked ?? 528} 期歷史帳本`, '10/10 關卡認證']}
        defaultOpen={false}
      >
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(235px, 1fr))', gap: '0.55rem', fontSize: '0.76rem', color: '#CBD5E1', background: 'rgba(15,23,42,0.55)', padding: '0.85rem 1rem', borderRadius: '8px', border: '1px solid rgba(148,163,184,0.16)' }}>
          <div><strong style={{ color: '#38BDF8' }}>① 美台 22 年正交核心 (-16 DOF)</strong>：美股拔除 <code>OpLev / rev21</code>，採用 <code>0.75 P16_SHY_NOA + 0.25 P6_SEQ_CATALYST</code>（匹配 60D 半衰期）；台股保留 4 柱純複利骨幹 <code>CbOP/ACQ/Grw/RDiff</code>。</div>
          <div><strong style={{ color: '#34D399' }}>② 完全淨額結算 × 注水法硬上限</strong>：4 艙同日買賣自動抵銷省雙邊手續費，鎖死進場 <code>24%/33%</code>、硬上限 <code>26.5%/35.5%</code>，總換手驟降至 <code>~551%/年</code>（遠低於 V19 的 <code>986%</code>）。</div>
          <div><strong style={{ color: '#A78BFA' }}>③ 4-Pod 雙月錯開 (TitanSync 01+22)</strong>：<code>A1/A2/B1/B2</code> 每月 1 號與 22 號各輪動 1 艙（<code>25%</code> 資金、持有 2 個月 <code>H=2M</code>），與泰坦 R28-CASH0 主節奏 100% 同步。</div>
          <div><strong style={{ color: '#FBBF24' }}>④ 零 bfill 雙均線包絡內生護盾 (DualEnv)</strong>：完全移除 VIX / 宏觀雙殺外部開關，僅用自身 <code>MA100/MA200</code> + <code>4%→10%</code> 線性回撤斜坡（<code>w_floor=25%, deadband=20%, 3D 確認, +1D 延遲</code>），純現金 0% 保留。</div>
        </div>

      {/* =================================================================
          5. 📈 互動式多策略累積淨值曲線與泰坦 R28×V24 槓鈴壓力比較
         ================================================================= */}
      <div className="glass-card" style={{ padding: '1.15rem', borderTop: '3px solid #A855F7' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.6rem', marginBottom: '0.75rem' }}>
          <h4 style={{ margin: 0, color: '#E9D5FF' }}>📈 累積淨值走勢對照（V24_SeqCat 純現金含盾 × 純股無盾 × V24_IO60 備案 × 泰坦 R28 槓鈴 vs SPY）</h4>
          <div style={{ display: 'flex', gap: '0.35rem', flexWrap: 'wrap', alignItems: 'center' }}>
            {[
              { id: '2010', label: '2010–2026 主期' },
              { id: '2005', label: '2005–2026 全22年' },
              { id: '5y', label: '近5年' },
              { id: '2022', label: '2022 升息熊市' },
              { id: '2020', label: '2020 疫情輪動' },
              { id: '2008', label: '2008 海嘯-V轉' },
            ].map((w) => (
              <button
                key={w.id}
                type="button"
                className={chartWindow === w.id ? 'btn' : 'btn btn-secondary'}
                onClick={() => setChartWindow(w.id)}
                style={{ fontSize: '0.73rem', padding: '0.26rem 0.6rem' }}
              >
                {w.label}
              </button>
            ))}
            <button type="button" className="btn btn-secondary" onClick={() => setChartLogScale((x) => !x)} style={{ fontSize: '0.73rem', padding: '0.26rem 0.6rem' }}>
              {chartLogScale ? '📐 對數刻度' : '📏 線性刻度'}
            </button>
            <button type="button" className="btn btn-secondary" onClick={() => setChartShowTitan((x) => !x)} style={{ fontSize: '0.73rem', padding: '0.26rem 0.6rem' }}>
              {chartShowTitan ? '隱藏單泰坦母艦' : '疊加單泰坦 (495x)'}
            </button>
          </div>
        </div>

        {renderEquitySvg()}

        {/* 危機區間抗震表現總表 */}
        <div style={{ marginTop: '1rem', overflowX: 'auto' }}>
          <table className="custom-table" style={{ width: '100%', fontSize: '0.75rem' }}>
            <thead>
              <tr>
                <th>歷史壓力區間</th>
                <th style={{ textAlign: 'right' }}>SPY 大盤</th>
                <th style={{ textAlign: 'right' }}>Global Titan</th>
                <th style={{ textAlign: 'right' }}>V24_M12 (月頻)</th>
                <th style={{ textAlign: 'right' }}>V24_SeqCat (純現金含盾)</th>
                <th style={{ textAlign: 'right' }}>V24_SeqCat (純股)</th>
                <th style={{ textAlign: 'right' }}>V24_IO60 (-17 DOF)</th>
                <th style={{ textAlign: 'right' }}>50/50 R28×V24 (SA)</th>
                <th style={{ textAlign: 'right' }}>70/30 R28×V24 (Q)</th>
                <th style={{ textAlign: 'right' }}>50/50 泰坦×SPY</th>
              </tr>
            </thead>
            <tbody>
              {[
                { key: 'crash_2008', label: '2008 金融海嘯' },
                { key: 'mom_crash_2009_vturn', label: '2009 動能崩盤 V 轉' },
                { key: 'bear_2011', label: '2011 歐債熊市' },
                { key: 'q4_2018', label: '2018 Q4 急殺' },
                { key: 'covid_2020_q1', label: '2020 Q1 新冠熔斷' },
                { key: 'vaccine_rot_2020_11', label: '2020-11 疫苗價值輪動' },
                { key: 'bear_2022', label: '2022 升息股債雙殺' },
                { key: 'ytd_2026', label: `2026 YTD (截至 ${data?.latest_data_date?.slice(5)?.replace('-', '/') || '11/19'})` },
              ].map((rg) => (
                <tr key={rg.key}>
                  <td><strong>{rg.label}</strong></td>
                  {['spy', 'titan', 'v7_lowturn', 'v3_core', 'v7_cochamp', 'v3_champ', 'bb50_sa', 'bb70_q', 'bb50_spy_sa'].map((sk) => {
                    const val = kpis?.regimes?.[sk]?.[rg.key];
                    return (
                      <td key={sk} style={{ textAlign: 'right', fontFamily: 'monospace', fontWeight: sk === 'v3_core' || sk === 'bb50_sa' ? 'bold' : 'normal', color: val >= 0 ? '#34D399' : '#F87171' }}>
                        {fmtPct(val)}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* =================================================================
          6. 📅 2005–2026 全 22 年 PIT 逐年績效與 526 期雙梯 (1號+22號) 交易歷史帳本
         ================================================================= */}
      <div className="glass-card" style={{ padding: '1.15rem', borderTop: '3px solid #3B82F6' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.6rem', marginBottom: '0.75rem' }}>
          <div>
            <h4 style={{ margin: 0, color: '#93C5FD' }}>
              📅 2005–2026 全 22 年歷年績效與 {pa?.gatekeeper_b1_b5_report?.rebalance_periods_checked ?? 526} 期雙梯 (1號A + 22號B) 完整交易歷史
            </h4>
            <div style={{ fontSize: '0.72rem', color: '#94A3B8', marginTop: '2px' }}>
              點擊任一年份列即可展開該年 {histTrancheFilter === 'ALL' ? '🅰️ A隊 (1號) / 🅱️ B隊 (22號) 同月兩欄對齊' : histTrancheFilter === 'A' ? '🅰️ 1號 A 梯' : '🅱️ 22號 B 梯'} 每期損益 %、護盾曝險、換倉買賣價與 K 線走勢
            </div>
          </div>
          <div style={{ display: 'flex', gap: '0.45rem', flexWrap: 'wrap', alignItems: 'center' }}>
            <div style={{ display: 'inline-flex', background: 'rgba(15,23,42,0.85)', border: '1px solid rgba(255,255,255,0.16)', borderRadius: '6px', padding: '2px' }}>
              {[
                { id: 'ALL', label: '雙梯全部' },
                { id: 'A', label: '🅰️ 1號 A梯' },
                { id: 'B', label: '🅱️ 22號 B梯' },
              ].map((tf) => (
                <button
                  key={tf.id}
                  type="button"
                  onClick={() => setHistTrancheFilter(tf.id)}
                  style={{
                    border: 'none',
                    borderRadius: '4px',
                    padding: '0.22rem 0.52rem',
                    fontSize: '0.72rem',
                    fontWeight: 'bold',
                    cursor: 'pointer',
                    background: histTrancheFilter === tf.id ? '#3B82F6' : 'transparent',
                    color: histTrancheFilter === tf.id ? '#FFF' : '#94A3B8',
                  }}
                >
                  {tf.label}
                </button>
              ))}
            </div>
            <input
              type="text"
              placeholder="搜尋股票代號或名稱 (如 AMP / 2451 / 2207)..."
              value={histSearch}
              onChange={(e) => setHistSearch(e.target.value)}
              style={{ background: 'rgba(15,23,42,0.85)', color: '#F8FAFC', border: '1px solid rgba(255,255,255,0.18)', borderRadius: '6px', padding: '0.3rem 0.65rem', fontSize: '0.75rem', width: '215px' }}
            />
            <select
              value={histYearFilter}
              onChange={(e) => setHistYearFilter(e.target.value)}
              style={{ background: 'rgba(15,23,42,0.85)', color: '#F8FAFC', border: '1px solid rgba(255,255,255,0.18)', borderRadius: '6px', padding: '0.3rem 0.6rem', fontSize: '0.75rem' }}
            >
              <option value="ALL">全部年份 (2005–2026)</option>
              {(data?.yearly_history || []).map((y) => (
                <option key={y.year} value={String(y.year)}>{y.year} 年</option>
              ))}
            </select>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => {
                const anyOpen = filteredYearly.some((y) => expandedYears[y.year]);
                if (anyOpen) {
                  setExpandedYears({});
                } else {
                  const allMap = {};
                  filteredYearly.forEach((y) => { allMap[y.year] = true; });
                  setExpandedYears(allMap);
                }
              }}
              style={{ fontSize: '0.73rem', padding: '0.28rem 0.6rem' }}
            >
              {filteredYearly.some((y) => expandedYears[y.year]) ? '🔼 全部收合' : '🔽 全部展開'}
            </button>
          </div>
        </div>

        <div style={{ overflowX: 'auto' }}>
          <table className="custom-table" style={{ width: '100%', fontSize: '0.77rem' }}>
            <thead>
              <tr>
                <th>年份</th>
                <th style={{ textAlign: 'right' }}>V24_SeqCat (純現金含盾)</th>
                <th style={{ textAlign: 'right' }}>V24_SeqCat (純股)</th>
                <th style={{ textAlign: 'right' }}>V24_IO60 (-17 DOF)</th>
                <th style={{ textAlign: 'right' }}>50/50 槓鈴</th>
                <th style={{ textAlign: 'right' }}>Titan R28</th>
                <th style={{ textAlign: 'right' }}>SPY 大盤</th>
                <th style={{ textAlign: 'right' }}>超額 SPY</th>
                <th style={{ textAlign: 'right' }}>V24 年內 MDD</th>
                <th style={{ textAlign: 'center' }}>雙梯期數 / 持股</th>
              </tr>
            </thead>
            <tbody>
              {filteredYearly.map((yr) => {
                const isOpen = !!expandedYears[yr.year];
                const rebalList = yr.rebalances || [];

                // 按「月份 (YYYY-MM)」分組，讓同月 🅰️ A隊 (1號) 與 🅱️ B隊 (22號) 左右兩欄對齊在同一列
                const monthMap = {};
                rebalList.forEach((rb) => {
                  const ym = String(rb.rebal_date || '').slice(0, 7) || `${yr.year}-01`;
                  if (!monthMap[ym]) {
                    monthMap[ym] = { ym, rbA: null, rbB: null };
                  }
                  const isA = String(rb.tranche_code || (String(rb.pod || rb.tranche || '').includes('01') ? 'A' : 'B')) === 'A';
                  if (isA) {
                    monthMap[ym].rbA = rb;
                  } else {
                    monthMap[ym].rbB = rb;
                  }
                });
                const monthlyRows = Object.values(monthMap).sort((a, b) => b.ym.localeCompare(a.ym));

                const renderV16RebalanceCard = (rb, teamKey, ymStr) => {
                  const isTeamA = teamKey === 'A';
                  const accentColor = isTeamA ? '#38BDF8' : '#C084FC';
                  const teamBadge = isTeamA ? '🅰️ A隊 (1號調倉)' : '🅱️ B隊 (22號調倉)';

                  if (!rb) {
                    return (
                      <div
                        key={`v16_empty_${teamKey}_${ymStr}`}
                        style={{
                          background: 'rgba(15, 23, 42, 0.5)',
                          border: '1px dashed rgba(148, 163, 184, 0.25)',
                          borderRadius: '8px',
                          padding: '0.85rem',
                          display: 'flex',
                          flexDirection: 'column',
                          justifyContent: 'center',
                          color: '#94A3B8',
                          fontSize: '0.76rem',
                        }}
                      >
                        <div style={{ fontWeight: 'bold', color: accentColor, marginBottom: '0.25rem' }}>
                          {teamBadge} — {ymStr}
                        </div>
                        <div>
                          {histSearch.trim()
                            ? '🔍 本期無符合搜尋條件之紀錄'
                            : '⏳ 本月尚未到達或無該梯調倉紀錄'}
                        </div>
                      </div>
                    );
                  }

                  const shExp = Number(rb.shield_exposure_pct ?? 100);
                  const isShielded = shExp < 99.5;
                  const trancheStockRet = (rb.picks || []).reduce(
                    (acc, p) => acc + ((Number(p.weight) || 0) * (Number(p.period_ret) || 0) / 100.0),
                    0
                  );
                  const trancheShieldRet = trancheStockRet * (shExp / 100.0);
                  const headlineRet = isShielded ? trancheShieldRet : trancheStockRet;
                  const isPeriodPos = headlineRet >= 0;

                  return (
                    <div
                      key={`v16_card_${teamKey}_${rb.rebal_date}`}
                      style={{
                        background: rb.is_active
                          ? 'rgba(16, 185, 129, 0.08)'
                          : (isTeamA ? 'rgba(14, 165, 233, 0.05)' : 'rgba(168, 85, 247, 0.05)'),
                        border: rb.is_active
                          ? '1px solid rgba(52, 211, 153, 0.6)'
                          : `1px solid ${accentColor}55`,
                        borderTop: `3px solid ${rb.is_active ? '#10B981' : accentColor}`,
                        borderRadius: '8px',
                        padding: '0.75rem 0.85rem',
                      }}
                    >
                      {/* 單期卡片頂部：梯隊 + 調倉日期 + 當期損益 % */}
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.4rem', marginBottom: '0.45rem' }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', flexWrap: 'wrap' }}>
                          <span style={{
                            fontSize: '0.75rem',
                            fontWeight: 'bold',
                            color: accentColor,
                            background: isTeamA ? 'rgba(56, 189, 248, 0.16)' : 'rgba(168, 85, 247, 0.16)',
                            padding: '2px 7px',
                            borderRadius: '4px',
                          }}>
                            {rb.tranche || (isTeamA ? '🅰️ A1/A2 (1號)' : '🅱️ B1/B2 (22號)')}
                          </span>
                          <strong style={{ color: '#F8FAFC', fontSize: '0.82rem', fontFamily: 'monospace' }}>
                            {rb.rebal_date}
                          </strong>
                          <span style={{ color: '#94A3B8', fontSize: '0.7rem', fontFamily: 'monospace' }}>
                            ({rb.entry_date?.slice(5)} ➔ {rb.is_active ? '持有中' : rb.exit_date?.slice(5)})
                          </span>
                        </div>

                        <div style={{ display: 'flex', gap: '0.35rem', alignItems: 'center' }}>
                          {rb.is_active && (
                            <span style={{ background: 'rgba(16, 185, 129, 0.25)', color: '#34D399', fontSize: '0.68rem', padding: '1px 6px', borderRadius: '4px', fontWeight: 'bold' }}>
                              🟢 當前持有
                            </span>
                          )}
                          {rb.picks && rb.picks.length > 0 && (
                            <span style={{
                              background: isPeriodPos ? 'rgba(16, 185, 129, 0.18)' : 'rgba(239, 68, 68, 0.18)',
                              color: isPeriodPos ? '#34D399' : '#FCA5A5',
                              fontSize: '0.73rem',
                              padding: '1px 7px',
                              borderRadius: '4px',
                              fontWeight: 'bold',
                              fontFamily: 'monospace',
                            }}>
                              當期損益 {isPeriodPos ? '+' : ''}{headlineRet.toFixed(2)}%
                            </span>
                          )}
                        </div>
                      </div>

                      {/* 🛡️ 護盾曝險比例與純股/折算說明條 */}
                      <div style={{
                        fontSize: '0.71rem',
                        padding: '0.28rem 0.55rem',
                        borderRadius: '5px',
                        marginBottom: '0.5rem',
                        background: isShielded ? 'rgba(245, 158, 11, 0.14)' : 'rgba(16, 185, 129, 0.1)',
                        border: isShielded ? '1px solid rgba(245, 158, 11, 0.4)' : '1px solid rgba(16, 185, 129, 0.3)',
                        color: isShielded ? '#FDE68A' : '#A7F3D0',
                        lineHeight: 1.4,
                      }}>
                        <strong>🛡️ 股票曝險 {fmtNum(shExp, 1)}%</strong>
                        {isShielded ? (
                          <span>
                            {' '}/ 純現金防守 {fmtNum(100 - shExp, 1)}%（純股加權損益 {trancheStockRet >= 0 ? '+' : ''}{trancheStockRet.toFixed(2)}%，上列已依護盾曝險折算）
                          </span>
                        ) : (
                          <span>（滿倉進攻・未觸發護盾防守）</span>
                        )}
                      </div>

                      {/* 單期持股明細表 */}
                      {(!rb.picks || rb.picks.length === 0) ? (
                        <div style={{ color: '#FCD34D', fontSize: '0.74rem', padding: '0.35rem 0.2rem', fontWeight: 'bold' }}>
                          💵 本期未買入股票（保留 100% 純現金防守）
                        </div>
                      ) : (
                        <table className="custom-table" style={{ width: '100%', fontSize: '0.75rem' }}>
                          <thead>
                            <tr style={{ background: 'rgba(0,0,0,0.35)' }}>
                              <th>股票</th>
                              <th style={{ textAlign: 'right' }}>梯內%</th>
                              <th style={{ textAlign: 'right' }}>總倉%</th>
                              <th style={{ textAlign: 'right' }}>買價</th>
                              <th style={{ textAlign: 'right' }}>{rb.is_active ? '現價' : '賣價'}</th>
                              <th style={{ textAlign: 'right' }}>損益%</th>
                            </tr>
                          </thead>
                          <tbody>
                            {rb.picks.map((pk, pIdx) => {
                              const pRet = Number(pk.period_ret) || 0;
                              const isPPos = pRet >= 0;
                              const curr = pk.market === 'US' ? '$' : 'NT$';
                              const showName = pk.name && pk.name !== pk.ticker ? pk.name : '';
                              return (
                                <tr key={`${pk.ticker}_${pk.entry_date}_${pIdx}`} style={{ background: 'rgba(255,255,255,0.015)' }}>
                                  <td>
                                    <div style={{ display: 'flex', alignItems: 'center', gap: '4px', flexWrap: 'wrap' }}>
                                      <span style={{ fontSize: '0.66rem' }}>{pk.market === 'US' ? '🇺🇸' : '🇹🇼'}</span>
                                      <strong style={{ color: pk.market === 'TW' ? '#6EE7B7' : '#93C5FD', fontFamily: 'monospace' }}>
                                        {String(pk.ticker || '').replace('.TW', '')}
                                      </strong>
                                      {showName && (
                                        <span style={{ color: '#F8FAFC', fontWeight: 'bold', fontSize: '0.7rem' }}>
                                          {showName}
                                        </span>
                                      )}
                                      <StockChartButton
                                        ticker={pk.ticker}
                                        name={pk.name}
                                        trade={{
                                          entry_date: pk.entry_date,
                                          exit_date: pk.exit_date,
                                          entry_price: pk.entry_price,
                                          exit_price: pk.exit_price,
                                          return_pct: pk.period_ret,
                                          role: rb.tranche,
                                        }}
                                      />
                                    </div>
                                  </td>
                                  <td style={{ textAlign: 'right', fontFamily: 'monospace', color: accentColor, fontWeight: 'bold' }}>
                                    {fmtNum(pk.weight, 1)}%
                                  </td>
                                  <td style={{ textAlign: 'right', fontFamily: 'monospace', color: '#CBD5E1' }}>
                                    {fmtNum(pk.effective_weight_pct ?? pk.portfolio_weight_pct ?? pk.weight, 1)}%
                                  </td>
                                  <td style={{ textAlign: 'right', fontFamily: 'monospace', color: '#CBD5E1' }}>
                                    {curr}{fmtNum(pk.entry_price, 2)}
                                  </td>
                                  <td style={{ textAlign: 'right', fontFamily: 'monospace', color: '#F8FAFC', fontWeight: 'bold' }}>
                                    {curr}{fmtNum(pk.exit_price, 2)}
                                  </td>
                                  <td style={{ textAlign: 'right', fontFamily: 'monospace', fontWeight: 'bold', color: isPPos ? '#34D399' : '#F87171' }}>
                                    {isPPos ? '+' : ''}{pRet.toFixed(2)}%
                                  </td>
                                </tr>
                              );
                            })}
                          </tbody>
                        </table>
                      )}
                    </div>
                  );
                };

                return (
                  <React.Fragment key={yr.year}>
                    <tr style={{ cursor: 'pointer' }} onClick={() => setExpandedYears((p) => ({ ...p, [yr.year]: !p[yr.year] }))}>
                      <td><strong>{isOpen ? '▼' : '▶'} {yr.year}</strong></td>
                      <td style={{ textAlign: 'right', fontFamily: 'monospace', fontWeight: 'bold', color: yr.return_pct >= 0 ? '#34D399' : '#F87171' }}>{fmtPct(yr.return_pct)}</td>
                      <td style={{ textAlign: 'right', fontFamily: 'monospace', color: (yr.cochamp_ret_pct ?? 0) >= 0 ? '#FDE047' : '#FCA5A5' }}>{fmtPct(yr.cochamp_ret_pct)}</td>
                      <td style={{ textAlign: 'right', fontFamily: 'monospace', color: yr.champ_ret_pct >= 0 ? '#A7F3D0' : '#FCA5A5' }}>{fmtPct(yr.champ_ret_pct)}</td>
                      <td style={{ textAlign: 'right', fontFamily: 'monospace', color: '#38BDF8', fontWeight: 'bold' }}>{fmtPct(yr.bb50_sa_ret_pct)}</td>
                      <td style={{ textAlign: 'right', fontFamily: 'monospace', color: '#FBBF24' }}>{fmtPct(yr.titan_ret_pct)}</td>
                      <td style={{ textAlign: 'right', fontFamily: 'monospace', color: '#94A3B8' }}>{fmtPct(yr.spy_ret_pct)}</td>
                      <td style={{ textAlign: 'right', fontFamily: 'monospace', color: yr.alpha_vs_spy >= 0 ? '#34D399' : '#F87171' }}>{fmtPct(yr.alpha_vs_spy)}</td>
                      <td style={{ textAlign: 'right', fontFamily: 'monospace', color: yr.yearly_mdd_pct >= -13 ? '#34D399' : '#FBBF24' }}>{fmtPct(yr.yearly_mdd_pct, false)}</td>
                      <td style={{ textAlign: 'center' }}>
                        <div style={{ display: 'inline-flex', alignItems: 'center', gap: '0.45rem', flexWrap: 'wrap', justifyContent: 'center' }}>
                          <span style={{ fontSize: '0.73rem', color: '#CBD5E1' }}>
                            {rebalList.length} 期 / {yr.unique_stocks_count} 檔
                          </span>
                          <span style={{
                            fontSize: '0.7rem',
                            padding: '2px 7px',
                            borderRadius: '4px',
                            border: isOpen ? '1px solid #F59E0B' : '1px solid rgba(56, 189, 248, 0.45)',
                            background: isOpen ? 'rgba(245, 158, 11, 0.22)' : 'rgba(56, 189, 248, 0.14)',
                            color: isOpen ? '#FDE047' : '#7DD3FC',
                            fontWeight: 'bold',
                            whiteSpace: 'nowrap',
                          }}>
                            {isOpen ? '▴ 收合明細' : '▾ 展開 A/B 隊損益'}
                          </span>
                        </div>
                      </td>
                    </tr>
                    {isOpen && (
                      <tr style={{ background: 'rgba(15, 23, 42, 0.98)' }}>
                        <td colSpan={10} style={{ padding: '0.9rem 1rem', borderBottom: '2px solid rgba(59, 130, 246, 0.45)' }}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem', marginBottom: '0.75rem' }}>
                            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
                              <span style={{ color: '#FDE047', fontWeight: 'bold', fontSize: '0.92rem' }}>
                                📂 {yr.year} 年 A隊 / B隊 買賣損益明細
                              </span>
                              <span style={{ fontSize: '0.72rem', background: 'rgba(16, 185, 129, 0.16)', color: '#6EE7B7', border: '1px solid rgba(16, 185, 129, 0.4)', padding: '2px 8px', borderRadius: '4px', fontWeight: 'bold' }}>
                                年度報酬 {fmtPct(yr.return_pct)} ｜ 純股 {fmtPct(yr.cochamp_ret_pct)} ｜ 年內 MDD {fmtPct(yr.yearly_mdd_pct, false)}
                              </span>
                            </div>
                            <span style={{ fontSize: '0.72rem', color: '#94A3B8' }}>
                              同月同一列對齊：左 <strong style={{ color: '#38BDF8' }}>🅰️ A隊 (1號調倉)</strong> ｜ 右 <strong style={{ color: '#C084FC' }}>🅱️ B隊 (22號調倉)</strong>
                            </span>
                          </div>

                          {monthlyRows.length === 0 ? (
                            <div style={{ color: '#94A3B8', fontSize: '0.78rem', padding: '0.5rem' }}>
                              暫無逐期明細紀錄。
                            </div>
                          ) : (
                            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.8rem' }}>
                              {monthlyRows.map((mRow) => {
                                if (histTrancheFilter === 'A') {
                                  return mRow.rbA ? renderV16RebalanceCard(mRow.rbA, 'A', mRow.ym) : null;
                                }
                                if (histTrancheFilter === 'B') {
                                  return mRow.rbB ? renderV16RebalanceCard(mRow.rbB, 'B', mRow.ym) : null;
                                }
                                return (
                                  <div
                                    key={`v16_month_row_${mRow.ym}`}
                                    style={{
                                      display: 'grid',
                                      gridTemplateColumns: 'repeat(auto-fit, minmax(410px, 1fr))',
                                      gap: '0.9rem',
                                      alignItems: 'stretch',
                                    }}
                                  >
                                    {renderV16RebalanceCard(mRow.rbA, 'A', mRow.ym)}
                                    {renderV16RebalanceCard(mRow.rbB, 'B', mRow.ym)}
                                  </div>
                                );
                              })}
                            </div>
                          )}
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* =================================================================
          7. 🔬 Round 24 (`V24_T24_SeqCat`) 最高法庭 10 道終極拷問與多網格高原實證
         ================================================================= */}
      <div className="glass-card" style={{ padding: '1.15rem', borderTop: '3px solid #10B981' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.6rem', marginBottom: '0.8rem' }}>
          <h4 style={{ margin: 0, color: '#6EE7B7' }}>🔬 Round 24 (<code>V24_SeqCat</code>) 最高法庭終局審計與 10 道關卡實證</h4>
          <div style={{ display: 'flex', gap: '0.35rem', flexWrap: 'wrap' }}>
            {[
              { id: 'v24_10g', label: '👑 R24 十道關卡總覽' },
              { id: 'grid27', label: '📐 R19 dd252 歷史對照' },
              { id: 'gate0', label: '🌪️ Gate 0 美台因子實證' },
              { id: 'loop1', label: '🪜 R16 演進對照' },
              { id: 'phase', label: '📅 相移對照' },
              { id: 'harsh_jk', label: '💸 R19 壓測參考' },
              { id: 'tier2', label: '⚡ Tier-2 槓鈴' },
            ].map((pt) => (
              <button
                key={pt.id}
                type="button"
                className={prosecutorTab === pt.id ? 'btn' : 'btn btn-secondary'}
                onClick={() => setProsecutorTab(pt.id)}
                style={{ fontSize: '0.73rem', padding: '0.28rem 0.62rem' }}
              >
                {pt.label}
              </button>
            ))}
          </div>
        </div>

        {prosecutorTab === 'v24_10g' && (() => {
          const v24r3 = pa?.v24_10gates?.r3_10gates || {};
          const ov = v24r3.overview_all_phase || {};
          const pl = v24r3.gate5_plateaus || {};
          const fr = v24r3.gate7_friction || {};
          const g6 = v24r3.gate6_falsification || {};
          const g2 = v24r3.gate2_raw_poisoning || {};
          const g10 = v24r3.gate10_barbells || {};
          const modelOrder = ['V19_Baseline_D24', 'V22_B_Weekly_K48', 'V23_T24_NoRev', 'V24_T24_SeqCat', 'V24_T24_IO60', 'V24_M12_SeqCat'];
          return (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem', overflowX: 'auto' }}>
              <div style={{ fontSize: '0.8rem', color: '#CBD5E1' }}>
                👑 最高法庭裁決：<strong style={{ color: '#34D399' }}>APPROVE_FOR_LIVE_CANDIDATE</strong> ｜
                雙截斷點原始價量＋PEAD 投毒：<code>{g2?.V24_T24_SeqCat?.['2015-12-31'] === 0 ? '0.00e+00' : '-'}</code> / <code>{g2?.V24_T24_SeqCat?.['2020-12-31'] === 0 ? '0.00e+00' : '-'}</code> ｜
                清理殭屍尾段：<strong>{v24r3.n_zombies_cleaned ?? 30} 檔</strong>
              </div>
              <table className="custom-table" style={{ width: '100%', fontSize: '0.73rem' }}>
                <thead>
                  <tr>
                    <th>模型 (全相位誠實均值)</th>
                    <th style={{ textAlign: 'right' }}>DOF</th>
                    <th style={{ textAlign: 'right' }}>Ex26</th>
                    <th style={{ textAlign: 'right' }}>mMDD / w05</th>
                    <th style={{ textAlign: 'right' }}>CalEx</th>
                    <th style={{ textAlign: 'right' }}>3x摩擦</th>
                    <th style={{ textAlign: 'right' }}>動手日 / 換手</th>
                    <th style={{ textAlign: 'right' }}>ALL27 &lt;15% / m05</th>
                    <th style={{ textAlign: 'right' }}>BB50 / Tri</th>
                  </tr>
                </thead>
                <tbody>
                  {modelOrder.filter((k) => ov[k]).map((k) => {
                    const m = ov[k];
                    const p = pl[k]?.grid27 || {};
                    const isCrown = k === 'V24_T24_SeqCat';
                    return (
                      <tr key={k} style={isCrown ? { background: 'rgba(16,185,129,0.12)' } : undefined}>
                        <td><strong style={{ color: isCrown ? '#34D399' : '#E2E8F0' }}>{isCrown ? '👑 ' : ''}{k}</strong></td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{m.dof > 0 ? `+${m.dof}` : m.dof}</td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace', fontWeight: 'bold', color: isCrown ? '#34D399' : '#F8FAFC' }}>{m.ex26_mean}%</td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{m.m_mdd_mean}% / {m.m_mdd_05_worst}%</td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace', color: '#FDE047' }}>{m.cal_ex26_mean}</td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{fr[k]?.['3x']?.ex26 ?? '--'}%</td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{m.action_days_yr_mean}天 / {m.total_to_mean}%</td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{p.all_ph_lt15 ? `${p.all_ph_lt15.split(' ')[1] || p.all_ph_lt15} / ${p.all_ph_m05_gt175_pct}%` : '--'}</td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{g10[k]?.bb50_cal ?? '--'} / {g10[k]?.tri404020_cal ?? '--'}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              {Object.keys(g6).length > 0 && (
                <div style={{ fontSize: '0.73rem', color: '#94A3B8' }}>
                  ⛔ 反轉與洗牌證偽：<code>Inv_IO60</code> {g6.Ctrl_Inv_IO60_Partner?.ex26}% (Cal {g6.Ctrl_Inv_IO60_Partner?.cal_ex26}) ｜
                  <code>Inv_SeqCat</code> {g6.Ctrl_Inv_SeqCat_Partner?.ex26}% (Cal {g6.Ctrl_Inv_SeqCat_Partner?.cal_ex26}) ｜
                  <code>Rand_SeqCat</code> {g6.Ctrl_Rand_SeqCat_Partner?.ex26}% ｜
                  <code>Inv_FullScore</code> {g6.Ctrl_Inv_FullScore_Seq?.ex26}% ｜
                  <code>Inv_Shield</code> {g6.Ctrl_Inv_Shield_Seq?.ex26}%
                </div>
              )}
            </div>
          );
        })()}

        {prosecutorTab === 'grid27' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem' }}>
            {(() => {
              const cells = pa?.gate_f8_grid27 || [];
              const passMdd = cells.filter((c) => c.pass_mdd13).length;
              const passBoth = cells.filter((c) => c.pass_mdd13 && c.pass_ortho).length;
              const cagrs = cells.map((c) => c.cagr_10_26).sort((a, b) => a - b);
              const mdds = cells.map((c) => c.m_mdd_10_26).sort((a, b) => a - b);
              const medCagr = cagrs.length ? cagrs[Math.floor(cagrs.length / 2)] : 20.35;
              const medMdd = mdds.length ? mdds[Math.floor(mdds.length / 2)] : -11.97;
              return (
                <>
                  <div style={{ fontSize: '0.8rem', color: '#CBD5E1' }}>
                    🛡️ <strong>V16 dd252 護盾 27 格參數高原 (sigmaCrisis&isin;&#123;0.19,0.22,0.25&#125; &times; ddMild&isin;&#123;-5.5%,-7%,-8.5%&#125; &times; dd252Deep&isin;&#123;-8.5%,-10%,-11.5%&#125;)</strong>：
                    中位 CAGR = <strong style={{ color: '#34D399' }}>{medCagr}%</strong> ｜ 中位 mMDD = <strong style={{ color: '#FDE047' }}>{medMdd}%</strong> ｜
                    mMDD &lt; 13% 達標 <strong style={{ color: '#34D399' }}>{passMdd}/{cells.length}</strong> ｜ 正交+風控雙達標 <strong style={{ color: '#FDE047' }}>{passBoth}/{cells.length}</strong>
                  </div>
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(215px, 1fr))', gap: '0.45rem' }}>
                    {cells.map((c, idx) => {
                      const ok = c.pass_mdd13;
                      return (
                        <div
                          key={idx}
                          style={{
                            background: ok ? 'rgba(16,185,129,0.1)' : 'rgba(245,158,11,0.1)',
                            border: `1px solid ${ok ? 'rgba(16,185,129,0.28)' : 'rgba(245,158,11,0.35)'}`,
                            borderRadius: '6px',
                            padding: '0.45rem 0.6rem',
                            fontSize: '0.72rem',
                          }}
                        >
                          <div style={{ fontWeight: 'bold', color: '#E2E8F0' }}>
                            &sigma;={c.sigma_crisis} ・ m={(c.dd_mild * 100).toFixed(1)}% ・ d={(c.dd_252_deep * 100).toFixed(1)}% {ok ? '✅' : '⚠️'}
                          </div>
                          <div style={{ fontFamily: 'monospace', color: ok ? '#34D399' : '#FBBF24', fontWeight: 'bold', fontSize: '0.84rem' }}>
                            {c.cagr_10_26}% (Ex26 {c.ex26}%)
                          </div>
                          <div style={{ fontFamily: 'monospace', color: '#94A3B8' }}>
                            mMDD {c.m_mdd_10_26}% ｜ dMDD {c.d_mdd_10_26}% ｜ Shp {c.sharpe} ｜ ExC +{c.ex_spy_corr}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </>
              );
            })()}
          </div>
        )}

        {prosecutorTab === 'gate0' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem', overflowX: 'auto' }}>
            {pa?.gate0?.composites && (
              <div>
                <div style={{ fontWeight: 'bold', color: '#A78BFA', fontSize: '0.82rem', marginBottom: '0.35rem' }}>
                  🧬 Gate 0 器官移植異質合意 Z 因子 vs V12 對照（Q5−Q1 年化月均超額 &amp; G1/G2 雙世代檢定）
                </div>
                <table className="custom-table" style={{ width: '100%', fontSize: '0.74rem' }}>
                  <thead>
                    <tr>
                      <th>合意因子模型</th>
                      <th style={{ textAlign: 'right' }}>Q5−Q1 4A (%)</th>
                      <th style={{ textAlign: 'right' }}>NW-t</th>
                      <th style={{ textAlign: 'right' }}>vs 動能相關</th>
                      <th style={{ textAlign: 'right' }}>Top10 超額 4A</th>
                      <th style={{ textAlign: 'right' }}>G1 (05–15)</th>
                      <th style={{ textAlign: 'right' }}>G2 (16–26)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(pa.gate0.composites).map(([k, v]) => {
                      const isCtrl = k.startsWith('Ctrl_');
                      return (
                        <tr key={k}>
                          <td><strong style={{ color: isCtrl ? '#FBBF24' : '#34D399' }}>{k}{isCtrl ? ' (舊基準)' : ''}</strong></td>
                          <td style={{ textAlign: 'right', fontFamily: 'monospace', fontWeight: 'bold' }}>{fmtPct(v.q5q1_4a)}</td>
                          <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{v.q5q1_t}</td>
                          <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{v.rho_mom}</td>
                          <td style={{ textAlign: 'right', fontFamily: 'monospace', color: '#FDE047' }}>{fmtPct(v.top10_ex_4a_pct)} (t={v.top10_ex_4a_t})</td>
                          <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{fmtPct(v.top10_ex_g1_pct)}</td>
                          <td style={{ textAlign: 'right', fontFamily: 'monospace', color: '#34D399' }}>{fmtPct(v.top10_ex_g2_pct)}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}

            {[
              { title: '🇺🇸 Gate 0 美股 S&P 500 候選單因子 (2005–2026)', pool: pa?.gate0?.us_pool },
              { title: '🇹🇼 Gate 0 台股純上市 0050∪0051 候選單因子 (2005–2026)', pool: pa?.gate0?.tw_pool },
            ].map((sec) => sec.pool && (
              <div key={sec.title}>
                <div style={{ fontWeight: 'bold', color: '#93C5FD', fontSize: '0.82rem', marginBottom: '0.35rem' }}>{sec.title}</div>
                <table className="custom-table" style={{ width: '100%', fontSize: '0.73rem' }}>
                  <thead>
                    <tr>
                      <th>因子代號</th>
                      <th style={{ textAlign: 'right' }}>Q5−Q1 4A</th>
                      <th style={{ textAlign: 'right' }}>NW-t</th>
                      <th style={{ textAlign: 'right' }}>G1 (05–15)</th>
                      <th style={{ textAlign: 'right' }}>G2 (16–26)</th>
                      <th style={{ textAlign: 'right' }}>動能相關</th>
                      <th style={{ textAlign: 'right' }}>Top10 超額 4A (G1 / G2)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(sec.pool).map(([k, v]) => (
                      <tr key={k}>
                        <td><strong>{k}</strong></td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace', color: v.q5q1_4a > 0 ? '#34D399' : '#F87171', fontWeight: 'bold' }}>{fmtPct(v.q5q1_4a)}</td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{v.q5q1_t}</td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{fmtPct(v.g1)}</td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{fmtPct(v.g2)}</td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{v.rho_mom}</td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>
                          {fmtPct(v.top10_ex_4a_pct)} ({fmtPct(v.top10_ex_g1_pct)} / {fmtPct(v.top10_ex_g2_pct)})
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ))}

            {pa?.titan_crash_months?.sleeves && (
              <div>
                <div style={{ fontWeight: 'bold', color: '#FBBF24', fontSize: '0.82rem', marginBottom: '0.35rem' }}>
                  🌪️ 泰坦重挫月份護航實測（2010–2026 共 {pa?.titan_crash_months?.n_crash_months} 個泰坦月跌 &lt; -3%，泰坦平均 {pa?.titan_crash_months?.titan_mean_pct}%）
                </div>
                <table className="custom-table" style={{ width: '100%', fontSize: '0.74rem' }}>
                  <thead>
                    <tr>
                      <th>對比標的 / 組合</th>
                      <th style={{ textAlign: 'right' }}>崩盤月平均報酬</th>
                      <th style={{ textAlign: 'right' }}>逆勢正報酬率</th>
                      <th style={{ textAlign: 'right' }}>跑贏泰坦月佔比</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(pa?.titan_crash_months?.sleeves || {}).map(([k, s]) => (
                      <tr key={k}>
                        <td><strong>{k}</strong></td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace', fontWeight: 'bold', color: s.mean_ret_pct > -1.0 ? '#34D399' : '#CBD5E1' }}>{fmtPct(s.mean_ret_pct)}</td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{s.pct_positive}%</td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace', fontWeight: 'bold', color: '#FDE047' }}>{s.pct_beat_titan}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {prosecutorTab === 'loop1' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem', overflowX: 'auto' }}>
            {[
              { title: 'Loop 1：純股選股引擎與證偽對照（等權 / 反向波動 / 反向阿法 / 同質 V12）', dict: pa?.loop1_unshielded },
              { title: 'Loop 2 & Gate F1：dd252 動態護盾 (BIL / DEF2) vs 反向護盾 / 舊V12 對照階梯', dict: pa?.loop2_shield_and_f1 },
            ].map((sec) => sec.dict && (
              <div key={sec.title}>
                <div style={{ fontWeight: 'bold', color: '#93C5FD', fontSize: '0.82rem', marginBottom: '0.35rem' }}>{sec.title}</div>
                <table className="custom-table" style={{ width: '100%', fontSize: '0.74rem' }}>
                  <thead>
                    <tr>
                      <th>模型名稱</th>
                      <th style={{ textAlign: 'right' }}>10–26 CAGR</th>
                      <th style={{ textAlign: 'right' }}>Ex26</th>
                      <th style={{ textAlign: 'right' }}>05–26 全期</th>
                      <th style={{ textAlign: 'right' }}>G1 / G2</th>
                      <th style={{ textAlign: 'right' }}>mMDD / dMDD</th>
                      <th style={{ textAlign: 'right' }}>Sharpe / Calmar</th>
                      <th style={{ textAlign: 'right' }}>ExSPY / 重疊</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(sec.dict).map(([k, ev]) => {
                      const isCtrl = k.startsWith('Ctrl_');
                      const isTop = k === 'V16_BIL_EXT' || k === 'V16_Unsh_WithRev21';
                      return (
                        <tr key={k}>
                          <td>
                            <strong style={{ color: isCtrl ? '#F87171' : isTop ? '#34D399' : '#E2E8F0' }}>
                              {isCtrl ? '⛔ ' : isTop ? '🏆 ' : '✅ '}{k}
                            </strong>
                          </td>
                          <td style={{ textAlign: 'right', fontFamily: 'monospace', fontWeight: 'bold', color: isCtrl ? '#F87171' : '#34D399' }}>{ev.era_2010_2026?.cagr}%</td>
                          <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{ev.era_2010_2025_ex26?.cagr}%</td>
                          <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{ev.era_2005_2026?.cagr}%</td>
                          <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{ev.g1_2005_2015?.cagr}% / {ev.g2_2016_2026?.cagr}%</td>
                          <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{ev.era_2010_2026?.m_mdd}% / {ev.era_2010_2026?.d_mdd}%</td>
                          <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{ev.era_2010_2026?.sharpe} / {ev.era_2010_2026?.calmar}</td>
                          <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{ev.corr_ex_spy_vs_titan_10_26 >= 0 ? '+' : ''}{ev.corr_ex_spy_vs_titan_10_26} / {ev.overlap?.mean_weight_overlap_pct}%</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            ))}
          </div>
        )}

        {prosecutorTab === 'phase' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem' }}>
            <div style={{ fontSize: '0.78rem', color: '#CBD5E1' }}>
              檢驗月內 4 個單梯執行日 (1/10/15/22 號) 與 4 組對稱雙梯相移組合：<strong>雙梯 Dual_01_22</strong> 與泰坦 A+B 雙梯 100% 同步，消除單日行事曆運氣並維持卓越正交性。
            </div>
            {[
              { title: '📅 雙梯相移對照組 (推薦 Dual_01_22 與泰坦同步)', dict: pa?.gate_f3_phase?.dual },
              { title: '📅 單梯月頻日曆錨點對照 (Day 01 / 10 / 15 / 22)', dict: pa?.gate_f3_phase?.single },
            ].map((sec) => sec.dict && (
              <div key={sec.title}>
                <div style={{ fontWeight: 'bold', color: '#93C5FD', fontSize: '0.8rem', marginBottom: '0.35rem' }}>{sec.title}</div>
                <table className="custom-table" style={{ width: '100%', fontSize: '0.75rem' }}>
                  <thead>
                    <tr>
                      <th>梯隊錨點</th>
                      <th style={{ textAlign: 'right' }}>10–26 CAGR</th>
                      <th style={{ textAlign: 'right' }}>Ex26</th>
                      <th style={{ textAlign: 'right' }}>05–26 全期</th>
                      <th style={{ textAlign: 'right' }}>mMDD / dMDD</th>
                      <th style={{ textAlign: 'right' }}>Sharpe / Calmar</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(sec.dict).map(([k, ev]) => (
                      <tr key={k}>
                        <td><strong style={{ color: k === 'Dual_01_22' || k === 'D22' ? '#34D399' : '#E2E8F0' }}>{k}{k === 'Dual_01_22' ? ' 🏆 (實盤選用)' : ''}</strong></td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace', fontWeight: 'bold', color: '#34D399' }}>{ev.era_2010_2026?.cagr}%</td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{ev.era_2010_2025_ex26?.cagr}%</td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{ev.era_2005_2026?.cagr}%</td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{ev.era_2010_2026?.m_mdd}% / {ev.era_2010_2026?.d_mdd}%</td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{ev.era_2010_2026?.sharpe} / {ev.era_2010_2026?.calmar}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ))}
          </div>
        )}

        {prosecutorTab === 'harsh_jk' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
            <table className="custom-table" style={{ width: '100%', fontSize: '0.75rem' }}>
              <thead>
                <tr>
                  <th>雙倍成本 (2x Harsh) 與 全週期刀切法 (Jackknife) 壓測</th>
                  <th style={{ textAlign: 'right' }}>10–26 CAGR</th>
                  <th style={{ textAlign: 'right' }}>Ex26</th>
                  <th style={{ textAlign: 'right' }}>05–26</th>
                  <th style={{ textAlign: 'right' }}>mMDD</th>
                  <th style={{ textAlign: 'right' }}>Sharpe / Calmar</th>
                </tr>
              </thead>
              <tbody>
                {[
                  ['V19_SV90_CASH0 含盾雙倍交易成本 (2x Harsh Friction)', pa?.gate_f9_harsh_jk?.harsh2x_shield],
                  ['V19_SV90_CASH0 含盾永久剔除 Top-3 大贏家', pa?.gate_f9_harsh_jk?.jackknife?.drop_top3],
                  ['V19_SV90_CASH0 含盾永久剔除 Top-5 大贏家', pa?.gate_f9_harsh_jk?.jackknife?.drop_top5],
                  ['V19_SV90_CASH0 含盾永久剔除 Top-10 大贏家', pa?.gate_f9_harsh_jk?.jackknife?.drop_top10],
                ].map(([lbl, ev]) => ev && (
                  <tr key={lbl}>
                    <td><strong>{lbl}</strong></td>
                    <td style={{ textAlign: 'right', fontFamily: 'monospace', fontWeight: 'bold', color: '#34D399' }}>{ev.era_2010_2026?.cagr}%</td>
                    <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{ev.era_2010_2025_ex26?.cagr}%</td>
                    <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{ev.era_2005_2026?.cagr}%</td>
                    <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{ev.era_2010_2026?.m_mdd}%</td>
                    <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{ev.era_2010_2026?.sharpe} / {ev.era_2010_2026?.calmar}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div style={{ fontSize: '0.74rem', color: '#94A3B8' }}>
              🏅 全週期 17 年累計 Top-10 功臣股剔除名單：{(pa?.gate_f9_harsh_jk?.jackknife?.top10_contributors || []).map(([t, v]) => `${t} (${v}%)`).join('、')}
            </div>
          </div>
        )}

        {prosecutorTab === 'tier2' && (
          <div style={{ overflowX: 'auto' }}>
            <div style={{ fontSize: '0.78rem', color: '#CBD5E1', marginBottom: '0.5rem' }}>
              ⚡ <strong>Tier-2 資本效率擴容驗證</strong>：不透過在互補艙強行集中押寶（保留 V16 mMDD -11.97% 高夏普底座），改以泰坦 R26-CASH0 槓鈴混倉或 Financed Vol-Targeting 放大利潤。
            </div>
            <table className="custom-table" style={{ width: '100%', fontSize: '0.75rem' }}>
              <thead>
                <tr>
                  <th>組合 / 資金效率架構</th>
                  <th style={{ textAlign: 'right' }}>10–26 CAGR</th>
                  <th style={{ textAlign: 'right' }}>Ex26</th>
                  <th style={{ textAlign: 'right' }}>05–26 全期</th>
                  <th style={{ textAlign: 'right' }}>mMDD / dMDD</th>
                  <th style={{ textAlign: 'right' }}>Sharpe / Calmar</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(pa?.tier2_capital_efficiency || {}).map(([k, ev]) => (
                  <tr key={k}>
                    <td><strong style={{ color: k.includes('50Titan') ? '#38BDF8' : '#E2E8F0' }}>{k}</strong></td>
                    <td style={{ textAlign: 'right', fontFamily: 'monospace', fontWeight: 'bold', color: '#34D399' }}>{ev.era_2010_2026?.cagr}%</td>
                    <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{ev.era_2010_2025_ex26?.cagr}%</td>
                    <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{ev.era_2005_2026?.cagr}%</td>
                    <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{ev.era_2010_2026?.m_mdd}% / {ev.era_2010_2026?.d_mdd}%</td>
                    <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{ev.era_2010_2026?.sharpe} / {ev.era_2010_2026?.calmar}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
      </CollapsibleResearchDrawer>

      {/* =================================================================
          Modals: 資金調整 & 手動賣出 & 交易明細編輯
         ================================================================= */}
      {cashModalOpen && (
        <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.68)', zIndex: 10000, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1rem' }}>
          <form className="glass-card" onSubmit={handleSaveCashModal} style={{ maxWidth: '420px', width: '100%', padding: '1.25rem' }}>
            <h4 style={{ margin: '0 0 0.85rem 0', color: '#FDE047' }}>💰 V24_SeqCat 4-Pod 互補帳戶資金管理</h4>
            <div style={{ display: 'flex', gap: '0.5rem', marginBottom: '0.75rem' }}>
              <button type="button" className={cashAction === 'deposit' ? 'btn' : 'btn btn-secondary'} onClick={() => setCashAction('deposit')}>追加存入</button>
              <button type="button" className={cashAction === 'set' ? 'btn' : 'btn btn-secondary'} onClick={() => setCashAction('set')}>直接重設現金餘額</button>
            </div>
            <input
              type="number"
              placeholder="輸入台幣金額 (TWD)"
              value={cashAmountInput}
              onChange={(e) => setCashAmountInput(e.target.value)}
              style={{ width: '100%', padding: '0.5rem', borderRadius: '6px', background: 'rgba(15,23,42,0.85)', color: '#FFF', border: '1px solid rgba(255,255,255,0.2)', marginBottom: '0.9rem' }}
            />
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.5rem' }}>
              <button type="button" className="btn btn-secondary" onClick={() => setCashModalOpen(false)}>取消</button>
              <button type="submit" className="btn">確認儲存</button>
            </div>
          </form>
        </div>
      )}

      {exitModal.open && exitModal.pos && (
        <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.68)', zIndex: 10000, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1rem' }}>
          <form className="glass-card" onSubmit={handleConfirmExitModal} style={{ maxWidth: '450px', width: '100%', padding: '1.25rem' }}>
            <h4 style={{ margin: '0 0 0.75rem 0', color: '#F87171' }}>🚪 賣出平倉：{exitModal.pos.ticker} ({exitModal.pos.name})</h4>
            <div style={{ fontSize: '0.78rem', color: '#94A3B8', marginBottom: '0.65rem', display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
              <span>目前持有：{exitModal.pos.shares} 股 ｜ 成本均價：{exitModal.pos.currency} {fmtNum(exitModal.pos.entry_price, 2)}</span>
              {(() => {
                const pm = POD_META[exitModal.pod || exitModal.pos.primaryPod || 'LEGACY'] || POD_META.LEGACY;
                return <span style={{ fontSize: '0.69rem', padding: '1px 6px', borderRadius: '4px', background: pm.bg, color: pm.color, border: `1px solid ${pm.border}`, fontWeight: 'bold' }}>{pm.badge}</span>;
              })()}
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.65rem', marginBottom: '0.65rem' }}>
              <div>
                <label style={{ fontSize: '0.75rem', color: '#CBD5E1' }}>賣出股數</label>
                <input
                  type="number"
                  step="any"
                  value={exitModal.shares}
                  onChange={(e) => setExitModal((p) => ({ ...p, shares: e.target.value }))}
                  style={{ width: '100%', padding: '0.42rem', borderRadius: '6px', background: 'rgba(15,23,42,0.85)', color: '#FFF', border: '1px solid rgba(255,255,255,0.2)' }}
                />
              </div>
              <div>
                <label style={{ fontSize: '0.75rem', color: '#CBD5E1' }}>成交價 ({exitModal.pos.currency})</label>
                <input
                  type="number"
                  step="0.01"
                  value={exitModal.price}
                  onChange={(e) => setExitModal((p) => ({ ...p, price: e.target.value }))}
                  style={{ width: '100%', padding: '0.42rem', borderRadius: '6px', background: 'rgba(15,23,42,0.85)', color: '#FFF', border: '1px solid rgba(255,255,255,0.2)' }}
                />
              </div>
              <div>
                <label style={{ fontSize: '0.75rem', color: '#CBD5E1' }}>交易日期</label>
                <input
                  type="date"
                  value={exitModal.date || ''}
                  onChange={(e) => setExitModal((p) => ({ ...p, date: e.target.value }))}
                  style={{ width: '100%', padding: '0.42rem', borderRadius: '6px', background: 'rgba(15,23,42,0.85)', color: '#FFF', border: '1px solid rgba(255,255,255,0.2)' }}
                />
              </div>
              <div>
                <label style={{ fontSize: '0.75rem', color: '#CBD5E1' }}>稅費/手續費 ({exitModal.pos.currency})</label>
                <input
                  type="number"
                  step="0.01"
                  value={exitModal.tax_fee ?? '0'}
                  onChange={(e) => setExitModal((p) => ({ ...p, tax_fee: e.target.value }))}
                  style={{ width: '100%', padding: '0.42rem', borderRadius: '6px', background: 'rgba(15,23,42,0.85)', color: '#FFF', border: '1px solid rgba(255,255,255,0.2)' }}
                />
              </div>
              {exitModal.pos.currency === 'USD' && (
                <div>
                  <label style={{ fontSize: '0.75rem', color: '#7DD3FC' }}>出場交割匯率 (USD/TWD)</label>
                  <input
                    type="number"
                    step="0.01"
                    value={exitModal.fx_rate || String(usdFx)}
                    onChange={(e) => setExitModal((p) => ({ ...p, fx_rate: e.target.value }))}
                    style={{ width: '100%', padding: '0.42rem', borderRadius: '6px', background: 'rgba(15,23,42,0.85)', color: '#7DD3FC', fontWeight: 'bold', border: '1px solid rgba(56,189,248,0.4)' }}
                  />
                </div>
              )}
            </div>
            <label style={{ fontSize: '0.75rem', color: '#CBD5E1' }}>平倉備註</label>
            <input
              type="text"
              value={exitModal.reason || ''}
              onChange={(e) => setExitModal((p) => ({ ...p, reason: e.target.value }))}
              style={{ width: '100%', padding: '0.42rem', borderRadius: '6px', background: 'rgba(15,23,42,0.85)', color: '#FFF', border: '1px solid rgba(255,255,255,0.2)', marginBottom: '0.9rem' }}
            />
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.5rem' }}>
              <button type="button" className="btn btn-secondary" onClick={() => setExitModal({ open: false, pos: null, pod: '', shares: '', price: '', fx_rate: '', date: '', tax_fee: '0', reason: '手動平倉獲利了結' })}>取消</button>
              <button type="submit" className="btn">確認賣出</button>
            </div>
          </form>
        </div>
      )}

      {editTxModal.open && (
        <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.72)', zIndex: 10000, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1rem' }}>
          <form className="glass-card" onSubmit={handleSaveTx} style={{ maxWidth: '520px', width: '100%', padding: '1.25rem', borderTop: '3px solid #38BDF8' }}>
            <h4 style={{ margin: '0 0 0.85rem 0', color: '#7DD3FC' }}>
              {editTxModal.isNew ? '➕ 新增 V24_SeqCat 實戰交易紀錄' : '✏️ 編輯交易明細 / 修改實際買價'}
            </h4>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.65rem', marginBottom: '0.65rem' }}>
              <div>
                <label style={{ fontSize: '0.74rem', color: '#94A3B8' }}>所屬隊伍 (Pod)</label>
                <select
                  value={editTxModal.pod || 'AUTO'}
                  onChange={(e) => setEditTxModal((p) => ({ ...p, pod: e.target.value }))}
                  style={{ width: '100%', padding: '0.42rem', borderRadius: '6px', background: 'rgba(15,23,42,0.85)', color: '#7DD3FC', fontWeight: 'bold', border: '1px solid rgba(56,189,248,0.4)' }}
                >
                  <option value="A1">🅰️ A1 單月1號</option>
                  <option value="A2">🅰️ A2 雙月1號</option>
                  <option value="B1">🅱️ B1 單月22號</option>
                  <option value="B2">🅱️ B2 雙月22號</option>
                  <option value="LEGACY">📦 V19 舊倉</option>
                  <option value="SHIELD">🛡️ BIL 護盾</option>
                  <option value="AUTO">⚪ 自動分配</option>
                </select>
              </div>
              <div>
                <label style={{ fontSize: '0.74rem', color: '#94A3B8' }}>交易日期</label>
                <input
                  type="date"
                  value={editTxModal.date}
                  onChange={(e) => setEditTxModal((p) => ({ ...p, date: e.target.value }))}
                  style={{ width: '100%', padding: '0.42rem', borderRadius: '6px', background: 'rgba(15,23,42,0.85)', color: '#FFF', border: '1px solid rgba(255,255,255,0.2)' }}
                />
              </div>
              <div>
                <label style={{ fontSize: '0.74rem', color: '#94A3B8' }}>動作</label>
                <select
                  value={editTxModal.action}
                  onChange={(e) => setEditTxModal((p) => ({ ...p, action: e.target.value }))}
                  style={{ width: '100%', padding: '0.42rem', borderRadius: '6px', background: 'rgba(15,23,42,0.85)', color: '#FFF', border: '1px solid rgba(255,255,255,0.2)' }}
                >
                  <option value="買入">買入</option>
                  <option value="加碼">加碼</option>
                  <option value="減持">減持</option>
                  <option value="賣出">賣出</option>
                  <option value="投入現金">投入現金</option>
                  <option value="調整資金">調整資金</option>
                </select>
              </div>
              <div>
                <label style={{ fontSize: '0.74rem', color: '#94A3B8' }}>股票代碼 (如 AMP / 2451.TW)</label>
                <input
                  type="text"
                  value={editTxModal.ticker}
                  onChange={(e) => {
                    const v = e.target.value.toUpperCase();
                    setEditTxModal((p) => ({
                      ...p,
                      ticker: v,
                      currency: v.endsWith('.TW') || v.endsWith('.TWO') ? 'TWD' : v === '-' ? 'TWD' : 'USD',
                    }));
                  }}
                  style={{ width: '100%', padding: '0.42rem', borderRadius: '6px', background: 'rgba(15,23,42,0.85)', color: '#FFF', border: '1px solid rgba(255,255,255,0.2)' }}
                />
              </div>
              <div>
                <label style={{ fontSize: '0.74rem', color: '#94A3B8' }}>標的名稱</label>
                <input
                  type="text"
                  value={editTxModal.name}
                  onChange={(e) => setEditTxModal((p) => ({ ...p, name: e.target.value }))}
                  style={{ width: '100%', padding: '0.42rem', borderRadius: '6px', background: 'rgba(15,23,42,0.85)', color: '#FFF', border: '1px solid rgba(255,255,255,0.2)' }}
                />
              </div>
              <div>
                <label style={{ fontSize: '0.74rem', color: '#94A3B8' }}>幣別</label>
                <select
                  value={editTxModal.currency}
                  onChange={(e) => setEditTxModal((p) => ({ ...p, currency: e.target.value }))}
                  style={{ width: '100%', padding: '0.42rem', borderRadius: '6px', background: 'rgba(15,23,42,0.85)', color: '#FFF', border: '1px solid rgba(255,255,255,0.2)' }}
                >
                  <option value="USD">USD</option>
                  <option value="TWD">TWD</option>
                </select>
              </div>
              <div>
                <label style={{ fontSize: '0.74rem', color: '#94A3B8' }}>股數</label>
                <input
                  type="number"
                  step="any"
                  value={editTxModal.shares}
                  onChange={(e) => setEditTxModal((p) => ({ ...p, shares: e.target.value }))}
                  style={{ width: '100%', padding: '0.42rem', borderRadius: '6px', background: 'rgba(15,23,42,0.85)', color: '#FFF', border: '1px solid rgba(255,255,255,0.2)' }}
                />
              </div>
              <div>
                <label style={{ fontSize: '0.74rem', color: '#FDE047' }}>成交價格 ({editTxModal.currency})</label>
                <input
                  type="number"
                  step="0.01"
                  value={editTxModal.price}
                  onChange={(e) => setEditTxModal((p) => ({ ...p, price: e.target.value }))}
                  style={{ width: '100%', padding: '0.42rem', borderRadius: '6px', background: 'rgba(15,23,42,0.85)', color: '#FDE047', fontWeight: 'bold', border: '1px solid rgba(253,224,71,0.45)' }}
                />
              </div>
              <div>
                <label style={{ fontSize: '0.74rem', color: '#94A3B8' }}>稅費/手續費 ({editTxModal.currency})</label>
                <input
                  type="number"
                  step="0.01"
                  value={editTxModal.tax_fee}
                  onChange={(e) => setEditTxModal((p) => ({ ...p, tax_fee: e.target.value }))}
                  style={{ width: '100%', padding: '0.42rem', borderRadius: '6px', background: 'rgba(15,23,42,0.85)', color: '#FFF', border: '1px solid rgba(255,255,255,0.2)' }}
                />
              </div>
              {editTxModal.currency === 'USD' && (
                <div>
                  <label style={{ fontSize: '0.74rem', color: '#7DD3FC' }}>成交匯率 (USD/TWD)</label>
                  <input
                    type="number"
                    step="0.01"
                    value={editTxModal.fx_rate}
                    onChange={(e) => setEditTxModal((p) => ({ ...p, fx_rate: e.target.value }))}
                    style={{ width: '100%', padding: '0.42rem', borderRadius: '6px', background: 'rgba(15,23,42,0.85)', color: '#7DD3FC', fontWeight: 'bold', border: '1px solid rgba(56,189,248,0.4)' }}
                  />
                </div>
              )}
            </div>

            <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'flex-end', marginBottom: '0.65rem' }}>
              <div style={{ flex: 1 }}>
                <label style={{ fontSize: '0.74rem', color: '#94A3B8' }}>台幣現金流變動 (TWD・買入為負)</label>
                <input
                  type="number"
                  value={editTxModal.cash_flow_twd}
                  onChange={(e) => setEditTxModal((p) => ({ ...p, cash_flow_twd: e.target.value }))}
                  style={{ width: '100%', padding: '0.42rem', borderRadius: '6px', background: 'rgba(15,23,42,0.85)', color: '#FFF', border: '1px solid rgba(255,255,255,0.2)' }}
                />
              </div>
              <button type="button" className="btn btn-secondary" onClick={handleAutoCalcTx} style={{ fontSize: '0.74rem', padding: '0.45rem 0.7rem', whiteSpace: 'nowrap' }}>
                🧮 自動試算現金流
              </button>
            </div>

            <div style={{ marginBottom: '0.85rem' }}>
              <label style={{ fontSize: '0.74rem', color: '#94A3B8' }}>備註 (含 A隊/B隊 標記)</label>
              <input
                type="text"
                value={editTxModal.note}
                onChange={(e) => setEditTxModal((p) => ({ ...p, note: e.target.value }))}
                style={{ width: '100%', padding: '0.42rem', borderRadius: '6px', background: 'rgba(15,23,42,0.85)', color: '#FFF', border: '1px solid rgba(255,255,255,0.2)' }}
              />
            </div>

            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.5rem' }}>
              <button type="button" className="btn btn-secondary" onClick={() => setEditTxModal((p) => ({ ...p, open: false }))}>取消</button>
              <button type="submit" className="btn">💾 確認儲存</button>
            </div>
          </form>
        </div>
      )}

      {reconcileModal.open && (
        <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.75)', zIndex: 10000, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1rem' }}>
          <form className="glass-card" onSubmit={handleConfirmReconcile} style={{ maxWidth: '720px', width: '100%', maxHeight: '88vh', display: 'flex', flexDirection: 'column', padding: '1.2rem', borderTop: '3px solid #0EA5E9' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem', marginBottom: '0.6rem' }}>
              <div>
                <h4 style={{ margin: 0, color: '#7DD3FC', fontSize: '1.05rem' }}>📸 券商總股數對帳（免維護分艙・自動分配 Pod）</h4>
                <div style={{ fontSize: '0.73rem', color: '#94A3B8', marginTop: '2px' }}>
                  直接填入券商 App 顯示的「實際總股數」，系統自動計算差異並按官方 4-Pod 缺口分配歸屬。
                </div>
              </div>
              <input
                type="date"
                value={reconcileModal.date}
                onChange={(e) => setReconcileModal((p) => ({ ...p, date: e.target.value }))}
                style={{ background: 'rgba(15,23,42,0.9)', color: '#FFF', border: '1px solid rgba(255,255,255,0.2)', borderRadius: '5px', padding: '0.26rem 0.45rem', fontSize: '0.74rem' }}
              />
            </div>

            <div style={{ overflowY: 'auto', flex: 1, marginBottom: '0.7rem' }}>
              <table className="custom-table" style={{ width: '100%', fontSize: '0.77rem' }}>
                <thead>
                  <tr style={{ background: 'rgba(0,0,0,0.4)' }}>
                    <th>標的</th>
                    <th style={{ textAlign: 'center' }}>歸屬判斷</th>
                    <th style={{ textAlign: 'right' }}>帳本股數</th>
                    <th style={{ textAlign: 'right', width: '105px' }}>券商實際總股數</th>
                    <th style={{ textAlign: 'right', width: '95px' }}>參考價</th>
                    <th style={{ textAlign: 'right' }}>調整差額</th>
                  </tr>
                </thead>
                <tbody>
                  {reconcileModal.rows.map((r) => {
                    const actVal = parseFloat(r.actualShares);
                    const diff = Number.isFinite(actVal) ? actVal - r.ledgerShares : 0;
                    const hasDiff = Math.abs(diff) > 1e-4;
                    return (
                      <tr key={`rec_${r.ticker}`} style={{ background: hasDiff ? 'rgba(14,165,233,0.08)' : 'transparent' }}>
                        <td>
                          <strong style={{ color: r.currency === 'TWD' ? '#FDE047' : '#F8FAFC' }}>{r.ticker}</strong>{' '}
                          <span style={{ fontSize: '0.7rem', color: '#CBD5E1' }}>{r.name.split(' (')[0]}</span>
                        </td>
                        <td style={{ textAlign: 'center' }}>
                          <span style={{
                            fontSize: '0.67rem',
                            padding: '1px 5px',
                            borderRadius: '3px',
                            fontWeight: 'bold',
                            background: r.isOfficial ? 'rgba(16,185,129,0.18)' : r.ticker === 'BIL' ? 'rgba(251,191,36,0.18)' : 'rgba(245,158,11,0.18)',
                            color: r.isOfficial ? '#6EE7B7' : r.ticker === 'BIL' ? '#FDE047' : '#FBBF24',
                          }}>
                            {r.isOfficial ? r.officialPods.join('+') : r.ticker === 'BIL' ? 'BIL 護盾' : 'V19 舊倉'}
                          </span>
                        </td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace', color: '#94A3B8' }}>
                          {fmtNum(r.ledgerShares, r.currency === 'TWD' ? 0 : 2)}
                        </td>
                        <td style={{ textAlign: 'right' }}>
                          <input
                            type="number"
                            step="any"
                            min="0"
                            value={r.actualShares}
                            onChange={(e) => handleUpdateReconcileRow(r.ticker, 'actualShares', e.target.value)}
                            style={{ width: '82px', padding: '2px 4px', borderRadius: '4px', background: 'rgba(0,0,0,0.65)', border: `1px solid ${hasDiff ? '#38BDF8' : 'rgba(255,255,255,0.22)'}`, color: '#FDE047', fontWeight: 'bold', textAlign: 'right', fontFamily: 'monospace', fontSize: '0.75rem' }}
                          />
                        </td>
                        <td style={{ textAlign: 'right' }}>
                          <input
                            type="number"
                            step="0.01"
                            value={r.price}
                            onChange={(e) => handleUpdateReconcileRow(r.ticker, 'price', e.target.value)}
                            style={{ width: '76px', padding: '2px 4px', borderRadius: '4px', background: 'rgba(0,0,0,0.65)', border: '1px solid rgba(255,255,255,0.22)', color: '#F8FAFC', textAlign: 'right', fontFamily: 'monospace', fontSize: '0.74rem' }}
                          />
                        </td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace', fontWeight: 'bold', color: !hasDiff ? '#64748B' : diff > 0 ? '#34D399' : '#FCA5A5' }}>
                          {!hasDiff ? '一致' : `${diff > 0 ? '+' : ''}${fmtNum(diff, r.currency === 'TWD' ? 0 : 2)}`}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap', alignItems: 'center', background: 'rgba(0,0,0,0.28)', padding: '0.5rem 0.6rem', borderRadius: '6px', marginBottom: '0.75rem' }}>
              <span style={{ fontSize: '0.72rem', color: '#94A3B8', fontWeight: 'bold' }}>補登其他券商標的：</span>
              <input
                type="text"
                placeholder="代碼 (例: AAPL / 2330.TW)"
                value={reconcileModal.newTicker}
                onChange={(e) => {
                  const v = e.target.value.toUpperCase();
                  setReconcileModal((p) => ({
                    ...p,
                    newTicker: v,
                    newCurrency: v.endsWith('.TW') || v.endsWith('.TWO') ? 'TWD' : 'USD',
                  }));
                }}
                style={{ width: '130px', padding: '3px 6px', borderRadius: '4px', background: 'rgba(15,23,42,0.9)', color: '#FFF', border: '1px solid rgba(255,255,255,0.2)', fontSize: '0.73rem' }}
              />
              <input
                type="number"
                step="any"
                placeholder="股數"
                value={reconcileModal.newShares}
                onChange={(e) => setReconcileModal((p) => ({ ...p, newShares: e.target.value }))}
                style={{ width: '75px', padding: '3px 6px', borderRadius: '4px', background: 'rgba(15,23,42,0.9)', color: '#FDE047', border: '1px solid rgba(255,255,255,0.2)', fontSize: '0.73rem' }}
              />
              <input
                type="number"
                step="0.01"
                placeholder="參考價"
                value={reconcileModal.newPrice}
                onChange={(e) => setReconcileModal((p) => ({ ...p, newPrice: e.target.value }))}
                style={{ width: '82px', padding: '3px 6px', borderRadius: '4px', background: 'rgba(15,23,42,0.9)', color: '#FFF', border: '1px solid rgba(255,255,255,0.2)', fontSize: '0.73rem' }}
              />
              <button
                type="button"
                onClick={handleAddReconcileRow}
                style={{ background: 'rgba(56,189,248,0.2)', border: '1px solid #38BDF8', color: '#7DD3FC', padding: '3px 8px', borderRadius: '4px', fontSize: '0.72rem', fontWeight: 'bold', cursor: 'pointer' }}
              >
                ➕ 加入清單
              </button>
            </div>

            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.5rem' }}>
              <button type="button" className="btn btn-secondary" onClick={() => setReconcileModal((p) => ({ ...p, open: false }))}>取消</button>
              <button type="submit" className="btn" style={{ background: 'linear-gradient(135deg, #0EA5E9, #10B981)', border: 'none' }}>
                ✅ 確認對帳並自動分艙入帳
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
