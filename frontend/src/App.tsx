import React, { useCallback, useEffect, useMemo, useState } from "react";
import { ApiError, fetchThemeTrends, fetchWeekDetail, fetchWeeks } from "./api";
import {
  ChevronRightIcon,
  DocIcon,
  MailIcon,
  MinusCircleIcon,
  PulseLogoIcon,
} from "./components/Icons";
import { MultiWeekPicker } from "./components/MultiWeekPicker";
import {
  DashboardSkeleton,
  EmptyWeeksState,
  ErrorState,
  NotFoundState,
} from "./components/States";
import { ThemeDrawer } from "./components/ThemeDrawer";
import { ThemeTrendsChart } from "./components/ThemeTrendsChart";
import type {
  ThemeTrendsResponse,
  WeekDetailResponse,
  WeekSummaryItem,
} from "./types";
import {
  formatDateWindow,
  formatNumber,
  formatRating,
  formatTimestampIST,
  ownerTone,
  ratingTone,
  safeExternalUrl,
} from "./utils/format";

export const App: React.FC = () => {
  const [weeks, setWeeks] = useState<WeekSummaryItem[]>([]);
  const [weeksLoading, setWeeksLoading] = useState(true);
  const [weeksError, setWeeksError] = useState<string | null>(null);

  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [availableIsoWeeks, setAvailableIsoWeeks] = useState<string[]>([]);
  // Empty means "all weeks of the run" so the unfiltered pipeline pulse is shown.
  const [selectedIsoWeeks, setSelectedIsoWeeks] = useState<string[]>([]);
  const [detailSettled, setDetailSettled] = useState(false);

  const [detail, setDetail] = useState<WeekDetailResponse | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<{ status: number; message: string } | null>(
    null,
  );

  const [trends, setTrends] = useState<ThemeTrendsResponse | null>(null);
  const [trendsLoading, setTrendsLoading] = useState(false);
  const [trendsError, setTrendsError] = useState<string | null>(null);

  const [drawerThemeId, setDrawerThemeId] = useState<string | null>(null);
  const closeDrawer = useCallback(() => setDrawerThemeId(null), []);

  // Load available saved runs
  const loadWeeks = useCallback(async (signal?: AbortSignal) => {
    setWeeksLoading(true);
    setWeeksError(null);
    try {
      const list = await fetchWeeks(signal);
      setWeeks(list);
      setSelectedRunId((prev) => {
        if (prev && list.some((w) => w.week_id === prev)) return prev;
        return list[0]?.week_id ?? null;
      });
    } catch (err) {
      if (signal?.aborted) return;
      setWeeksError("The server didn't respond. Check your connection, then try again.");
    } finally {
      if (!signal?.aborted) setWeeksLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void loadWeeks(controller.signal);
    return () => controller.abort();
  }, [loadWeeks]);

  // Load selected run detail (filtered by selectedIsoWeeks when set)
  const loadDetail = useCallback(
    async (runId: string, filterWeeks: string[], signal?: AbortSignal) => {
      setDetailLoading(true);
      setDetailError(null);
      try {
        const res = await fetchWeekDetail(
          runId,
          filterWeeks.length > 0 ? filterWeeks : undefined,
          signal,
        );
        setDetail(res);
        setAvailableIsoWeeks(res.available_iso_weeks ?? []);
      } catch (err) {
        if (signal?.aborted) return;
        if (err instanceof ApiError && err.status < 500) {
          setDetailError({ status: err.status, message: err.message });
        } else {
          setDetailError({
            status: err instanceof ApiError ? err.status : 0,
            message: "The server didn't respond. Check your connection, then try again.",
          });
        }
        setDetail(null);
      } finally {
        if (!signal?.aborted) {
          setDetailLoading(false);
          setDetailSettled(true);
        }
      }
    },
    [],
  );

  useEffect(() => {
    if (!selectedRunId) return;
    const controller = new AbortController();
    void loadDetail(selectedRunId, selectedIsoWeeks, controller.signal);
    return () => controller.abort();
  }, [selectedRunId, selectedIsoWeeks, loadDetail]);

  // Load multi-week theme trends synchronized with selectedIsoWeeks
  const loadTrends = useCallback(async (filterWeeks: string[], signal?: AbortSignal) => {
    setTrendsLoading(true);
    setTrendsError(null);
    try {
      const res = await fetchThemeTrends(
        filterWeeks.length > 0 ? filterWeeks : undefined,
        signal,
      );
      setTrends(res);
    } catch (err) {
      if (signal?.aborted) return;
      setTrendsError("Couldn't load theme trends.");
    } finally {
      if (!signal?.aborted) setTrendsLoading(false);
    }
  }, []);

  const effectiveIsoWeeks = selectedIsoWeeks.length > 0 ? selectedIsoWeeks : availableIsoWeeks;
  const trendsKey = effectiveIsoWeeks.join(",");

  // Wait for the run's week list so the chart is fetched once, scoped to the same weeks.
  useEffect(() => {
    if (!detailSettled) return;
    const controller = new AbortController();
    void loadTrends(trendsKey ? trendsKey.split(",") : [], controller.signal);
    return () => controller.abort();
  }, [detailSettled, trendsKey, loadTrends]);

  const themeLabelMap = useMemo(() => {
    const map = new Map<string, string>();
    if (detail) {
      for (const t of detail.themes) map.set(t.theme_id, t.label);
      for (const t of detail.pulse.top_themes) map.set(t.theme_id, t.label);
    }
    return map;
  }, [detail]);

  const isInitialLoading = weeksLoading || (!!selectedRunId && !detail && !detailError);
  const docUrl = safeExternalUrl(detail?.delivery.doc_url);

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="topbar-inner">
          <div className="brand-group">
            <PulseLogoIcon size={28} />
            <span className="brand-name">
              <span className="brand-groww">Groww</span> Review Pulse
            </span>
            <span className="pkg-pill">com.nextbillion.groww · en_IN</span>
          </div>

          <div className="week-picker">
            {weeksLoading ? (
              <div className="skel skel-week-select" />
            ) : availableIsoWeeks.length > 0 ? (
              <MultiWeekPicker
                availableWeeks={availableIsoWeeks}
                selectedWeeks={effectiveIsoWeeks}
                onChange={(next) => {
                  setDrawerThemeId(null);
                  setSelectedIsoWeeks(next.length >= availableIsoWeeks.length ? [] : next);
                }}
              />
            ) : null}
          </div>
        </div>
      </header>

      <main className="main-container">
        {isInitialLoading ? (
          <DashboardSkeleton />
        ) : weeksError ? (
          <ErrorState
            title="Couldn't load weekly pulses"
            message={weeksError}
            onRetry={() => void loadWeeks()}
          />
        ) : weeks.length === 0 ? (
          <EmptyWeeksState />
        ) : detailError?.status === 404 && selectedRunId ? (
          <NotFoundState weekId={selectedRunId} />
        ) : detailError && selectedRunId ? (
          <ErrorState
            title={`Couldn't load ${selectedRunId}`}
            message={detailError.message}
            onRetry={() => void loadDetail(selectedRunId, selectedIsoWeeks)}
          />
        ) : detail ? (
          <div className={`dashboard ${detailLoading ? "is-refreshing" : ""}`} aria-busy={detailLoading}>
            {/* Week summary strip */}
            <section className="card summary-strip" aria-label="Week summary">
              <div className="summary-cell">
                <span className="summary-label">Review window</span>
                <span className="summary-value-md">
                  {formatDateWindow(detail.window.start, detail.window.end)}
                </span>
              </div>

              <div className="summary-cell">
                <span className="summary-label">Total reviews</span>
                <span className="summary-value-lg">
                  {formatNumber(detail.window.total_reviews)}
                </span>
              </div>

              <div className="summary-cell">
                <span className="summary-label">Average rating</span>
                <span className="summary-value-lg">
                  {formatRating(detail.window.avg_rating)}
                  <span className="star-gold">★</span>
                </span>
              </div>

              <div className="summary-cell">
                <span className="summary-label">Compose mode</span>
                <div>
                  {detail.pulse.compose_mode === "llm" ? (
                    <span className="compose-pill compose-llm">LLM</span>
                  ) : (
                    <span className="compose-pill compose-fallback">Template fallback</span>
                  )}
                </div>
              </div>

              <div className="summary-cell">
                <span className="summary-label">Delivery</span>
                <div className="delivery-stack">
                  {!docUrl && !detail.delivery.email_sent_at ? (
                    <span className="delivery-none">
                      <MinusCircleIcon />
                      <span>Not delivered</span>
                    </span>
                  ) : (
                    <>
                      {docUrl && (
                        <a
                          href={docUrl}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="delivery-doc-link"
                        >
                          <DocIcon />
                          <span>Google Doc ↗</span>
                        </a>
                      )}
                      {detail.delivery.email_sent_at && (
                        <span className="delivery-email">
                          <MailIcon />
                          <span>
                            Email sent · {formatTimestampIST(detail.delivery.email_sent_at)}
                          </span>
                        </span>
                      )}
                      {detail.delivery.email_dry_run === true && (
                        <span className="dry-run-pill">Dry run</span>
                      )}
                    </>
                  )}
                </div>
              </div>
            </section>

            {/* Weekly pulse headline banner */}
            <section className="pulse-banner">
              <p className="pulse-banner-eyebrow">Weekly pulse · {detail.week_id}</p>
              <h1 className="pulse-banner-headline">{detail.pulse.headline}</h1>
            </section>

            {/* Top 3 themes */}
            {detail.pulse.top_themes.length > 0 && (
              <section className="page-section">
                <div className="section-header">
                  <h2 className="section-title">Top 3 themes</h2>
                  <span className="section-hint">
                    Ranked by severity · select a theme to drill down
                  </span>
                </div>
                <div className="grid-3">
                  {detail.pulse.top_themes.slice(0, 3).map((theme, idx) => {
                    const tone = ratingTone(theme.avg_rating);
                    return (
                      <button
                        key={theme.theme_id}
                        type="button"
                        className="card theme-card"
                        onClick={() => setDrawerThemeId(theme.theme_id)}
                      >
                        <div className="theme-card-top">
                          <span className="rank-pill">#{idx + 1}</span>
                          <span className="theme-card-arrow">
                            <ChevronRightIcon size={15} />
                          </span>
                        </div>
                        <h3 className="theme-card-title">{theme.label}</h3>
                        <p className="theme-card-summary">{theme.summary}</p>
                        <div className="theme-card-footer">
                          <div className="theme-count-wrap">
                            <span className="theme-count">{formatNumber(theme.count)}</span>
                            <span className="theme-count-label">reviews</span>
                          </div>
                          <div className="theme-metrics-right">
                            <span className={`rating-badge tone-${tone}`}>
                              <span className={`tone-dot tone-${tone}`} />
                              {formatRating(theme.avg_rating)}★ avg
                            </span>
                            <span className="theme-severity">
                              Severity {formatNumber(theme.severity_score)}
                            </span>
                          </div>
                        </div>
                      </button>
                    );
                  })}
                </div>
              </section>
            )}

            {/* What users said */}
            {detail.pulse.quotes.length > 0 && (
              <section className="page-section">
                <div className="section-header">
                  <h2 className="section-title">What users said</h2>
                </div>
                <div className="grid-3">
                  {detail.pulse.quotes.slice(0, 3).map((quote, idx) => {
                    const tone = ratingTone(quote.rating);
                    const themeLabel = themeLabelMap.get(quote.theme_id) ?? quote.theme_id;
                    return (
                      <article key={quote.review_id ?? idx} className="card quote-card">
                        <div className="quote-meta">
                          <span className={`rating-badge tone-${tone}`}>
                            <span className={`tone-dot tone-${tone}`} />
                            {quote.rating}★
                          </span>
                          <span className="quote-theme-label">{themeLabel}</span>
                        </div>
                        <p className="quote-text">&ldquo;{quote.text}&rdquo;</p>
                      </article>
                    );
                  })}
                </div>
              </section>
            )}

            {/* Recommended actions */}
            {detail.pulse.actions.length > 0 && (
              <section className="page-section">
                <div className="section-header">
                  <h2 className="section-title">Recommended actions</h2>
                </div>
                <div className="grid-3">
                  {detail.pulse.actions.slice(0, 3).map((action, idx) => {
                    const tone = ownerTone(action.owner_hint);
                    return (
                      <article key={idx} className="card action-card">
                        <div>
                          <span className={`owner-pill owner-${tone}`}>
                            {action.owner_hint}
                          </span>
                        </div>
                        <h3 className="action-title">{action.title}</h3>
                        <p className="action-rationale">{action.rationale}</p>
                      </article>
                    );
                  })}
                </div>
              </section>
            )}

            {/* Bottom 2-column: All themes + Theme frequency trends */}
            <section className="bottom-grid">
              <div className="card all-themes-card">
                <div className="all-themes-head">
                  <h3 className="card-title">All themes</h3>
                  <p className="card-subtitle">
                    {detail.week_id} · select a row to drill down
                  </p>
                </div>

                <div className="themes-table-wrap">
                  <table className="themes-table">
                    <thead>
                      <tr>
                        <th>Theme</th>
                        <th className="num">Reviews</th>
                        <th className="num">Avg ★</th>
                        <th className="num">Severity</th>
                      </tr>
                    </thead>
                    <tbody>
                      {detail.themes.map((t) => {
                        const tone = ratingTone(t.avg_rating);
                        return (
                          <tr
                            key={t.theme_id}
                            className="theme-table-row"
                            onClick={() => setDrawerThemeId(t.theme_id)}
                            tabIndex={0}
                            onKeyDown={(e) => {
                              if (e.key === "Enter" || e.key === " ") {
                                e.preventDefault();
                                setDrawerThemeId(t.theme_id);
                              }
                            }}
                          >
                            <td className="theme-name-cell">
                              <span>{t.label}</span>
                              <ChevronRightIcon size={13} />
                            </td>
                            <td className="num">{formatNumber(t.count)}</td>
                            <td className="num">
                              <span className="table-rating">
                                <span className={`tone-dot tone-${tone}`} />
                                {formatRating(t.avg_rating)}★
                              </span>
                            </td>
                            <td className="num">{formatNumber(t.severity_score)}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>

                <div className="severity-formula" role="note" aria-label="Severity formula">
                  <span className="severity-formula-eyebrow">Severity formula</span>
                  <code className="severity-formula-expr">
                    Severity = count × (5 − avg ★)
                  </code>
                  <p className="severity-formula-legend">
                    <span className="legend-chip tone-red">Red ≤ 2.9★</span>
                    <span className="legend-chip tone-amber">Amber 3–3.9★</span>
                    <span className="legend-chip tone-green">Green ≥ 4★</span>
                  </p>
                </div>
              </div>

              <ThemeTrendsChart
                data={trends}
                loading={trendsLoading}
                error={trendsError}
                onRetry={() => void loadTrends(effectiveIsoWeeks)}
              />
            </section>
          </div>
        ) : null}
      </main>

      {selectedRunId && drawerThemeId && (
        <ThemeDrawer
          key={`${selectedRunId}:${drawerThemeId}`}
          weekId={selectedRunId}
          selectedWeeks={selectedIsoWeeks}
          themeId={drawerThemeId}
          onClose={closeDrawer}
        />
      )}
    </div>
  );
};

export default App;
