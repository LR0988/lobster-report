import React, { useState, useEffect, useMemo } from 'react';
import { StockChartButton } from './StockChart';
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
  const [activeSubTab, setActiveSubTab] = useState('radar'); // 'radar' | 'tracker' | 'history' | 'audit'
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

  // 資金規模配置 (預設 NT$ 500 萬台幣，可切換 50萬 / 100萬 / 300萬 / 500萬 / 自訂)
  const [totalCapitalTwd, setTotalCapitalTwd] = useState(5000000);

  // 手動新增實盤持倉表單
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
          triggerNotice(`✅ 重新掃描完成！已同步至最新台股交易日 ${dataObj.market_date || ''}`);
        }
      }
    } catch (e) {
      console.error('載入台股恐慌快打 4.0 看板失敗:', e);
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
    const headers = ['標的代號', '名稱', '訊號日', 'T+1開盤買進日', 'T+1開盤賣出日', '買入參考開盤價', '賣出參考開盤價', '扣除元大6折+證交稅+滑價淨報酬(%)', '持有交易日', '建議倉位(%)', '境況模式', '出場理由'];
    const rows = allBacktestTrades.map((t) => [
      t.ticker,
      `"${t.name || ''}"`,
      t.signal_date || '',
      t.entry_date || '',
      t.exit_date || '',
      t.entry_price,
      t.exit_price,
      t.pnl_pct,
      t.holding_days,
      t.slot_weight_pct || 33.3,
      `"${t.context_mode || ''}"`,
      `"${t.exit_reason || ''}"`
    ]);
    const csv = 'data:text/csv;charset=utf-8,\uFEFF' + [headers.join(','), ...rows.map((r) => r.join(','))].join('\n');
    const link = document.createElement('a');
    link.href = encodeURI(csv);
    link.download = `tw_panic_sniper_v4_pit_22y_${new Date().toISOString().split('T')[0]}.csv`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  const calcSuggestedShares = (item) => {
    const slotW = (item.slot_weight_pct || 33.3) / 100.0;
    const budget = totalCapitalTwd * slotW;
    const px = item.close || 100;
    return Math.max(100, Math.floor(budget / px / 100) * 100);
  };

  const handleInlineBuy = async (item) => {
    const rowInput = radarRowInputs[item.ticker] || {};
    const px = rowInput.price !== undefined && rowInput.price !== '' ? parseFloat(rowInput.price) : item.close;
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
      entry_time: new Date().toTimeString().split(' ')[0],
      tier: 'A',
      natr_pct: item.natr_pct || 2.8,
      mom60_pct: item.ret60_pct || 15.0,
      trust_buy: 0,
      context_mode: item.context_mode || '🔥 強勢龍頭急洗盤',
      notes: `【4.0 PIT】Z=${item.z_score}｜IBS=${item.ibs}｜60D=${item.ret60_pct}%｜建議倉位${item.slot_weight_pct}%`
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

  const handleCopyOrder = (item) => {
    const sh = calcSuggestedShares(item);
    const amt = Math.round(sh * item.close);
    const text = `【🎯台股恐慌快打4.0 元大明日09:00開盤買單】標的：${item.name} (${item.ticker}) | 模式：${item.context_mode} | T+1 09:00 開盤買進參考價：NT$${item.close} | 風險平價建議倉位：${item.slot_weight_pct}% (約 ${sh.toLocaleString()} 股 / NT$${amt.toLocaleString()}) | 出場紀律：收盤站上 5MA (參考 NT$${item.ma5}) 或滿 8 交易日隔日開盤平倉`;
    if (navigator?.clipboard?.writeText) {
      navigator.clipboard.writeText(text);
      triggerNotice(`📋 已複製 ${item.name} (${item.ticker}) 元大 09:00 開盤委託指令！`);
    } else {
      window.prompt('請複製委託指令：', text);
    }
  };

  const handleClosePosition = async (pos) => {
    const rowIn = exitRowInputs[pos.id] || {};
    const exitPx = rowIn.price !== undefined && rowIn.price !== '' ? parseFloat(rowIn.price) : pos.current_price;
    const reason = rowIn.reason || (pos.days_held >= 8 ? '⏱️ 滿 8 交易日時間風控出場 (T+1開盤)' : '🎯 觸及 5MA 均值回歸停利 (T+1開盤)');
    if (!exitPx || exitPx <= 0) {
      alert('請輸入有效平倉價格！');
      return;
    }
    setLoading(true);
    const res = await apiCloseOversoldSniperTrade(pos.id, {
      exit_price: exitPx,
      exit_date: new Date().toISOString().split('T')[0],
      exit_time: new Date().toTimeString().split(' ')[0],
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
      notes: newTradeForm.notes || '手動新增台股恐慌快打部位'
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
      {/* 1. 頂部標題與操作列 */}
      <div
        style={{
          background: 'linear-gradient(135deg, rgba(15, 23, 42, 0.96), rgba(30, 58, 138, 0.35))',
          border: '1px solid rgba(56, 189, 248, 0.35)',
          borderRadius: '14px',
          padding: '1.15rem 1.35rem',
          display: 'flex',
          flexWrap: 'wrap',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: '1rem'
        }}
      >
        <div style={{ flex: '1 1 480px' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', flexWrap: 'wrap' }}>
            <h2 style={{ margin: 0, fontSize: '1.35rem', color: '#38BDF8', fontWeight: 800 }}>
              🎯 台股恐慌錯殺快打 4.0（Gen-2 純上市 0050∪0051 PIT）
            </h2>
            <span style={{ background: 'rgba(16, 185, 129, 0.18)', border: '1px solid rgba(16, 185, 129, 0.45)', color: '#34D399', padding: '0.18rem 0.6rem', borderRadius: '999px', fontSize: '0.76rem', fontWeight: 700 }}>
              6 參數無過擬合｜Zero-PIT 781 檔
            </span>
            <span style={{ background: 'rgba(245, 158, 11, 0.15)', border: '1px solid rgba(245, 158, 11, 0.4)', color: '#FCD34D', padding: '0.18rem 0.6rem', borderRadius: '999px', fontSize: '0.76rem', fontWeight: 700 }}>
              元大台幣專屬・零換匯損耗
            </span>
          </div>
          <p style={{ margin: '0.45rem 0 0', fontSize: '0.84rem', color: '#CBD5E1', lineHeight: 1.55 }}>
            已徹底汰除舊版 25 參數靜態名單（35 筆）與盤前限價偷看偏誤！嚴格執行 <strong>T 日收盤訊號 ➔ T+1 09:00 開盤買進</strong>、NATR 波動率平價分槽（最多 3 槽）與 <strong>收盤站上 5MA / 滿 8 交易日</strong> 出場；平均 <strong>{summary.avg_idle_cash_pct ?? 87.0}% 台幣現金待命</strong>，專吃恐慌與急洗流動性紅利。
          </p>
          <div style={{ marginTop: '0.5rem', fontSize: '0.78rem', color: '#94A3B8', display: 'flex', gap: '0.9rem', flexWrap: 'wrap' }}>
            <span>📅 最新交易日：<strong style={{ color: '#E2E8F0' }}>{liveData?.market_date || '2026-12-04'}</strong></span>
            <span>🗄️ {dbInfo.sync_status_badge || '✅ Gen-2 PIT 同步'}</span>
            <span>💰 實盤基準費用：0.30% 證交稅 + 元大 6 折 (0.171%) + 0.10% 滑價</span>
          </div>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', flexWrap: 'wrap' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', background: 'rgba(15,23,42,0.7)', padding: '0.4rem 0.7rem', borderRadius: '8px', border: '1px solid rgba(255,255,255,0.12)' }}>
            <span style={{ fontSize: '0.78rem', color: '#94A3B8' }}>配置資金(TWD):</span>
            <select
              value={totalCapitalTwd}
              onChange={(e) => setTotalCapitalTwd(Number(e.target.value))}
              style={{ background: '#0F172A', color: '#FCD34D', border: '1px solid rgba(255,255,255,0.18)', borderRadius: '6px', padding: '0.25rem 0.45rem', fontSize: '0.82rem', fontWeight: 700 }}
            >
              <option value={500000}>50 萬</option>
              <option value={1000000}>100 萬</option>
              <option value={3000000}>300 萬</option>
              <option value={5000000}>500 萬 (上限)</option>
              <option value={10000000}>1,000 萬</option>
            </select>
          </div>
          <button
            onClick={() => loadDashboardData(true)}
            disabled={loading}
            style={{
              padding: '0.5rem 1rem',
              borderRadius: '8px',
              border: 'none',
              background: loading ? '#334155' : 'linear-gradient(135deg, #0284C7, #2563EB)',
              color: '#FFF',
              fontWeight: 700,
              cursor: loading ? 'wait' : 'pointer',
              fontSize: '0.84rem'
            }}
          >
            {loading ? '⏳ 掃描重算中...' : '🔄 重算 PIT 雷達與同步'}
          </button>
        </div>
      </div>

      {feedbackMsg && (
        <div style={{ background: 'rgba(16, 185, 129, 0.2)', border: '1px solid #10B981', color: '#6EE7B7', padding: '0.65rem 1rem', borderRadius: '8px', fontSize: '0.86rem', fontWeight: 600 }}>
          {feedbackMsg}
        </div>
      )}

      {/* 2. 核心績效條 (22 年 Gen-2 PIT 實證) */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(165px, 1fr))', gap: '0.75rem' }}>
        {[
          { label: '22年真實年化 (元大6折)', val: `+${summary.cagr ?? 14.78}%`, sub: `元大2.8折 +${summary.yuanta_28_cagr ?? 15.72}%`, color: '#34D399' },
          { label: '雙世代全勝 (G1 / G2)', val: `+${summary.g1_cagr ?? 23.62}% / +${summary.g2_cagr ?? 6.74}%`, sub: `勝年 ${summary.win_years ?? 20}/${summary.total_years ?? 22} 年`, color: '#38BDF8' },
          { label: '月度 MDD / 日度 MDD', val: `${summary.mdd ?? -17.84}%`, sub: `日MDD ${summary.daily_mdd ?? -25.29}%｜Sharpe ${summary.sharpe ?? 1.17}`, color: '#FBBF24' },
          { label: '總樣本數 / 個股勝率', val: `${summary.total_trades ?? 653} 筆｜${summary.win_rate ?? 70.6}%`, sub: `單筆淨均賺 +${summary.avg_return_pct ?? 1.75}%｜PF ${summary.profit_factor ?? 2.48}`, color: '#A78BFA' },
          { label: '平均持倉 / 現金比例', val: `${summary.avg_holding_days ?? 3.9} 天`, sub: `平均閒置台幣現金 ${summary.avg_idle_cash_pct ?? 87.0}%`, color: '#F472B6' },
          { label: '與全球泰坦 R26 相關性', val: `${synergy.corr_with_titan ?? 0.0316}`, sub: `17個聯合虧損月快打均賺 +${synergy.joint_dd_sniper_avg_pct ?? 2.16}%`, color: '#2DD4BF' }
        ].map((k, idx) => (
          <div key={idx} style={cardStyle}>
            <div style={{ fontSize: '0.75rem', color: '#94A3B8' }}>{k.label}</div>
            <div style={{ fontSize: '1.18rem', fontWeight: 800, color: k.color, marginTop: '0.25rem' }}>{k.val}</div>
            <div style={{ fontSize: '0.72rem', color: '#CBD5E1', marginTop: '0.2rem' }}>{k.sub}</div>
          </div>
        ))}
      </div>

      {/* 3. 即時市場境況溫度計 + 泰坦/V18 閒置護盾現金協同卡 */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(340px, 1fr))', gap: '0.85rem' }}>
        <div
          style={{
            ...cardStyle,
            borderColor: regime.is_panic_day ? '#F59E0B' : regime.is_bull_breadth ? '#10B981' : '#EF4444',
            background: regime.is_panic_day
              ? 'rgba(120, 53, 15, 0.25)'
              : regime.is_bull_breadth
              ? 'rgba(6, 78, 59, 0.22)'
              : 'rgba(127, 29, 29, 0.2)'
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
            <span style={{ fontWeight: 800, fontSize: '0.96rem', color: '#F8FAFC' }}>
              {regime.active_mode_badge || '🛑 空頭弱廣度保護狀態'}
            </span>
            <span style={{ fontSize: '0.75rem', color: '#CBD5E1' }}>
              活躍 PIT 成分：{regime.active_pit_count ?? 155} 檔 / 流動性達標：{regime.eligible_liquid_count ?? '-'} 檔
            </span>
          </div>
          <p style={{ margin: '0.45rem 0 0.65rem', fontSize: '0.8rem', color: '#CBD5E1', lineHeight: 1.5 }}>
            {regime.active_mode_desc}
          </p>
          <div style={{ display: 'flex', gap: '1.2rem', fontSize: '0.78rem', flexWrap: 'wrap' }}>
            <span>
              站上 60MA 廣度：<strong style={{ color: (regime.br_ma60_pct ?? 0) >= 40 ? '#34D399' : '#F87171' }}>{regime.br_ma60_pct ?? 0}%</strong> (多頭門檻 ≥ 40%)
            </span>
            <span>
              PIT 全市場 5 日均值：<strong style={{ color: (regime.mkt_r5_pct ?? 0) <= -5.5 ? '#FBBF24' : '#E2E8F0' }}>{regime.mkt_r5_pct > 0 ? `+${regime.mkt_r5_pct}` : regime.mkt_r5_pct}%</strong> (恐慌觸發 ≤ -5.5%)
            </span>
          </div>
        </div>

        <div style={{ ...cardStyle, borderColor: 'rgba(45, 212, 191, 0.35)' }}>
          <div style={{ fontWeight: 800, fontSize: '0.95rem', color: '#2DD4BF', marginBottom: '0.35rem' }}>
            🔗 50/50 全球泰坦 R26 + V18_SV90 閒置台幣護盾即時協同
          </div>
          <p style={{ margin: '0 0 0.55rem', fontSize: '0.8rem', color: '#CBD5E1', lineHeight: 1.5 }}>
            {liveReserve.note || '泰坦與 V18_SV90 啟動防守護盾期間釋出之現金，可與台股恐慌快打 4.0 共用元大台幣池，完全免去複委託與美元換匯雙重損耗。'}
          </p>
          <div style={{ display: 'flex', gap: '1rem', fontSize: '0.78rem', flexWrap: 'wrap', color: '#E2E8F0' }}>
            <span>👑 泰坦 R26 現金：<strong style={{ color: '#FCD34D' }}>{liveReserve.titan_cash_pct ?? 100}%</strong></span>
            <span>🛡️ V18_SV90 現金：<strong style={{ color: '#38BDF8' }}>{liveReserve.v18_cash_pct ?? 75}%</strong></span>
            <span>💼 50/50 槓鈴總閒置：<strong style={{ color: '#34D399' }}>{liveReserve.barbell_idle_cash_pct ?? 87.5}%</strong></span>
          </div>
        </div>
      </div>

      {/* 4. 四大分頁導覽 */}
      <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', borderBottom: '1px solid rgba(255,255,255,0.1)', paddingBottom: '0.6rem' }}>
        {[
          { id: 'radar', label: `📡 今日訊號與雷達 (${strictBuyTriggers.length} 買進 / ${watchList.length} 觀察)` },
          { id: 'tracker', label: `💼 實盤持倉領航 (${activeHoldings.length} 持倉 / ${tradeHistory.length} 已平倉)` },
          { id: 'history', label: `📊 22年 Gen-2 PIT 逐年績效與 ${allBacktestTrades.length} 筆全帳本` },
          { id: 'audit', label: '⚖️ 無過擬合檢察官審計 & 三強互補實證' }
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
                { id: 'strict_buy', label: `🎯 明日 09:00 可買 (${strictBuyTriggers.length})` },
                { id: 'watchlist', label: `👀 接近觸發觀察名單 (${watchList.length})` },
                { id: 'all', label: `🌐 0050∪0051 PIT 流動性全排行 (${allScanned.length})` }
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
              觸發門檻：Z_MA10 ≤ -1.8 ｜ IBS ≤ 0.25 ｜ 日均量 ≥ 0.5億 ｜ 恐慌(Mkt5≤-5.5%) 或 廣度≥40%+60D≥15%
            </div>
          </div>

          {radarFilter === 'strict_buy' && strictBuyTriggers.length === 0 && (
            <div style={{ background: 'rgba(245, 158, 11, 0.12)', border: '1px solid rgba(245, 158, 11, 0.35)', borderRadius: '8px', padding: '0.75rem 1rem', marginBottom: '0.85rem', fontSize: '0.84rem', color: '#FDE68A' }}>
              今日 ({liveData?.market_date}) 無完全通過 6 參數閘門之明日開盤買進標的（系統自動持有 100% 台幣現金），以下為最接近觸發條件之 PIT 觀察名單：
            </div>
          )}

          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.81rem' }}>
              <thead>
                <tr style={{ borderBottom: '1px solid rgba(255,255,255,0.14)', color: '#94A3B8', textAlign: 'left' }}>
                  <th style={{ padding: '0.55rem 0.4rem' }}>標的 (0050∪0051)</th>
                  <th style={{ padding: '0.55rem 0.4rem' }}>今日收盤 / 5MA</th>
                  <th style={{ padding: '0.55rem 0.4rem' }}>Z_MA10</th>
                  <th style={{ padding: '0.55rem 0.4rem' }}>IBS (≤0.25)</th>
                  <th style={{ padding: '0.55rem 0.4rem' }}>60日動能</th>
                  <th style={{ padding: '0.55rem 0.4rem' }}>NATR / 倉位</th>
                  <th style={{ padding: '0.55rem 0.4rem' }}>狀態評估與紀律</th>
                  <th style={{ padding: '0.55rem 0.4rem' }}>跟單建倉 (T+1開盤參考)</th>
                </tr>
              </thead>
              <tbody>
                {radarDisplayItems.slice(0, 60).map((item) => {
                  const rowIn = radarRowInputs[item.ticker] || {};
                  const defSh = calcSuggestedShares(item);
                  return (
                    <tr key={item.ticker} style={{ borderBottom: '1px solid rgba(255,255,255,0.06)' }}>
                      <td style={{ padding: '0.55rem 0.4rem' }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
                          <strong style={{ color: '#F8FAFC' }}>{item.ticker}</strong>
                          <span style={{ color: '#CBD5E1' }}>{item.name}</span>
                          <StockChartButton ticker={item.ticker} name={item.name} market="TW" />
                        </div>
                        <div style={{ fontSize: '0.72rem', color: '#64748B' }}>20日均額 {item.adv20_yi} 億</div>
                      </td>
                      <td style={{ padding: '0.55rem 0.4rem', fontFamily: 'monospace' }}>
                        <div style={{ color: '#F8FAFC', fontWeight: 700 }}>NT${item.close}</div>
                        <div style={{ fontSize: '0.72rem', color: '#34D399' }}>5MA: NT${item.ma5}</div>
                      </td>
                      <td style={{ padding: '0.55rem 0.4rem', fontFamily: 'monospace', fontWeight: 700, color: item.z_score <= -1.8 ? '#34D399' : '#FBBF24' }}>
                        {item.z_score}
                      </td>
                      <td style={{ padding: '0.55rem 0.4rem', fontFamily: 'monospace', fontWeight: 700, color: item.ibs <= 0.25 ? '#34D399' : '#94A3B8' }}>
                        {item.ibs}
                      </td>
                      <td style={{ padding: '0.55rem 0.4rem', fontFamily: 'monospace', color: item.ret60_pct >= 15 ? '#34D399' : item.ret60_pct < 0 ? '#F87171' : '#E2E8F0' }}>
                        {item.ret60_pct > 0 ? `+${item.ret60_pct}%` : `${item.ret60_pct}%`}
                      </td>
                      <td style={{ padding: '0.55rem 0.4rem', fontFamily: 'monospace' }}>
                        <div>{item.natr_pct}%</div>
                        <div style={{ fontSize: '0.72rem', color: '#38BDF8' }}>倉位 {item.slot_weight_pct}%</div>
                      </td>
                      <td style={{ padding: '0.55rem 0.4rem', maxWidth: '280px' }}>
                        <span style={{ display: 'inline-block', padding: '0.18rem 0.5rem', borderRadius: '6px', background: `${item.action_color}22`, border: `1px solid ${item.action_color}66`, color: item.action_color, fontWeight: 700, fontSize: '0.75rem' }}>
                          {item.action_badge}
                        </span>
                      </td>
                      <td style={{ padding: '0.55rem 0.4rem' }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '0.3rem', flexWrap: 'wrap' }}>
                          <input
                            type="number"
                            step="any"
                            placeholder={String(item.close)}
                            value={rowIn.price ?? ''}
                            onChange={(e) => setRadarRowInputs((p) => ({ ...p, [item.ticker]: { ...p[item.ticker], price: e.target.value } }))}
                            style={{ width: '68px', padding: '0.22rem 0.35rem', borderRadius: '4px', border: '1px solid rgba(255,255,255,0.2)', background: '#0B1120', color: '#FFF', fontSize: '0.75rem' }}
                          />
                          <input
                            type="number"
                            placeholder={String(defSh)}
                            value={rowIn.shares ?? ''}
                            onChange={(e) => setRadarRowInputs((p) => ({ ...p, [item.ticker]: { ...p[item.ticker], shares: e.target.value } }))}
                            style={{ width: '68px', padding: '0.22rem 0.35rem', borderRadius: '4px', border: '1px solid rgba(255,255,255,0.2)', background: '#0B1120', color: '#FFF', fontSize: '0.75rem' }}
                          />
                          <button
                            onClick={() => handleInlineBuy(item)}
                            style={{ padding: '0.25rem 0.5rem', borderRadius: '5px', border: 'none', background: item.is_trigger ? '#10B981' : '#334155', color: '#FFF', fontSize: '0.74rem', fontWeight: 700, cursor: 'pointer' }}
                          >
                            買入
                          </button>
                          <button
                            onClick={() => handleCopyOrder(item)}
                            title="複製元大明日開盤買單"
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
          {/* 手動建倉表單 */}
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
              <div style={{ fontSize: '0.72rem', color: '#94A3B8', marginBottom: '2px' }}>買進開盤價</div>
              <input
                type="number"
                step="any"
                placeholder="如 1050"
                value={newTradeForm.entry_price}
                onChange={(e) => setNewTradeForm((p) => ({ ...p, entry_price: e.target.value }))}
                style={{ width: '95px', padding: '0.35rem 0.5rem', borderRadius: '6px', background: '#0B1120', border: '1px solid rgba(255,255,255,0.2)', color: '#FFF', fontSize: '0.8rem' }}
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
                placeholder="可選填進場訊號備註"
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

          {/* 進行中持倉 */}
          <div style={cardStyle}>
            <h3 style={{ margin: '0 0 0.75rem', fontSize: '1rem', color: '#38BDF8' }}>
              🚀 實盤進行中持倉（5MA 均值回歸停利 / 最長 8 交易日風控）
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
                        <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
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
                        <span>今日 5MA 目標：<strong style={{ color: '#34D399' }}>{cSign}{pos.target_ma5 || pos.target_ma10}</strong></span>
                        <span>持倉天數：<strong>第 {pos.days_held} / {pos.max_holding_days || 8} 交易日</strong></span>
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

          {/* 實盤已平倉歷史 */}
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

      {/* ================= TAB 3: 22 年 Gen-2 PIT 逐年績效與 653 筆全帳本 ================= */}
      {activeSubTab === 'history' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
          {/* 逐年績效表 */}
          <div style={cardStyle}>
            <h3 style={{ margin: '0 0 0.75rem', fontSize: '1rem', color: '#38BDF8' }}>
              📅 2005–2026 完整 22 年 Gen-2 純上市 0050∪0051 PIT 逐年實證績效（已扣元大6折+0.30%證交稅+0.10%滑價）
            </h3>
            <div style={{ overflowX: 'auto' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.8rem' }}>
                <thead>
                  <tr style={{ borderBottom: '1px solid rgba(255,255,255,0.14)', color: '#94A3B8', textAlign: 'right' }}>
                    <th style={{ padding: '0.45rem', textAlign: 'left' }}>年份</th>
                    <th style={{ padding: '0.45rem' }}>年度報酬率</th>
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

          {/* 653 筆完整回測帳本 */}
          <div style={cardStyle}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.75rem', flexWrap: 'wrap', gap: '0.6rem' }}>
              <h3 style={{ margin: 0, fontSize: '1rem', color: '#FCD34D' }}>
                🧾 22 年全成分 PIT 逐筆進出帳本（共 {allBacktestTrades.length} 筆｜T+1 開盤真實價格成交）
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
                    <th style={{ padding: '0.45rem' }}>標的 (PIT驗證)</th>
                    <th style={{ padding: '0.45rem' }}>模式</th>
                    <th style={{ padding: '0.45rem' }}>T+1買進開盤</th>
                    <th style={{ padding: '0.45rem' }}>T+1賣出開盤</th>
                    <th style={{ padding: '0.45rem' }}>淨報酬 (扣費稅)</th>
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
                        </div>
                        <div style={{ fontSize: '0.7rem', color: '#64748B' }}>訊號 {t.signal_date}｜Z={t.z_score} IBS={t.ibs}</div>
                      </td>
                      <td style={{ padding: '0.45rem', color: t.context_mode?.includes('恐慌') ? '#FBBF24' : '#38BDF8', fontWeight: 600 }}>{t.context_mode}</td>
                      <td style={{ padding: '0.45rem', fontFamily: 'monospace' }}>{t.entry_date} @ {t.entry_price}</td>
                      <td style={{ padding: '0.45rem', fontFamily: 'monospace' }}>{t.exit_date} @ {t.exit_price}</td>
                      <td style={{ padding: '0.45rem', fontFamily: 'monospace', fontWeight: 800, color: t.pnl_pct >= 0 ? '#34D399' : '#F87171' }}>
                        {t.pnl_pct > 0 ? `+${t.pnl_pct}%` : `${t.pnl_pct}%`}
                      </td>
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

      {/* ================= TAB 4: 無過擬合檢察官審計 & 三強互補實證 ================= */}
      {activeSubTab === 'audit' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
          {/* 1. 新舊策略體質對決 */}
          <div style={cardStyle}>
            <h3 style={{ margin: '0 0 0.75rem', fontSize: '1rem', color: '#34D399' }}>
              🧬 新舊策略結構對照：徹底根除過擬合、限價偷看與生存者偏誤
            </h3>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: '0.85rem' }}>
              <div style={{ background: 'rgba(127, 29, 29, 0.2)', border: '1px solid rgba(239, 68, 68, 0.4)', borderRadius: '10px', padding: '0.85rem' }}>
                <div style={{ fontWeight: 800, color: '#FCA5A5', marginBottom: '0.45rem' }}>
                  ❌ 已汰除：舊版超賣快打 3.0（{audit?.dof_comparison?.old_v3_dof ?? 25} 參數・僅 {audit?.dof_comparison?.old_v3_trades ?? 35} 筆樣本）
                </div>
                <ul style={{ margin: 0, paddingLeft: '1.1rem', fontSize: '0.8rem', color: '#FECACA', lineHeight: 1.6 }}>
                  {(audit?.dof_comparison?.old_v3_flaws || []).map((f, i) => <li key={i}>{f}</li>)}
                </ul>
              </div>
              <div style={{ background: 'rgba(6, 78, 59, 0.24)', border: '1px solid rgba(16, 185, 129, 0.45)', borderRadius: '10px', padding: '0.85rem' }}>
                <div style={{ fontWeight: 800, color: '#6EE7B7', marginBottom: '0.45rem' }}>
                  ✅ 本機線上升級：台股恐慌快打 4.0（僅 {audit?.dof_comparison?.new_v4_dof ?? 6} 參數・{audit?.dof_comparison?.new_v4_trades ?? 653} 筆 PIT）
                </div>
                <ul style={{ margin: 0, paddingLeft: '1.1rem', fontSize: '0.8rem', color: '#D1FAE5', lineHeight: 1.6 }}>
                  {(audit?.dof_comparison?.new_v4_guarantees || []).map((g, i) => <li key={i}>{g}</li>)}
                </ul>
              </div>
            </div>
          </div>

          {/* 2. 四級手續費與滑價酷刑 + 雙 27 點參數高原 */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(340px, 1fr))', gap: '0.85rem' }}>
            <div style={cardStyle}>
              <h3 style={{ margin: '0 0 0.7rem', fontSize: '0.96rem', color: '#FBBF24' }}>
                💸 元大證券四級真實手續費 & 雙倍滑價壓力測試
              </h3>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.79rem' }}>
                <thead>
                  <tr style={{ borderBottom: '1px solid rgba(255,255,255,0.14)', color: '#94A3B8', textAlign: 'right' }}>
                    <th style={{ padding: '0.4rem', textAlign: 'left' }}>摩擦等級</th>
                    <th style={{ padding: '0.4rem' }}>22年 CAGR</th>
                    <th style={{ padding: '0.4rem' }}>G1 (05-15)</th>
                    <th style={{ padding: '0.4rem' }}>G2 (16-26)</th>
                    <th style={{ padding: '0.4rem' }}>mMDD</th>
                  </tr>
                </thead>
                <tbody>
                  {(audit?.friction_stress || []).map((ft, idx) => (
                    <tr key={idx} style={{ borderBottom: '1px solid rgba(255,255,255,0.06)', textAlign: 'right' }}>
                      <td style={{ padding: '0.42rem', textAlign: 'left', color: '#E2E8F0' }}>{ft.tier}</td>
                      <td style={{ padding: '0.42rem', fontWeight: 800, color: '#34D399' }}>+{ft.cagr}%</td>
                      <td style={{ padding: '0.42rem', color: '#38BDF8' }}>+{ft.g1_cagr}%</td>
                      <td style={{ padding: '0.42rem', color: '#A78BFA' }}>+{ft.g2_cagr}%</td>
                      <td style={{ padding: '0.42rem', color: '#FBBF24' }}>{ft.mdd}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div style={cardStyle}>
              <h3 style={{ margin: '0 0 0.7rem', fontSize: '0.96rem', color: '#38BDF8' }}>
                🏔️ 雙組 27 點 ±20% 參數高原審計（54 / 54 = 100% 雙世代皆正）
              </h3>
              {[audit?.plateau_entry_27, audit?.plateau_regime_27].filter(Boolean).map((pl, idx) => (
                <div key={idx} style={{ background: 'rgba(30,41,59,0.55)', borderRadius: '8px', padding: '0.65rem 0.85rem', marginBottom: '0.6rem', fontSize: '0.8rem' }}>
                  <div style={{ fontWeight: 700, color: '#E2E8F0' }}>{pl.grid_desc}</div>
                  <div style={{ marginTop: '0.3rem', color: '#34D399', fontWeight: 700 }}>
                    通過率：{pl.pass_all_count} / {pl.total_count} 格（全歴史 & G1 & G2 同時正報酬）
                  </div>
                  <div style={{ marginTop: '0.2rem', color: '#CBD5E1', fontSize: '0.76rem' }}>
                    CAGR 區間：<strong>+{pl.cagr_min}% ~ +{pl.cagr_max}%</strong>（中位數 +{pl.cagr_median}%）｜ 最差 G2 下界仍為 <strong>+{pl.g2_min}%</strong>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* 3. 三強合體互補實證 */}
          <div style={cardStyle}>
            <h3 style={{ margin: '0 0 0.65rem', fontSize: '0.96rem', color: '#2DD4BF' }}>
              ⚔️ 與「50% 全球泰坦 R26 + 50% 互補 V18_SV90」261 個月真實協同實證
            </h3>
            <p style={{ margin: '0 0 0.75rem', fontSize: '0.82rem', color: '#CBD5E1', lineHeight: 1.55 }}>
              台股恐慌快打 4.0 與全球泰坦 R26 之月相關係數僅 <strong style={{ color: '#34D399' }}>{synergy.corr_with_titan}</strong>（與 V18_SV90 僅 <strong style={{ color: '#34D399' }}>{synergy.corr_with_v18}</strong>）。
              在過去 22 年泰坦與 V18 同時虧損超過 -2% 的 <strong style={{ color: '#FBBF24' }}>{synergy.joint_dd_months_count} 個聯合危機月份</strong>（50/50 槓鈴平均 <strong>{synergy.joint_dd_barbell_avg_pct}%</strong>）中，台股恐慌快打 4.0 逆勢平均創造 <strong style={{ color: '#34D399' }}>+{synergy.joint_dd_sniper_avg_pct}%</strong>，且在 <strong>{synergy.joint_dd_beat_barbell}/{synergy.joint_dd_months_count}</strong> 個危機月份跑贏雙強槓鈴！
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
    </div>
  );
}
