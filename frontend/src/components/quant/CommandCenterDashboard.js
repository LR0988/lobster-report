import React from 'react';

/**
 * Brand-new default landing page: 今日決策總控台 (Today's Action Command Center)
 * Implements approved Stitch Desktop Screen 1 & Mobile Screen 4:
 *   - Top 3-metric Hero Executive Status Strip
 *   - 6 Strategy Conclusion Cards (2x3 desktop / 1-col mobile)
 *   - Zero backtest charts, zero Smart Screener clutter
 */
export default function CommandCenterDashboard({ overview, onSelectTab }) {
  const {
    shieldCount = 0,
    offenseCount = 0,
    totalStrategies = 6,
    nearestRebal = {},
    strategies = [],
  } = overview || {};

  const activeV19 = overview?.byId?.complementary_v3;
  const nextDateShort =
    nearestRebal?.date && nearestRebal.date.length >= 10
      ? nearestRebal.date.slice(5).replace('-', '/')
      : '--';

  return (
    <div>
      <div className="lq-hero-strip">
        <div className="lq-hero-metric">
          <span className="lq-hero-kicker">防禦護盾啟動</span>
          <div className="lq-hero-value">
            {shieldCount} / {totalStrategies} <span style={{ fontSize: '0.95rem', fontWeight: 600 }}>策略</span>
          </div>
          <div>
            <span className={`lq-pill ${shieldCount >= 3 ? 'amber' : 'emerald'}`}>
              {shieldCount >= 3 ? '多數市場進入防禦待機' : '多數市場處於進攻區間'}
            </span>
          </div>
        </div>

        <div className="lq-hero-metric">
          <span className="lq-hero-kicker">當前進攻訊號</span>
          <div className="lq-hero-value">
            {offenseCount} <span style={{ fontSize: '0.95rem', fontWeight: 600 }}>策略持股</span>
          </div>
          <div>
            <span className={`lq-pill ${offenseCount > 0 ? 'emerald' : 'slate'}`}>
              {activeV19 && activeV19.exposurePct > 0
                ? `V24 4-Pod 總曝險 ${activeV19.exposurePct.toFixed(1)}%`
                : '全市場空倉保護本金'}
            </span>
          </div>
        </div>

        <div className="lq-hero-metric">
          <span className="lq-hero-kicker">近期換倉排程</span>
          <div className="lq-hero-value">
            {nextDateShort}
            {nearestRebal?.daysLeft != null && (
              <span style={{ fontSize: '0.92rem', color: '#94A3B8', fontWeight: 500, marginLeft: '8px' }}>
                (剩 {nearestRebal.daysLeft} 天)
              </span>
            )}
          </div>
          <div>
            <span className="lq-pill cyan">
              {nearestRebal?.label || '定期換倉監控中'}
            </span>
          </div>
        </div>
      </div>

      <div className="lq-strategy-grid">
        {strategies.map((s) => {
          const pillTone =
            s.status === 'offense'
              ? 'emerald'
              : s.status === 'shield'
              ? 'amber'
              : s.status === 'radar'
              ? 'cyan'
              : 'slate';

          return (
            <article
              key={s.id}
              className={`lq-strategy-card tone-${s.status}`}
              onClick={() => onSelectTab && onSelectTab(s.id)}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  onSelectTab && onSelectTab(s.id);
                }
              }}
            >
              <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                <div className="lq-card-head">
                  <h3 className="lq-card-title">{s.fullName}</h3>
                  <span className={`lq-pill ${pillTone}`}>{s.statusBadge}</span>
                </div>

                <p className="lq-card-summary">{s.summaryLine}</p>

                {s.picks && s.picks.length > 0 ? (
                  <div className="lq-ticker-chips">
                    {s.picks.map((p, idx) => (
                      <span key={`${p.ticker}-${idx}`} className="lq-ticker-chip lq-mono">
                        <strong style={{ color: '#F8FAFC' }}>{p.ticker}</strong>
                        {p.name && <span style={{ color: '#CBD5E1', fontFamily: 'var(--lq-sans)' }}>{p.name}</span>}
                        {p.weightPct != null && (
                          <span style={{ color: s.status === 'radar' ? '#7DD3FC' : '#34D399', fontWeight: 600 }}>
                            {p.weightPct}{p.unit || '%'}
                          </span>
                        )}
                      </span>
                    ))}
                  </div>
                ) : (
                  <div className="lq-empty-box">
                    <span>{s.status === 'shield' ? '🛡️' : s.status === 'radar' ? '📡' : '⏳'}</span>
                    <span>{s.emptyMessage}</span>
                  </div>
                )}
              </div>

              <div className="lq-card-foot">
                <span className="lq-mono">{s.footerLeft}</span>
                <span className="lq-card-link">進入詳情 →</span>
              </div>
            </article>
          );
        })}
      </div>
    </div>
  );
}
