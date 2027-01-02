import React, { useState, useEffect, useMemo, useRef } from 'react';
import defaultData from '../data/defaultFactorObservatoryData.json';
import { apiGetFactorObservatoryDashboard } from '../api';

const fmtSigned = (v, d = 3) => {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return '--';
  const n = Number(v);
  return `${n >= 0 ? '+' : ''}${n.toFixed(d)}`;
};

const fmtPct = (v, d = 2, plus = true) => {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return '--';
  const n = Number(v);
  return `${plus && n > 0 ? '+' : ''}${n.toFixed(d)}%`;
};

const colorForIc = (v) => {
  const n = Number(v);
  if (!Number.isFinite(n)) return '#94A3B8';
  if (n >= 0.05) return '#34D399';
  if (n >= 0.015) return '#6EE7B7';
  if (n > -0.015) return '#CBD5E1';
  if (n > -0.05) return '#FBBF24';
  return '#F87171';
};

const colorForPctBar = (p) => {
  const n = Number(p);
  if (n >= 65) return '#34D399';
  if (n >= 28) return '#60A5FA';
  if (n >= 12) return '#FBBF24';
  return '#F87171';
};

export default function FactorObservatoryDashboard() {
  const [data, setData] = useState(defaultData);
  const [sourceBadge, setSourceBadge] = useState('snapshot');
  const [loading, setLoading] = useState(false);

  const [panelTab, setPanelTab] = useState('ALL'); // 'ALL' | 'R28' | 'V24'
  const [v24Horizon, setV24Horizon] = useState('h42'); // 'h42' | 'h21'
  const [selectedFactorId, setSelectedFactorId] = useState('s_g5_open');
  const [chartWindow, setChartWindow] = useState('5y'); // '3y' | '5y' | 'all'
  const [hoverIdx, setHoverIdx] = useState(null);
  const svgRef = useRef(null);

  const refreshData = async (forceRefresh = false) => {
    setLoading(true);
    try {
      const res = await apiGetFactorObservatoryDashboard(forceRefresh);
      if (res && res.status === 'ok') {
        setData(res);
        setSourceBadge(res._source || 'local_api');
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    refreshData(false);
  }, []);

  const r28List = useMemo(() => (data?.r28_factors || []).filter((f) => !f.insufficient), [data]);
  const v24List = useMemo(() => {
    const raw = v24Horizon === 'h21' ? data?.v24_factors_h21 : data?.v24_factors_h42;
    return (raw || []).filter((f) => !f.insufficient);
  }, [data, v24Horizon]);

  const visibleFactors = useMemo(() => {
    if (panelTab === 'R28') return r28List;
    if (panelTab === 'V24') return v24List;
    return [...r28List, ...v24List];
  }, [panelTab, r28List, v24List]);

  const selectedFactor = useMemo(() => {
    return (
      visibleFactors.find((f) => f.id === selectedFactorId) ||
      [...r28List, ...v24List].find((f) => f.id === selectedFactorId) ||
      visibleFactors[0] ||
      r28List[0] ||
      null
    );
  }, [visibleFactors, r28List, v24List, selectedFactorId]);

  const chartSeries = useMemo(() => {
    const raw = selectedFactor?.series || [];
    if (raw.length < 4) return [];
    const lastDt = raw[raw.length - 1].d;
    const endYear = Number(String(lastDt).slice(0, 4)) || 2026;
    if (chartWindow === '3y') {
      const cut = `${endYear - 3}${String(lastDt).slice(4)}`;
      return raw.filter((pt) => pt.d >= cut);
    }
    if (chartWindow === '5y') {
      const cut = `${endYear - 5}${String(lastDt).slice(4)}`;
      return raw.filter((pt) => pt.d >= cut);
    }
    return raw;
  }, [selectedFactor, chartWindow]);

  const verdictCounts = data?.verdict_counts || { STRONG: 0, HEALTHY: 0, PAUSE: 0, REVERSAL: 0, DECAY: 0 };
  const summaryR28 = data?.summary_cards?.r28 || {};
  const summaryV24 = data?.summary_cards?.v24 || {};
  const redlines = data?.summary_cards?.redlines || [];
  const barbell = data?.barbell_attribution || {};
  const splitFixes = data?.split_guard_events || [];

  const decayFactors = useMemo(() => {
    return [...r28List, ...(data?.v24_factors_h42 || [])].filter((f) => f?.verdict?.code === 'DECAY');
  }, [r28List, data]);

  const renderCumulativeIcSvg = () => {
    if (!selectedFactor || chartSeries.length < 4) {
      return <div style={{ padding: '2rem', textAlign: 'center', color: '#94A3B8' }}>暫無足夠曲線資料</div>;
    }

    const W = 920;
    const H = 290;
    const padL = 56;
    const padR = 54;
    const padT = 20;
    const padB = 34;
    const iw = W - padL - padR;
    const ih = H - padT - padB;

    const baseCum = chartSeries[0].cum;
    const cumVals = chartSeries.map((pt) => pt.cum - baseCum);
    const barVals = chartSeries.map((pt) => pt.r6);

    const cumMin = Math.min(...cumVals, 0);
    const cumMax = Math.max(...cumVals, 0.05);
    const cumPad = (cumMax - cumMin) * 0.1 || 0.2;
    const yCumLo = cumMin - cumPad;
    const yCumHi = cumMax + cumPad;

    const barAbsMax = Math.max(...barVals.map((v) => Math.abs(v)), 0.05) * 1.15;

    const xAt = (i) => padL + (i / Math.max(chartSeries.length - 1, 1)) * iw;
    const yCumAt = (v) => padT + (1 - (v - yCumLo) / Math.max(yCumHi - yCumLo, 1e-6)) * ih;
    const yBarAt = (v) => padT + (1 - (v + barAbsMax) / (2 * barAbsMax)) * ih;
    const zeroBarY = yBarAt(0);

    const linePath = cumVals
      .map((v, i) => `${i === 0 ? 'M' : 'L'}${xAt(i).toFixed(1)},${yCumAt(v).toFixed(1)}`)
      .join(' ');
    const barW = Math.max(1.5, iw / chartSeries.length - 1.2);

    const handleMove = (e) => {
      if (!svgRef.current) return;
      const rect = svgRef.current.getBoundingClientRect();
      const relX = ((e.clientX - rect.left) / rect.width) * W;
      const idx = Math.round(((relX - padL) / iw) * (chartSeries.length - 1));
      if (idx >= 0 && idx < chartSeries.length) setHoverIdx(idx);
    };

    const hPt = hoverIdx !== null && chartSeries[hoverIdx] ? chartSeries[hoverIdx] : null;
    const hCumRel = hPt ? hPt.cum - baseCum : 0;

    return (
      <div style={{ position: 'relative' }}>
        <svg
          ref={svgRef}
          viewBox={`0 0 ${W} ${H}`}
          style={{ width: '100%', height: 'auto', display: 'block', background: 'rgba(2, 6, 23, 0.55)', borderRadius: '8px', border: '1px solid rgba(148,163,184,0.16)' }}
          onMouseMove={handleMove}
          onMouseLeave={() => setHoverIdx(null)}
        >
          {/* Zero baseline for Rolling 6M IC bars */}
          <line x1={padL} x2={W - padR} y1={zeroBarY} y2={zeroBarY} stroke="rgba(148,163,184,0.28)" strokeDasharray="4,4" />
          {/* Left Y ticks (Cumulative IC) */}
          {[yCumLo, (yCumLo + yCumHi) / 2, yCumHi].map((tv, i) => (
            <g key={`yl_${i}`}>
              <line x1={padL} x2={W - padR} y1={yCumAt(tv)} y2={yCumAt(tv)} stroke="rgba(255,255,255,0.05)" />
              <text x={padL - 8} y={yCumAt(tv) + 4} textAnchor="end" fontSize="10" fill="#7DD3FC" fontFamily="monospace">
                {tv >= 0 ? `+${tv.toFixed(1)}` : tv.toFixed(1)}
              </text>
            </g>
          ))}
          {/* Right Y ticks (Rolling 6M IC) */}
          {[-barAbsMax, 0, barAbsMax].map((tv, i) => (
            <text key={`yr_${i}`} x={W - padR + 8} y={yBarAt(tv) + 4} textAnchor="start" fontSize="10" fill="#94A3B8" fontFamily="monospace">
              {tv >= 0 ? `+${tv.toFixed(2)}` : tv.toFixed(2)}
            </text>
          ))}
          {/* Rolling 6M IC bars */}
          {barVals.map((bv, i) => {
            const x = xAt(i) - barW / 2;
            const yTop = bv >= 0 ? yBarAt(bv) : zeroBarY;
            const bh = Math.max(1, Math.abs(yBarAt(bv) - zeroBarY));
            return (
              <rect
                key={`b_${i}`}
                x={x.toFixed(1)}
                y={yTop.toFixed(1)}
                width={barW.toFixed(1)}
                height={bh.toFixed(1)}
                fill={bv >= 0 ? 'rgba(52, 211, 153, 0.30)' : 'rgba(248, 113, 113, 0.34)'}
              />
            );
          })}
          {/* Cumulative IC line */}
          <path d={linePath} fill="none" stroke="#38BDF8" strokeWidth="2.3" />
          {/* X labels */}
          {[0, Math.floor(chartSeries.length / 4), Math.floor(chartSeries.length / 2), Math.floor((chartSeries.length * 3) / 4), chartSeries.length - 1].map((idx, i) => (
            <text key={`xl_${i}`} x={xAt(idx)} y={H - 10} textAnchor="middle" fontSize="10" fill="#94A3B8" fontFamily="monospace">
              {String(chartSeries[idx]?.d || '').slice(0, 7)}
            </text>
          ))}
          {/* Hover crosshair */}
          {hPt && (
            <g>
              <line x1={xAt(hoverIdx)} x2={xAt(hoverIdx)} y1={padT} y2={H - padB} stroke="rgba(253,224,71,0.55)" strokeDasharray="3,3" />
              <circle cx={xAt(hoverIdx)} cy={yCumAt(hCumRel)} r="4" fill="#FDE047" stroke="#0F172A" strokeWidth="1.5" />
            </g>
          )}
        </svg>
        {hPt && (
          <div style={{
            position: 'absolute',
            top: '8px',
            left: '64px',
            background: 'rgba(15, 23, 42, 0.92)',
            border: '1px solid rgba(56,189,248,0.45)',
            borderRadius: '6px',
            padding: '5px 10px',
            fontSize: '0.73rem',
            fontFamily: 'monospace',
            color: '#F8FAFC',
            pointerEvents: 'none',
          }}>
            <strong>{hPt.d}</strong> ｜ 累積 IC: <span style={{ color: '#7DD3FC' }}>{fmtSigned(hCumRel, 2)}</span> ｜ 當期 IC: <span style={{ color: colorForIc(hPt.ic) }}>{fmtSigned(hPt.ic, 3)}</span> ｜ 滾動6M: <span style={{ color: colorForIc(hPt.r6) }}>{fmtSigned(hPt.r6, 3)}</span> ｜ Top分位超額: <span style={{ color: hPt.sp >= 0 ? '#34D399' : '#F87171' }}>{fmtPct(hPt.sp, 2)}</span>
          </div>
        )}
      </div>
    );
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.1rem' }}>
      {/* Top Status Strip */}
      <div className="glass-card" style={{ padding: '1rem 1.2rem', borderTop: '3px solid #38BDF8', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem' }}>
        <div>
          <h3 style={{ margin: 0, color: '#7DD3FC', fontSize: '1.18rem', display: 'flex', alignItems: 'center', gap: '0.45rem', flexWrap: 'wrap' }}>
            🧬 雙旗艦因子失效觀測雷達（R29-CASH0 × V24_T24_SeqCat）
            <span style={{ fontSize: '0.7rem', padding: '2px 8px', borderRadius: '99px', background: 'rgba(16,185,129,0.18)', color: '#6EE7B7', border: '1px solid rgba(16,185,129,0.38)' }}>
              100% Gen-2 PIT 零偏誤唯讀健檢
            </span>
          </h3>
          <div style={{ fontSize: '0.75rem', color: '#94A3B8', marginTop: '0.25rem', display: 'flex', gap: '0.8rem', flexWrap: 'wrap' }}>
            <span>R29 行情至 <code style={{ color: '#E2E8F0' }}>{data?.latest_gs_date || '--'}</code></span>
            <span>V24 快取至 <code style={{ color: '#E2E8F0' }}>{data?.latest_v24_date || '--'}</code></span>
            <span>
              資料源：<code>{sourceBadge === 'local_api' ? '本機 API' : sourceBadge === 'supabase_cache' ? 'Supabase 雲端' : '靜態快照'}</code>
            </span>
            {splitFixes.length > 0 && (
              <span style={{ color: '#FDE047' }}>
                拆股自動校正：{splitFixes.map((e) => `${e.ticker} ${e.ratio} (${e.date})`).join('、')}
              </span>
            )}
          </div>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', flexWrap: 'wrap' }}>
          {[
            ['STRONG', '🟢 強勢', '#34D399'],
            ['HEALTHY', '🔵 正常', '#60A5FA'],
            ['PAUSE', '🟡 休眠', '#FBBF24'],
            ['REVERSAL', '🔴 反轉', '#F87171'],
            ['DECAY', '⚫ 衰退', '#CBD5E1'],
          ].map(([k, lbl, col]) => (
            <span key={k} style={{ fontSize: '0.72rem', fontFamily: 'monospace', padding: '3px 7px', borderRadius: '6px', background: 'rgba(15,23,42,0.75)', border: '1px solid rgba(148,163,184,0.2)', color: col, fontWeight: 'bold' }}>
              {lbl} {verdictCounts[k] ?? 0}
            </span>
          ))}
          <button
            type="button"
            onClick={() => refreshData(true)}
            disabled={loading}
            style={{ background: 'rgba(56,189,248,0.18)', border: '1px solid rgba(56,189,248,0.5)', color: '#7DD3FC', padding: '0.3rem 0.65rem', borderRadius: '6px', fontSize: '0.74rem', fontWeight: 'bold', cursor: 'pointer' }}
          >
            {loading ? '重算中...' : '🔄 重新檢驗'}
          </button>
        </div>
      </div>

      {/* Section 1: 近期失效法醫總診斷 */}
      <div className="glass-card" style={{ padding: '1.05rem 1.15rem', borderTop: '3px solid #F59E0B' }}>
        <h4 style={{ margin: '0 0 0.75rem 0', color: '#FDE047', fontSize: '1.02rem' }}>
          🔬 1. 近期失效法醫總診斷（區分「週期輪動／護盾雙巴」vs「真正結構衰退」）
        </h4>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(290px, 1fr))', gap: '0.85rem' }}>
          {/* Card 1: R28 */}
          <div style={{ background: 'rgba(239,68,68,0.06)', border: '1px solid rgba(248,113,113,0.35)', borderRadius: '8px', padding: '0.85rem' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.4rem' }}>
              <strong style={{ color: '#FCA5A5', fontSize: '0.9rem' }}>🌍 全球主權泰坦 R29-CASH0</strong>
              <span style={{ fontSize: '0.68rem', padding: '2px 6px', borderRadius: '4px', background: 'rgba(245,158,11,0.2)', color: '#FDE047', fontWeight: 'bold' }}>
                實盤曝險 {summaryR28.current_exposure_pct ?? 0}%
              </span>
            </div>
            <div style={{ fontSize: '0.8rem', fontWeight: 'bold', color: '#F8FAFC', marginBottom: '0.35rem' }}>
              {summaryR28.headline}
            </div>
            <p style={{ margin: 0, fontSize: '0.75rem', color: '#CBD5E1', lineHeight: 1.55 }}>
              {summaryR28.detail}
            </p>
            <div style={{ marginTop: '0.5rem', display: 'flex', gap: '0.5rem', flexWrap: 'wrap', fontSize: '0.7rem', fontFamily: 'monospace' }}>
              <span style={{ color: '#F87171' }}>Mom12M 6M: {fmtSigned(summaryR28.mom12m_ic_6m)} (P{summaryR28.mom12m_pct_6m})</span>
              <span style={{ color: '#34D399' }}>IO_5 6M: {fmtSigned(summaryR28.io5_ic_6m)} (P{summaryR28.io5_pct_6m})</span>
            </div>
          </div>

          {/* Card 2: V24 */}
          <div style={{ background: 'rgba(16,185,129,0.06)', border: '1px solid rgba(52,211,153,0.35)', borderRadius: '8px', padding: '0.85rem' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.4rem' }}>
              <strong style={{ color: '#6EE7B7', fontSize: '0.9rem' }}>🛡️ 泰坦互補 V24_SeqCat</strong>
              <span style={{ fontSize: '0.68rem', padding: '2px 6px', borderRadius: '4px', background: 'rgba(16,185,129,0.2)', color: '#6EE7B7', fontWeight: 'bold' }}>
                曝險 {summaryV24.current_exposure_pct ?? 100}%
              </span>
            </div>
            <div style={{ fontSize: '0.8rem', fontWeight: 'bold', color: '#F8FAFC', marginBottom: '0.35rem' }}>
              {summaryV24.headline}
            </div>
            <p style={{ margin: 0, fontSize: '0.75rem', color: '#CBD5E1', lineHeight: 1.55 }}>
              {summaryV24.detail}
            </p>
            <div style={{ marginTop: '0.5rem', display: 'flex', gap: '0.5rem', flexWrap: 'wrap', fontSize: '0.7rem', fontFamily: 'monospace' }}>
              <span style={{ color: '#34D399' }}>TW 合意Z 6M: {fmtSigned(summaryV24.tw_comp_ic_6m)} (P{summaryV24.tw_comp_pct_6m})</span>
              <span style={{ color: '#FBBF24' }}>MA100 距離: {fmtPct(summaryV24.ma100_dist_pct)}</span>
            </div>
          </div>

          {/* Card 3: Barbell & Red Lines */}
          <div style={{ background: 'rgba(99,102,241,0.07)', border: '1px solid rgba(129,140,248,0.38)', borderRadius: '8px', padding: '0.85rem' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.4rem' }}>
              <strong style={{ color: '#A5B4FC', fontSize: '0.9rem' }}>⚖️ 雙旗艦正交槓鈴 &amp; 退場紅線</strong>
              <span style={{ fontSize: '0.68rem', padding: '2px 6px', borderRadius: '4px', background: 'rgba(56,189,248,0.2)', color: '#7DD3FC', fontWeight: 'bold' }}>
                重疊 {barbell.active_overlap_count ?? 0} 檔
              </span>
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.35rem', fontSize: '0.74rem' }}>
              {redlines.map((rl) => (
                <div key={rl.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.4rem', padding: '3px 6px', borderRadius: '5px', background: rl.triggered ? 'rgba(245,158,11,0.14)' : 'rgba(16,185,129,0.10)', border: `1px solid ${rl.triggered ? 'rgba(251,191,36,0.35)' : 'rgba(52,211,153,0.25)'}` }}>
                  <span style={{ color: '#E2E8F0' }}>{rl.triggered ? '⚠️' : '✅'} {rl.label}</span>
                  <strong style={{ fontFamily: 'monospace', color: rl.triggered ? '#FDE047' : '#6EE7B7', whiteSpace: 'nowrap' }}>{rl.current}</strong>
                </div>
              ))}
              <div style={{ fontSize: '0.7rem', color: '#94A3B8', marginTop: '2px', fontFamily: 'monospace' }}>
                6M 相關性: Raw {barbell.correlations?.c_6m?.raw ?? '--'} / ExSPY {barbell.correlations?.c_6m?.ex_spy ?? '--'}（22Y: {barbell.correlations?.c_22y?.raw ?? '--'}）
              </div>
              {decayFactors.length > 0 && (
                <div style={{ fontSize: '0.7rem', color: '#CBD5E1' }}>
                  ℹ️ 觸發結構衰退之單因子：<strong>{decayFactors.map((f) => f.id).join(', ')}</strong>（在 G5 僅佔極小輔助權重，其餘核心因子無結構衰退）
                </div>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Section 2: 全因子滾動 Rank-IC 與 Top 分位超額熱力矩陣 + 互動累積 IC 曲線 */}
      <div className="glass-card" style={{ padding: '1.05rem 1.15rem', borderTop: '3px solid #6366F1' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.6rem', marginBottom: '0.75rem' }}>
          <div>
            <h4 style={{ margin: 0, color: '#A5B4FC', fontSize: '1.04rem' }}>
              📊 2. 全因子滾動 Rank-IC 與 Top 分位超額熱力矩陣（點擊任一列繪製累積 IC 曲線）
            </h4>
            <div style={{ fontSize: '0.73rem', color: '#94A3B8', marginTop: '2px' }}>
              嚴格使用 T+1 開盤成交計算前瞻報酬；R29 採半月 <code>H=15D (Top 5% 超額)</code>，V24 採正交池 <code>Top 10% 超額</code>（可切換 2M 實盤 / 1M 敏捷）。
            </div>
          </div>
          <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap', alignItems: 'center' }}>
            {[
              ['ALL', '🌟 雙戰艦總覽 (21)'],
              ['R28', '🌍 全球泰坦 R29 (12)'],
              ['V24', '🛡️ 泰坦互補 V24 (9)'],
            ].map(([id, lbl]) => (
              <button
                key={id}
                type="button"
                onClick={() => setPanelTab(id)}
                style={{
                  border: `1px solid ${panelTab === id ? '#818CF8' : 'rgba(255,255,255,0.14)'}`,
                  background: panelTab === id ? 'rgba(99,102,241,0.32)' : 'rgba(0,0,0,0.28)',
                  color: panelTab === id ? '#FFF' : '#94A3B8',
                  borderRadius: '6px',
                  padding: '0.26rem 0.62rem',
                  fontSize: '0.73rem',
                  fontWeight: 'bold',
                  cursor: 'pointer',
                }}
              >
                {lbl}
              </button>
            ))}
            {panelTab !== 'R28' && (
              <select
                value={v24Horizon}
                onChange={(e) => setV24Horizon(e.target.value)}
                style={{ background: 'rgba(15,23,42,0.9)', color: '#6EE7B7', border: '1px solid rgba(16,185,129,0.45)', borderRadius: '6px', padding: '0.24rem 0.5rem', fontSize: '0.72rem', fontWeight: 'bold' }}
              >
                <option value="h42">V24 週期: H=2M (42D 實盤)</option>
                <option value="h21">V24 週期: H=1M (21D 敏捷)</option>
              </select>
            )}
          </div>
        </div>

        <div style={{ overflowX: 'auto' }}>
          <table className="custom-table" style={{ width: '100%', fontSize: '0.76rem' }}>
            <thead>
              <tr style={{ background: 'rgba(0,0,0,0.35)' }}>
                <th style={{ width: '78px' }}>策略 / 市場</th>
                <th>因子名稱與權重定位</th>
                <th style={{ textAlign: 'center', width: '112px' }}>當前健康判定</th>
                <th style={{ textAlign: 'right' }}>近 3M IC</th>
                <th style={{ minWidth: '148px' }}>近 6M IC (22Y 分位)</th>
                <th style={{ textAlign: 'right' }}>近 12M IC</th>
                <th style={{ textAlign: 'right' }}>近 3Y IC</th>
                <th style={{ textAlign: 'right' }}>22Y 均 IC (IR / 勝率)</th>
                <th style={{ textAlign: 'right' }}>Top 超額 (3M / 6M / 22Y)</th>
              </tr>
            </thead>
            <tbody>
              {visibleFactors.map((f) => {
                const isSel = selectedFactor?.id === f.id && selectedFactor?.strategy === f.strategy;
                const v = f.verdict || {};
                const pct = Number(f.roll6m_pct || 0);
                return (
                  <tr
                    key={`${f.strategy}_${f.id}_${f.horizon}`}
                    onClick={() => setSelectedFactorId(f.id)}
                    style={{
                      cursor: 'pointer',
                      background: isSel ? 'rgba(56,189,248,0.12)' : 'transparent',
                      outline: isSel ? '1px solid rgba(56,189,248,0.45)' : 'none',
                    }}
                  >
                    <td>
                      <span style={{
                        fontSize: '0.66rem',
                        fontWeight: 'bold',
                        padding: '1px 5px',
                        borderRadius: '4px',
                        background: f.strategy === 'R28' ? 'rgba(59,130,246,0.2)' : f.market === 'TW' ? 'rgba(234,179,8,0.2)' : 'rgba(16,185,129,0.2)',
                        color: f.strategy === 'R28' ? '#93C5FD' : f.market === 'TW' ? '#FDE047' : '#6EE7B7',
                      }}>
                        {f.strategy === 'R28' ? 'R29 全球' : f.market === 'TW' ? 'V24 台股' : 'V24 美股'}
                      </span>
                    </td>
                    <td>
                      <div style={{ fontWeight: 'bold', color: '#F8FAFC' }}>{f.name}</div>
                      <div style={{ fontSize: '0.66rem', color: '#94A3B8' }}>{f.role} ({f.horizon})</div>
                    </td>
                    <td style={{ textAlign: 'center' }}>
                      <span style={{ fontSize: '0.68rem', fontWeight: 'bold', padding: '2px 6px', borderRadius: '4px', background: v.bg, color: v.color, whiteSpace: 'nowrap' }}>
                        {v.badge}
                      </span>
                    </td>
                    <td style={{ textAlign: 'right', fontFamily: 'monospace', fontWeight: 'bold', color: colorForIc(f.ic_3m) }}>
                      {fmtSigned(f.ic_3m)}
                    </td>
                    <td>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontFamily: 'monospace', fontSize: '0.72rem' }}>
                        <strong style={{ color: colorForIc(f.ic_6m) }}>{fmtSigned(f.ic_6m)}</strong>
                        <span style={{ color: colorForPctBar(pct) }}>P{pct.toFixed(1)}</span>
                      </div>
                      <div style={{ width: '100%', height: '5px', background: 'rgba(255,255,255,0.08)', borderRadius: '3px', overflow: 'hidden', marginTop: '3px' }}>
                        <div style={{ width: `${Math.min(100, Math.max(2, pct))}%`, height: '100%', background: colorForPctBar(pct) }} />
                      </div>
                    </td>
                    <td style={{ textAlign: 'right', fontFamily: 'monospace', color: colorForIc(f.ic_12m) }}>
                      {fmtSigned(f.ic_12m)}
                    </td>
                    <td style={{ textAlign: 'right', fontFamily: 'monospace', color: colorForIc(f.ic_3y) }}>
                      {fmtSigned(f.ic_3y)}
                    </td>
                    <td style={{ textAlign: 'right', fontFamily: 'monospace', fontSize: '0.71rem' }}>
                      <div style={{ color: colorForIc(f.ic_22y), fontWeight: 'bold' }}>{fmtSigned(f.ic_22y)}</div>
                      <div style={{ color: '#94A3B8', fontSize: '0.65rem' }}>IR {fmtSigned(f.ic_ir_22y, 2)} / {f.hit_rate_22y}%</div>
                    </td>
                    <td style={{ textAlign: 'right', fontFamily: 'monospace', fontSize: '0.71rem', whiteSpace: 'nowrap' }}>
                      <span style={{ color: f.spread_3m >= 0 ? '#34D399' : '#F87171' }}>{fmtPct(f.spread_3m, 1)}</span>
                      {' / '}
                      <span style={{ color: f.spread_6m >= 0 ? '#34D399' : '#F87171' }}>{fmtPct(f.spread_6m, 1)}</span>
                      {' / '}
                      <span style={{ color: f.spread_22y >= 0 ? '#6EE7B7' : '#FCA5A5' }}>{fmtPct(f.spread_22y, 1)}</span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        {/* Interactive Cumulative IC Chart */}
        {selectedFactor && (
          <div style={{ marginTop: '0.95rem', paddingTop: '0.85rem', borderTop: '1px solid rgba(148,163,184,0.18)' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem', marginBottom: '0.55rem' }}>
              <div>
                <strong style={{ color: '#7DD3FC', fontSize: '0.94rem' }}>
                  📈 累積 Rank-IC 曲線 × 滾動 6M IC 柱狀圖：{selectedFactor.name}
                </strong>
                <span style={{ marginLeft: '0.6rem', fontSize: '0.72rem', color: '#94A3B8' }}>
                  左軸：區間累積 Rank-IC（藍線）｜右軸：滾動 6M 均 IC（綠/紅柱）
                </span>
              </div>
              <div style={{ display: 'flex', gap: '0.35rem' }}>
                {[
                  ['3y', '近 3 年'],
                  ['5y', '近 5 年'],
                  ['all', '全 22 年'],
                ].map(([w, lbl]) => (
                  <button
                    key={w}
                    type="button"
                    onClick={() => setChartWindow(w)}
                    style={{
                      border: `1px solid ${chartWindow === w ? '#38BDF8' : 'rgba(255,255,255,0.15)'}`,
                      background: chartWindow === w ? 'rgba(56,189,248,0.24)' : 'rgba(0,0,0,0.25)',
                      color: chartWindow === w ? '#FFF' : '#94A3B8',
                      borderRadius: '5px',
                      padding: '0.22rem 0.55rem',
                      fontSize: '0.72rem',
                      fontWeight: 'bold',
                      cursor: 'pointer',
                    }}
                  >
                    {lbl}
                  </button>
                ))}
              </div>
            </div>
            {renderCumulativeIcSvg()}
          </div>
        )}
      </div>

      {/* Section 3: 離散排雷濾網「條件期望值」與護盾雙巴歸因 */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(460px, 1fr))', gap: '1rem' }}>
        {/* Left: R28 Discrete Filters + Last 12 Half-Monthly Audit */}
        <div className="glass-card" style={{ padding: '1rem 1.1rem', borderTop: '3px solid #3B82F6', display: 'flex', flexDirection: 'column', gap: '0.9rem' }}>
          <div>
            <h4 style={{ margin: '0 0 0.35rem 0', color: '#93C5FD', fontSize: '0.98rem' }}>
              🛡️ 3A. 全球泰坦 R29 離散排雷濾網「條件期望值」 (5)
            </h4>
            <div style={{ fontSize: '0.71rem', color: '#94A3B8', marginBottom: '0.45rem' }}>
              排雷／降權濾網（期望值 <strong>&lt; 0%</strong> 代表觸發股跑輸合格池，成功避雷）；加分濾網（期望值 <strong>&gt; 0%</strong> 代表成功加碼）。
            </div>
            <div style={{ overflowX: 'auto' }}>
              <table className="custom-table" style={{ width: '100%', fontSize: '0.73rem' }}>
                <thead>
                  <tr>
                    <th>濾網規則</th>
                    <th style={{ textAlign: 'right' }}>22Y 觸發超額</th>
                    <th style={{ textAlign: 'right' }}>近 3Y 超額</th>
                    <th style={{ textAlign: 'right' }}>近 12M 超額</th>
                    <th style={{ textAlign: 'center' }}>狀態</th>
                  </tr>
                </thead>
                <tbody>
                  {(data?.r28_filters || []).map((flt) => {
                    const fmtCell = (w) => {
                      if (!w || w.excess_pct === null) return '--';
                      return `${fmtPct(w.excess_pct, 2)} (n=${w.n_events})`;
                    };
                    return (
                      <tr key={flt.id}>
                        <td>
                          <strong style={{ color: '#F8FAFC' }}>{flt.name}</strong>
                          <div style={{ fontSize: '0.65rem', color: '#94A3B8' }}>{flt.rule}</div>
                        </td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{fmtCell(flt.w_22y)}</td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{fmtCell(flt.w_3y)}</td>
                        <td style={{ textAlign: 'right', fontFamily: 'monospace', fontWeight: 'bold', color: flt.status?.color }}>{fmtCell(flt.w_12m)}</td>
                        <td style={{ textAlign: 'center', whiteSpace: 'nowrap', color: flt.status?.color, fontWeight: 'bold' }}>{flt.status?.label}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          <div>
            <h5 style={{ margin: '0 0 0.4rem 0', color: '#7DD3FC', fontSize: '0.9rem' }}>
              近 12 期半月調倉：裸奔 G5 Top-5 vs R29 實盤護盾
            </h5>
            <div style={{ overflowX: 'auto' }}>
              <table className="custom-table" style={{ width: '100%', fontSize: '0.72rem' }}>
                <thead>
                  <tr>
                    <th>調倉日</th>
                    <th style={{ textAlign: 'right' }}>寬幅</th>
                    <th style={{ textAlign: 'right' }}>R29 曝險</th>
                    <th style={{ textAlign: 'right' }}>G5 IC</th>
                    <th style={{ textAlign: 'right' }}>裸奔 Top5 / 池均</th>
                    <th>裸奔前3</th>
                  </tr>
                </thead>
                <tbody>
                  {(data?.r28_recent_audit || []).map((row) => (
                    <tr key={row.rebal_date} style={{ background: (row.r28_exposure_pct ?? 100) <= 20 ? 'rgba(245,158,11,0.06)' : 'transparent' }}>
                      <td style={{ fontFamily: 'monospace', whiteSpace: 'nowrap' }}>
                        {row.rebal_date}
                        <span style={{ display: 'block', fontSize: '0.62rem', color: '#64748B' }}>{row.horizon_tag}</span>
                      </td>
                      <td style={{ textAlign: 'right', fontFamily: 'monospace', color: row.global_breadth_pct < 30 ? '#F87171' : '#CBD5E1' }}>
                        {row.global_breadth_pct}%
                      </td>
                      <td style={{ textAlign: 'right', fontFamily: 'monospace', fontWeight: 'bold', color: (row.r28_exposure_pct ?? 100) === 0 ? '#FDE047' : '#6EE7B7' }}>
                        {row.r28_exposure_pct !== null ? `${row.r28_exposure_pct}%` : '--'}
                      </td>
                      <td style={{ textAlign: 'right', fontFamily: 'monospace', fontWeight: 'bold', color: colorForIc(row.raw_g5_ic) }}>
                        {fmtSigned(row.raw_g5_ic, 3)}
                      </td>
                      <td style={{ textAlign: 'right', fontFamily: 'monospace', whiteSpace: 'nowrap' }}>
                        <span style={{ color: row.raw_g5_top5_ret_pct >= 0 ? '#34D399' : '#F87171', fontWeight: 'bold' }}>{fmtPct(row.raw_g5_top5_ret_pct, 1)}</span>
                        {' / '}
                        <span style={{ color: '#94A3B8' }}>{fmtPct(row.univ_ret_pct, 1)}</span>
                      </td>
                      <td style={{ fontFamily: 'monospace', fontSize: '0.66rem', color: '#CBD5E1' }}>
                        {(row.raw_g5_top5_tickers || []).slice(0, 3).join(', ')}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>

        {/* Right: V24 Pure Stock vs DualEnv Shield Attribution */}
        <div className="glass-card" style={{ padding: '1rem 1.1rem', borderTop: '3px solid #10B981', display: 'flex', flexDirection: 'column', gap: '0.9rem' }}>
          <div>
            <h4 style={{ margin: '0 0 0.35rem 0', color: '#6EE7B7', fontSize: '0.98rem' }}>
              ⚖️ 3B. 泰坦互補 V24 選股 Alpha vs DualEnv 護盾雙巴歸因
            </h4>
            <div style={{ fontSize: '0.71rem', color: '#94A3B8', marginBottom: '0.45rem' }}>
              以日曆日期精算至 <code>{barbell.curve_latest_date || '--'}</code>；<strong>護盾淨損益 = 含盾 − 純股無盾</strong>，一眼看清回撤是否來自選股還是均線邊界切換。
            </div>
            <div style={{ overflowX: 'auto' }}>
              <table className="custom-table" style={{ width: '100%', fontSize: '0.73rem' }}>
                <thead>
                  <tr>
                    <th>區間</th>
                    <th style={{ textAlign: 'right' }}>V24 含盾</th>
                    <th style={{ textAlign: 'right' }}>V24 純股</th>
                    <th style={{ textAlign: 'right' }}>護盾淨損益</th>
                    <th style={{ textAlign: 'right' }}>泰坦 R28</th>
                    <th style={{ textAlign: 'right' }}>50/50 槓鈴</th>
                    <th style={{ textAlign: 'right' }}>SPY</th>
                  </tr>
                </thead>
                <tbody>
                  {(barbell.trailing || []).map((row) => (
                    <tr key={row.label}>
                      <td>
                        <strong>{row.label}</strong>
                        <span style={{ display: 'block', fontSize: '0.62rem', color: '#64748B', fontFamily: 'monospace' }}>{row.from_date}→</span>
                      </td>
                      <td style={{ textAlign: 'right', fontFamily: 'monospace', fontWeight: 'bold', color: (row.v3_core ?? 0) >= 0 ? '#34D399' : '#F87171' }}>{fmtPct(row.v3_core, 2)}</td>
                      <td style={{ textAlign: 'right', fontFamily: 'monospace', color: (row.v7_cochamp ?? 0) >= 0 ? '#6EE7B7' : '#FCA5A5' }}>{fmtPct(row.v7_cochamp, 2)}</td>
                      <td style={{ textAlign: 'right', fontFamily: 'monospace', fontWeight: 'bold', color: (row.shield_net ?? 0) >= 0 ? '#34D399' : '#FBBF24' }}>{fmtPct(row.shield_net, 2)}</td>
                      <td style={{ textAlign: 'right', fontFamily: 'monospace', color: (row.titan ?? 0) >= 0 ? '#93C5FD' : '#F87171' }}>{fmtPct(row.titan, 2)}</td>
                      <td style={{ textAlign: 'right', fontFamily: 'monospace', color: (row.bb50_sa ?? 0) >= 0 ? '#A5B4FC' : '#F87171' }}>{fmtPct(row.bb50_sa, 2)}</td>
                      <td style={{ textAlign: 'right', fontFamily: 'monospace', color: '#CBD5E1' }}>{fmtPct(row.spy, 2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div>
            <h5 style={{ margin: '0 0 0.4rem 0', color: '#A5B4FC', fontSize: '0.9rem' }}>
              2026 逐月報酬對照表 (%)
            </h5>
            <div style={{ overflowX: 'auto' }}>
              <table className="custom-table" style={{ width: '100%', fontSize: '0.72rem' }}>
                <thead>
                  <tr>
                    <th>月份</th>
                    <th style={{ textAlign: 'right' }}>V24 含盾</th>
                    <th style={{ textAlign: 'right' }}>V24 純股</th>
                    <th style={{ textAlign: 'right' }}>護盾差</th>
                    <th style={{ textAlign: 'right' }}>泰坦 R28</th>
                    <th style={{ textAlign: 'right' }}>50/50 槓鈴</th>
                    <th style={{ textAlign: 'right' }}>SPY</th>
                  </tr>
                </thead>
                <tbody>
                  {(barbell.monthly_2026 || []).map((row) => (
                    <tr key={row.month}>
                      <td style={{ fontFamily: 'monospace', fontWeight: 'bold' }}>{row.month}</td>
                      <td style={{ textAlign: 'right', fontFamily: 'monospace', color: (row.v3_core ?? 0) >= 0 ? '#34D399' : '#F87171' }}>{fmtPct(row.v3_core, 2)}</td>
                      <td style={{ textAlign: 'right', fontFamily: 'monospace', color: (row.v7_cochamp ?? 0) >= 0 ? '#6EE7B7' : '#FCA5A5' }}>{fmtPct(row.v7_cochamp, 2)}</td>
                      <td style={{ textAlign: 'right', fontFamily: 'monospace', fontWeight: Math.abs(row.shield_net ?? 0) > 0.01 ? 'bold' : 'normal', color: (row.shield_net ?? 0) === 0 ? '#64748B' : (row.shield_net ?? 0) > 0 ? '#34D399' : '#FBBF24' }}>{fmtPct(row.shield_net, 2)}</td>
                      <td style={{ textAlign: 'right', fontFamily: 'monospace', color: (row.titan ?? 0) >= 0 ? '#93C5FD' : '#F87171' }}>{fmtPct(row.titan, 2)}</td>
                      <td style={{ textAlign: 'right', fontFamily: 'monospace', color: (row.bb50_sa ?? 0) >= 0 ? '#A5B4FC' : '#F87171' }}>{fmtPct(row.bb50_sa, 2)}</td>
                      <td style={{ textAlign: 'right', fontFamily: 'monospace', color: '#CBD5E1' }}>{fmtPct(row.spy, 2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
