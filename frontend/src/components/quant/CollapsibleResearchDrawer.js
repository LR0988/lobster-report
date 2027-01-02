import React, { useState } from 'react';

/**
 * Layer 3 — Bottom Collapsible Research & Backtest Container
 * Keeps heavy backtest curves, annual tables, rules, and audits tucked neatly
 * below the action & execution layers until the user explicitly expands them.
 */
export default function CollapsibleResearchDrawer({
  title = '深度研究、策略介紹與歷史回測',
  subtitle = '日常看盤無須展開，點擊可查閱完整歷史曲線、逐年報酬與風控規則',
  badges = [],
  defaultOpen = false,
  onToggle,
  children,
}) {
  const [open, setOpen] = useState(defaultOpen);

  const handleToggle = () => {
    setOpen((prev) => {
      const next = !prev;
      if (onToggle) onToggle(next);
      return next;
    });
  };

  return (
    <div style={{ marginTop: '12px' }}>
      <div className="lq-research-divider">
        <span>{title}（點選展開）</span>
      </div>

      <div className="lq-research-drawer">
        <button
          type="button"
          className="lq-research-toggle"
          onClick={handleToggle}
          aria-expanded={open}
        >
          <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
              <strong style={{ fontSize: '0.96rem', color: '#F8FAFC' }}>{title}</strong>
              {badges.map((b, idx) => (
                <span key={idx} className="lq-pill slate" style={{ fontSize: '0.72rem', padding: '2px 8px' }}>
                  {b}
                </span>
              ))}
            </div>
            {subtitle && (
              <span style={{ fontSize: '0.78rem', color: '#94A3B8' }}>{subtitle}</span>
            )}
          </div>

          <span
            className={`lq-pill ${open ? 'cyan' : 'slate'}`}
            style={{ fontSize: '0.78rem' }}
          >
            {open ? '收合深度研究 ▴' : '展開回測與介紹 ▾'}
          </span>
        </button>

        {open && <div className="lq-research-body">{children}</div>}
      </div>
    </div>
  );
}
