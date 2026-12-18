import React, { useMemo, useState } from "react";
import type { ThemeTrendsResponse } from "../types";
import { formatNumber, formatRating, shortWeekLabel } from "../utils/format";
import { EmptyTrendsState } from "./States";

const THEME_COLORS: Record<string, string> = {
  support_resolution: "#00B386",
  trading_reliability: "#5B6CEB",
  charges_fees: "#B83280",
  fo_margins: "#334155",
  investing_ux: "#60A5FA",
  other: "#94A3B8",
};

const FALLBACK_COLORS = ["#00B386", "#5B6CEB", "#B83280", "#334155", "#60A5FA", "#94A3B8"];

interface ThemeTrendsChartProps {
  data: ThemeTrendsResponse | null;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
}

export const ThemeTrendsChart: React.FC<ThemeTrendsChartProps> = ({
  data,
  loading,
  error,
  onRetry,
}) => {
  const [hiddenIds, setHiddenIds] = useState<Set<string>>(new Set());
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);

  const toggleSeries = (themeId: string) => {
    setHiddenIds((prev) => {
      const next = new Set(prev);
      if (next.has(themeId)) next.delete(themeId);
      else next.add(themeId);
      return next;
    });
  };

  const seriesWithColor = useMemo(() => {
    if (!data) return [];
    return data.series.map((s, idx) => ({
      ...s,
      color: THEME_COLORS[s.theme_id] ?? FALLBACK_COLORS[idx % FALLBACK_COLORS.length],
      dashed: s.theme_id === "other",
    }));
  }, [data]);

  const visibleSeries = useMemo(
    () => seriesWithColor.filter((s) => !hiddenIds.has(s.theme_id)),
    [seriesWithColor, hiddenIds],
  );

  const weeks = data?.weeks ?? [];
  const availableWeeks = data?.available_weeks ?? weeks.length;

  // Chart geometry
  const width = 620;
  const height = 220;
  const padLeft = 36;
  const padRight = 18;
  const padTop = 16;
  const padBottom = 30;
  const plotW = width - padLeft - padRight;
  const plotH = height - padTop - padBottom;

  const maxCount = useMemo(() => {
    let m = 0;
    for (const s of visibleSeries) {
      for (const c of s.counts) {
        if (c > m) m = c;
      }
    }
    if (m <= 0) return 4;
    const step = m <= 20 ? 5 : m <= 60 ? 15 : Math.ceil(m / 4 / 10) * 10;
    return Math.ceil(m / step) * step;
  }, [visibleSeries]);

  const yTicks = useMemo(() => {
    return [0, 0.25, 0.5, 0.75, 1].map((t) => Math.round(maxCount * t));
  }, [maxCount]);

  const xFor = (i: number) => {
    if (weeks.length <= 1) return padLeft + plotW / 2;
    return padLeft + (i / (weeks.length - 1)) * plotW;
  };

  const yFor = (val: number) => {
    if (maxCount <= 0) return padTop + plotH;
    return padTop + plotH - (val / maxCount) * plotH;
  };

  return (
    <section className="card trends-card">
      <div className="trends-header">
        <div>
          <h3 className="card-title">Theme frequency trends</h3>
          <p className="card-subtitle">
            {weeks.length > 0
              ? `Reviews per theme per ISO week · showing ${weeks.length} of ${availableWeeks} available weeks`
              : "Reviews per theme per ISO week"}
          </p>
        </div>
      </div>

      {loading && !data ? (
        <div className="trends-skeleton">
          <div className="skeleton-bars" style={{ height: 180 }}>
            {[42, 64, 52, 74, 60, 82].map((h, i) => (
              <div key={i} className="skel skeleton-bar" style={{ height: `${h}%` }} />
            ))}
          </div>
        </div>
      ) : error ? (
        <div className="trends-error">
          <p>{error}</p>
          <button type="button" className="btn-secondary-pill" onClick={onRetry}>
            Retry
          </button>
        </div>
      ) : weeks.length === 0 ? (
        <EmptyTrendsState />
      ) : (
        <>
          <div className="legend-pills">
            {seriesWithColor.map((s) => {
              const hidden = hiddenIds.has(s.theme_id);
              return (
                <button
                  key={s.theme_id}
                  type="button"
                  className={`legend-pill ${hidden ? "is-hidden" : ""}`}
                  onClick={() => toggleSeries(s.theme_id)}
                  title={hidden ? `Show ${s.label}` : `Hide ${s.label}`}
                >
                  <span
                    className={`legend-line ${s.dashed ? "dashed" : ""}`}
                    style={{ borderColor: s.color }}
                  />
                  <span className="legend-label">{s.label}</span>
                  <span className="legend-count">{formatNumber(s.total_count)}</span>
                </button>
              );
            })}
          </div>

          <div className="chart-wrap">
            <svg
              viewBox={`0 0 ${width} ${height}`}
              className="trends-svg"
              role="img"
              aria-label="Theme frequency trends line chart"
              onMouseLeave={() => setHoveredIdx(null)}
            >
              {/* Horizontal grid lines + Y labels */}
              {yTicks.map((tick) => {
                const y = yFor(tick);
                return (
                  <g key={tick}>
                    <line
                      x1={padLeft}
                      x2={width - padRight}
                      y1={y}
                      y2={y}
                      stroke="#EEF2F6"
                      strokeWidth="1"
                    />
                    <text
                      x={padLeft - 8}
                      y={y + 3.5}
                      textAnchor="end"
                      fontSize="10.5"
                      fill="#94A3B8"
                    >
                      {tick}
                    </text>
                  </g>
                );
              })}

              {/* Hover guide line */}
              {hoveredIdx !== null && (
                <line
                  x1={xFor(hoveredIdx)}
                  x2={xFor(hoveredIdx)}
                  y1={padTop}
                  y2={padTop + plotH}
                  stroke="#CBD5E1"
                  strokeDasharray="3 3"
                  strokeWidth="1"
                />
              )}

              {/* Series lines + points */}
              {visibleSeries.map((s) => {
                const points = s.counts.map((c, i) => `${xFor(i)},${yFor(c)}`).join(" ");
                return (
                  <g key={s.theme_id}>
                    {weeks.length > 1 && (
                      <polyline
                        fill="none"
                        stroke={s.color}
                        strokeWidth={s.dashed ? "1.6" : "2"}
                        strokeDasharray={s.dashed ? "4 3" : undefined}
                        strokeLinejoin="round"
                        strokeLinecap="round"
                        points={points}
                      />
                    )}
                    {s.counts.map((c, i) => (
                      <circle
                        key={`${s.theme_id}-${i}`}
                        cx={xFor(i)}
                        cy={yFor(c)}
                        r={hoveredIdx === i ? 4.2 : 2.8}
                        fill="#FFFFFF"
                        stroke={s.color}
                        strokeWidth="2"
                      />
                    ))}
                  </g>
                );
              })}

              {/* X-axis week labels */}
              {weeks.map((wk, i) => (
                <text
                  key={wk}
                  x={xFor(i)}
                  y={height - 8}
                  textAnchor="middle"
                  fontSize="10.5"
                  fill={hoveredIdx === i ? "#0F172A" : "#94A3B8"}
                  fontWeight={hoveredIdx === i ? "600" : "400"}
                >
                  {shortWeekLabel(wk)}
                </text>
              ))}

              {/* Invisible hover columns */}
              {weeks.map((wk, i) => {
                const colW = weeks.length > 1 ? plotW / (weeks.length - 1) : plotW;
                const x = Math.max(padLeft, xFor(i) - colW / 2);
                return (
                  <rect
                    key={`hit-${wk}`}
                    x={x}
                    y={padTop}
                    width={colW}
                    height={plotH}
                    fill="transparent"
                    onMouseEnter={() => setHoveredIdx(i)}
                  />
                );
              })}
            </svg>

            {hoveredIdx !== null && weeks[hoveredIdx] && (
              <div className="chart-tooltip">
                <div className="chart-tooltip-week">{weeks[hoveredIdx]}</div>
                {visibleSeries.map((s) => {
                  const cnt = s.counts[hoveredIdx] ?? 0;
                  const avg = s.avg_ratings[hoveredIdx];
                  return (
                    <div key={s.theme_id} className="chart-tooltip-row">
                      <span className="tooltip-dot" style={{ backgroundColor: s.color }} />
                      <span className="tooltip-name">{s.label}</span>
                      <span className="tooltip-val">
                        {cnt}
                        {avg != null ? ` · ${formatRating(avg)}★` : ""}
                      </span>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </>
      )}
    </section>
  );
};
