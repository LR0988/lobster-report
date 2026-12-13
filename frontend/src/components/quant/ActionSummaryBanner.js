import React from 'react';
import { StockChartButton } from '../StockChart';

/**
 * Layer 1 — Action-First 5-Second Executive Banner for every Strategy Page
 * Modes:
 *   - 'shield'  : Full-width calm Amber Shield Hero (matches Stitch Screen 3)
 *   - 'offense' : 35% Left Shield/Exposure + 65% Right Buy/Hold Table (matches Stitch Screen 2)
 *   - 'idle'    : Calm Slate Standby Hero (e.g. Oversold Sniper 0 signals)
 *   - 'radar'   : Cyan Strike-Zone Radar Hero (e.g. CB Fallen Angel candidates)
 */
export default function ActionSummaryBanner({
  title,
  statusBadge,
  statusTone = 'emerald', // 'emerald' | 'amber' | 'coral' | 'cyan' | 'slate'
  kpis = [],
  mode = 'offense', // 'offense' | 'shield' | 'idle' | 'radar'
  shieldTitle,
  shieldSummary,
  diagnostics = [], // [{ label, value, tone }]
  exposurePct = 0,
  breakdownBars = [], // [{ label, pct, color }]
  nextRebalText = '',
  picksTitle = '目前該買／持有標的',
  picks = [], // [{ ticker, name, weightPct, weightUnit, weightLabel, entryPrice, currentPrice, retPct, badge, badgeTone }]
  emptyTitle = '目前應買清單：0 檔',
  emptyDesc = '請耐心等待護盾解除或訊號觸發，無需進行買進操作',
  rightHeaderExtra = null,
  onJumpToExecution = null,
}) {
  const isCalmHero = mode === 'shield' || mode === 'idle';

  return (
    <section aria-label={`${title} 結論總覽`} style={{ marginBottom: '18px' }}>
      <div className="lq-page-header-row">
        <div className="lq-page-title-wrap">
          <h2 className="lq-page-title">{title}</h2>
          {statusBadge && (
            <span className={`lq-pill ${statusTone}`}>{statusBadge}</span>
          )}
        </div>
        {kpis.length > 0 && (
          <div className="lq-kpi-pills">
            {kpis.map((k, idx) => (
              <div key={idx} className="lq-kpi-pill">
                <span>{k.label}</span>
                <strong>{k.value}</strong>
              </div>
            ))}
          </div>
        )}
      </div>

      {isCalmHero ? (
        <div className={`lq-shield-hero ${mode === 'idle' ? 'tone-idle' : ''}`}>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
              <span
                style={{
                  width: '36px',
                  height: '36px',
                  borderRadius: '8px',
                  background: mode === 'idle' ? 'rgba(100,116,139,0.2)' : 'rgba(245,158,11,0.16)',
                  border: `1px solid ${mode === 'idle' ? 'rgba(148,163,184,0.3)' : 'rgba(245,158,11,0.4)'}`,
                  display: 'inline-flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontSize: '1.15rem',
                  flexShrink: 0,
                }}
              >
                {mode === 'idle' ? '⏸' : '🛡️'}
              </span>
              <h3 style={{ margin: 0, fontSize: '1.12rem', fontWeight: 700, color: '#F8FAFC' }}>
                {shieldTitle || '防禦護盾已啟動 — 全數空倉待機'}
              </h3>
            </div>

            {shieldSummary && (
              <p style={{ margin: 0, fontSize: '0.88rem', color: '#CBD5E1', lineHeight: 1.55 }}>
                {shieldSummary}
              </p>
            )}

            {diagnostics.length > 0 && (
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px', marginTop: '2px' }}>
                {diagnostics.map((d, idx) => (
                  <span key={idx} className={`lq-pill ${d.tone || 'slate'}`} style={{ fontSize: '0.75rem' }}>
                    {d.label}：{d.value}
                  </span>
                ))}
              </div>
            )}
          </div>

          <div
            style={{
              background: 'rgba(15, 23, 42, 0.72)',
              border: '1px solid rgba(148, 163, 184, 0.16)',
              borderRadius: '8px',
              padding: '16px',
              textAlign: 'center',
              display: 'flex',
              flexDirection: 'column',
              gap: '6px',
              alignItems: 'center',
            }}
          >
            <strong className="lq-mono" style={{ fontSize: '0.98rem', color: '#F8FAFC' }}>
              {emptyTitle}
            </strong>
            <span style={{ fontSize: '0.8rem', color: '#94A3B8', lineHeight: 1.45 }}>
              {emptyDesc}
            </span>
            {nextRebalText && (
              <span className="lq-mono" style={{ fontSize: '0.75rem', color: '#38BDF8', marginTop: '2px' }}>
                {nextRebalText}
              </span>
            )}
          </div>
        </div>
      ) : (
        <div className="lq-offense-grid">
          <div className="lq-panel-card" style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between', gap: '14px' }}>
            <div>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '10px' }}>
                <span style={{ fontSize: '0.84rem', fontWeight: 600, color: '#CBD5E1' }}>護盾與曝險狀態</span>
                <span style={{ fontSize: '0.95rem' }}>{mode === 'radar' ? '📡' : '🛡️'}</span>
              </div>

              <div
                style={{
                  background: mode === 'radar' ? 'rgba(56,189,248,0.1)' : 'rgba(245,158,11,0.1)',
                  border: `1px solid ${mode === 'radar' ? 'rgba(56,189,248,0.32)' : 'rgba(245,158,11,0.32)'}`,
                  borderRadius: '8px',
                  padding: '9px 12px',
                  fontSize: '0.84rem',
                  fontWeight: 600,
                  color: mode === 'radar' ? '#7DD3FC' : '#FCD34D',
                  marginBottom: '12px',
                }}
              >
                {shieldTitle}
              </div>

              {diagnostics.length > 0 && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', marginBottom: '14px' }}>
                  {diagnostics.map((d, idx) => (
                    <div
                      key={idx}
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        fontSize: '0.8rem',
                        paddingBottom: '6px',
                        borderBottom: '1px solid rgba(148,163,184,0.08)',
                      }}
                    >
                      <span style={{ color: '#94A3B8' }}>{d.label}</span>
                      <span
                        className="lq-mono"
                        style={{
                          fontWeight: 600,
                          color:
                            d.tone === 'emerald'
                              ? '#34D399'
                              : d.tone === 'amber'
                              ? '#FBBF24'
                              : d.tone === 'coral'
                              ? '#FB7185'
                              : '#7DD3FC',
                        }}
                      >
                        {d.value}
                      </span>
                    </div>
                  ))}
                </div>
              )}

              <div>
                <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', marginBottom: '6px' }}>
                  <span style={{ fontSize: '0.8rem', color: '#94A3B8' }}>
                    {mode === 'radar' ? '槽位使用率' : '總曝險比例'}
                  </span>
                  <strong className="lq-mono" style={{ fontSize: '1.45rem', color: '#F8FAFC' }}>
                    {Number(exposurePct || 0).toFixed(1)}%
                  </strong>
                </div>

                <div
                  style={{
                    height: '8px',
                    borderRadius: '999px',
                    background: '#1E293B',
                    overflow: 'hidden',
                    display: 'flex',
                    marginBottom: '8px',
                  }}
                >
                  {(breakdownBars.length > 0
                    ? breakdownBars
                    : [{ label: '曝險', pct: Math.min(100, Math.max(0, exposurePct)), color: mode === 'radar' ? '#38BDF8' : '#10B981' }]
                  ).map((seg, i) => (
                    <div
                      key={i}
                      style={{
                        width: `${Math.min(100, Math.max(0, Number(seg.pct || 0)))}%`,
                        background: seg.color,
                      }}
                    />
                  ))}
                </div>

                {breakdownBars.length > 0 && (
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: '10px', fontSize: '0.74rem', color: '#94A3B8' }}>
                    {breakdownBars.map((seg, i) => (
                      <span key={i} className="lq-mono" style={{ display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
                        <span style={{ width: '6px', height: '6px', borderRadius: '50%', background: seg.color }} />
                        {seg.label} {Number(seg.pct || 0).toFixed(1)}%
                      </span>
                    ))}
                  </div>
                )}
              </div>
            </div>

            {nextRebalText && (
              <div
                style={{
                  paddingTop: '10px',
                  borderTop: '1px solid rgba(148,163,184,0.1)',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  fontSize: '0.78rem',
                }}
              >
                <span style={{ color: '#94A3B8' }}>排程提醒</span>
                <span className="lq-mono" style={{ color: '#38BDF8', fontWeight: 600 }}>
                  {nextRebalText}
                </span>
              </div>
            )}
          </div>

          <div className="lq-panel-card" style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
            <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: '10px' }}>
              <strong style={{ fontSize: '0.94rem', color: '#F8FAFC' }}>{picksTitle}</strong>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                {rightHeaderExtra}
                {onJumpToExecution && (
                  <button
                    type="button"
                    className="lq-btn-outline"
                    style={{ fontSize: '0.76rem', padding: '4px 10px' }}
                    onClick={onJumpToExecution}
                  >
                    前往實盤記帳 ↓
                  </button>
                )}
              </div>
            </div>

            {picks.length === 0 ? (
              <div className="lq-empty-box" style={{ justifyContent: 'center', padding: '24px 14px' }}>
                <span>{emptyDesc}</span>
              </div>
            ) : (
              <div style={{ overflowX: 'auto' }}>
                <table className="lq-action-table">
                  <thead>
                    <tr>
                      <th>標的代碼 / 名稱</th>
                      <th className="num">{picks[0]?.weightLabel || '目標權重'}</th>
                      {picks.some((p) => p.entryPrice != null) && <th className="num">參考進場</th>}
                      {picks.some((p) => p.currentPrice != null) && <th className="num">現價 / 報酬</th>}
                      <th style={{ textAlign: 'right' }}>操作建議</th>
                    </tr>
                  </thead>
                  <tbody>
                    {picks.map((p, idx) => {
                      const retVal = p.retPct != null ? Number(p.retPct) : null;
                      return (
                        <tr key={`${p.ticker}-${idx}`}>
                          <td>
                            <div style={{ display: 'inline-flex', alignItems: 'center', gap: '6px' }}>
                              <strong className="lq-mono" style={{ color: '#7DD3FC' }}>{p.ticker}</strong>
                              {p.name && <span style={{ color: '#E2E8F0' }}>{p.name}</span>}
                              {p.ticker && (
                                <StockChartButton
                                  stockId={String(p.ticker).replace('.TW', '')}
                                  stockName={p.name || p.ticker}
                                  compact
                                />
                              )}
                            </div>
                          </td>
                          <td className="num">
                            {p.weightPct != null ? `${Number(p.weightPct).toFixed(2)}${p.weightUnit || '%'}` : '--'}
                          </td>
                          {picks.some((x) => x.entryPrice != null) && (
                            <td className="num">{p.entryPrice != null ? Number(p.entryPrice).toFixed(2) : '--'}</td>
                          )}
                          {picks.some((x) => x.currentPrice != null) && (
                            <td className="num">
                              <span>{p.currentPrice != null ? Number(p.currentPrice).toFixed(2) : '--'}</span>
                              {retVal != null && Number.isFinite(retVal) && (
                                <span
                                  style={{
                                    marginLeft: '6px',
                                    color: retVal >= 0 ? '#34D399' : '#FB7185',
                                    fontWeight: 600,
                                  }}
                                >
                                  ({retVal >= 0 ? '+' : ''}{retVal.toFixed(2)}%)
                                </span>
                              )}
                            </td>
                          )}
                          <td style={{ textAlign: 'right' }}>
                            <span className={`lq-pill ${p.badgeTone || 'emerald'}`} style={{ fontSize: '0.72rem', padding: '2px 9px' }}>
                              {p.badge || '續抱'}
                            </span>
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
    </section>
  );
}
