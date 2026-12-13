import React, { useState, useEffect, useMemo, useRef } from 'react';
import { StockChartButton } from './StockChart';
import ActionSummaryBanner from './quant/ActionSummaryBanner';
import CollapsibleResearchDrawer from './quant/CollapsibleResearchDrawer';
import defaultOversoldSniperData from '../data/defaultOversoldSniperData.json';
import defaultSniperBacktestData from '../data/sniper_backtest_data.json';
import {
  apiGetOversoldSniperDashboard,
  apiTriggerOversoldSniperScan,
  apiAddOversoldSniperTrade,
  apiCloseOversoldSniperTrade,
  apiDeleteOversoldSniperTrade
} from '../api';

export default function OversoldSniperDashboard() {
  const [activeSubTab, setActiveSubTab] = useState('radar'); // 'radar' | 'tracker'
  const [researchSubTab, setResearchSubTab] = useState('history'); // 'history' | 'audit'
  const trackerRef = useRef(null);
  const [radarFilter, setRadarFilter] = useState('strict_buy'); // 'strict_buy' | 'watchlist' | 'all'
  const [tradeFilter, setTradeFilter] = useState('all'); // 'all' | 'win' | 'loss'
  const [tradeSearch, setTradeSearch] = useState('');
  const [backtestTradeFilter, setBacktestTradeFilter] = useState('all'); // 'all' | 'win' | 'loss' | 'panic' | 'leader'
  const [backtestTradeSearch, setBacktestTradeSearch] = useState('');
  const [backtestPage, setBacktestPage] = useState(1);

  const [liveData, setLiveData] = useState(defaultOversoldSniperData);
  const [loading, setLoading] = useState(false);
  const [feedbackMsg, setFeedbackMsg] = useState('');

  const [radarRowInputs, setRadarRowInputs] = useState({});
  const [exitRowInputs, setExitRowInputs] = useState({});
  const [totalCapitalTwd, setTotalCapitalTwd] = useState(5000000);

  const [newTradeForm, setNewTradeForm] = useState({
    ticker: '',
    name: '',
    entry_price: '',
    shares: '1000',
    entry_date: new Date().toISOString().split('T')[0],
    notes: ''
  });

  const triggerNotice = (msg) => {
    setFeedbackMsg(msg);
    setTimeout(() => setFeedbackMsg(''), 6500);
  };

  const loadDashboardData = async (forceRescan = false) => {
    setLoading(true);
    try {
      const res = forceRescan
        ? await apiTriggerOversoldSniperScan()
        : await apiGetOversoldSniperDashboard(false);
      const dataObj = res?.data || res;
      if (dataObj && dataObj.status === 'ok') {
        setLiveData(dataObj);
        if (forceRescan) {
          triggerNotice(`✅ V4.1 實戰重算完成！已同步至最新台股交易日 ${dataObj.market_date || ''}`);
        }
      }
    } catch (e) {
      console.error('載入台股恐慌快打 4.1 實戰看板失敗:', e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDashboardData(false);
    const onUpdated = () => loadDashboardData(false);
    window.addEventListener('lobster:data-updated', onUpdated);
    return () => window.removeEventListener('lobster:data-updated', onUpdated);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const summary = liveData?.strategy_summary || defaultSniperBacktestData?.summary || {};
  const regime = liveData?.market_regime || {};
  const dbInfo = liveData?.database_info || {};
  const audit = liveData?.prosecutor_audit || defaultSniperBacktestData?.prosecutor_audit || {};
  const synergy = liveData?.barbell_synergy || defaultSniperBacktestData?.barbell_synergy || {};
  const liveReserve = synergy?.live_reserve || {};

  const strictBuyTriggers = liveData?.radar?.strict_buy_triggers || [];
  const watchList = liveData?.radar?.watch_list || [];
  const allScanned = liveData?.radar?.all_ranked || [];

  const radarDisplayItems = useMemo(() => {
    if (radarFilter === 'strict_buy') {
      return strictBuyTriggers.length > 0 ? strictBuyTriggers : watchList;
    }
    if (radarFilter === 'watchlist') return watchList;
    return allScanned;
  }, [radarFilter, strictBuyTriggers, watchList, allScanned]);

  const activeHoldings = liveData?.active_holdings || [];
  const tradeHistory = liveData?.trade_history || [];
  const userPerf = liveData?.user_performance || {
    total_closed_trades: tradeHistory.length,
    win_rate: 0,
    profit_factor: 0,
    avg_return_pct: 0,
    avg_holding_days: 0,
    total_pnl_twd: 0,
    active_positions_count: activeHoldings.length
  };

  const filteredHistoryTrades = useMemo(() => {
    return tradeHistory.filter((t) => {
      if (tradeFilter === 'win' && (t.pnl_pct || 0) <= 0) return false;
      if (tradeFilter === 'loss' && (t.pnl_pct || 0) > 0) return false;
      if (tradeSearch) {
        const q = tradeSearch.toUpperCase();
        return (
          (t.ticker && t.ticker.toUpperCase().includes(q)) ||
          (t.name && t.name.toUpperCase().includes(q)) ||
          (t.entry_date && t.entry_date.includes(q))
        );
      }
      return true;
    });
  }, [tradeHistory, tradeFilter, tradeSearch]);

  const backtestYearly = liveData?.yearly || defaultSniperBacktestData?.yearly || [];
  const allBacktestTrades = defaultSniperBacktestData?.trades || [];

  const filteredBacktestTrades = useMemo(() => {
    return allBacktestTrades.filter((t) => {
      if (backtestTradeFilter === 'win' && (t.pnl_pct || 0) <= 0) return false;
      if (backtestTradeFilter === 'loss' && (t.pnl_pct || 0) > 0) return false;
      if (backtestTradeFilter === 'panic' && !t.context_mode?.includes('恐慌')) return false;
      if (backtestTradeFilter === 'leader' && !t.context_mode?.includes('龍頭')) return false;
      if (backtestTradeSearch) {
        const q = backtestTradeSearch.toUpperCase();
        return (
          (t.ticker && t.ticker.toUpperCase().includes(q)) ||
          (t.name && t.name.toUpperCase().includes(q)) ||
          (t.entry_date && t.entry_date.includes(q)) ||
          (t.exit_date && t.exit_date.includes(q)) ||
          (t.exit_reason && t.exit_reason.toUpperCase().includes(q))
        );
      }
      return true;
    });
  }, [allBacktestTrades, backtestTradeFilter, backtestTradeSearch]);

  const BACKTEST_PAGE_SIZE = 25;
  const totalBacktestPages = Math.max(1, Math.ceil(filteredBacktestTrades.length / BACKTEST_PAGE_SIZE));
  const displayedBacktestTrades = useMemo(() => {
    const start = (backtestPage - 1) * BACKTEST_PAGE_SIZE;
    return filteredBacktestTrades.slice(start, start + BACKTEST_PAGE_SIZE);
  }, [filteredBacktestTrades, backtestPage]);

  const handleExportBacktestCsv = () => {
    if (!allBacktestTrades.length) return;
    const headers = ['標的代號', '名稱', '訊號日', 'T+1開盤買進日', 'T+1開盤賣出日', '買入參考開盤價', '賣出參考開盤價', '扣實戰全摩擦後淨報酬(%)', '合計真實摩擦(%)', '零股', '持有交易日', '建議倉位(%)', '境況模式', '出場理由'];
    const rows = allBacktestTrades.map((t) => [
      t.ticker,
      `"${t.name || ''}"`,
      t.signal_date || '',
      t.entry_date || '',
      t.exit_date || '',
      t.entry_price,
      t.exit_price,
      t.pnl_pct,
      t.tot_fric_pct ?? 1.13,
      t.is_odd_lot ? '零股' : '整張',
      t.holding_days,
      t.slot_weight_pct || 33.3,
      `"${t.context_mode || ''}"`,
      `"${t.exit_reason || ''}"`
    ]);
    const csv = 'data:text/csv;charset=utf-8,\uFEFF' + [headers.join(','), ...rows.map((r) => r.join(','))].join('\n');
    const link = document.createElement('a');
    link.href = encodeURI(csv);
    link.download = `tw_panic_sniper_v41_real_pit_${new Date().toISOString().split('T')[0]}.csv`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  const calcSuggestedShares = (item) => {
    const slotW = (item.slot_weight_pct || 33.3) / 100.0;
    const budget = totalCapitalTwd * slotW;
    const px = item.close || 100;
    if (budget >= px * 1000) {
      return Math.max(1000, Math.floor(budget / (px * 1000)) * 1000);
    }
    return Math.max(100, Math.floor(budget / px / 100) * 100);
  };

  const handleInlineBuy = async (item) => {
    const rowInput = radarRowInputs[item.ticker] || {};
    const px = rowInput.price !== undefined && rowInput.price !== '' ? parseFloat(rowInput.price) : (item.rod_buy_limit_price || item.close);
    const sh = rowInput.shares !== undefined && rowInput.shares !== '' ? parseFloat(rowInput.shares) : calcSuggestedShares(item);
    if (!px || px <= 0 || !sh || sh <= 0) {
      alert('請輸入有效的買進價格與股數！');
      return;
    }
    setLoading(true);
    const res = await apiAddOversoldSniperTrade({
      ticker: item.ticker.toUpperCase(),
      name: item.name || item.ticker,
      market: '台股',
      currency: 'TWD',
      entry_price: px,
      shares: sh,
      entry_date: new Date().toISOString().split('T')[0],
      entry_time: '09:00:00',
      tier: 'A',
      natr_pct: item.natr_pct || 2.8,
      mom60_pct: item.ret60_pct || 15.0,
      trust_buy: 0,
      context_mode: item.context_mode || '🔥 強勢龍頭急洗盤',
      notes: `【4.1 實戰版】Z=${item.z_score}｜IBS=${item.ibs}｜均量${item.adv20_yi}億｜ROD+3%限價=${item.rod_buy_limit_price || item.close}`
    });
    setLoading(false);
    if (res && res.status === 'ok') {
      triggerNotice(`✅ 已跟單買進 ${item.ticker} (${item.name}) ${sh.toLocaleString()} 股 @ NT$${px}`);
      setActiveSubTab('tracker');
      loadDashboardData(false);
    } else {
      alert(res?.message || '跟單寫入失敗');
    }
  };

  const handleCopyBuyOrder = (item) => {
    const sh = calcSuggestedShares(item);
    const amt = Math.round(sh * item.close);
    const rodPx = item.rod_buy_limit_price || item.close;
    const isOdd = sh < 1000;
    const text = `【🎯台股恐慌快打4.1 元大20:00零盯盤買單】標的：${item.name} (${item.ticker}) | ① 今晚20:00預約限價(ROD)：NT$${rodPx} (昨收+3%，將於09:00集合競價單一價成交) | ② 建議股數：${sh.toLocaleString()} 股 (${isOdd ? '⚠️請改09:10盤中零股' : `${sh / 1000} 張`} / 約NT$${amt.toLocaleString()}) | ③ 條件防守：開盤若跌逾 -6% 自動不觸發 | ④ 出場：收盤站上 20MA (參考NT$${item.ma20}) 或滿 20 交易日`;
    if (navigator?.clipboard?.writeText) {
      navigator.clipboard.writeText(text);
      triggerNotice(`📋 已複製 ${item.name} (${item.ticker}) 元大 20:00 ROD 委託指令！`);
    } else {
      window.prompt('請複製委託指令：', text);
    }
  };

  const handleCopySellOrder = (pos) => {
    const isTw = pos.currency === 'TWD' || (pos.ticker || '').endsWith('.TW');
    const cSign = isTw ? 'NT$' : '$';
    const rodSell = pos.rod_sell_limit_price || pos.current_price;
    const text = `【🎯台股恐慌快打4.1 元大20:00預約賣單】標的：${pos.name} (${pos.ticker})｜持倉第 ${pos.days_held}/20 天 | 今晚 20:00 掛 ROD 限價賣單 ${cSign}${rodSell} (昨收×0.95) × ${pos.shares} 股，於明日 09:00 集合競價單一價平倉！`;
    if (navigator?.clipboard?.writeText) {
      navigator.clipboard.writeText(text);
      triggerNotice(`📋 已複製 ${pos.name} (${pos.ticker}) 元大 20:00 ROD 預約賣單指令！`);
    } else {
      window.prompt('請複製賣出指令：', text);
    }
  };

  const handleClosePosition = async (pos) => {
    const rowIn = exitRowInputs[pos.id] || {};
    const exitPx = rowIn.price !== undefined && rowIn.price !== '' ? parseFloat(rowIn.price) : pos.current_price;
    const reason = rowIn.reason || (pos.days_held >= 20 ? '⏱️ 滿 20 交易日時間風控出場 (T+1開盤)' : '🎯 觸及 20MA 月線均值回歸停利 (T+1開盤)');
    if (!exitPx || exitPx <= 0) {
      alert('請輸入有效平倉價格！');
      return;
    }
    setLoading(true);
    const res = await apiCloseOversoldSniperTrade(pos.id, {
      exit_price: exitPx,
      exit_date: new Date().toISOString().split('T')[0],
      exit_time: '09:00:00',
      exit_reason: reason
    });
    setLoading(false);
    if (res && res.status === 'ok') {
      triggerNotice(`✅ 已平倉 ${pos.ticker} @ ${exitPx}，報酬 ${res.pnl_pct}%`);
      loadDashboardData(false);
    } else {
      alert(res?.message || '平倉失敗');
    }
  };

  const handleDeleteTrade = async (id) => {
    if (!window.confirm('確定要刪除此筆實盤紀錄？')) return;
    setLoading(true);
    await apiDeleteOversoldSniperTrade(id);
    setLoading(false);
    triggerNotice('🗑️ 已刪除該筆實盤紀錄');
    loadDashboardData(false);
  };

  const handleAddManualTrade = async (e) => {
    e.preventDefault();
    if (!newTradeForm.ticker || !newTradeForm.entry_price) {
      alert('請輸入股票代號與買進價格！');
      return;
    }
    setLoading(true);
    const res = await apiAddOversoldSniperTrade({
      ticker: newTradeForm.ticker.trim().toUpperCase(),
      name: newTradeForm.name.trim() || newTradeForm.ticker.trim().toUpperCase(),
      market: '台股',
      currency: 'TWD',
      entry_price: parseFloat(newTradeForm.entry_price),
      shares: parseFloat(newTradeForm.shares) || 1000,
      entry_date: newTradeForm.entry_date,
      entry_time: '09:00:00',
      tier: 'A',
      context_mode: '🔥 手動新增持倉',
      notes: newTradeForm.notes || '手動新增台股恐慌快打 4.1 實戰部位'
    });
    setLoading(false);
    if (res && res.status === 'ok') {
      setNewTradeForm({
        ticker: '',
        name: '',
        entry_price: '',
        shares: '1000',
        entry_date: new Date().toISOString().split('T')[0],
        notes: ''
      });
      triggerNotice(`✅ 已新增 ${res.trade_id} 到實盤追蹤清單`);
      loadDashboardData(false);
    }
  };

  const cardStyle = {
    background: 'rgba(15, 23, 42, 0.78)',
    border: '1px solid rgba(148, 163, 184, 0.2)',
    borderRadius: '12px',
    padding: '1rem 1.15rem'
  };

  return (
    <div style={{ color: '#F1F5F9', display: 'flex', flexDirection: 'column', gap: '1rem' }}>
      {/* Layer 1 — Conclusion-First 5-Second Executive Banner */}
      {(() => {
        const hasTriggers = strictBuyTriggers.length > 0;
        const heroMode = hasTriggers ? 'offense' : 'idle';
        const heroPicks = strictBuyTriggers.map((p) => ({
          ticker: p.ticker,
          name: p.name,
          weightPct: Number(p.slot_weight_pct ?? 33.3),
          weightLabel: `Tier ${p.tier || 'A'} · Z ${p.z_score}`,
          entryPrice: p.rod_buy_limit_price ?? p.tomorrow_sniper_price,
          currentPrice: p.close,
          badge: 'Tonight 20:00 ROD+3%',
          badgeTone: 'emerald',
        }));
        return (
          <ActionSummaryBanner
            title="台股恐慌錯殺快打 4.1"
            statusBadge={
              hasTriggers
                ? `🎯 嚴選擊發 ${strictBuyTriggers.length} 檔 · 今晚 20:00 可掛單`
                : `⏸ 暫無嚴選擊發 · 觀察池 ${watchList.length} 檔`
            }
            statusTone={hasTriggers ? 'emerald' : 'slate'}
            kpis={[
              { label: '最新交易日', value: liveData?.market_date || '-' },
              { label: '60MA 廣度', value: `${regime.br_ma60_pct ?? 0}%` },
              { label: '5 日均跌', value: `${regime.mkt_r5_pct > 0 ? '+' : ''}${regime.mkt_r5_pct ?? 0}%` },
              { label: '16–26 淨年化', value: `+${summary.g2_cagr ?? 6.96}%` },
            ]}
            mode={heroMode}
            shieldTitle={
              hasTriggers
                ? `🎯 恐慌錯殺狙擊啟動 — 今晚 20:00 掛買 ${strictBuyTriggers.length} 檔`
                : '⏸ 待機空倉狀態 — 目前 0 檔符合嚴格狙擊條件'
            }
            shieldSummary={
              regime.active_mode_desc ||
              (hasTriggers
                ? '已觸發 Z_MA10 ≤ -1.8 且 IBS ≤ 0.25 之高流動性超跌標的，請依建議金額預掛 ROD 買單。'
                : '尚無同時通過流動性 ≥3 億、60D 動能與超跌雙門檻之標的，保留現金靜待恐慌錯殺。')
            }
            exposurePct={Math.min(100, strictBuyTriggers.reduce((s, x) => s + Number(x.slot_weight_pct || 0), 0))}
            diagnostics={[
              { label: '市場模式', value: regime.is_panic_day ? '⚡ 系統性恐慌啟動' : regime.is_bull_breadth ? '🟢 多頭廣度許可' : '🛑 弱廣度保護', tone: regime.is_panic_day ? 'amber' : regime.is_bull_breadth ? 'emerald' : 'coral' },
              { label: '觀察名單', value: `${watchList.length} 檔待機`, tone: 'slate' },
              { label: '實盤持倉 / 平倉', value: `${activeHoldings.length} 檔 / ${tradeHistory.length} 筆`, tone: 'cyan' },
            ]}
            nextRebalText="每日盤後掃描 · 20:00 元大預約單"
            emptyTitle="目前應買清單：0 檔"
            emptyDesc={`目前無符合全部過濾門檻之嚴選超跌股（下方觀察名單共 ${watchList.length} 檔接近門檻），請保留現金待機。`}
            picksTitle={`今晚 20:00 可掛單標的 (${strictBuyTriggers.length} 檔)`}
            picks={heroPicks}
            onJumpToExecution={() => {
              setActiveSubTab('tracker');
              setTimeout(() => trackerRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 60);
            }}
          />
        );
      })()}

      {/* 1. 精簡操作列（本金試算與即時重算） */}
      <div
        style={{
          background: 'rgba(15, 23, 42, 0.85)',
          border: '1px solid rgba(56, 189, 248, 0.28)',
          borderRadius: '12px',
          padding: '0.8rem 1.15rem',
          display: 'flex',
          flexWrap: 'wrap',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: '0.8rem'
        }}
      >
        <div style={{ fontSize: '0.79rem', color: '#94A3B8', display: 'flex', gap: '0.85rem', flexWrap: 'wrap', alignItems: 'center' }}>
          <span style={{ color: '#E2E8F0', fontWeight: 700 }}>{regime.active_mode_badge || '🛑 空頭弱廣度保護狀態'}</span>
          <span>🗄️ {dbInfo.sync_status_badge || '✅ Gen-2 純上市 0050∪0051 PIT'}</span>
          <span>摩擦基準：<strong style={{ color: '#FCD34D' }}>{summary.avg_real_friction_pct ?? 1.13}%</strong></span>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', flexWrap: 'wrap' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', background: 'rgba(15,23,42,0.7)', padding: '0.35rem 0.65rem', borderRadius: '8px', border: '1px solid rgba(255,255,255,0.12)' }}>
            <span style={{ fontSize: '0.78rem', color: '#94A3B8' }}>實盤本金(TWD):</span>
            <select
              value={totalCapitalTwd}
              onChange={(e) => setTotalCapitalTwd(Number(e.target.value))}
              style={{ background: '#0F172A', color: '#FCD34D', border: '1px solid rgba(255,255,255,0.18)', borderRadius: '6px', padding: '0.22rem 0.45rem', fontSize: '0.82rem', fontWeight: 700 }}
            >
              <option value={1000000}>100 萬</option>
              <option value={3000000}>300 萬</option>
              <option value={5000000}>500 萬 (基準上限)</option>
              <option value={10000000}>1,000 萬</option>
            </select>
          </div>
          <button
            onClick={() => loadDashboardData(true)}
            disabled={loading}
            style={{
              padding: '0.45rem 0.95rem',
              borderRadius: '8px',
              border: 'none',
              background: loading ? '#334155' : 'linear-gradient(135deg, #0284C7, #2563EB)',
              color: '#FFF',
              fontWeight: 700,
              cursor: loading ? 'wait' : 'pointer',
              fontSize: '0.82rem'
            }}
          >
            {loading ? '⏳ 重算實戰微結構...' : '🔄 重算 4.1 雷達與同步'}
          </button>
        </div>
      </div>

      {feedbackMsg && (
        <div style={{ background: 'rgba(16, 185, 129, 0.2)', border: '1px solid #10B981', color: '#6EE7B7', padding: '0.65rem 1rem', borderRadius: '8px', fontSize: '0.86rem', fontWeight: 600 }}>
          {feedbackMsg}
        </div>
      )}

      {/* Layer 2 — 兩大實戰執行分頁 */}
      <div ref={trackerRef} style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', borderBottom: '1px solid rgba(255,255,255,0.1)', paddingBottom: '0.6rem' }}>
        {[
          { id: 'radar', label: `📡 今日 4.1 雷達 (${strictBuyTriggers.length} 買進 / ${watchList.length} 觀察)` },
          { id: 'tracker', label: `💼 實盤持倉領航 (${activeHoldings.length} 持倉 / ${tradeHistory.length} 已平倉)` },
        ].map((t) => (
          <button
            key={t.id}
            onClick={() => setActiveSubTab(t.id)}
            style={{
              padding: '0.5rem 0.95rem',
              borderRadius: '8px',
              border: activeSubTab === t.id ? '1px solid #38BDF8' : '1px solid rgba(255,255,255,0.12)',
              background: activeSubTab === t.id ? 'rgba(56, 189, 248, 0.2)' : 'rgba(15, 23, 42, 0.6)',
              color: activeSubTab === t.id ? '#38BDF8' : '#CBD5E1',
              fontWeight: 700,
              cursor: 'pointer',
              fontSize: '0.84rem'
            }}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* ================= TAB 1: 今日訊號與雷達 ================= */}
      {activeSubTab === 'radar' && (
        <div style={cardStyle}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.85rem', flexWrap: 'wrap', gap: '0.6rem' }}>
            <div style={{ display: 'flex', gap: '0.45rem', flexWrap: 'wrap' }}>
              {[
                { id: 'strict_buy', label: `🎯 今晚 20:00 可掛買 (${strictBuyTriggers.length})` },
                { id: 'watchlist', label: `👀 接近觸發觀察名單 (${watchList.length})` },
                { id: 'all', label: `🌐 ≥3億高流動 PIT 全排行 (${allScanned.length})` }
              ].map((f) => (
                <button
                  key={f.id}
                  onClick={() => setRadarFilter(f.id)}
                  style={{
                    padding: '0.35rem 0.75rem',
                    borderRadius: '6px',
                    border: '1px solid rgba(255,255,255,0.15)',
                    background: radarFilter === f.id ? '#0284C7' : 'rgba(15,23,42,0.8)',
                    color: '#FFF',
                    fontSize: '0.8rem',
                    fontWeight: 600,
                    cursor: 'pointer'
                  }}
                >
                  {f.label}
                </button>
              ))}
            </div>
            <div style={{ fontSize: '0.78rem', color: '#94A3B8' }}>
              鐵律：日均量 ≥ 3.0億 ｜ Z_MA10 ≤ -1.8 ｜ IBS ≤ 0.25 ｜ 站上 20MA 或滿 20 日出場
            </div>
          </div>

          {radarFilter === 'strict_buy' && strictBuyTriggers.length === 0 && (
            <div style={{ background: 'rgba(245, 158, 11, 0.12)', border: '1px solid rgba(245, 158, 11, 0.35)', borderRadius: '8px', padding: '0.75rem 1rem', marginBottom: '0.85rem', fontSize: '0.84rem', color: '#FDE68A' }}>
              今日 ({liveData?.market_date}) 無完全通過 V4.1 全部閘門之買進標的（維持 100% 台幣現金），以下為日均量 ≥ 3 億且最接近觸發之 PIT 觀察名單：
            </div>
          )}

          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.8rem' }}>
              <thead>
                <tr style={{ borderBottom: '1px solid rgba(255,255,255,0.14)', color: '#94A3B8', textAlign: 'left' }}>
                  <th style={{ padding: '0.5rem 0.4rem' }}>標的 (0050∪0051 / 均量)</th>
                  <th style={{ padding: '0.5rem 0.4rem' }}>收盤 / 20MA目標</th>
                  <th style={{ padding: '0.5rem 0.4rem' }}>20:00 ROD+3%</th>
                  <th style={{ padding: '0.5rem 0.4rem' }}>Z_MA10 / IBS</th>
                  <th style={{ padding: '0.5rem 0.4rem' }}>60日動能</th>
                  <th style={{ padding: '0.5rem 0.4rem' }}>倉位 / 1張成本</th>
                  <th style={{ padding: '0.5rem 0.4rem' }}>狀態評估</th>
                  <th style={{ padding: '0.5rem 0.4rem' }}>元大下單 & 紀錄</th>
                </tr>
              </thead>
              <tbody>
                {radarDisplayItems.slice(0, 60).map((item) => {
                  const rowIn = radarRowInputs[item.ticker] || {};
                  const defSh = calcSuggestedShares(item);
                  return (
                    <tr key={item.ticker} style={{ borderBottom: '1px solid rgba(255,255,255,0.06)' }}>
                      <td style={{ padding: '0.5rem 0.4rem' }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
                          <strong style={{ color: '#F8FAFC' }}>{item.ticker}</strong>
                          <span style={{ color: '#CBD5E1' }}>{item.name}</span>
                          <StockChartButton ticker={item.ticker} name={item.name} market="TW" />
                        </div>
                        <div style={{ fontSize: '0.72rem', color: '#64748B' }}>20日均額 {item.adv20_yi} 億</div>
                      </td>
                      <td style={{ padding: '0.5rem 0.4rem', fontFamily: 'monospace' }}>
                        <div style={{ color: '#F8FAFC', fontWeight: 700 }}>NT${item.close}</div>
                        <div style={{ fontSize: '0.72rem', color: '#34D399' }}>20MA: NT${item.ma20}</div>
                      </td>
                      <td style={{ padding: '0.5rem 0.4rem', fontFamily: 'monospace', color: '#FCD34D', fontWeight: 700 }}>
                        NT${item.rod_buy_limit_price || item.close}
                      </td>
                      <td style={{ padding: '0.5rem 0.4rem', fontFamily: 'monospace' }}>
                        <div style={{ fontWeight: 700, color: item.z_score <= -1.8 ? '#34D399' : '#FBBF24' }}>Z: {item.z_score}</div>
                        <div style={{ fontSize: '0.72rem', color: item.ibs <= 0.25 ? '#34D399' : '#94A3B8' }}>IBS: {item.ibs}</div>
                      </td>
                      <td style={{ padding: '0.5rem 0.4rem', fontFamily: 'monospace', color: item.ret60_pct >= 15 ? '#34D399' : item.ret60_pct < 0 ? '#F87171' : '#E2E8F0' }}>
                        {item.ret60_pct > 0 ? `+${item.ret60_pct}%` : `${item.ret60_pct}%`}
                      </td>
                      <td style={{ padding: '0.5rem 0.4rem', fontFamily: 'monospace' }}>
                        <div style={{ color: '#38BDF8', fontWeight: 700 }}>倉位 {item.slot_weight_pct}%</div>
                        <div style={{ fontSize: '0.71rem', color: item.needs_odd_lot ? '#FBBF24' : '#94A3B8' }}>
                          1張 {item.one_lot_wan}萬 {item.needs_odd_lot ? '⚠️零股' : ''}
                        </div>
                      </td>
                      <td style={{ padding: '0.5rem 0.4rem', maxWidth: '250px' }}>
                        <span style={{ display: 'inline-block', padding: '0.18rem 0.45rem', borderRadius: '6px', background: `${item.action_color}22`, border: `1px solid ${item.action_color}66`, color: item.action_color, fontWeight: 700, fontSize: '0.74rem' }}>
                          {item.action_badge}
                        </span>
                      </td>
                      <td style={{ padding: '0.5rem 0.4rem' }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '0.3rem', flexWrap: 'wrap' }}>
                          <input
                            type="number"
                            step="any"
                            placeholder={String(item.rod_buy_limit_price || item.close)}
                            value={rowIn.price ?? ''}
                            onChange={(e) => setRadarRowInputs((p) => ({ ...p, [item.ticker]: { ...p[item.ticker], price: e.target.value } }))}
                            style={{ width: '66px', padding: '0.22rem 0.35rem', borderRadius: '4px', border: '1px solid rgba(255,255,255,0.2)', background: '#0B1120', color: '#FFF', fontSize: '0.74rem' }}
                          />
                          <input
                            type="number"
                            placeholder={String(defSh)}
                            value={rowIn.shares ?? ''}
                            onChange={(e) => setRadarRowInputs((p) => ({ ...p, [item.ticker]: { ...p[item.ticker], shares: e.target.value } }))}
                            style={{ width: '66px', padding: '0.22rem 0.35rem', borderRadius: '4px', border: '1px solid rgba(255,255,255,0.2)', background: '#0B1120', color: '#FFF', fontSize: '0.74rem' }}
                          />
                          <button
                            onClick={() => handleInlineBuy(item)}
                            style={{ padding: '0.25rem 0.5rem', borderRadius: '5px', border: 'none', background: item.is_trigger ? '#10B981' : '#334155', color: '#FFF', fontSize: '0.73rem', fontWeight: 700, cursor: 'pointer' }}
                          >
                            買入
                          </button>
                          <button
                            onClick={() => handleCopyBuyOrder(item)}
                            title="複製元大20:00預約買單"
                            style={{ padding: '0.25rem 0.45rem', borderRadius: '5px', border: '1px solid rgba(56,189,248,0.4)', background: 'transparent', color: '#38BDF8', fontSize: '0.73rem', cursor: 'pointer' }}
                          >
                            📋
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* ================= TAB 2: 實盤持倉領航與進出紀錄 ================= */}
      {activeSubTab === 'tracker' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
          <form onSubmit={handleAddManualTrade} style={{ ...cardStyle, display: 'flex', flexWrap: 'wrap', gap: '0.6rem', alignItems: 'flex-end' }}>
            <div>
              <div style={{ fontSize: '0.72rem', color: '#94A3B8', marginBottom: '2px' }}>台股代號</div>
              <input
                type="text"
                placeholder="如 2330"
                value={newTradeForm.ticker}
                onChange={(e) => setNewTradeForm((p) => ({ ...p, ticker: e.target.value }))}
                style={{ width: '95px', padding: '0.35rem 0.5rem', borderRadius: '6px', background: '#0B1120', border: '1px solid rgba(255,255,255,0.2)', color: '#FFF', fontSize: '0.8rem' }}
              />
            </div>
            <div>
              <div style={{ fontSize: '0.72rem', color: '#94A3B8', marginBottom: '2px' }}>名稱</div>
              <input
                type="text"
                placeholder="台積電"
                value={newTradeForm.name}
                onChange={(e) => setNewTradeForm((p) => ({ ...p, name: e.target.value }))}
                style={{ width: '100px', padding: '0.35rem 0.5rem', borderRadius: '6px', background: '#0B1120', border: '1px solid rgba(255,255,255,0.2)', color: '#FFF', fontSize: '0.8rem' }}
              />
            </div>
            <div>
              <div style={{ fontSize: '0.72rem', color: '#94A3B8', marginBottom: '2px' }}>實際開盤成交價</div>
              <input
                type="number"
                step="any"
                placeholder="如 1050"
                value={newTradeForm.entry_price}
                onChange={(e) => setNewTradeForm((p) => ({ ...p, entry_price: e.target.value }))}
                style={{ width: '110px', padding: '0.35rem 0.5rem', borderRadius: '6px', background: '#0B1120', border: '1px solid rgba(255,255,255,0.2)', color: '#FFF', fontSize: '0.8rem' }}
              />
            </div>
            <div>
              <div style={{ fontSize: '0.72rem', color: '#94A3B8', marginBottom: '2px' }}>股數</div>
              <input
                type="number"
                value={newTradeForm.shares}
                onChange={(e) => setNewTradeForm((p) => ({ ...p, shares: e.target.value }))}
                style={{ width: '85px', padding: '0.35rem 0.5rem', borderRadius: '6px', background: '#0B1120', border: '1px solid rgba(255,255,255,0.2)', color: '#FFF', fontSize: '0.8rem' }}
              />
            </div>
            <div>
              <div style={{ fontSize: '0.72rem', color: '#94A3B8', marginBottom: '2px' }}>買進日期</div>
              <input
                type="date"
                value={newTradeForm.entry_date}
                onChange={(e) => setNewTradeForm((p) => ({ ...p, entry_date: e.target.value }))}
                style={{ padding: '0.32rem 0.5rem', borderRadius: '6px', background: '#0B1120', border: '1px solid rgba(255,255,255,0.2)', color: '#FFF', fontSize: '0.8rem' }}
              />
            </div>
            <div style={{ flex: '1 1 180px' }}>
              <div style={{ fontSize: '0.72rem', color: '#94A3B8', marginBottom: '2px' }}>備註</div>
              <input
                type="text"
                placeholder="進場備註"
                value={newTradeForm.notes}
                onChange={(e) => setNewTradeForm((p) => ({ ...p, notes: e.target.value }))}
                style={{ width: '100%', padding: '0.35rem 0.5rem', borderRadius: '6px', background: '#0B1120', border: '1px solid rgba(255,255,255,0.2)', color: '#FFF', fontSize: '0.8rem' }}
              />
            </div>
            <button
              type="submit"
              style={{ padding: '0.42rem 0.9rem', borderRadius: '6px', border: 'none', background: '#10B981', color: '#FFF', fontWeight: 700, cursor: 'pointer', fontSize: '0.82rem' }}
            >
              ➕ 新增實盤追蹤
            </button>
          </form>

          <div style={cardStyle}>
            <h3 style={{ margin: '0 0 0.75rem', fontSize: '1rem', color: '#38BDF8' }}>
              🚀 實盤進行中持倉（20MA 月線停利 / 最長 20 交易日風控）
            </h3>
            {activeHoldings.length === 0 ? (
              <div style={{ color: '#94A3B8', fontSize: '0.84rem', padding: '0.5rem 0' }}>目前尚無進行中實盤快打持倉，請於雷達分頁點選「買入」或上方手動新增。</div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
                {activeHoldings.map((pos) => {
                  const isTw = pos.currency === 'TWD' || (pos.ticker || '').endsWith('.TW');
                  const cSign = isTw ? 'NT$' : '$';
                  const rowIn = exitRowInputs[pos.id] || {};
                  return (
                    <div key={pos.id} style={{ background: 'rgba(30, 41, 59, 0.6)', border: `1px solid ${pos.sell_badge_color || '#38BDF8'}55`, borderRadius: '10px', padding: '0.85rem 1rem' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: '0.5rem', alignItems: 'center' }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
                          <strong style={{ fontSize: '1.05rem', color: '#FFF' }}>{pos.ticker}</strong>
                          <span style={{ color: '#CBD5E1' }}>{pos.name}</span>
                          <StockChartButton ticker={pos.ticker} name={pos.name} market={isTw ? 'TW' : 'US'} />
                          <span style={{ padding: '0.15rem 0.5rem', borderRadius: '6px', background: `${pos.sell_badge_color}22`, color: pos.sell_badge_color, fontWeight: 700, fontSize: '0.76rem' }}>
                            {pos.sell_badge}
                          </span>
                        </div>
                        <div style={{ fontFamily: 'monospace', fontWeight: 800, fontSize: '1rem', color: (pos.unrealized_pnl_pct || 0) >= 0 ? '#34D399' : '#F87171' }}>
                          {pos.unrealized_pnl_pct > 0 ? `+${pos.unrealized_pnl_pct}%` : `${pos.unrealized_pnl_pct}%`} ({cSign}{Math.round(pos.unrealized_pnl_amount || 0).toLocaleString()})
                        </div>
                      </div>
                      <div style={{ marginTop: '0.45rem', fontSize: '0.8rem', color: '#CBD5E1', display: 'flex', gap: '1.2rem', flexWrap: 'wrap' }}>
                        <span>進場日：{pos.entry_date} @ <strong>{cSign}{pos.entry_price}</strong> ({pos.shares}股)</span>
                        <span>現價：<strong>{cSign}{pos.current_price}</strong></span>
                        <span>20MA 月線目標：<strong style={{ color: '#34D399' }}>{cSign}{pos.target_ma20 || pos.target_ma10}</strong></span>
                        <span>持倉天數：<strong>第 {pos.days_held} / {pos.max_holding_days || 20} 交易日</strong></span>
                      </div>
                      <div style={{ marginTop: '0.4rem', fontSize: '0.78rem', color: '#94A3B8' }}>{pos.sell_instruction}</div>
                      <div style={{ marginTop: '0.6rem', display: 'flex', gap: '0.5rem', alignItems: 'center', flexWrap: 'wrap' }}>
                        <input
                          type="number"
                          step="any"
                          placeholder={`賣價 (現${pos.current_price})`}
                          value={rowIn.price ?? ''}
                          onChange={(e) => setExitRowInputs((p) => ({ ...p, [pos.id]: { ...p[pos.id], price: e.target.value } }))}
                          style={{ width: '115px', padding: '0.3rem 0.45rem', borderRadius: '6px', background: '#0B1120', border: '1px solid rgba(255,255,255,0.2)', color: '#FFF', fontSize: '0.78rem' }}
                        />
                        <button
                          onClick={() => handleClosePosition(pos)}
                          style={{ padding: '0.35rem 0.8rem', borderRadius: '6px', border: 'none', background: '#059669', color: '#FFF', fontWeight: 700, cursor: 'pointer', fontSize: '0.78rem' }}
                        >
                          ✅ 紀錄平倉
                        </button>
                        <button
                          onClick={() => handleCopySellOrder(pos)}
                          style={{ padding: '0.35rem 0.75rem', borderRadius: '6px', border: '1px solid rgba(56,189,248,0.45)', background: 'transparent', color: '#38BDF8', fontWeight: 600, cursor: 'pointer', fontSize: '0.78rem' }}
                        >
                          📋 複製 20:00 ROD 賣單
                        </button>
                        <button
                          onClick={() => handleDeleteTrade(pos.id)}
                          style={{ padding: '0.35rem 0.7rem', borderRadius: '6px', border: '1px solid rgba(239,68,68,0.45)', background: 'transparent', color: '#F87171', cursor: 'pointer', fontSize: '0.78rem' }}
                        >
                          🗑️ 刪除
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          <div style={cardStyle}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.75rem', flexWrap: 'wrap', gap: '0.5rem' }}>
              <h3 style={{ margin: 0, fontSize: '1rem', color: '#A78BFA' }}>
                📜 實盤已平倉戰績（{userPerf.total_closed_trades} 筆｜勝率 {userPerf.win_rate}%｜台幣損益 NT${Math.round(userPerf.total_pnl_twd || 0).toLocaleString()}）
              </h3>
              <div style={{ display: 'flex', gap: '0.4rem' }}>
                <input
                  type="text"
                  placeholder="搜尋代號/日期..."
                  value={tradeSearch}
                  onChange={(e) => setTradeSearch(e.target.value)}
                  style={{ padding: '0.3rem 0.55rem', borderRadius: '6px', background: '#0B1120', border: '1px solid rgba(255,255,255,0.2)', color: '#FFF', fontSize: '0.78rem' }}
                />
                {['all', 'win', 'loss'].map((f) => (
                  <button
                    key={f}
                    onClick={() => setTradeFilter(f)}
                    style={{ padding: '0.28rem 0.6rem', borderRadius: '6px', border: '1px solid rgba(255,255,255,0.15)', background: tradeFilter === f ? '#6366F1' : 'transparent', color: '#FFF', fontSize: '0.76rem', cursor: 'pointer' }}
                  >
                    {f === 'all' ? '全部' : f === 'win' ? '獲利' : '虧損'}
                  </button>
                ))}
              </div>
            </div>
            {filteredHistoryTrades.length === 0 ? (
              <div style={{ color: '#94A3B8', fontSize: '0.83rem' }}>尚無已平倉紀錄。</div>
            ) : (
              <div style={{ overflowX: 'auto' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.8rem' }}>
                  <thead>
                    <tr style={{ borderBottom: '1px solid rgba(255,255,255,0.14)', color: '#94A3B8', textAlign: 'left' }}>
                      <th style={{ padding: '0.45rem' }}>標的</th>
                      <th style={{ padding: '0.45rem' }}>進場</th>
                      <th style={{ padding: '0.45rem' }}>出場</th>
                      <th style={{ padding: '0.45rem' }}>報酬率</th>
                      <th style={{ padding: '0.45rem' }}>天數</th>
                      <th style={{ padding: '0.45rem' }}>出場理由</th>
                      <th style={{ padding: '0.45rem' }}>操作</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredHistoryTrades.map((t) => (
                      <tr key={t.id} style={{ borderBottom: '1px solid rgba(255,255,255,0.06)' }}>
                        <td style={{ padding: '0.45rem' }}><strong>{t.ticker}</strong> {t.name}</td>
                        <td style={{ padding: '0.45rem' }}>{t.entry_date} @ {t.entry_price}</td>
                        <td style={{ padding: '0.45rem' }}>{t.exit_date} @ {t.exit_price}</td>
                        <td style={{ padding: '0.45rem', fontWeight: 700, color: (t.pnl_pct || 0) >= 0 ? '#34D399' : '#F87171' }}>{t.pnl_pct > 0 ? `+${t.pnl_pct}%` : `${t.pnl_pct}%`}</td>
                        <td style={{ padding: '0.45rem' }}>{t.holding_days} 天</td>
                        <td style={{ padding: '0.45rem', color: '#CBD5E1' }}>{t.exit_reason}</td>
                        <td style={{ padding: '0.45rem' }}>
                          <button onClick={() => handleDeleteTrade(t.id)} style={{ background: 'transparent', border: 'none', color: '#F87171', cursor: 'pointer' }}>🗑️</button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {/* ===== Layer 3: 深度研究、元大 SOP 與 22 年實戰回測（預設收合） ===== */}
      <CollapsibleResearchDrawer
        title="深度研究、20:00 元大實戰 SOP 與 22 年歷史回測"
        subtitle="包含 22 年實戰 KPI、元大投資先生下單流程、與全球泰坦現金協同實證、388 筆回測帳本及微結構審計"
        badges={[`G2 +${summary.g2_cagr ?? 6.96}%`, `${summary.total_trades ?? 388} 筆實證`, '20:00 零盯盤 SOP']}
        defaultOpen={false}
      >
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(175px, 1fr))', gap: '0.75rem' }}>
          {[
            { label: '近十年 G2 實得年化 (16–26)', val: `+${summary.g2_cagr ?? 6.96}%`, sub: `元大2.8折 +${summary.yuanta_28_g2_cagr ?? 8.56}%｜23-26連4年大賺`, color: '#34D399' },
            { label: '22年全實戰淨年化 (含1.13%費滑)', val: `+${summary.cagr ?? 6.42}%`, sub: `元大2.8折 +${summary.yuanta_28_cagr ?? 7.99}%｜G1 +${summary.g1_cagr ?? 5.87}%`, color: '#38BDF8' },
            { label: '月度 MDD / 勝年比例', val: `${summary.mdd ?? -20.95}%`, sub: `勝年 ${summary.win_years ?? 16}/${summary.total_years ?? 22} 年｜Sharpe ${summary.sharpe ?? 0.51}`, color: '#FBBF24' },
            { label: 'PIT 樣本數 / 個股勝率', val: `${summary.total_trades ?? 388} 筆｜${summary.win_rate ?? 68.0}%`, sub: `扣費後均賺 +${summary.avg_return_pct ?? 1.29}%｜PF ${summary.profit_factor ?? 1.43}`, color: '#A78BFA' },
            { label: '均倉天數 / 現金待命', val: `${summary.avg_holding_days ?? 9.5} 天`, sub: `平均閒置台幣現金 ${summary.avg_idle_cash_pct ?? 75.7}%`, color: '#F472B6' },
            { label: '元大實戰摩擦計提紀錄', val: `${summary.avg_real_friction_pct ?? 1.13}% / 筆`, sub: `零股 ${summary.odd_lot_trades ?? 12}筆｜停牌順延 ${summary.lock_delays ?? 24}日`, color: '#2DD4BF' }
          ].map((k, idx) => (
            <div key={idx} style={cardStyle}>
              <div style={{ fontSize: '0.74rem', color: '#94A3B8' }}>{k.label}</div>
              <div style={{ fontSize: '1.16rem', fontWeight: 800, color: k.color, marginTop: '0.25rem' }}>{k.val}</div>
              <div style={{ fontSize: '0.71rem', color: '#CBD5E1', marginTop: '0.2rem' }}>{k.sub}</div>
            </div>
          ))}
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: '0.85rem' }}>
          <div style={{ ...cardStyle, borderColor: 'rgba(251, 191, 36, 0.4)' }}>
            <div style={{ fontWeight: 800, fontSize: '0.94rem', color: '#FCD34D', marginBottom: '0.35rem' }}>
              📱 元大投資先生 20:00 零盯盤標準實戰 SOP
            </div>
            <ul style={{ margin: 0, paddingLeft: '1.1rem', fontSize: '0.78rem', color: '#E2E8F0', lineHeight: 1.58 }}>
              <li><strong>買進</strong>：訊號日晚間 20:00 預掛 <strong>ROD 限價買單 = 昨收×1.03</strong>（設開盤跌逾 -6% 不觸發條件單），將於 09:00 集合競價單一價成交。</li>
              <li><strong>賣出</strong>：收盤站上 <strong>20MA</strong> 或滿 <strong>20 交易日</strong>，當晚掛 <strong>昨收×0.95</strong> 預約賣單於明日 09:00 單一價全數出清。</li>
              <li><strong>千金股注意</strong>：若「單張價格 &gt; 槽位預算(166萬)」，請於 <strong>09:10 盤中零股</strong>下單（回測已預扣 15bps 價差）。</li>
            </ul>
          </div>

          <div style={{ ...cardStyle, borderColor: 'rgba(45, 212, 191, 0.35)' }}>
            <div style={{ fontWeight: 800, fontSize: '0.94rem', color: '#2DD4BF', marginBottom: '0.35rem' }}>
              🔗 50/50 泰坦 R26 + V18_SV90 台幣現金協同
            </div>
            <p style={{ margin: '0 0 0.5rem', fontSize: '0.78rem', color: '#CBD5E1', lineHeight: 1.5 }}>
              {liveReserve.note || '泰坦與 V18_SV90 防守期間釋出之台幣現金可直接與 4.1 實戰版共用，免除複委託與美元換匯損耗。'}
            </p>
            <div style={{ display: 'flex', gap: '0.85rem', fontSize: '0.77rem', flexWrap: 'wrap', color: '#E2E8F0' }}>
              <span>👑 泰坦現金：<strong style={{ color: '#FCD34D' }}>{liveReserve.titan_cash_pct ?? 100}%</strong></span>
              <span>🛡️ V18現金：<strong style={{ color: '#38BDF8' }}>{liveReserve.v18_cash_pct ?? 75}%</strong></span>
              <span>💼 槓鈴閒置：<strong style={{ color: '#34D399' }}>{liveReserve.barbell_idle_cash_pct ?? 87.5}%</strong></span>
            </div>
          </div>
        </div>

        <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
          {[
            { id: 'history', label: `📊 22年實戰淨值與 ${allBacktestTrades.length} 筆全帳本` },
            { id: 'audit', label: '⚖️ 4.0 vs 4.1 微結構辯駁 & 高原實證' }
          ].map((rt) => (
            <button
              key={rt.id}
              type="button"
              onClick={() => setResearchSubTab(rt.id)}
              style={{
                padding: '0.45rem 0.9rem',
                borderRadius: '7px',
                border: researchSubTab === rt.id ? '1px solid #38BDF8' : '1px solid rgba(255,255,255,0.14)',
                background: researchSubTab === rt.id ? 'rgba(56, 189, 248, 0.2)' : 'rgba(15, 23, 42, 0.7)',
                color: researchSubTab === rt.id ? '#38BDF8' : '#CBD5E1',
                fontWeight: 700,
                cursor: 'pointer',
                fontSize: '0.82rem'
              }}
            >
              {rt.label}
            </button>
          ))}
        </div>

      {/* ================= TAB 3: 22年實戰淨值與 388 筆全帳本 ================= */}
      {researchSubTab === 'history' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
          <div style={cardStyle}>
            <h3 style={{ margin: '0 0 0.75rem', fontSize: '1rem', color: '#38BDF8' }}>
              📅 2005–2026 V4.1 元大實戰逐年績效（已實扣平均 {summary.avg_real_friction_pct ?? 1.13}% 全微結構摩擦）
            </h3>
            <div style={{ overflowX: 'auto' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.8rem' }}>
                <thead>
                  <tr style={{ borderBottom: '1px solid rgba(255,255,255,0.14)', color: '#94A3B8', textAlign: 'right' }}>
                    <th style={{ padding: '0.45rem', textAlign: 'left' }}>年份</th>
                    <th style={{ padding: '0.45rem' }}>年度實得報酬</th>
                    <th style={{ padding: '0.45rem' }}>進場筆數</th>
                    <th style={{ padding: '0.45rem' }}>年度勝率</th>
                    <th style={{ padding: '0.45rem' }}>單筆均賺</th>
                    <th style={{ padding: '0.45rem' }}>平均閒置現金</th>
                  </tr>
                </thead>
                <tbody>
                  {backtestYearly.map((yr) => (
                    <tr key={yr.year} style={{ borderBottom: '1px solid rgba(255,255,255,0.06)', textAlign: 'right' }}>
                      <td style={{ padding: '0.42rem 0.45rem', textAlign: 'left', fontWeight: 700, color: '#F8FAFC' }}>{yr.year}</td>
                      <td style={{ padding: '0.42rem 0.45rem', fontFamily: 'monospace', fontWeight: 800, color: yr.return_pct >= 0 ? '#34D399' : '#F87171' }}>
                        {yr.return_pct > 0 ? `+${yr.return_pct}%` : `${yr.return_pct}%`}
                      </td>
                      <td style={{ padding: '0.42rem 0.45rem', fontFamily: 'monospace' }}>{yr.trades_count}</td>
                      <td style={{ padding: '0.42rem 0.45rem', fontFamily: 'monospace', color: '#38BDF8' }}>{yr.win_rate_pct}%</td>
                      <td style={{ padding: '0.42rem 0.45rem', fontFamily: 'monospace', color: yr.avg_pnl_pct >= 0 ? '#34D399' : '#F87171' }}>
                        {yr.avg_pnl_pct > 0 ? `+${yr.avg_pnl_pct}%` : `${yr.avg_pnl_pct}%`}
                      </td>
                      <td style={{ padding: '0.42rem 0.45rem', fontFamily: 'monospace', color: '#CBD5E1' }}>{yr.avg_idle_pct}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div style={cardStyle}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.75rem', flexWrap: 'wrap', gap: '0.6rem' }}>
              <h3 style={{ margin: 0, fontSize: '1rem', color: '#FCD34D' }}>
                🧾 V4.1 實戰全帳本（共 {allBacktestTrades.length} 筆｜逐筆內建真實 Tick＋競價衝擊＋ROD 模擬）
              </h3>
              <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap', alignItems: 'center' }}>
                <input
                  type="text"
                  placeholder="搜尋代號/名稱/年份..."
                  value={backtestTradeSearch}
                  onChange={(e) => { setBacktestTradeSearch(e.target.value); setBacktestPage(1); }}
                  style={{ padding: '0.32rem 0.55rem', borderRadius: '6px', background: '#0B1120', border: '1px solid rgba(255,255,255,0.2)', color: '#FFF', fontSize: '0.78rem' }}
                />
                {[
                  { id: 'all', label: '全部' },
                  { id: 'win', label: '獲利' },
                  { id: 'loss', label: '虧損' },
                  { id: 'panic', label: '⚡系統恐慌' },
                  { id: 'leader', label: '🔥龍頭洗盤' }
                ].map((f) => (
                  <button
                    key={f.id}
                    onClick={() => { setBacktestTradeFilter(f.id); setBacktestPage(1); }}
                    style={{ padding: '0.3rem 0.6rem', borderRadius: '6px', border: '1px solid rgba(255,255,255,0.15)', background: backtestTradeFilter === f.id ? '#0284C7' : 'transparent', color: '#FFF', fontSize: '0.76rem', cursor: 'pointer' }}
                  >
                    {f.label}
                  </button>
                ))}
                <button
                  onClick={handleExportBacktestCsv}
                  style={{ padding: '0.32rem 0.65rem', borderRadius: '6px', border: 'none', background: '#10B981', color: '#FFF', fontWeight: 700, fontSize: '0.76rem', cursor: 'pointer' }}
                >
                  ⬇️ 匯出 CSV
                </button>
              </div>
            </div>

            <div style={{ overflowX: 'auto' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.79rem' }}>
                <thead>
                  <tr style={{ borderBottom: '1px solid rgba(255,255,255,0.14)', color: '#94A3B8', textAlign: 'left' }}>
                    <th style={{ padding: '0.45rem' }}>標的 (PIT)</th>
                    <th style={{ padding: '0.45rem' }}>模式</th>
                    <th style={{ padding: '0.45rem' }}>買進開盤</th>
                    <th style={{ padding: '0.45rem' }}>賣出開盤</th>
                    <th style={{ padding: '0.45rem' }}>實得淨報酬</th>
                    <th style={{ padding: '0.45rem' }}>實扣摩擦</th>
                    <th style={{ padding: '0.45rem' }}>天數 / 倉位</th>
                    <th style={{ padding: '0.45rem' }}>出場原因</th>
                  </tr>
                </thead>
                <tbody>
                  {displayedBacktestTrades.map((t, i) => (
                    <tr key={`${t.ticker}-${t.entry_date}-${i}`} style={{ borderBottom: '1px solid rgba(255,255,255,0.06)' }}>
                      <td style={{ padding: '0.45rem' }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '0.3rem' }}>
                          <strong>{t.ticker}</strong>
                          <span style={{ color: '#CBD5E1' }}>{t.name}</span>
                          <StockChartButton ticker={t.ticker} name={t.name} market="TW" />
                          {t.is_odd_lot && <span style={{ fontSize: '0.68rem', padding: '0.05rem 0.3rem', borderRadius: '4px', background: 'rgba(245,158,11,0.2)', color: '#FBBF24' }}>零股</span>}
                        </div>
                        <div style={{ fontSize: '0.7rem', color: '#64748B' }}>訊號 {t.signal_date}｜Z={t.z_score} IBS={t.ibs}</div>
                      </td>
                      <td style={{ padding: '0.45rem', color: t.context_mode?.includes('恐慌') ? '#FBBF24' : '#38BDF8', fontWeight: 600 }}>{t.context_mode}</td>
                      <td style={{ padding: '0.45rem', fontFamily: 'monospace' }}>{t.entry_date} @ {t.entry_price}</td>
                      <td style={{ padding: '0.45rem', fontFamily: 'monospace' }}>{t.exit_date} @ {t.exit_price}</td>
                      <td style={{ padding: '0.45rem', fontFamily: 'monospace', fontWeight: 800, color: t.pnl_pct >= 0 ? '#34D399' : '#F87171' }}>
                        {t.pnl_pct > 0 ? `+${t.pnl_pct}%` : `${t.pnl_pct}%`}
                      </td>
                      <td style={{ padding: '0.45rem', fontFamily: 'monospace', color: '#94A3B8' }}>-{t.tot_fric_pct ?? 1.13}%</td>
                      <td style={{ padding: '0.45rem', fontFamily: 'monospace' }}>{t.holding_days}日 / {t.slot_weight_pct}%</td>
                      <td style={{ padding: '0.45rem', color: '#CBD5E1' }}>{t.exit_reason}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: '0.8rem', fontSize: '0.8rem' }}>
              <span style={{ color: '#94A3B8' }}>篩選共 {filteredBacktestTrades.length} 筆｜第 {backtestPage} / {totalBacktestPages} 頁</span>
              <div style={{ display: 'flex', gap: '0.4rem' }}>
                <button
                  disabled={backtestPage <= 1}
                  onClick={() => setBacktestPage((p) => Math.max(1, p - 1))}
                  style={{ padding: '0.28rem 0.7rem', borderRadius: '5px', border: '1px solid rgba(255,255,255,0.18)', background: '#1E293B', color: backtestPage <= 1 ? '#475569' : '#FFF', cursor: backtestPage <= 1 ? 'not-allowed' : 'pointer' }}
                >
                  ◀ 上一頁
                </button>
                <button
                  disabled={backtestPage >= totalBacktestPages}
                  onClick={() => setBacktestPage((p) => Math.min(totalBacktestPages, p + 1))}
                  style={{ padding: '0.28rem 0.7rem', borderRadius: '5px', border: '1px solid rgba(255,255,255,0.18)', background: '#1E293B', color: backtestPage >= totalBacktestPages ? '#475569' : '#FFF', cursor: backtestPage >= totalBacktestPages ? 'not-allowed' : 'pointer' }}
                >
                  下一頁 ▶
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* ================= TAB 4: 4.0 vs 4.1 微結構辯駁 & 高原實證 ================= */}
      {researchSubTab === 'audit' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
          <div style={cardStyle}>
            <h3 style={{ margin: '0 0 0.75rem', fontSize: '1rem', color: '#34D399' }}>
              ⚖️ 自我反方辯駁後的演化：為什麼從 4.0 (5MA) 升級為 4.1 (≥3億・20MA)？
            </h3>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: '0.85rem' }}>
              <div style={{ background: 'rgba(127, 29, 29, 0.2)', border: '1px solid rgba(239, 68, 68, 0.4)', borderRadius: '10px', padding: '0.85rem' }}>
                <div style={{ fontWeight: 800, color: '#FCA5A5', marginBottom: '0.45rem' }}>
                  ❌ 舊 3.0 過擬合 ＆ 舊 4.0 紙上短線脆弱問題
                </div>
                <p style={{ margin: '0 0 0.4rem', fontSize: '0.8rem', color: '#FECACA', lineHeight: 1.55 }}>
                  {audit?.dof_comparison?.old_v4_paper_flaw}
                </p>
                <div style={{ fontSize: '0.77rem', color: '#FCA5A5' }}>
                  • 舊版 3.0 更只有 {audit?.dof_comparison?.old_v3_trades ?? 35} 筆樣本搭配 {audit?.dof_comparison?.old_v3_dof ?? 25} 個門檻與日內限價偷看。
                </div>
              </div>
              <div style={{ background: 'rgba(6, 78, 59, 0.24)', border: '1px solid rgba(16, 185, 129, 0.45)', borderRadius: '10px', padding: '0.85rem' }}>
                <div style={{ fontWeight: 800, color: '#6EE7B7', marginBottom: '0.45rem' }}>
                  ✅ V4.1 元大實戰耐滑價版（{audit?.dof_comparison?.new_v41_dof ?? 6} 參數・{audit?.dof_comparison?.new_v41_trades ?? 388} 筆全實戰摩擦驗證）
                </div>
                <ul style={{ margin: 0, paddingLeft: '1.1rem', fontSize: '0.8rem', color: '#D1FAE5', lineHeight: 1.6 }}>
                  {(audit?.dof_comparison?.new_v41_guarantees || []).map((g, i) => <li key={i}>{g}</li>)}
                </ul>
              </div>
            </div>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(340px, 1fr))', gap: '0.85rem' }}>
            <div style={cardStyle}>
              <h3 style={{ margin: '0 0 0.7rem', fontSize: '0.96rem', color: '#FBBF24' }}>
                💸 元大五級微結構酷刑壓力測試 (500萬實盤・含離散Tick＋競價衝擊＋ROD＋零股)
              </h3>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.78rem' }}>
                <thead>
                  <tr style={{ borderBottom: '1px solid rgba(255,255,255,0.14)', color: '#94A3B8', textAlign: 'right' }}>
                    <th style={{ padding: '0.4rem', textAlign: 'left' }}>實戰測試情境</th>
                    <th style={{ padding: '0.4rem' }}>均扣成本</th>
                    <th style={{ padding: '0.4rem' }}>22年CAGR</th>
                    <th style={{ padding: '0.4rem' }}>G1(05-15)</th>
                    <th style={{ padding: '0.4rem' }}>G2(16-26)</th>
                  </tr>
                </thead>
                <tbody>
                  {(audit?.friction_stress || []).map((ft, idx) => (
                    <tr key={idx} style={{ borderBottom: '1px solid rgba(255,255,255,0.06)', textAlign: 'right' }}>
                      <td style={{ padding: '0.42rem', textAlign: 'left', color: '#E2E8F0' }}>{ft.tier}</td>
                      <td style={{ padding: '0.42rem', color: '#94A3B8' }}>{ft.avg_fric_pct}%</td>
                      <td style={{ padding: '0.42rem', fontWeight: 800, color: '#34D399' }}>+{ft.cagr}%</td>
                      <td style={{ padding: '0.42rem', color: '#38BDF8' }}>+{ft.g1_cagr}%</td>
                      <td style={{ padding: '0.42rem', color: '#A78BFA', fontWeight: 700 }}>+{ft.g2_cagr}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div style={cardStyle}>
              <h3 style={{ margin: '0 0 0.7rem', fontSize: '0.96rem', color: '#38BDF8' }}>
                🏔️ 全摩擦下雙組 27 點 ±20% 參數高原審計
              </h3>
              {[audit?.plateau_entry_27, audit?.plateau_regime_27].filter(Boolean).map((pl, idx) => (
                <div key={idx} style={{ background: 'rgba(30,41,59,0.55)', borderRadius: '8px', padding: '0.65rem 0.85rem', marginBottom: '0.6rem', fontSize: '0.8rem' }}>
                  <div style={{ fontWeight: 700, color: '#E2E8F0' }}>{pl.grid_desc}</div>
                  <div style={{ marginTop: '0.3rem', color: '#34D399', fontWeight: 700 }}>
                    雙世代皆正通過率：{pl.pass_all_count} / {pl.total_count} 格
                  </div>
                  <div style={{ marginTop: '0.2rem', color: '#CBD5E1', fontSize: '0.76rem' }}>
                    CAGR 區間：<strong>{pl.cagr_min}% ~ +{pl.cagr_max}%</strong>（中位數 +{pl.cagr_median}%）｜ G2 下界：{pl.g2_min}%
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div style={cardStyle}>
            <h3 style={{ margin: '0 0 0.65rem', fontSize: '0.96rem', color: '#2DD4BF' }}>
              ⚔️ 與「50% 全球泰坦 R26 + 50% 互補 V18_SV90」261 個月真實協同實證（已含 1.13% 實戰摩擦）
            </h3>
            <p style={{ margin: '0 0 0.75rem', fontSize: '0.82rem', color: '#CBD5E1', lineHeight: 1.55 }}>
              台股恐慌快打 4.1 實戰版與泰坦 R26 月相關為 <strong style={{ color: '#34D399' }}>{synergy.corr_with_titan}</strong>（與 V18_SV90 為 <strong style={{ color: '#34D399' }}>{synergy.corr_with_v18}</strong>）。
              在 <strong>{synergy.joint_dd_months_count} 個聯合虧損危機月</strong>（50/50 槓鈴均跌 <strong>{synergy.joint_dd_barbell_avg_pct}%</strong>）中，4.1 實戰版均僅 <strong>{synergy.joint_dd_sniper_avg_pct}%</strong>，在 <strong>{synergy.joint_dd_beat_barbell}/{synergy.joint_dd_months_count}</strong> 個危機月跑贏雙強槓鈴！
            </p>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.81rem' }}>
              <thead>
                <tr style={{ borderBottom: '1px solid rgba(255,255,255,0.14)', color: '#94A3B8', textAlign: 'right' }}>
                  <th style={{ padding: '0.45rem', textAlign: 'left' }}>三強配置方案 (2005–2026 同基準)</th>
                  <th style={{ padding: '0.45rem' }}>CAGR</th>
                  <th style={{ padding: '0.45rem' }}>月度 MDD</th>
                  <th style={{ padding: '0.45rem' }}>Calmar</th>
                  <th style={{ padding: '0.45rem' }}>月度 Sharpe</th>
                </tr>
              </thead>
              <tbody>
                {(synergy.portfolios || []).map((pt, idx) => (
                  <tr key={idx} style={{ borderBottom: '1px solid rgba(255,255,255,0.06)', textAlign: 'right' }}>
                    <td style={{ padding: '0.48rem', textAlign: 'left', fontWeight: 700, color: idx === 2 ? '#34D399' : '#F8FAFC' }}>{pt.name}</td>
                    <td style={{ padding: '0.48rem', fontWeight: 800, color: '#34D399' }}>+{pt.cagr}%</td>
                    <td style={{ padding: '0.48rem', color: '#FBBF24' }}>{pt.mdd}%</td>
                    <td style={{ padding: '0.48rem', color: '#38BDF8', fontWeight: 700 }}>{pt.calmar}</td>
                    <td style={{ padding: '0.48rem', color: '#A78BFA', fontWeight: 700 }}>{pt.sharpe}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
      </CollapsibleResearchDrawer>
    </div>
  );
}
