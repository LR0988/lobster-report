import React, { useState, useEffect, useMemo, useRef } from 'react';
import defaultCtaData from '../data/defaultCommodityCtaData.json';
import {
  apiGetCommodityCtaDashboard,
  apiTriggerCommodityCtaRescan,
  apiAddCommodityCtaTrade,
  apiCloseCommodityCtaTrade,
  apiDeleteCommodityCtaTrade
} from '../api';
import { StockChartButton } from './StockChart';
import ActionSummaryBanner from './quant/ActionSummaryBanner';
import CollapsibleResearchDrawer from './quant/CollapsibleResearchDrawer';

export default function CommodityCtaDashboard() {
  const [data, setData] = useState(defaultCtaData);
  const [loading, setLoading] = useState(false);
  const [rescanning, setRescanning] = useState(false);
  const [notice, setNotice] = useState('');

  // 子分頁: 'active_sizing' | 'radar' | 'ledger'
  const [activeSubTab, setActiveSubTab] = useState('active_sizing');
  const subTabSectionRef = useRef(null);
  const [sectorFilter, setSectorFilter] = useState('ALL');
  const [tradeDirFilter, setTradeDirFilter] = useState('ALL'); // 'ALL' | 'SUBSTANTIVE' | 'WIN' | 'LOSS' | 'LONG' | 'SHORT'
  const [tradeTickerFilter, setTradeTickerFilter] = useState('ALL');
  const [showAllTrades, setShowAllTrades] = useState(false);
  const [capitalUsd, setCapitalUsd] = useState(100000); // 預設 $100,000 USD (約 320 萬台幣)
  const [execMode, setExecMode] = useState('MICRO'); // 'MICRO' | 'STD' | 'ETF'

  // 手動新增跟單表單
  const [newTradeForm, setNewTradeForm] = useState({
    ticker: 'BZ=F',
    name_zh: '布蘭特原油',
    sector: '能源 (Energy)',
    direction: '做多 (Long)',
    instrument_type: 'Micro微型期貨',
    symbol_used: 'MBZ',
    contracts: '2',
    multiplier: '100',
    entry_price: '98.32',
    entry_date: new Date().toISOString().split('T')[0],
    notes: '逆價差 +32.3%/年 順勢回檔買進'
  });

  const [closeInputs, setCloseInputs] = useState({});

  useEffect(() => {
    let mounted = true;
    async function load() {
      setLoading(true);
      try {
        const fresh = await apiGetCommodityCtaDashboard(false);
        if (mounted && fresh && fresh.status === 'ok') {
          setData(fresh);
        }
      } catch (e) {
        console.warn('載入原物料 CTA 數據失敗，使用內建基準數據:', e);
      } finally {
        if (mounted) setLoading(false);
      }
    }
    load();
    const onUpdated = () => { load(); };
    window.addEventListener('lobster:data-updated', onUpdated);
    return () => {
      mounted = false;
      window.removeEventListener('lobster:data-updated', onUpdated);
    };
  }, []);

  const handleRescan = async () => {
    setRescanning(true);
    setNotice('⏳ 正在從統一資料庫 tw_stock.db 重新運算 19 大原物料期貨期限結構與 CTA 動能訊號...');
    try {
      const res = await apiTriggerCommodityCtaRescan();
      if (res && res.data) {
        setData(res.data);
        setNotice(`✅ ${res.message || '重算完成！'}`);
      } else {
        const fresh = await apiGetCommodityCtaDashboard(true);
        if (fresh) setData(fresh);
        setNotice('✅ 已同步最新原物料期貨與期限結構數據！');
      }
    } catch (e) {
      setNotice(`⚠️ 重算連線異常，目前顯示快取數據 (${e.message})`);
    } finally {
      setRescanning(false);
      setTimeout(() => setNotice(''), 6000);
    }
  };

  const handleQuickFollow = async (pos) => {
    const isMicro = execMode === 'MICRO';
    const isStd = execMode === 'STD';
    const targetNotional = capitalUsd * ((pos.target_weight_pct || 15) / 100.0);
    let sym = pos.micro_symbol;
    let mult = pos.micro_multiplier || 100;
    let instType = 'Micro微型海期';
    let qty = Math.max(1, Math.round(targetNotional / Math.max(pos.micro_notional_usd || 5000, 100)));

    if (isStd) {
      sym = pos.std_symbol;
      mult = pos.std_multiplier || 1000;
      instType = 'Standard標準海期';
      qty = Math.max(1, Math.round(targetNotional / Math.max(pos.std_notional_usd || 50000, 1000)));
    } else if (execMode === 'ETF') {
      sym = pos.etf_proxy;
      mult = 1.0;
      instType = '美股原物料ETF';
      qty = Math.max(10, Math.round(targetNotional / 50));
    }

    const payload = {
      ticker: pos.ticker,
      name_zh: pos.name_zh,
      sector: pos.sector,
      direction: pos.direction,
      instrument_type: instType,
      symbol_used: sym,
      contracts: qty,
      multiplier: mult,
      entry_price: pos.front_price,
      entry_date: data?.market_date || new Date().toISOString().split('T')[0],
      notes: `CTA泰坦正選 #${pos.rank} | 轉倉收益 ${pos.live_roll_yield_pct >= 0 ? '+' : ''}${pos.live_roll_yield_pct}%/年 | 停損 ${pos.active_stop_price}`
    };

    try {
      const updated = await apiAddCommodityCtaTrade(payload);
      if (updated && updated.status === 'ok') {
        setData(updated);
        setNotice(`✅ 已將【${pos.name_zh} (${sym}) ${pos.direction} ${qty} 口/股】寫入 tw_stock.db 實戰帳本！`);
        setActiveSubTab('ledger');
      }
    } catch (e) {
      setNotice(`⚠️ 寫入本機資料庫失敗: ${e.message}`);
    }
    setTimeout(() => setNotice(''), 5000);
  };

  const handleManualAddTrade = async (e) => {
    e.preventDefault();
    try {
      const updated = await apiAddCommodityCtaTrade(newTradeForm);
      if (updated && updated.status === 'ok') {
        setData(updated);
        setNotice(`✅ 已新增【${newTradeForm.name_zh} (${newTradeForm.symbol_used})】至 tw_stock.db！`);
      }
    } catch (err) {
      setNotice(`⚠️ 新增失敗: ${err.message}`);
    }
    setTimeout(() => setNotice(''), 4000);
  };

  const handleCloseTrade = async (tradeId, defaultPx) => {
    const inp = closeInputs[tradeId] || {};
    const exitPx = parseFloat(inp.exit_price ?? defaultPx);
    if (!exitPx || isNaN(exitPx)) return;
    try {
      const updated = await apiCloseCommodityCtaTrade(tradeId, {
        exit_price: exitPx,
        exit_date: inp.exit_date || new Date().toISOString().split('T')[0],
        exit_reason: inp.exit_reason || '🎯 觸及移動停利/換月平倉'
      });
      if (updated && updated.status === 'ok') {
        setData(updated);
        setNotice('✅ 已完成平倉結算並更新至 tw_stock.db！');
      }
    } catch (err) {
      setNotice(`⚠️ 平倉失敗: ${err.message}`);
    }
  };

  const handleDeleteTrade = async (tradeId) => {
    try {
      const updated = await apiDeleteCommodityCtaTrade(tradeId);
      if (updated && updated.status === 'ok') {
        setData(updated);
        setNotice('🗑️ 已刪除該筆交易紀錄。');
      }
    } catch (err) {
      setNotice(`⚠️ 刪除失敗: ${err.message}`);
    }
  };

  const fs = data?.flagship_summary || {};
  const v60 = data?.v60_baseline_summary || data?.v50_baseline_summary || {};
  const v41 = data?.v41_baseline_summary || {};
  const macro = data?.macro_regime || {};
  const twStats = data?.trade_win_rate_stats || {};
  const aoAudit = data?.anti_overfit_audit || {};
  const fpAudit = aoAudit?.five_phase_audit || {};
  const sb3 = aoAudit?.sovereign_barbell_3pillar || {};
  const taAudit = data?.tradability_audit || {};
  const activePositions = data?.official_active_positions || [];
  const radarList = data?.term_structure_radar || [];
  const ablationTiers = data?.ablation_tiers || [];
  const crisisList = data?.crisis_alpha_periods || [];
  const annualList = data?.annual_comparison || [];
  const recentTrades = data?.recent_trades || [];
  const userTrades = data?.user_trades || [];
  const pillars = data?.methodology_pillars || [];
  const eqCurve = data?.equity_curve || [];

  const filteredTrades = useMemo(() => {
    return recentTrades.filter(t => {
      if (tradeTickerFilter !== 'ALL' && t.ticker !== tradeTickerFilter) return false;
      if (tradeDirFilter === 'SUBSTANTIVE' && (t.peak_weight_pct || 0) < 8.0) return false;
      if (tradeDirFilter === 'WIN' && (t.return_pct || 0) <= 0) return false;
      if (tradeDirFilter === 'LOSS' && (t.return_pct || 0) > 0) return false;
      if (tradeDirFilter === 'LONG' && !t.direction?.includes('做多')) return false;
      if (tradeDirFilter === 'SHORT' && !t.direction?.includes('做空')) return false;
      return true;
    });
  }, [recentTrades, tradeDirFilter, tradeTickerFilter]);

  const filteredRadar = useMemo(() => {
    if (sectorFilter === 'ALL') return radarList;
    return radarList.filter(r => r.sector === sectorFilter);
  }, [radarList, sectorFilter]);

  const radarMap = useMemo(() => {
    const m = {};
    radarList.forEach(r => { m[r.ticker] = r; });
    return m;
  }, [radarList]);

  // 繪製 2005-2026 對數淨值曲線 SVG
  const renderEquitySvg = () => {
    if (!eqCurve || eqCurve.length < 10) return null;
    const W = 880;
    const H = 270;
    const padL = 55;
    const padR = 25;
    const padT = 22;
    const padB = 34;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;

    // 採用對數刻度呈現 22 年長期複利
    const allVals = [];
    eqCurve.forEach(pt => {
      allVals.push(Math.log10(Math.max(pt.cta_titan || 1, 0.3)));
      if (pt.cta_v60 || pt.cta_v50) allVals.push(Math.log10(Math.max(pt.cta_v60 || pt.cta_v50, 0.3)));
      if (pt.cta_v41) allVals.push(Math.log10(Math.max(pt.cta_v41, 0.3)));
      allVals.push(Math.log10(Math.max(pt.carry_atr || 1, 0.3)));
      allVals.push(Math.log10(Math.max(pt.spy || 1, 0.3)));
      allVals.push(Math.log10(Math.max(pt.passive_comm || 1, 0.3)));
    });
    const minLog = Math.min(...allVals, -0.2);
    const maxLog = Math.max(...allVals, 2.02);

    const xOf = (i) => padL + (i / (eqCurve.length - 1)) * plotW;
    const yOf = (val) => {
      const lv = Math.log10(Math.max(val || 1, 0.3));
      return padT + plotH - ((lv - minLog) / (maxLog - minLog + 1e-6)) * plotH;
    };

    const buildPath = (key) =>
      eqCurve.map((pt, i) => `${i === 0 ? 'M' : 'L'}${xOf(i).toFixed(1)},${yOf(pt[key]).toFixed(1)}`).join(' ');

    const yTicks = [0.5, 1, 2, 5, 10, 25, 50, 100];

    return (
      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 'auto', background: 'rgba(15, 23, 42, 0.75)', borderRadius: '10px', border: '1px solid rgba(245, 158, 11, 0.25)' }}>
        {yTicks.map(tv => {
          const y = yOf(tv);
          if (y < padT || y > padT + plotH) return null;
          return (
            <g key={tv}>
              <line x1={padL} y1={y} x2={W - padR} y2={y} stroke="rgba(148, 163, 184, 0.14)" strokeDasharray="3,3" />
              <text x={padL - 8} y={y + 4} textAnchor="end" fill="#94A3B8" fontSize="10" fontFamily="monospace">{tv}x</text>
            </g>
          );
        })}
        {eqCurve.map((pt, i) => {
          if (i % 36 !== 0 && i !== eqCurve.length - 1) return null;
          const x = xOf(i);
          return (
            <text key={pt.date} x={x} y={H - 10} textAnchor="middle" fill="#94A3B8" fontSize="10" fontFamily="monospace">
              {pt.date.slice(0, 4)}
            </text>
          );
        })}
        {/* 被動原物料指數 */}
        <path d={buildPath('passive_comm')} fill="none" stroke="#64748B" strokeWidth="1.6" strokeDasharray="4,3" />
        {/* 標普 500 */}
        <path d={buildPath('spy')} fill="none" stroke="#38BDF8" strokeWidth="1.8" />
        {/* Tier 3: Carry + 1/ATR */}
        <path d={buildPath('carry_atr')} fill="none" stroke="#A78BFA" strokeWidth="1.8" />
        {/* Clean V4.1 對照線 */}
        {eqCurve[0]?.cta_v41 && (
          <path d={buildPath('cta_v41')} fill="none" stroke="#F472B6" strokeWidth="1.7" strokeDasharray="5,3" />
        )}
        {/* V6.0 修漏洞五相均值基準線 */}
        {(eqCurve[0]?.cta_v60 || eqCurve[0]?.cta_v50) && (
          <path d={buildPath(eqCurve[0]?.cta_v60 ? 'cta_v60' : 'cta_v50')} fill="none" stroke="#10B981" strokeWidth="2.0" strokeDasharray="6,3" />
        )}
        {/* Tier S++: 全球原物料泰坦 CTA 旗艦 V7.0-Pure-Runner */}
        <path d={buildPath('cta_titan')} fill="none" stroke="#F59E0B" strokeWidth="2.9" />
      </svg>
    );
  };

  return (
    <div style={{ color: '#F8FAFC', paddingBottom: '2.5rem' }}>
      {/* Layer 1 — Conclusion-First 5-Second Executive Banner */}
      {(() => {
        const futPct = Number(macro.active_futures_weight_pct ?? 0);
        const gldPct = Number(macro.gld_reserve_weight_pct ?? 0);
        const bilPct = Number(macro.bil_shield_weight_pct ?? 100);
        const isOffense = futPct > 0.5 && bilPct < 99;
        const heroPicks = isOffense
          ? activePositions.map((p) => {
              const isShort = String(p.signal_dir || p.direction || '').toUpperCase().includes('SHORT') || String(p.direction || '').includes('空');
              return {
                ticker: p.ticker,
                name: `${p.name_zh || p.ticker} (${p.active_tranches_label || 'CTA'})`,
                weightPct: Number(p.target_weight_pct ?? 0),
                weightLabel: p.sector?.split(' ')[0] || '目標權重',
                entryPrice: p.official_entry_price ?? p.front_price,
                currentPrice: p.front_price,
                retPct: p.unrealized_return_pct,
                badge: isShort ? '做空 SHORT' : '做多 LONG',
                badgeTone: isShort ? 'coral' : 'emerald',
              };
            })
          : [];
        return (
          <ActionSummaryBanner
            title="全球原物料期貨 CTA V7.0"
            statusBadge={
              isOffense
                ? `🔥 CTA 趨勢巡航 · 期貨 ${futPct.toFixed(1)}% (${activePositions.length} 檔)`
                : `🛡️ BIL 純現金防禦 ${bilPct.toFixed(1)}% · 0 檔期貨`
            }
            statusTone={isOffense ? 'emerald' : 'amber'}
            kpis={[
              { label: '最新行情日期', value: data?.market_date || '2026-12-11' },
              { label: 'DXY 美元體制', value: `${macro.dxy_spot ?? '-'} (${macro.dxy_ret20_pct >= 0 ? '+' : ''}${macro.dxy_ret20_pct ?? 0}%)` },
              { label: '22Y 回測 CAGR', value: `+${fs.cagr_pct ?? 21.69}%` },
              { label: '累積倍數 / mMDD', value: `${fs.total_multiple ?? 74.32}x / ${fs.mdd_monthly_pct ?? -23.19}%` },
            ]}
            mode={isOffense ? 'offense' : 'shield'}
            shieldTitle={
              isOffense
                ? `🔥 K=5 多空順勢運作中（當期正選 ${activePositions.length} 檔 · 期貨 ${futPct.toFixed(1)}%）`
                : '🛡️ 原物料空窗／震盪過濾啟動 — 100% 保留 T-Bill (BIL) 停泊待機'
            }
            shieldSummary={
              macro.regime_title ||
              (isOffense
                ? `19 大商品 200MA 廣度 ${macro.breadth_200ma_pct ?? '-'}%，K=5 交錯淨額帳本運作中（保證金占用外剩餘資金停泊 BIL 收息 ${macro.tbill_collateral_yield_pct ?? 4.45}%）。`
                : '目前未達 CTA 正選動能進場門檻或處於雙邊震盪區間，資金全數停泊 BIL 國庫券防禦。')
            }
            exposurePct={futPct}
            breakdownBars={[
              { label: '🛢️ 期貨順勢部位', pct: Math.min(100, futPct), color: '#10B981' },
              ...(gldPct > 0.1 ? [{ label: '🪙 GLD_Strict 停泊', pct: gldPct, color: '#F59E0B' }] : []),
              { label: '💵 BIL 現金擔保品', pct: Math.min(100, bilPct), color: '#38BDF8' },
            ]}
            diagnostics={[
              { label: '年線廣度', value: `${macro.breadth_200ma_pct ?? '-'}%`, tone: Number(macro.breadth_200ma_pct ?? 0) < 30 ? 'amber' : 'cyan' },
              { label: 'M5 波動倍率', value: `${macro.portfolio_vol_scalar ?? 1.0}x`, tone: 'slate' },
              { label: '美元體制', value: (macro.dxy_regime_label || '').split('(')[0].trim() || '平衡', tone: Number(macro.dxy_ret20_pct ?? 0) > 1.5 ? 'amber' : 'slate' },
            ]}
            nextRebalText="K=5 日交錯動能調倉 · 依 1/ATR 風控口數下單"
            emptyTitle="目前應買清單：0 檔（BIL 100% 停泊）"
            emptyDesc="無符合趨勢門檻的原物料合約，暫不進場交易。"
            picksTitle={`官方正選期貨合約 (${heroPicks.length} 檔)`}
            picks={heroPicks}
            onJumpToExecution={() => {
              setActiveSubTab('ledger');
              setTimeout(() => subTabSectionRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 60);
            }}
          />
        );
      })()}

      {/* 頂部精簡操作與訊號重算條 */}
      <div style={{
        background: 'rgba(15, 23, 42, 0.85)',
        border: '1px solid rgba(245, 158, 11, 0.3)',
        borderRadius: '12px',
        padding: '0.85rem 1.15rem',
        marginBottom: '1rem',
      }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', flexWrap: 'wrap' }}>
            <span style={{
              background: 'rgba(16, 185, 129, 0.16)',
              color: '#34D399',
              border: '1px solid rgba(16, 185, 129, 0.35)',
              fontSize: '0.75rem',
              padding: '0.22rem 0.65rem',
              borderRadius: '6px',
              fontWeight: 'bold'
            }}>
              🗄️ tw_stock.db 直連 (19大商品 K=5 淨額帳本)
            </span>
            <span style={{ color: '#CBD5E1', fontSize: '0.78rem' }}>
              {macro.dxy_regime_label || 'DXY 美元體制監控中'}
            </span>
          </div>

          <button
            type="button"
            onClick={handleRescan}
            disabled={rescanning || loading}
            style={{
              background: 'linear-gradient(135deg, #F59E0B, #D97706)',
              color: '#0F172A',
              fontWeight: 800,
              border: 'none',
              borderRadius: '8px',
              padding: '0.45rem 0.95rem',
              cursor: rescanning ? 'wait' : 'pointer',
              fontSize: '0.8rem',
              whiteSpace: 'nowrap'
            }}
          >
            {rescanning ? '⏳ 正在重算 19 大期貨...' : '🔄 重算 tw_stock.db 期貨訊號'}
          </button>
        </div>

        {notice && (
          <div style={{
            marginTop: '0.65rem',
            padding: '0.5rem 0.85rem',
            borderRadius: '8px',
            background: 'rgba(16, 185, 129, 0.18)',
            border: '1px solid rgba(16, 185, 129, 0.45)',
            color: '#A7F3D0',
            fontSize: '0.82rem',
            fontWeight: 600
          }}>
            {notice}
          </div>
        )}
      </div>

      {/* Layer 2 — 三大實戰執行子分頁 */}
      <div ref={subTabSectionRef} style={{ display: 'flex', gap: '0.6rem', flexWrap: 'wrap', marginBottom: '1.2rem' }}>
        {[
          { id: 'active_sizing', label: `🎯 官方當期正選部位 & 1/ATR 口數計算機 (${activePositions.length}檔)` },
          { id: 'radar', label: `📡 19大原物料期限結構與動能全雷達 (${radarList.length}檔)` },
          { id: 'ledger', label: `💼 我的海期/ETF實戰跟單帳本 (${userTrades.length}筆)` },
        ].map(tab => {
          const active = activeSubTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveSubTab(tab.id)}
              style={{
                padding: '0.6rem 1.05rem',
                borderRadius: '10px',
                border: active ? '1px solid #F59E0B' : '1px solid rgba(148, 163, 184, 0.25)',
                background: active ? 'rgba(245, 158, 11, 0.22)' : 'rgba(15, 23, 42, 0.65)',
                color: active ? '#FDE68A' : '#CBD5E1',
                fontWeight: active ? 800 : 600,
                fontSize: '0.84rem',
                cursor: 'pointer'
              }}
            >
              {tab.label}
            </button>
          );
        })}
      </div>

      {/* ================= 子分頁 1: 官方當期正選部位 & 1/ATR 口數計算機 ================= */}
      {activeSubTab === 'active_sizing' && (
        <div>
          {/* 資金規模與交易工具選擇器 */}
          <div style={{
            background: 'rgba(15, 23, 42, 0.8)',
            border: '1px solid rgba(56, 189, 248, 0.35)',
            borderRadius: '12px',
            padding: '1rem 1.25rem',
            marginBottom: '1.2rem',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: '1rem'
          }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
              <span style={{ fontSize: '0.85rem', fontWeight: 700, color: '#BAE6FD' }}>💰 帳戶總資金規模 (USD)：</span>
              {[
                { label: '$30,000 (約100萬台幣)', val: 30000 },
                { label: '$100,000 (約320萬台幣)', val: 100000 },
                { label: '$300,000 (約960萬台幣)', val: 300000 },
                { label: '$1,000,000 (機構標準倉)', val: 1000000 },
              ].map(preset => (
                <button
                  key={preset.val}
                  type="button"
                  onClick={() => setCapitalUsd(preset.val)}
                  style={{
                    padding: '0.35rem 0.7rem',
                    borderRadius: '6px',
                    border: capitalUsd === preset.val ? '1px solid #38BDF8' : '1px solid rgba(148,163,184,0.3)',
                    background: capitalUsd === preset.val ? 'rgba(56, 189, 248, 0.22)' : 'rgba(30, 41, 59, 0.7)',
                    color: capitalUsd === preset.val ? '#E0F2FE' : '#94A3B8',
                    fontSize: '0.78rem',
                    fontWeight: 700,
                    cursor: 'pointer'
                  }}
                >
                  {preset.label}
                </button>
              ))}
              <input
                type="number"
                value={capitalUsd}
                onChange={e => setCapitalUsd(Math.max(5000, Number(e.target.value) || 0))}
                style={{
                  width: '115px',
                  padding: '0.35rem 0.55rem',
                  borderRadius: '6px',
                  border: '1px solid rgba(56,189,248,0.4)',
                  background: '#0F172A',
                  color: '#FDE68A',
                  fontFamily: 'monospace',
                  fontWeight: 700,
                  fontSize: '0.84rem'
                }}
              />
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: '0.55rem', flexWrap: 'wrap' }}>
              <span style={{ fontSize: '0.84rem', fontWeight: 700, color: '#FDE68A' }}>⚙️ 執行載具：</span>
              {[
                { id: 'MICRO', label: '⚡ CME 微型/迷你海期 (MCL/MGC/SIL/XC・推薦)' },
                { id: 'STD', label: '🏛️ 標準海期合約 (CL/GC/SI/ZC)' },
                { id: 'ETF', label: '📈 免轉倉美股 ETF 替代 (USO/BNO/GLD/DBA)' }
              ].map(m => (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setExecMode(m.id)}
                  style={{
                    padding: '0.35rem 0.7rem',
                    borderRadius: '6px',
                    border: execMode === m.id ? '1px solid #F59E0B' : '1px solid rgba(148,163,184,0.3)',
                    background: execMode === m.id ? 'rgba(245, 158, 11, 0.25)' : 'rgba(30, 41, 59, 0.7)',
                    color: execMode === m.id ? '#FEF3C7' : '#94A3B8',
                    fontSize: '0.78rem',
                    fontWeight: 700,
                    cursor: 'pointer'
                  }}
                >
                  {m.label}
                </button>
              ))}
            </div>
          </div>

          {/* V7.0-Pure-Runner 嚴格 T+1 開盤成交 × UNTRAD 預留上限鎖 × K=5 小資金載具稽核面板 */}
          <div style={{
            background: 'linear-gradient(135deg, rgba(6, 78, 59, 0.35), rgba(15, 23, 42, 0.9))',
            border: '1px solid rgba(16, 185, 129, 0.45)',
            borderRadius: '12px',
            padding: '0.9rem 1.15rem',
            marginBottom: '1.15rem',
            fontSize: '0.8rem',
            color: '#E2E8F0',
            lineHeight: 1.65
          }}>
            <div style={{ fontWeight: 800, color: '#34D399', fontSize: '0.88rem', marginBottom: '0.35rem' }}>
              🛡️ V7.0-Pure-Runner 嚴格 T+1 開盤執行 (Strict T+1 Open) × UNTRAD 預留上限 ≤ {taAudit.max_gross_observed ?? 1.95}x × 雙截點投毒 0.00e+00 通過
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: '0.65rem' }}>
              <div>
                <strong style={{ color: '#FDE68A' }}>① K=5 日交錯主帳本 + 嚴格 T+1 開盤：</strong>
                每日僅輪動 <code>1/5</code> 梯隊並於主帳本內部淨額對沖（年周轉降至 <strong>{taAudit.ann_turnover_netted ?? 31.0}x</strong>），徹底消除星期換倉擇時運氣 (Phase Spread <strong>0.00%</strong>)。計入 6 bps 滑價年化 <strong style={{ color: '#34D399' }}>+{fs.cagr_pct ?? 21.69}%</strong>；雙倍成本 (12 bps) 達 <strong style={{ color: '#38BDF8' }}>+{taAudit.harsh_12bps_cagr_pct ?? 19.44}%</strong>，極端延遲滿 24 小時至 <code>T+1 收盤</code> 仍達 <strong>+{taAudit.delayed_24h_next_close_cagr_pct ?? 18.1}% ({taAudit.delayed_24h_next_close_win_years ?? '19/22'})</strong>。
              </div>
              <div>
                <strong style={{ color: '#38BDF8' }}>② UNTRAD 鎖倉預留上限修復 × 無量禁買保護：</strong>
                當 <code>Open[t]</code> 出現漲跌停鎖死 (<code>High == Low</code>)、休市無量或極端跳空時，先鎖定無法交易之舊倉再縮放可交易部位，22 年最大總曝險嚴守 <strong style={{ color: '#34D399' }}>{taAudit.max_gross_observed ?? 1.95}x ≤ 1.95x</strong>（徹底根除 V6.0 2.637x 漏洞；攔截延後 <strong>{taAudit.blocked_limit_or_holiday_trades_22y ?? 484}</strong> 次異常單，違規成交 <strong>{taAudit.untradable_violations ?? 0}</strong>）。
              </div>
              <div>
                <strong style={{ color: '#C4B5FD' }}>③ 小資金微期/ETF 解方與主帳本 100% 同步：</strong>
                19 檔中有 <strong>14 檔為 CME 集團品種</strong>（具 <code>MCL, MGC, SIL, MHG, XC, XK</code> 微型合約）；遇到無微型合約之 5 檔 ICE/活牛品種可切換上方 ETF 模式，或採用<strong>「💎 純 CME 14 檔子集」</strong>（V7.0 年化仍達 <strong>+{taAudit.cme_14_subset_cagr_pct ?? 16.59}%、月度 MDD {taAudit.cme_14_subset_mdd_pct ?? -21.95}%、{taAudit.cme_14_subset_win_years ?? '18/22'} 勝年</strong>）。
              </div>
            </div>
          </div>

          {/* 官方當期 K=5 主帳本正選持倉與建議買賣口數表 */}
          <div style={{
            background: 'rgba(15, 23, 42, 0.85)',
            border: '1px solid rgba(245, 158, 11, 0.4)',
            borderRadius: '12px',
            padding: '1.1rem 1.25rem',
            marginBottom: '1.3rem'
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.85rem', flexWrap: 'wrap', gap: '0.5rem' }}>
              <h3 style={{ margin: 0, fontSize: '1.08rem', color: '#FDE68A' }}>
                🏛️ 全球原物料泰坦 CTA V7.0-Pure-Runner【當期 K=5 主帳本官方部位 &amp; 1/ATR 口數建議】
              </h3>
              <span style={{ fontSize: '0.78rem', color: '#94A3B8' }}>
                規則：K=5 淨額對沖 ｜ 單板塊上限 2 檔 ｜ 閒置保證金依 <code style={{ color: '#38BDF8' }}>GLD_Strict (MA60/120 &amp; Ret20&gt;0)</code> 動態停泊黃金或 <code>BIL 短債</code>
              </span>
            </div>

            {activePositions.length === 0 ? (
              <div style={{
                background: 'linear-gradient(135deg, rgba(14, 116, 144, 0.22), rgba(15, 23, 42, 0.92))',
                border: '1px solid rgba(56, 189, 248, 0.45)',
                borderRadius: '10px',
                padding: '1.15rem 1.25rem',
                color: '#E2E8F0',
                lineHeight: 1.65
              }}>
                <div style={{ fontWeight: 900, fontSize: '1.0rem', color: '#38BDF8', marginBottom: '0.35rem' }}>
                  🛡️ 100% 美元短債 (BIL) 防禦空倉護盾啟動中（當期 0 檔原物料符合 V7.0 K=5 嚴格進場條件）
                </div>
                <div style={{ fontSize: '0.82rem', color: '#CBD5E1' }}>
                  目前最新基準日（<strong style={{ color: '#FDE68A' }}>{data?.market_date || '2026-12-11'}</strong>）全市場 19 檔原物料僅 <strong style={{ color: '#FBBF24' }}>{macro.breadth_200ma_pct ?? 36.8}%</strong> 位於 200 日年線之上，尚未觸發任何多空雙邊突破與期限結構共鳴條件。
                  V7.0 秉持<strong>「實盤與模擬帳本 100% 一致」</strong>原則（嚴禁硬編碼湊數），將全部保證金自動停泊於 <strong style={{ color: '#34D399' }}>BIL 美國超短天期公債 ({macro.bil_shield_weight_pct ?? 100}%)</strong>。
                </div>
              </div>
            ) : (
              <div style={{ overflowX: 'auto' }}>
              <table className="stock-table" style={{ width: '100%', fontSize: '0.82rem' }}>
                <thead>
                  <tr>
                    <th>順位</th>
                    <th>商品名稱 (代碼)</th>
                    <th>所屬板塊</th>
                    <th>多空方向</th>
                    <th>近月現價 / 遠月價</th>
                    <th>年化轉倉收益 (Carry)</th>
                    <th>20D / 60D / 126D</th>
                    <th>NATR(20) 日波動</th>
                    <th>目標曝險權重</th>
                    <th>建議下單口數 ({execMode === 'MICRO' ? '微型合約' : execMode === 'STD' ? '標準合約' : 'ETF股數'})</th>
                    <th>預估保證金 / 1ATR風險</th>
                    <th>2.2×ATR 停損保護價</th>
                    <th>K線 / 一鍵跟單</th>
                  </tr>
                </thead>
                <tbody>
                  {activePositions.map((pos) => {
                    const isLong = pos.direction?.includes('做多');
                    const isBack = (pos.live_roll_yield_pct || 0) >= 0;
                    const targetNotional = capitalUsd * ((pos.target_weight_pct || 15) / 100.0);

                    let sym = pos.micro_symbol;
                    let unitDesc = pos.micro_unit;
                    let notionalPerLot = pos.micro_notional_usd || 5000;
                    let marginPerLot = pos.micro_margin_usd || 600;
                    let atrRiskPerLot = pos.micro_1atr_risk_usd || 100;

                    if (execMode === 'STD') {
                      sym = pos.std_symbol;
                      unitDesc = pos.std_unit;
                      notionalPerLot = pos.std_notional_usd || 50000;
                      marginPerLot = pos.std_margin_usd || 6000;
                      atrRiskPerLot = pos.std_1atr_risk_usd || 1000;
                    } else if (execMode === 'ETF') {
                      sym = pos.etf_proxy;
                      unitDesc = 'ETF股數';
                      notionalPerLot = 50;
                      marginPerLot = 50;
                      atrRiskPerLot = Math.round(50 * ((pos.natr_20_pct || 2) / 100));
                    }

                    const recLots = Math.max(1, Math.round(targetNotional / Math.max(notionalPerLot, 1)));
                    const totalMargin = Math.round(recLots * marginPerLot);
                    const total1AtrRisk = Math.round(recLots * atrRiskPerLot);

                    return (
                      <tr key={pos.ticker} style={{ background: isLong ? 'rgba(16, 185, 129, 0.06)' : 'rgba(239, 68, 68, 0.06)' }}>
                        <td style={{ fontWeight: 900, color: '#FBBF24', fontFamily: 'monospace' }}>#{pos.rank}</td>
                        <td style={{ fontWeight: 800, color: '#F8FAFC' }}>
                          {pos.name_zh} <span style={{ color: '#94A3B8', fontSize: '0.74rem' }}>({pos.ticker})</span>
                          {pos.active_tranches_label && (
                            <span style={{
                              display: 'inline-block',
                              marginLeft: '0.4rem',
                              padding: '0.08rem 0.4rem',
                              borderRadius: '4px',
                              background: 'rgba(56, 189, 248, 0.18)',
                              color: '#38BDF8',
                              fontSize: '0.67rem',
                              fontWeight: 800
                            }}>
                              {pos.active_tranches_label}
                            </span>
                          )}
                          <div style={{ fontSize: '0.7rem', color: '#38BDF8', marginTop: '2px' }}>{pos.signal_status}</div>
                          {pos.official_entry_date && (
                            <div style={{ fontSize: '0.68rem', color: '#34D399', fontWeight: 700, marginTop: '2px' }}>
                              📅 建倉 {pos.official_entry_date} @ {pos.official_entry_price} (浮動 {pos.unrealized_return_pct >= 0 ? '+' : ''}{pos.unrealized_return_pct}%)
                            </div>
                          )}
                          {pos.event_signal_badge && (
                            <div style={{ fontSize: '0.68rem', color: '#FBBF24', marginTop: '2px' }}>{pos.event_signal_badge}</div>
                          )}
                        </td>
                        <td style={{ color: '#CBD5E1', fontSize: '0.76rem' }}>{pos.sector}</td>
                        <td>
                          <span style={{
                            padding: '0.2rem 0.55rem',
                            borderRadius: '6px',
                            fontWeight: 800,
                            fontSize: '0.76rem',
                            background: isLong ? 'rgba(16, 185, 129, 0.22)' : 'rgba(239, 68, 68, 0.22)',
                            color: isLong ? '#34D399' : '#FCA5A5',
                            border: isLong ? '1px solid rgba(16, 185, 129, 0.5)' : '1px solid rgba(239, 68, 68, 0.5)'
                          }}>
                            {pos.direction}
                          </span>
                        </td>
                        <td style={{ fontFamily: 'monospace' }}>
                          <strong style={{ color: '#FDE68A' }}>{pos.front_price}</strong>
                          <span style={{ color: '#94A3B8', fontSize: '0.73rem' }}> / {pos.deferred_price} ({pos.deferred_ticker})</span>
                        </td>
                        <td style={{ fontFamily: 'monospace', fontWeight: 700, color: isBack ? '#34D399' : '#F87171' }}>
                          {pos.live_roll_yield_pct >= 0 ? '+' : ''}{pos.live_roll_yield_pct}%/年
                          <div style={{ fontSize: '0.68rem', color: '#94A3B8' }}>{pos.curve_structure}</div>
                        </td>
                        <td style={{ fontFamily: 'monospace', fontSize: '0.75rem' }}>
                          <span style={{ color: pos.ret_20d_pct >= 0 ? '#34D399' : '#F87171' }}>{pos.ret_20d_pct >= 0 ? '+' : ''}{pos.ret_20d_pct}%</span>
                          {' / '}
                          <span style={{ color: pos.ret_60d_pct >= 0 ? '#34D399' : '#F87171' }}>{pos.ret_60d_pct >= 0 ? '+' : ''}{pos.ret_60d_pct}%</span>
                          {' / '}
                          <span style={{ color: pos.ret_126d_pct >= 0 ? '#34D399' : '#F87171' }}>{pos.ret_126d_pct >= 0 ? '+' : ''}{pos.ret_126d_pct}%</span>
                        </td>
                        <td style={{ fontFamily: 'monospace', color: '#E2E8F0' }}>
                          {pos.natr_20_pct}%
                          <div style={{ fontSize: '0.68rem', color: '#94A3B8' }}>ATR: {pos.atr_20}</div>
                        </td>
                        <td style={{ fontFamily: 'monospace', fontWeight: 800, color: '#FBBF24' }}>
                          {pos.target_weight_pct}%
                          <div style={{ fontSize: '0.68rem', color: '#94A3B8' }}>${Math.round(targetNotional).toLocaleString()}</div>
                        </td>
                        <td style={{ fontFamily: 'monospace', fontWeight: 900, color: '#38BDF8', fontSize: '0.88rem' }}>
                          {recLots} {execMode === 'ETF' ? '股' : '口'} <code style={{ color: '#FDE68A' }}>{sym}</code>
                          <div style={{ fontSize: '0.68rem', color: '#94A3B8', fontWeight: 400 }}>{unitDesc}</div>
                        </td>
                        <td style={{ fontFamily: 'monospace', fontSize: '0.75rem' }}>
                          <div style={{ color: '#E2E8F0' }}>保證金: ${totalMargin.toLocaleString()}</div>
                          <div style={{ color: '#FCA5A5' }}>1ATR波動: ±${total1AtrRisk.toLocaleString()}</div>
                        </td>
                        <td style={{ fontFamily: 'monospace', fontWeight: 800, color: '#FCA5A5' }}>
                          {pos.active_stop_price}
                        </td>
                        <td>
                          <div style={{ display: 'flex', gap: '0.35rem', alignItems: 'center' }}>
                            <StockChartButton ticker={pos.ticker} name={pos.name_zh} />
                            <button
                              type="button"
                              onClick={() => handleQuickFollow(pos)}
                              style={{
                                padding: '0.28rem 0.55rem',
                                borderRadius: '6px',
                                border: '1px solid rgba(52, 211, 153, 0.5)',
                                background: 'rgba(16, 185, 129, 0.2)',
                                color: '#6EE7B7',
                                fontWeight: 700,
                                fontSize: '0.73rem',
                                cursor: 'pointer',
                                whiteSpace: 'nowrap'
                              }}
                            >
                              ⚡ 記帳跟單
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            )}
          </div>

          {/* 五大正交策略支柱說明卡 */}
          <div style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(290px, 1fr))',
            gap: '0.85rem'
          }}>
            {pillars.map((p) => (
              <div key={p.id} style={{
                background: 'rgba(15, 23, 42, 0.78)',
                border: '1px solid rgba(148, 163, 184, 0.22)',
                borderRadius: '10px',
                padding: '0.95rem 1.1rem'
              }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.4rem' }}>
                  <span style={{ fontWeight: 800, color: '#FBBF24', fontSize: '0.88rem' }}>{p.title}</span>
                </div>
                <div style={{
                  display: 'inline-block',
                  padding: '0.15rem 0.5rem',
                  borderRadius: '4px',
                  background: 'rgba(56, 189, 248, 0.15)',
                  color: '#38BDF8',
                  fontFamily: 'monospace',
                  fontSize: '0.73rem',
                  fontWeight: 700,
                  marginBottom: '0.45rem'
                }}>
                  {p.metric}
                </div>
                <p style={{ margin: 0, fontSize: '0.79rem', color: '#CBD5E1', lineHeight: 1.55 }}>{p.desc}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* ================= 子分頁 2: 19大原物料期限結構與動能全雷達 ================= */}
      {activeSubTab === 'radar' && (
        <div style={{
          background: 'rgba(15, 23, 42, 0.85)',
          border: '1px solid rgba(148, 163, 184, 0.25)',
          borderRadius: '12px',
          padding: '1.1rem 1.25rem'
        }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.8rem', marginBottom: '1rem' }}>
            <h3 style={{ margin: 0, fontSize: '1.05rem', color: '#FDE68A' }}>
              📡 全球 19 大核心原物料期貨【近遠月期限結構 (Carry) × 多週期動能 × 合約規格全雷達】
            </h3>
            <div style={{ display: 'flex', gap: '0.45rem', flexWrap: 'wrap' }}>
              {['ALL', '能源 (Energy)', '貴金屬 (Precious Metals)', '工業金屬 (Industrial Metals)', '農產品穀物 (Grains)', '軟性與農畜 (Softs)'].map(sec => (
                <button
                  key={sec}
                  type="button"
                  onClick={() => setSectorFilter(sec)}
                  style={{
                    padding: '0.32rem 0.68rem',
                    borderRadius: '6px',
                    border: sectorFilter === sec ? '1px solid #F59E0B' : '1px solid rgba(148,163,184,0.25)',
                    background: sectorFilter === sec ? 'rgba(245, 158, 11, 0.22)' : 'rgba(30, 41, 59, 0.7)',
                    color: sectorFilter === sec ? '#FDE68A' : '#94A3B8',
                    fontSize: '0.76rem',
                    fontWeight: 700,
                    cursor: 'pointer'
                  }}
                >
                  {sec === 'ALL' ? '全部 19 檔' : sec}
                </button>
              ))}
            </div>
          </div>

          <div style={{ overflowX: 'auto' }}>
            <table className="stock-table" style={{ width: '100%', fontSize: '0.8rem' }}>
              <thead>
                <tr>
                  <th>商品名稱 (代碼)</th>
                  <th>板塊 / 交易所</th>
                  <th>近月價</th>
                  <th>遠月價 (合約)</th>
                  <th>年化轉倉收益 (Carry)</th>
                  <th>20D / 60D / 126D 報酬</th>
                  <th>TSMOM Z分</th>
                  <th>ER_40 / 量能比 / DXY</th>
                  <th>均線結構 (20/60/200)</th>
                  <th>NATR(20)</th>
                  <th>標準合約 / 微型合約 / ETF</th>
                  <th>換月月份</th>
                  <th>當期 CTA 診斷訊號</th>
                  <th>K線</th>
                </tr>
              </thead>
              <tbody>
                {filteredRadar.map((r) => {
                  const isBack = r.live_roll_yield_pct >= 0;
                  return (
                    <tr key={r.ticker}>
                      <td style={{ fontWeight: 800, color: '#F8FAFC' }}>
                        {r.name_zh} <span style={{ color: '#94A3B8', fontSize: '0.73rem' }}>({r.ticker})</span>
                      </td>
                      <td style={{ fontSize: '0.74rem', color: '#CBD5E1' }}>
                        {r.sector} <span style={{ color: '#64748B' }}>({r.exchange})</span>
                      </td>
                      <td style={{ fontFamily: 'monospace', fontWeight: 700, color: '#FDE68A' }}>{r.front_price}</td>
                      <td style={{ fontFamily: 'monospace', color: '#CBD5E1' }}>
                        {r.deferred_price} <span style={{ fontSize: '0.7rem', color: '#64748B' }}>({r.deferred_ticker})</span>
                      </td>
                      <td style={{ fontFamily: 'monospace', fontWeight: 700, color: isBack ? '#34D399' : '#F87171' }}>
                        {r.live_roll_yield_pct >= 0 ? '+' : ''}{r.live_roll_yield_pct}%/年
                        <div style={{ fontSize: '0.68rem', color: '#94A3B8' }}>{r.curve_structure}</div>
                      </td>
                      <td style={{ fontFamily: 'monospace', fontSize: '0.74rem' }}>
                        <span style={{ color: r.ret_20d_pct >= 0 ? '#34D399' : '#F87171' }}>{r.ret_20d_pct >= 0 ? '+' : ''}{r.ret_20d_pct}%</span>
                        {' / '}
                        <span style={{ color: r.ret_60d_pct >= 0 ? '#34D399' : '#F87171' }}>{r.ret_60d_pct >= 0 ? '+' : ''}{r.ret_60d_pct}%</span>
                        {' / '}
                        <span style={{ color: r.ret_126d_pct >= 0 ? '#34D399' : '#F87171' }}>{r.ret_126d_pct >= 0 ? '+' : ''}{r.ret_126d_pct}%</span>
                      </td>
                      <td style={{ fontFamily: 'monospace', fontWeight: 700, color: r.tsmom_z >= 0 ? '#38BDF8' : '#FCA5A5' }}>
                        {r.tsmom_z >= 0 ? '+' : ''}{r.tsmom_z}
                      </td>
                      <td style={{ fontFamily: 'monospace', fontSize: '0.73rem' }}>
                        <span style={{ color: (r.er40_pct || 0) >= 25 ? '#34D399' : '#94A3B8', fontWeight: 700 }}>
                          ER {r.er40_pct ?? '—'}%
                        </span>
                        <span style={{ color: '#94A3B8', marginLeft: '4px' }}>
                          / 量能 <strong style={{ color: (r.vol_part_20_120 ?? 1.0) >= 1.05 ? '#34D399' : (r.vol_part_20_120 ?? 1.0) < 0.72 ? '#F87171' : '#CBD5E1' }}>{r.vol_part_20_120 ?? 1.0}x</strong>
                        </span>
                        <div style={{ fontSize: '0.68rem', color: '#CBD5E1' }}>
                          em {r.er_multiplier ?? '1.0'}x / vm {r.vol_part_multiplier ?? '1.0'}x / DXY {r.dxy_multiplier ?? '1.0'}x
                        </div>
                      </td>
                      <td style={{ fontFamily: 'monospace', fontSize: '0.73rem' }}>
                        <span style={{ color: r.above_ma20 ? '#34D399' : '#64748B' }}>20MA{r.above_ma20 ? '▲' : '▼'}</span>{' '}
                        <span style={{ color: r.above_ma60 ? '#34D399' : '#64748B' }}>60MA{r.above_ma60 ? '▲' : '▼'}</span>{' '}
                        <span style={{ color: r.above_ma200 ? '#FBBF24' : '#64748B', fontWeight: r.above_ma200 ? 700 : 400 }}>200MA{r.above_ma200 ? '▲' : '▼'}</span>
                      </td>
                      <td style={{ fontFamily: 'monospace', color: '#E2E8F0' }}>{r.natr_20_pct}%</td>
                      <td style={{ fontSize: '0.72rem', fontFamily: 'monospace', color: '#CBD5E1' }}>
                        標準 <strong style={{ color: '#FDE68A' }}>{r.std_symbol}</strong> (${r.std_notional_usd?.toLocaleString()})
                        <br />
                        微型 <strong style={{ color: '#38BDF8' }}>{r.micro_symbol}</strong> (${r.micro_notional_usd?.toLocaleString()}) / ETF: {r.etf_proxy}
                      </td>
                      <td style={{ fontSize: '0.71rem', color: '#94A3B8' }}>{r.roll_months}</td>
                      <td style={{ fontSize: '0.75rem', fontWeight: 700, color: r.signal_dir === 'LONG' ? '#34D399' : r.signal_dir === 'SHORT' ? '#FCA5A5' : '#94A3B8' }}>
                        {r.signal_status}
                        {r.event_signal_badge && (
                          <div style={{ fontSize: '0.68rem', color: '#FBBF24', fontWeight: 600, marginTop: '2px' }}>
                            {r.event_signal_badge} (量比 {r.vol_ratio_5d ?? 1.0}x / CLV {r.clv_5d_pct ?? 50}%)
                          </div>
                        )}
                      </td>
                      <td>
                        <StockChartButton ticker={r.ticker} name={r.name_zh} />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* ================= 子分頁 4: 我的海期/ETF 實戰跟單帳本 ================= */}
      {activeSubTab === 'ledger' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.2rem' }}>
          {/* 手動新增海期/ETF 部位表單 */}
          <form onSubmit={handleManualAddTrade} style={{
            background: 'rgba(15, 23, 42, 0.85)',
            border: '1px solid rgba(56, 189, 248, 0.35)',
            borderRadius: '12px',
            padding: '1rem 1.25rem'
          }}>
            <h3 style={{ margin: '0 0 0.75rem 0', fontSize: '1rem', color: '#38BDF8' }}>
              ➕ 新增原物料海期 / 微型期貨 / ETF 實戰部位（直接寫入 tw_stock.db `commodity_cta_user_trades`）
            </h3>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))', gap: '0.65rem', alignItems: 'end' }}>
              <div>
                <label style={{ fontSize: '0.73rem', color: '#94A3B8', display: 'block', marginBottom: '3px' }}>選擇商品</label>
                <select
                  value={newTradeForm.ticker}
                  onChange={e => {
                    const tk = e.target.value;
                    const r = radarMap[tk];
                    if (r) {
                      setNewTradeForm(prev => ({
                        ...prev,
                        ticker: tk,
                        name_zh: r.name_zh,
                        sector: r.sector,
                        symbol_used: r.micro_symbol,
                        multiplier: String(r.micro_multiplier || 100),
                        entry_price: String(r.front_price || '')
                      }));
                    }
                  }}
                  style={{ width: '100%', padding: '0.4rem', borderRadius: '6px', background: '#0F172A', color: '#F8FAFC', border: '1px solid rgba(148,163,184,0.3)' }}
                >
                  {radarList.map(r => (
                    <option key={r.ticker} value={r.ticker}>{r.name_zh} ({r.ticker})</option>
                  ))}
                </select>
              </div>
              <div>
                <label style={{ fontSize: '0.73rem', color: '#94A3B8', display: 'block', marginBottom: '3px' }}>多空方向</label>
                <select
                  value={newTradeForm.direction}
                  onChange={e => setNewTradeForm(prev => ({ ...prev, direction: e.target.value }))}
                  style={{ width: '100%', padding: '0.4rem', borderRadius: '6px', background: '#0F172A', color: '#F8FAFC', border: '1px solid rgba(148,163,184,0.3)' }}
                >
                  <option value="做多 (Long)">做多 (Long)</option>
                  <option value="做空 (Short)">做空 (Short)</option>
                </select>
              </div>
              <div>
                <label style={{ fontSize: '0.73rem', color: '#94A3B8', display: 'block', marginBottom: '3px' }}>交易代碼 (如 MCL/MGC)</label>
                <input
                  type="text"
                  value={newTradeForm.symbol_used}
                  onChange={e => setNewTradeForm(prev => ({ ...prev, symbol_used: e.target.value }))}
                  style={{ width: '100%', padding: '0.4rem', borderRadius: '6px', background: '#0F172A', color: '#FDE68A', border: '1px solid rgba(148,163,184,0.3)' }}
                />
              </div>
              <div>
                <label style={{ fontSize: '0.73rem', color: '#94A3B8', display: 'block', marginBottom: '3px' }}>口數 / 股數</label>
                <input
                  type="number"
                  step="any"
                  value={newTradeForm.contracts}
                  onChange={e => setNewTradeForm(prev => ({ ...prev, contracts: e.target.value }))}
                  style={{ width: '100%', padding: '0.4rem', borderRadius: '6px', background: '#0F172A', color: '#F8FAFC', border: '1px solid rgba(148,163,184,0.3)' }}
                />
              </div>
              <div>
                <label style={{ fontSize: '0.73rem', color: '#94A3B8', display: 'block', marginBottom: '3px' }}>每點乘數 (Multiplier)</label>
                <input
                  type="number"
                  step="any"
                  value={newTradeForm.multiplier}
                  onChange={e => setNewTradeForm(prev => ({ ...prev, multiplier: e.target.value }))}
                  style={{ width: '100%', padding: '0.4rem', borderRadius: '6px', background: '#0F172A', color: '#F8FAFC', border: '1px solid rgba(148,163,184,0.3)' }}
                />
              </div>
              <div>
                <label style={{ fontSize: '0.73rem', color: '#94A3B8', display: 'block', marginBottom: '3px' }}>進場價格</label>
                <input
                  type="number"
                  step="any"
                  value={newTradeForm.entry_price}
                  onChange={e => setNewTradeForm(prev => ({ ...prev, entry_price: e.target.value }))}
                  style={{ width: '100%', padding: '0.4rem', borderRadius: '6px', background: '#0F172A', color: '#F8FAFC', border: '1px solid rgba(148,163,184,0.3)' }}
                />
              </div>
              <button
                type="submit"
                style={{
                  padding: '0.45rem 0.9rem',
                  borderRadius: '6px',
                  border: 'none',
                  background: 'linear-gradient(135deg, #38BDF8, #0284C7)',
                  color: '#0F172A',
                  fontWeight: 800,
                  cursor: 'pointer'
                }}
              >
                💾 寫入 tw_stock.db
              </button>
            </div>
          </form>

          {/* 已登錄部位清單 */}
          <div style={{
            background: 'rgba(15, 23, 42, 0.85)',
            border: '1px solid rgba(148, 163, 184, 0.25)',
            borderRadius: '12px',
            padding: '1.1rem 1.25rem'
          }}>
            <h3 style={{ margin: '0 0 0.8rem 0', fontSize: '1.05rem', color: '#FDE68A' }}>
              💼 我的原物料期貨 CTA 實戰部位與歷史結算帳本
            </h3>
            {userTrades.length === 0 ? (
              <div style={{ textAlign: 'center', padding: '2rem', color: '#94A3B8', fontSize: '0.88rem' }}>
                目前尚無自訂實盤部位，您可從「🎯 官方當期正選部位」點擊「⚡ 記帳跟單」一鍵帶入，或由上方表單新增。
              </div>
            ) : (
              <div style={{ overflowX: 'auto' }}>
                <table className="stock-table" style={{ width: '100%', fontSize: '0.8rem' }}>
                  <thead>
                    <tr>
                      <th>狀態</th>
                      <th>商品 (執行代碼)</th>
                      <th>方向</th>
                      <th>口數 × 乘數</th>
                      <th>進場日期 / 價格</th>
                      <th>最新價 / 平倉價</th>
                      <th>損益點數 / 報酬率</th>
                      <th>預估美元損益 (USD)</th>
                      <th>備註 / 操作</th>
                    </tr>
                  </thead>
                  <tbody>
                    {userTrades.map(ut => {
                      const isOpen = ut.status === 'OPEN';
                      const livePx = radarMap[ut.ticker]?.front_price || ut.entry_price;
                      const refPx = isOpen ? livePx : (ut.exit_price || ut.entry_price);
                      const dSign = ut.direction?.includes('做多') ? 1 : -1;
                      const ptDiff = (refPx - ut.entry_price) * dSign;
                      const retPct = ut.entry_price > 0 ? (ptDiff / ut.entry_price) * 100.0 : 0.0;
                      const pnlUsd = ptDiff * (ut.contracts || 1) * (ut.multiplier || 1);

                      return (
                        <tr key={ut.trade_id}>
                          <td>
                            <span style={{
                              padding: '0.15rem 0.45rem',
                              borderRadius: '4px',
                              fontSize: '0.72rem',
                              fontWeight: 700,
                              background: isOpen ? 'rgba(56, 189, 248, 0.2)' : 'rgba(148, 163, 184, 0.2)',
                              color: isOpen ? '#38BDF8' : '#94A3B8'
                            }}>
                              {isOpen ? '持倉中 OPEN' : '已平倉 CLOSED'}
                            </span>
                          </td>
                          <td style={{ fontWeight: 700, color: '#FDE68A' }}>
                            {ut.name_zh} <code style={{ color: '#38BDF8' }}>({ut.symbol_used})</code>
                          </td>
                          <td style={{ color: dSign > 0 ? '#34D399' : '#FCA5A5', fontWeight: 700 }}>{ut.direction}</td>
                          <td style={{ fontFamily: 'monospace' }}>{ut.contracts} 口 × {ut.multiplier}</td>
                          <td style={{ fontFamily: 'monospace' }}>{ut.entry_date} @ {ut.entry_price}</td>
                          <td style={{ fontFamily: 'monospace', fontWeight: 700 }}>{refPx}</td>
                          <td style={{ fontFamily: 'monospace', fontWeight: 700, color: retPct >= 0 ? '#34D399' : '#F87171' }}>
                            {retPct >= 0 ? '+' : ''}{retPct.toFixed(2)}%
                          </td>
                          <td style={{ fontFamily: 'monospace', fontWeight: 800, color: pnlUsd >= 0 ? '#34D399' : '#F87171' }}>
                            {pnlUsd >= 0 ? '+' : ''}${Math.round(pnlUsd).toLocaleString()}
                          </td>
                          <td>
                            {isOpen ? (
                              <div style={{ display: 'flex', gap: '0.35rem', alignItems: 'center' }}>
                                <input
                                  type="number"
                                  step="any"
                                  placeholder={String(livePx)}
                                  value={closeInputs[ut.trade_id]?.exit_price ?? ''}
                                  onChange={e => setCloseInputs(prev => ({
                                    ...prev,
                                    [ut.trade_id]: { ...(prev[ut.trade_id] || {}), exit_price: e.target.value }
                                  }))}
                                  style={{ width: '75px', padding: '0.22rem', borderRadius: '4px', background: '#0F172A', color: '#FDE68A', border: '1px solid rgba(148,163,184,0.3)', fontSize: '0.75rem' }}
                                />
                                <button
                                  type="button"
                                  onClick={() => handleCloseTrade(ut.trade_id, livePx)}
                                  style={{ padding: '0.22rem 0.5rem', borderRadius: '4px', background: '#F59E0B', color: '#0F172A', border: 'none', fontWeight: 700, fontSize: '0.72rem', cursor: 'pointer' }}
                                >
                                  平倉
                                </button>
                                <button
                                  type="button"
                                  onClick={() => handleDeleteTrade(ut.trade_id)}
                                  style={{ padding: '0.22rem 0.45rem', borderRadius: '4px', background: 'rgba(239,68,68,0.2)', color: '#FCA5A5', border: '1px solid rgba(239,68,68,0.4)', fontSize: '0.72rem', cursor: 'pointer' }}
                                >
                                  刪除
                                </button>
                              </div>
                            ) : (
                              <div style={{ display: 'flex', gap: '0.4rem', alignItems: 'center', fontSize: '0.73rem', color: '#94A3B8' }}>
                                <span>{ut.exit_reason || ut.notes}</span>
                                <button
                                  type="button"
                                  onClick={() => handleDeleteTrade(ut.trade_id)}
                                  style={{ padding: '0.15rem 0.4rem', borderRadius: '4px', background: 'rgba(239,68,68,0.15)', color: '#FCA5A5', border: 'none', fontSize: '0.7rem', cursor: 'pointer' }}
                                >
                                  🗑️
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
            )}
          </div>
        </div>
      )}
      {/* ===== Layer 3: 深度研究、策略原理與 22 年五階消融實證（預設收合） ===== */}
      <div style={{ marginTop: '1.35rem' }}>
        <CollapsibleResearchDrawer
          title="深度研究、V7.0-Pure-Runner 架構與 22 年五階消融回測"
          subtitle="包含 K=5 零相位主帳本設計、10-Gate 審計指標、2005–2026 對數淨值曲線與逐筆交易明細"
          badges={[`+${fs.cagr_pct ?? 21.69}% CAGR`, `${fs.total_multiple ?? 74.32}x 累積`, '10/10 審計認證', 'K=5 消融明細']}
          defaultOpen={false}
        >
          <div style={{
            background: 'rgba(15, 23, 42, 0.78)',
            border: '1px solid rgba(245, 158, 11, 0.28)',
            borderRadius: '10px',
            padding: '1rem 1.15rem',
            marginBottom: '0.5rem'
          }}>
            <p style={{ margin: '0 0 0.85rem 0', fontSize: '0.82rem', color: '#CBD5E1', lineHeight: 1.6 }}>
              從 <strong style={{ color: '#34D399' }}>修正後 V6.0 五相均值 ({fpAudit.v6_mean_cagr ?? 18.99}% / 最差月回撤 {fpAudit.v6_worst_mdd ?? -27.22}%)</strong>
              {' '}升級為審計委員會全票核准之 <strong style={{ color: '#FDE68A' }}>Cell A：V7.0-Pure-Runner (+{fs.cagr_pct ?? 21.69}% / {fs.total_multiple ?? 74.32}x / 淨減 -9 DOF)</strong>：
              導入 <strong style={{ color: '#FDE68A' }}>K=5 日交錯淨額主帳本</strong> 將星期擇時極差歸零 (0.00%)、
              修復 <strong style={{ color: '#38BDF8' }}>UNTRAD 鎖倉預留上限漏洞</strong>（MaxGross 嚴控 ≤ {taAudit.max_gross_observed ?? 1.95}x）、
              拔除單相位過擬合贅肉與砍右尾的 M4/M6，並疊加 <strong style={{ color: '#34D399' }}>GLD_Strict 黃金動能停泊鎖</strong>；
              與 <code>Global Titan + 互補 V19</code> 組成 <strong style={{ color: '#FBBF24' }}>40/40/20 零槓桿三柱槓鈴</strong> 達 <strong>+{sb3?.portfolios?.[2]?.cagr_pct ?? 31.51}% CAGR / Calmar {sb3?.portfolios?.[2]?.calmar ?? 2.55}</strong>。
            </p>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(185px, 1fr))', gap: '0.75rem' }}>
              <div style={{ background: 'rgba(0,0,0,0.28)', borderRadius: '8px', padding: '0.65rem 0.8rem' }}>
                <div style={{ fontSize: '0.72rem', color: '#94A3B8' }}>🏆 22年年化 (Strict T+1 Open)</div>
                <div style={{ fontSize: '1.25rem', fontWeight: 900, color: '#FBBF24', fontFamily: 'monospace' }}>+{fs.cagr_pct ?? 21.69}%</div>
                <div style={{ fontSize: '0.71rem', color: '#34D399' }}>累積 {fs.total_multiple ?? 74.32}x · 20–26 +{fs.oos_20_26_cagr_pct ?? 28.29}%</div>
              </div>
              <div style={{ background: 'rgba(0,0,0,0.28)', borderRadius: '8px', padding: '0.65rem 0.8rem' }}>
                <div style={{ fontSize: '0.72rem', color: '#94A3B8' }}>⚡ K=5 零相位運氣</div>
                <div style={{ fontSize: '1.25rem', fontWeight: 900, color: '#34D399', fontFamily: 'monospace' }}>Spread {fpAudit.v7_k5_phase_spread ?? 0}%</div>
                <div style={{ fontSize: '0.71rem', color: '#CBD5E1' }}>五相均 +{fpAudit.v7_mean_cagr ?? 21.29}% · 年周轉 {taAudit.ann_turnover_netted ?? 31.0}x</div>
              </div>
              <div style={{ background: 'rgba(0,0,0,0.28)', borderRadius: '8px', padding: '0.65rem 0.8rem' }}>
                <div style={{ fontSize: '0.72rem', color: '#94A3B8' }}>🛡️ 回撤 &amp; 風險比</div>
                <div style={{ fontSize: '1.25rem', fontWeight: 900, color: '#38BDF8', fontFamily: 'monospace' }}>{fs.mdd_monthly_pct ?? -23.19}% / Sh {fs.sharpe ?? 0.98}</div>
                <div style={{ fontSize: '0.71rem', color: '#CBD5E1' }}>Calmar {fs.calmar ?? 0.94} · 勝年 {fs.win_years ?? '19/22'}</div>
              </div>
              <div style={{ background: 'rgba(0,0,0,0.28)', borderRadius: '8px', padding: '0.65rem 0.8rem' }}>
                <div style={{ fontSize: '0.72rem', color: '#94A3B8' }}>🏛️ 10-Gate 審計</div>
                <div style={{ fontSize: '1.25rem', fontWeight: 900, color: '#C4B5FD', fontFamily: 'monospace' }}>{aoAudit.all_10_gates_passed ? '10/10 PASS' : 'AUDITING'}</div>
                <div style={{ fontSize: '0.71rem', color: '#34D399' }}>高原 {aoAudit.grid_54_beat_v6_cagr ?? 54}/54 · 2x 12bps +{aoAudit.harsh_12bps_cagr_pct ?? 19.44}%</div>
              </div>
            </div>
          </div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
          {/* 對數淨值走勢圖 */}
          <div style={{
            background: 'rgba(15, 23, 42, 0.85)',
            border: '1px solid rgba(245, 158, 11, 0.35)',
            borderRadius: '12px',
            padding: '1.1rem 1.25rem'
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem', marginBottom: '0.75rem' }}>
              <h3 style={{ margin: 0, fontSize: '1.05rem', color: '#FDE68A' }}>
                📈 2005–2026 (21.95年) 全球原物料泰坦 CTA V7.0 vs 各階層基準對數累積淨值曲線
              </h3>
              <div style={{ display: 'flex', gap: '0.85rem', fontSize: '0.76rem', fontWeight: 700, flexWrap: 'wrap' }}>
                <span style={{ color: '#F59E0B' }}>━━ 🏆 旗艦 V7.0-Pure-Runner ({fs.total_multiple ?? 74.32}x)</span>
                <span style={{ color: '#10B981' }}>┄┄ 修正後 V6.0 五相均線 ({v60.total_multiple ?? 47.41}x)</span>
                <span style={{ color: '#F472B6' }}>┄┄ Clean V4.1 ({v41.total_multiple ?? 44.31}x)</span>
                <span style={{ color: '#A78BFA' }}>━━ Tier 3: Carry + 1/ATR</span>
                <span style={{ color: '#38BDF8' }}>━━ 標普 500 SPY</span>
                <span style={{ color: '#94A3B8' }}>┅┅ 被動原物料</span>
              </div>
            </div>
            {renderEquitySvg()}
          </div>

          {/* 多階消融對決總表 */}
          <div style={{
            background: 'rgba(15, 23, 42, 0.85)',
            border: '1px solid rgba(148, 163, 184, 0.25)',
            borderRadius: '12px',
            padding: '1.1rem 1.25rem'
          }}>
            <h3 style={{ margin: '0 0 0.8rem 0', fontSize: '1.05rem', color: '#FDE68A' }}>
              🔬 2005–2026 原物料期貨策略多階消融實證總表 (含 6 bps 期貨滑價與轉倉價差還原)
            </h3>
            <div style={{ overflowX: 'auto' }}>
              <table className="stock-table" style={{ width: '100%', fontSize: '0.81rem' }}>
                <thead>
                  <tr>
                    <th>段位</th>
                    <th>策略架構名稱</th>
                    <th>年化報酬 (CAGR)</th>
                    <th>22年累積倍數</th>
                    <th>月度 MDD</th>
                    <th>日度 MDD</th>
                    <th>Sharpe</th>
                    <th>Sortino</th>
                    <th>Calmar</th>
                    <th>G1 (05–15)</th>
                    <th>G2 (16–26)</th>
                    <th>勝年比例</th>
                    <th>核心物理機制診斷</th>
                  </tr>
                </thead>
                <tbody>
                  {ablationTiers.map((t, idx) => {
                    const isFlagship = t.tier === 'Tier S++' || t.tier === 'Tier S+';
                    return (
                      <tr key={idx} style={{ background: isFlagship ? 'rgba(245, 158, 11, 0.14)' : 'transparent' }}>
                        <td style={{ fontWeight: 800, color: isFlagship ? '#FBBF24' : '#38BDF8' }}>{t.tier}</td>
                        <td style={{ fontWeight: isFlagship ? 900 : 700, color: isFlagship ? '#FEF3C7' : '#F8FAFC' }}>{t.name}</td>
                        <td style={{ fontFamily: 'monospace', fontWeight: 800, color: '#34D399' }}>+{t.cagr_pct}%</td>
                        <td style={{ fontFamily: 'monospace', fontWeight: 800, color: '#FDE68A' }}>{t.total_multiple}x</td>
                        <td style={{ fontFamily: 'monospace', color: '#FCA5A5' }}>{t.mdd_monthly_pct}%</td>
                        <td style={{ fontFamily: 'monospace', color: '#94A3B8' }}>{t.mdd_daily_pct}%</td>
                        <td style={{ fontFamily: 'monospace', fontWeight: 700, color: '#38BDF8' }}>{t.sharpe}</td>
                        <td style={{ fontFamily: 'monospace', color: '#A78BFA' }}>{t.sortino}</td>
                        <td style={{ fontFamily: 'monospace', fontWeight: 800, color: '#FBBF24' }}>{t.calmar}</td>
                        <td style={{ fontFamily: 'monospace', color: '#34D399' }}>+{t.g1_cagr_pct}%</td>
                        <td style={{ fontFamily: 'monospace', color: '#34D399' }}>+{t.g2_cagr_pct}%</td>
                        <td style={{ fontFamily: 'monospace', fontWeight: 700 }}>{t.win_years}</td>
                        <td style={{ fontSize: '0.74rem', color: '#CBD5E1', maxWidth: '300px' }}>{t.desc}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* Panel A: K=5 主帳本實質波段與子梯隊執行透明度看板 */}
          <div style={{
            background: 'rgba(15, 23, 42, 0.85)',
            border: '1px solid rgba(52, 211, 153, 0.4)',
            borderRadius: '12px',
            padding: '1.1rem 1.25rem'
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem', marginBottom: '0.85rem' }}>
              <h3 style={{ margin: 0, fontSize: '1.05rem', color: '#34D399' }}>
                🎯 V7.0-Pure-Runner K=5 雙層帳本誠實統計（完整右尾複利，絕不為刷帳面勝率砍斷主升段）
              </h3>
              <span style={{ fontSize: '0.76rem', color: '#CBD5E1' }}>
                子梯隊執行 WR <strong style={{ color: '#34D399' }}>{twStats.sub_tranche_win_rate_pct ?? 44.04}%</strong> (PF {twStats.sub_tranche_pf ?? 1.82}, {twStats.sub_tranche_trades ?? 4087} 筆)
                {' '}｜ 實質波段 (Peak ≥8%) PF <strong style={{ color: '#FBBF24' }}>{twStats.substantive_pf ?? 2.16}</strong> ({twStats.substantive_trades ?? 870} 筆, 中位持有 {twStats.median_holding_days ?? 21} 天)
              </span>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: '0.7rem', marginBottom: '0.95rem' }}>
              <div style={{ background: 'rgba(30, 41, 59, 0.72)', padding: '0.65rem 0.85rem', borderRadius: '9px', border: '1px solid rgba(52, 211, 153, 0.3)' }}>
                <div style={{ fontSize: '0.72rem', color: '#94A3B8' }}>K=5 單一梯隊執行勝率</div>
                <div style={{ fontSize: '1.22rem', fontWeight: 900, color: '#34D399', fontFamily: 'monospace' }}>
                  {twStats.sub_tranche_win_rate_pct ?? 44.04}% <span style={{ fontSize: '0.8rem', color: '#94A3B8' }}>({twStats.sub_tranche_trades ?? 4087} 筆)</span>
                </div>
                <div style={{ fontSize: '0.7rem', color: '#CBD5E1' }}>子梯隊獲利因子 PF <strong>{twStats.sub_tranche_pf ?? 1.82}</strong>（標準順勢右尾分布）</div>
              </div>

              <div style={{ background: 'rgba(30, 41, 59, 0.72)', padding: '0.65rem 0.85rem', borderRadius: '9px', border: '1px solid rgba(251, 191, 36, 0.3)' }}>
                <div style={{ fontSize: '0.72rem', color: '#94A3B8' }}>主帳本實質波段 (Peak ≥ 8%)</div>
                <div style={{ fontSize: '1.22rem', fontWeight: 900, color: '#FBBF24', fontFamily: 'monospace' }}>
                  {twStats.substantive_win_rate_pct ?? 38.62}% <span style={{ fontSize: '0.8rem', color: '#34D399' }}>(PF {twStats.substantive_pf ?? 2.16})</span>
                </div>
                <div style={{ fontSize: '0.7rem', color: '#CBD5E1' }}>剔除 1/5 梯隊微型試單雜訊：{twStats.substantive_trades ?? 870} 筆｜中位持有 {twStats.median_holding_days ?? 21} 天</div>
              </div>

              <div style={{ background: 'rgba(30, 41, 59, 0.72)', padding: '0.65rem 0.85rem', borderRadius: '9px', border: '1px solid rgba(56, 189, 248, 0.3)' }}>
                <div style={{ fontSize: '0.72rem', color: '#94A3B8' }}>主帳本全波段 多 / 空 筆數與勝率</div>
                <div style={{ fontSize: '1.1rem', fontWeight: 800, color: '#38BDF8', fontFamily: 'monospace' }}>
                  多 {twStats.long_win_rate_pct ?? 34.4}% ｜ 空 {twStats.short_win_rate_pct ?? 38.7}%
                </div>
                <div style={{ fontSize: '0.7rem', color: '#CBD5E1' }}>多 {twStats.long_trades ?? 842} 筆 ｜ 空 {twStats.short_trades ?? 243} 筆（共 {twStats.total_trades ?? 1085} 筆）</div>
              </div>

              <div style={{ background: 'rgba(30, 41, 59, 0.72)', padding: '0.65rem 0.85rem', borderRadius: '9px', border: '1px solid rgba(167, 139, 250, 0.3)' }}>
                <div style={{ fontSize: '0.72rem', color: '#94A3B8' }}>主帳本賺賠比 / 右尾期望值</div>
                <div style={{ fontSize: '1.15rem', fontWeight: 900, color: '#C4B5FD', fontFamily: 'monospace' }}>
                  PF {twStats.profit_factor ?? 1.88} <span style={{ fontSize: '0.8rem', color: '#34D399' }}>(賠率 {twStats.payoff_ratio ?? 3.45}x)</span>
                </div>
                <div style={{ fontSize: '0.7rem', color: '#CBD5E1' }}>
                  均賺 +{twStats.avg_win_pct ?? 13.8}% / 均虧 {twStats.avg_loss_pct ?? -4.0}% ｜ EV +{twStats.expectancy_per_trade_pct ?? 2.3}%
                </div>
              </div>
            </div>

            {Array.isArray(twStats.per_commodity_stats) && twStats.per_commodity_stats.length > 0 && (
              <div style={{ overflowX: 'auto', maxHeight: '280px' }}>
                <table className="stock-table" style={{ width: '100%', fontSize: '0.76rem' }}>
                  <thead>
                    <tr>
                      <th>商品 (代碼)</th>
                      <th>板塊</th>
                      <th>主帳本波段數</th>
                      <th>波段勝率</th>
                      <th>單筆平均報酬</th>
                      <th>22年主帳本累計損益貢獻 (% 淨值)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {twStats.per_commodity_stats.map((cs) => (
                      <tr key={cs.ticker}>
                        <td style={{ fontWeight: 700, color: '#FDE68A' }}>{cs.name_zh} ({cs.ticker})</td>
                        <td style={{ color: '#94A3B8' }}>{cs.sector}</td>
                        <td style={{ fontFamily: 'monospace' }}>{cs.count} 筆</td>
                        <td style={{ fontFamily: 'monospace', fontWeight: 800, color: cs.win_rate_pct >= 40 ? '#34D399' : '#CBD5E1' }}>
                          {cs.win_rate_pct}%
                        </td>
                        <td style={{ fontFamily: 'monospace', color: cs.avg_return_pct >= 0 ? '#34D399' : '#F87171' }}>
                          {cs.avg_return_pct >= 0 ? '+' : ''}{cs.avg_return_pct}%
                        </td>
                        <td style={{ fontFamily: 'monospace', fontWeight: 800, color: (cs.port_pnl_pct ?? cs.sum_return_pct) >= 0 ? '#38BDF8' : '#F87171' }}>
                          {(cs.port_pnl_pct ?? cs.sum_return_pct) >= 0 ? '+' : ''}{cs.port_pnl_pct ?? cs.sum_return_pct}%
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {/* Panel B: 十重酷刑審計委員會終審報告 + Gate 10 主權三柱槓鈴 */}
          <div style={{
            background: 'rgba(15, 23, 42, 0.85)',
            border: '1px solid rgba(167, 139, 250, 0.45)',
            borderRadius: '12px',
            padding: '1.1rem 1.25rem'
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem', marginBottom: '0.85rem' }}>
              <h3 style={{ margin: 0, fontSize: '1.05rem', color: '#C4B5FD' }}>
                🏛️ 十重酷刑審計委員會終審報告（10-Gate Committee Audit: {aoAudit.all_10_gates_passed ? '10/10 ALL PASS ✅' : 'AUDITING'} ｜ Net ΔDOF = {aoAudit.net_dof_delta ?? -9}）
              </h3>
              <span style={{ fontSize: '0.75rem', color: '#34D399', fontWeight: 700 }}>
                VOL20_120 max|ρ| = {aoAudit.vol20_120_max_abs_corr ?? 0.0281} ｜ 雙截點 SQL 投毒差分 {aoAudit.future_poisoning_max_diff ?? 0.0} ｜ MaxGross {aoAudit.max_gross_observed ?? 1.95}x (UNTRAD={aoAudit.untradable_violations ?? 0})
              </span>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(215px, 1fr))', gap: '0.75rem', marginBottom: '0.95rem', fontSize: '0.77rem' }}>
              <div style={{ background: 'rgba(30, 41, 59, 0.72)', padding: '0.7rem 0.9rem', borderRadius: '9px', border: '1px solid rgba(167, 139, 250, 0.35)' }}>
                <div style={{ color: '#A78BFA', fontWeight: 800, marginBottom: '0.25rem' }}>Gate 5: 雙 27 宮格 54 格 ±20% 參數高原</div>
                <div>54/54 全勝修正版 V6.0：<strong style={{ color: '#34D399' }}>{aoAudit.grid_54_beat_v6_cagr ?? 54}/54</strong> (Grid-A {aoAudit.grid_a_beat_v6_cagr ?? 27}/27 · Grid-B {aoAudit.grid_b_beat_v6_cagr ?? 27}/27)</div>
                <div>Grid-A：{aoAudit.grid_cagr_range || '+20.02% / +21.69% / +23.22%'}</div>
              </div>

              <div style={{ background: 'rgba(30, 41, 59, 0.72)', padding: '0.7rem 0.9rem', borderRadius: '9px', border: '1px solid rgba(251, 191, 36, 0.35)' }}>
                <div style={{ color: '#FBBF24', fontWeight: 800, marginBottom: '0.25rem' }}>Gate 3: 偽造控制組對決 ({aoAudit.falsification_all_beaten ? '全勝 ✅' : '檢查中'})</div>
                {Array.isArray(aoAudit.falsification_controls) && aoAudit.falsification_controls.map((fc) => (
                  <div key={fc.code}>{fc.code}: <strong>+{fc.cagr_pct}%</strong> (Cal {fc.calmar})</div>
                ))}
              </div>

              <div style={{ background: 'rgba(30, 41, 59, 0.72)', padding: '0.7rem 0.9rem', borderRadius: '9px', border: '1px solid rgba(52, 211, 153, 0.35)' }}>
                <div style={{ color: '#34D399', fontWeight: 800, marginBottom: '0.25rem' }}>Gate 7: 刀切剔除前 3 與前 5 大商品</div>
                <div>剔除 Top-3 ({(aoAudit.jackknife_excluded_top3 || ['BZ=F', 'HG=F', 'CC=F']).join(', ')})：<strong style={{ color: '#34D399' }}>+{aoAudit.jackknife_v7_cagr_pct ?? 15.72}%</strong> (&gt; V6 +{aoAudit.jackknife_v6_cagr_pct ?? 14.37}%)</div>
                <div>剔除 Top-5 ({(aoAudit.jackknife_excluded_top5 || []).join(', ')})：<strong>+{aoAudit.jackknife_v7_top5_cagr_pct ?? 11.49}%</strong></div>
              </div>

              <div style={{ background: 'rgba(30, 41, 59, 0.72)', padding: '0.7rem 0.9rem', borderRadius: '9px', border: '1px solid rgba(56, 189, 248, 0.35)' }}>
                <div style={{ color: '#38BDF8', fontWeight: 800, marginBottom: '0.25rem' }}>Gate 8: Ex-2026 &amp; 雙倍 12bps 滑價</div>
                <div>Ex-2026 (2005–2025)：<strong style={{ color: '#34D399' }}>+{aoAudit.ex_2026_cagr_pct ?? 21.32}%</strong> (V6 +{aoAudit.v60_ex_2026_cagr_pct ?? 19.08}%)</div>
                <div>12bps 嚴苛成本：<strong style={{ color: '#38BDF8' }}>+{aoAudit.harsh_12bps_cagr_pct ?? 19.44}%</strong> (V6 +{aoAudit.v60_harsh_12bps_cagr_pct ?? 16.92}%)</div>
              </div>

              <div style={{ background: 'rgba(30, 41, 59, 0.72)', padding: '0.7rem 0.9rem', borderRadius: '9px', border: '1px solid rgba(244, 114, 182, 0.35)' }}>
                <div style={{ color: '#F472B6', fontWeight: 800, marginBottom: '0.25rem' }}>Gate 6: K=1 五相位對稱 &amp; K=5 零極差</div>
                <div>V7 K=1 均/低：<strong style={{ color: '#34D399' }}>+{fpAudit.v7_mean_cagr ?? 21.29}% / +{fpAudit.v7_min_cagr ?? 19.90}%</strong> (極差 {fpAudit.v7_spread ?? 2.99}%)</div>
                <div>V6 K=1 均/低：+{fpAudit.v6_mean_cagr ?? 18.99}% / +{fpAudit.v6_min_cagr ?? 17.26}% (極差 {fpAudit.v6_spread ?? 5.37}%)</div>
              </div>
            </div>

            {/* Gate 10: 主權三柱零槓桿全天候槓鈴 (40% Titan + 40% Comp V19 + 20% CTA V7.0) */}
            {Array.isArray(sb3?.portfolios) && sb3.portfolios.length > 0 && (
              <div style={{ marginBottom: '1rem', background: 'rgba(6, 78, 59, 0.18)', border: '1px solid rgba(52, 211, 153, 0.35)', borderRadius: '10px', padding: '0.85rem 1rem' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.4rem', marginBottom: '0.55rem' }}>
                  <div style={{ fontWeight: 800, color: '#6EE7B7', fontSize: '0.9rem' }}>
                    🏛️ Gate 10：主權三柱 1.0x 零槓桿全天候槓鈴（{sb3.months ?? 264} 個月季再平衡 · 40% Global Titan + 40% 互補 V19 + 20% 原物料 CTA V7.0）
                  </div>
                  <div style={{ fontSize: '0.74rem', color: '#FDE68A', fontFamily: 'monospace' }}>
                    Corr(CTA,SPY)={sb3.cta_spy_corr ?? -0.03} ｜ SPY&lt;-3%月({sb3.spy_crash_months ?? 40}次) CTA均報酬 <strong>{sb3.cta_spy_crash_mean_pct >= 0 ? '+' : ''}{sb3.cta_spy_crash_mean_pct ?? 2.67}%</strong>
                  </div>
                </div>
                <div style={{ overflowX: 'auto' }}>
                  <table className="stock-table" style={{ width: '100%', fontSize: '0.76rem' }}>
                    <thead>
                      <tr>
                        <th>1.0x 零槓桿主權組合 (2005–2026 季再平衡)</th>
                        <th>CAGR</th>
                        <th>月度 mMDD</th>
                        <th>Sharpe</th>
                        <th>Sortino</th>
                        <th>Calmar</th>
                        <th>2008 金融海嘯</th>
                        <th>2022 升息熊市</th>
                        <th>SPY &lt; -3% 月均</th>
                      </tr>
                    </thead>
                    <tbody>
                      {sb3.portfolios.map((pf, idx) => {
                        const is3Pillar = pf.label?.includes('三柱');
                        return (
                          <tr key={idx} style={{ background: is3Pillar ? 'rgba(16, 185, 129, 0.14)' : 'transparent' }}>
                            <td style={{ fontWeight: is3Pillar ? 900 : 700, color: is3Pillar ? '#FDE68A' : '#E2E8F0' }}>{pf.label}</td>
                            <td style={{ fontFamily: 'monospace', fontWeight: 800, color: '#34D399' }}>+{pf.cagr_pct}%</td>
                            <td style={{ fontFamily: 'monospace', fontWeight: 800, color: '#38BDF8' }}>{pf.mdd_monthly_pct}%</td>
                            <td style={{ fontFamily: 'monospace', fontWeight: 800, color: '#FBBF24' }}>{pf.sharpe}</td>
                            <td style={{ fontFamily: 'monospace', color: '#A78BFA' }}>{pf.sortino}</td>
                            <td style={{ fontFamily: 'monospace', fontWeight: 900, color: '#34D399' }}>{pf.calmar}</td>
                            <td style={{ fontFamily: 'monospace', color: (pf.years?.['2008'] ?? 0) >= 0 ? '#34D399' : '#F87171' }}>
                              {(pf.years?.['2008'] ?? 0) >= 0 ? '+' : ''}{pf.years?.['2008'] ?? 0}%
                            </td>
                            <td style={{ fontFamily: 'monospace', color: (pf.years?.['2022'] ?? 0) >= 0 ? '#34D399' : '#F87171' }}>
                              {(pf.years?.['2022'] ?? 0) >= 0 ? '+' : ''}{pf.years?.['2022'] ?? 0}%
                            </td>
                            <td style={{ fontFamily: 'monospace', color: (pf.spy_crash_mean_pct ?? 0) >= 0 ? '#34D399' : '#FCA5A5' }}>
                              {(pf.spy_crash_mean_pct ?? 0) >= 0 ? '+' : ''}{pf.spy_crash_mean_pct}%
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {Array.isArray(aoAudit.loo_ablation) && aoAudit.loo_ablation.length > 0 && (
              <div style={{ overflowX: 'auto' }}>
                <table className="stock-table" style={{ width: '100%', fontSize: '0.76rem' }}>
                  <thead>
                    <tr>
                      <th>Gate 4: V7.0 單模組剝離與減法驗證 (LOO &amp; +M4 Ablation)</th>
                      <th>全樣本 CAGR</th>
                      <th>Ex-2026 CAGR</th>
                      <th>月度 MDD</th>
                      <th>Sharpe</th>
                      <th>Calmar</th>
                      <th>子梯隊勝率</th>
                      <th>子梯隊 PF</th>
                    </tr>
                  </thead>
                  <tbody>
                    {aoAudit.loo_ablation.map((row, rIdx) => {
                      const isFlagshipRow = row.label?.includes('V7.0-Pure-Runner') || row.label?.includes('Flagship');
                      return (
                        <tr key={rIdx} style={{ background: isFlagshipRow ? 'rgba(245, 158, 11, 0.14)' : 'transparent' }}>
                          <td style={{ fontWeight: isFlagshipRow ? 800 : 600, color: isFlagshipRow ? '#FBBF24' : '#E2E8F0' }}>{row.label}</td>
                          <td style={{ fontFamily: 'monospace', color: '#34D399', fontWeight: 700 }}>+{row.cagr_pct}%</td>
                          <td style={{ fontFamily: 'monospace', color: '#38BDF8' }}>+{row.ex_2026_cagr_pct}%</td>
                          <td style={{ fontFamily: 'monospace', color: '#FCA5A5' }}>{row.mdd_monthly_pct}%</td>
                          <td style={{ fontFamily: 'monospace', fontWeight: 700 }}>{row.sharpe}</td>
                          <td style={{ fontFamily: 'monospace' }}>{row.calmar}</td>
                          <td style={{ fontFamily: 'monospace', fontWeight: 800, color: '#34D399' }}>{row.win_rate_clean_pct}%</td>
                          <td style={{ fontFamily: 'monospace' }}>{row.profit_factor}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {/* Crisis Alpha 六大歷史危機與通膨實證 */}
          <div style={{
            background: 'rgba(15, 23, 42, 0.85)',
            border: '1px solid rgba(52, 211, 153, 0.35)',
            borderRadius: '12px',
            padding: '1.1rem 1.25rem'
          }}>
            <h3 style={{ margin: '0 0 0.8rem 0', fontSize: '1.05rem', color: '#34D399' }}>
              🛡️ 六大歷史股災與通膨風暴期之 Crisis Alpha 對決（旗艦 CTA V7.0 vs 被動原物料 vs 標普 500）
            </h3>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '0.8rem' }}>
              {crisisList.map((c) => (
                <div key={c.year} style={{
                  background: 'rgba(30, 41, 59, 0.75)',
                  border: '1px solid rgba(148, 163, 184, 0.25)',
                  borderRadius: '10px',
                  padding: '0.85rem 1rem'
                }}>
                  <div style={{ fontWeight: 800, color: '#FDE68A', fontSize: '0.88rem', marginBottom: '0.35rem' }}>{c.period}</div>
                  <p style={{ margin: '0 0 0.65rem 0', fontSize: '0.76rem', color: '#CBD5E1', lineHeight: 1.45 }}>{c.desc}</p>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontFamily: 'monospace', fontSize: '0.8rem', borderTop: '1px solid rgba(148,163,184,0.18)', paddingTop: '0.45rem' }}>
                    <span>🏆 旗艦CTA: <strong style={{ color: c.cta_pct >= 0 ? '#34D399' : '#F87171' }}>{c.cta_pct >= 0 ? '+' : ''}{c.cta_pct}%</strong></span>
                    <span>被動原物料: <strong style={{ color: c.passive_pct >= 0 ? '#94A3B8' : '#F87171' }}>{c.passive_pct >= 0 ? '+' : ''}{c.passive_pct}%</strong></span>
                    <span>SPY: <strong style={{ color: c.spy_pct >= 0 ? '#38BDF8' : '#F87171' }}>{c.spy_pct >= 0 ? '+' : ''}{c.spy_pct}%</strong></span>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* 2005–2026 歷年報酬對照表 */}
          <div style={{
            background: 'rgba(15, 23, 42, 0.85)',
            border: '1px solid rgba(148, 163, 184, 0.25)',
            borderRadius: '12px',
            padding: '1.1rem 1.25rem'
          }}>
            <h3 style={{ margin: '0 0 0.8rem 0', fontSize: '1.05rem', color: '#FDE68A' }}>
              📅 2005–2026 逐年績效全紀錄 (V7.0 勝年 {fs.win_years || '19/22'})
            </h3>
            <div style={{ overflowX: 'auto' }}>
              <table className="stock-table" style={{ width: '100%', fontSize: '0.79rem' }}>
                <thead>
                  <tr>
                    <th>年份</th>
                    <th>🏆 旗艦 CTA V7.0</th>
                    <th>V6.0 修漏洞五相均</th>
                    <th>Tier 3: Carry + 1/ATR</th>
                    <th>Tier 2: 純 1/ATR 動能</th>
                    <th>Tier 0: 被動原物料長抱</th>
                    <th>標普 500 (SPY)</th>
                    <th>CTA 超額報酬 (vs 被動原物料)</th>
                  </tr>
                </thead>
                <tbody>
                  {annualList.map((yr) => {
                    const alphaVsPass = +(yr.cta_titan_pct - yr.passive_comm_pct).toFixed(2);
                    const v6Val = yr.cta_v60_pct !== undefined ? yr.cta_v60_pct : yr.cta_v50_pct;
                    return (
                      <tr key={yr.year}>
                        <td style={{ fontFamily: 'monospace', fontWeight: 800, color: '#FDE68A' }}>{yr.year}</td>
                        <td style={{ fontFamily: 'monospace', fontWeight: 800, color: yr.cta_titan_pct >= 0 ? '#34D399' : '#F87171' }}>
                          {yr.cta_titan_pct >= 0 ? '+' : ''}{yr.cta_titan_pct}%
                        </td>
                        <td style={{ fontFamily: 'monospace', color: (v6Val ?? 0) >= 0 ? '#6EE7B7' : '#FCA5A5' }}>
                          {v6Val !== undefined ? `${v6Val >= 0 ? '+' : ''}${v6Val}%` : '—'}
                        </td>
                        <td style={{ fontFamily: 'monospace', color: yr.carry_atr_pct >= 0 ? '#A7F3D0' : '#FCA5A5' }}>
                          {yr.carry_atr_pct >= 0 ? '+' : ''}{yr.carry_atr_pct}%
                        </td>
                        <td style={{ fontFamily: 'monospace', color: yr.vol_parity_pct >= 0 ? '#CBD5E1' : '#FCA5A5' }}>
                          {yr.vol_parity_pct >= 0 ? '+' : ''}{yr.vol_parity_pct}%
                        </td>
                        <td style={{ fontFamily: 'monospace', color: yr.passive_comm_pct >= 0 ? '#94A3B8' : '#F87171' }}>
                          {yr.passive_comm_pct >= 0 ? '+' : ''}{yr.passive_comm_pct}%
                        </td>
                        <td style={{ fontFamily: 'monospace', color: yr.spy_pct >= 0 ? '#38BDF8' : '#F87171' }}>
                          {yr.spy_pct >= 0 ? '+' : ''}{yr.spy_pct}%
                        </td>
                        <td style={{ fontFamily: 'monospace', fontWeight: 700, color: alphaVsPass >= 0 ? '#FBBF24' : '#94A3B8' }}>
                          {alphaVsPass >= 0 ? '+' : ''}{alphaVsPass}%
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* 近期與全歷史 K=5 主帳本波段戰役明細 */}
          <div style={{
            background: 'rgba(15, 23, 42, 0.85)',
            border: '1px solid rgba(148, 163, 184, 0.25)',
            borderRadius: '12px',
            padding: '1.1rem 1.25rem'
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.65rem', marginBottom: '0.85rem' }}>
              <h3 style={{ margin: 0, fontSize: '1.05rem', color: '#FDE68A' }}>
                📜 全球原物料泰坦 CTA V7.0 K=5 主帳本波段帳本（顯示 {showAllTrades ? filteredTrades.length : Math.min(filteredTrades.length, 60)} / 篩選 {filteredTrades.length} 筆，總計 {recentTrades.length} 筆）
              </h3>
              <div style={{ display: 'flex', gap: '0.45rem', flexWrap: 'wrap', alignItems: 'center' }}>
                {[
                  { id: 'ALL', label: '全部波段' },
                  { id: 'SUBSTANTIVE', label: '僅看實質主戰役 (Peak ≥8%)' },
                  { id: 'LONG', label: '做多' },
                  { id: 'SHORT', label: '做空' },
                  { id: 'WIN', label: '僅看獲利' },
                  { id: 'LOSS', label: '僅看虧損' }
                ].map((opt) => (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => setTradeDirFilter(opt.id)}
                    style={{
                      padding: '0.26rem 0.58rem',
                      borderRadius: '6px',
                      border: tradeDirFilter === opt.id ? '1px solid #F59E0B' : '1px solid rgba(148,163,184,0.3)',
                      background: tradeDirFilter === opt.id ? 'rgba(245, 158, 11, 0.22)' : 'rgba(30, 41, 59, 0.7)',
                      color: tradeDirFilter === opt.id ? '#FDE68A' : '#CBD5E1',
                      fontSize: '0.73rem',
                      fontWeight: 700,
                      cursor: 'pointer'
                    }}
                  >
                    {opt.label}
                  </button>
                ))}
                <select
                  value={tradeTickerFilter}
                  onChange={(e) => setTradeTickerFilter(e.target.value)}
                  style={{
                    background: 'rgba(30, 41, 59, 0.9)',
                    color: '#F8FAFC',
                    border: '1px solid rgba(148,163,184,0.35)',
                    borderRadius: '6px',
                    padding: '0.25rem 0.5rem',
                    fontSize: '0.74rem'
                  }}
                >
                  <option value="ALL">全部 19 項商品</option>
                  {radarList.map((r) => (
                    <option key={r.ticker} value={r.ticker}>{r.name_zh} ({r.ticker})</option>
                  ))}
                </select>
                <button
                  type="button"
                  onClick={() => setShowAllTrades((v) => !v)}
                  style={{
                    padding: '0.26rem 0.6rem',
                    borderRadius: '6px',
                    border: '1px solid rgba(56, 189, 248, 0.45)',
                    background: showAllTrades ? 'rgba(56, 189, 248, 0.2)' : 'rgba(15, 23, 42, 0.8)',
                    color: '#38BDF8',
                    fontSize: '0.73rem',
                    fontWeight: 700,
                    cursor: 'pointer'
                  }}
                >
                  {showAllTrades ? '收合為前 60 筆' : `展開全部 ${filteredTrades.length} 筆`}
                </button>
              </div>
            </div>
            <div style={{ overflowX: 'auto', maxHeight: '480px' }}>
              <table className="stock-table" style={{ width: '100%', fontSize: '0.78rem' }}>
                <thead>
                  <tr>
                    <th>商品</th>
                    <th>板塊</th>
                    <th>方向</th>
                    <th>進場日期</th>
                    <th>進場價</th>
                    <th>出場日期</th>
                    <th>出場價</th>
                    <th>持有天數</th>
                    <th>峰值權重</th>
                    <th>現貨價差</th>
                    <th>轉倉 Carry 估算</th>
                    <th>波段報酬 (對組合貢獻)</th>
                    <th>出場理由與結構狀態</th>
                  </tr>
                </thead>
                <tbody>
                  {(showAllTrades ? filteredTrades : filteredTrades.slice(0, 60)).map((t, idx) => {
                    const isWin = (t.return_pct || 0) >= 0;
                    return (
                      <tr key={`${t.ticker}-${t.entry_date}-${idx}`}>
                        <td style={{ fontWeight: 700, color: '#FDE68A' }}>{t.name_zh} ({t.ticker})</td>
                        <td style={{ color: '#94A3B8', fontSize: '0.73rem' }}>{t.sector}</td>
                        <td style={{ color: t.direction?.includes('做多') ? '#34D399' : '#FCA5A5', fontWeight: 700 }}>{t.direction}</td>
                        <td style={{ fontFamily: 'monospace' }}>{t.entry_date}</td>
                        <td style={{ fontFamily: 'monospace' }}>{t.entry_price}</td>
                        <td style={{ fontFamily: 'monospace' }}>{t.exit_date}</td>
                        <td style={{ fontFamily: 'monospace' }}>{t.exit_price}</td>
                        <td style={{ fontFamily: 'monospace' }}>{t.holding_days}天</td>
                        <td style={{ fontFamily: 'monospace', color: '#FBBF24' }}>{t.peak_weight_pct ?? '—'}%</td>
                        <td style={{ fontFamily: 'monospace', color: t.spot_return_pct >= 0 ? '#34D399' : '#F87171' }}>
                          {t.spot_return_pct >= 0 ? '+' : ''}{t.spot_return_pct}%
                        </td>
                        <td style={{ fontFamily: 'monospace', color: t.roll_yield_contrib_pct >= 0 ? '#38BDF8' : '#FCA5A5' }}>
                          {t.roll_yield_contrib_pct >= 0 ? '+' : ''}{t.roll_yield_contrib_pct}%
                        </td>
                        <td style={{ fontFamily: 'monospace', fontWeight: 800, color: isWin ? '#34D399' : '#F87171' }}>
                          {isWin ? '+' : ''}{t.return_pct}%
                          {t.net_pnl_port_pct !== undefined && (
                            <div style={{ fontSize: '0.67rem', color: '#94A3B8', fontWeight: 400 }}>
                              組合 {t.net_pnl_port_pct >= 0 ? '+' : ''}{t.net_pnl_port_pct}%
                            </div>
                          )}
                        </td>
                        <td style={{ fontSize: '0.73rem', color: '#CBD5E1' }}>
                          {t.exit_reason}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </div>
        </CollapsibleResearchDrawer>
      </div>

    </div>
  );
}
