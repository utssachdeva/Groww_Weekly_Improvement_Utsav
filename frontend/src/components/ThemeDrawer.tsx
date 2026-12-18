import React, { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, fetchThemeDrilldown } from "../api";
import type { DrilldownReview, RatingGroup, ThemeDrilldownResponse } from "../types";
import {
  formatDateShort,
  formatNumber,
  formatRating,
  ratingTone,
} from "../utils/format";
import { CloseIcon, RefreshIcon } from "./Icons";

interface ThemeDrawerProps {
  weekId: string;
  selectedWeeks: string[];
  themeId: string | null;
  onClose: () => void;
}

const RATING_TABS: { id: RatingGroup; label: string }[] = [
  { id: "all", label: "All" },
  { id: "low", label: "Low (1–2★)" },
  { id: "mid", label: "Mid (3★)" },
  { id: "high", label: "High (4–5★)" },
];

export const ThemeDrawer: React.FC<ThemeDrawerProps> = ({
  weekId,
  selectedWeeks,
  themeId,
  onClose,
}) => {
  const [data, setData] = useState<ThemeDrilldownResponse | null>(null);
  const [items, setItems] = useState<DrilldownReview[]>([]);
  const [ratingGroup, setRatingGroup] = useState<RatingGroup>("all");
  const [exactRating, setExactRating] = useState<number | null>(null);
  const [selectedSubtopic, setSelectedSubtopic] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const requestSeq = useRef(0);
  const panelRef = useRef<HTMLElement>(null);
  const closeBtnRef = useRef<HTMLButtonElement>(null);

  // Escape closes, Tab stays inside the dialog, background doesn't scroll.
  useEffect(() => {
    if (!themeId) return;
    const previouslyFocused = document.activeElement as HTMLElement | null;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    closeBtnRef.current?.focus();

    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
        return;
      }
      if (e.key !== "Tab" || !panelRef.current) return;
      const focusable = panelRef.current.querySelectorAll<HTMLElement>(
        'button:not([disabled]), a[href], [tabindex]:not([tabindex="-1"])',
      );
      if (focusable.length === 0) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = prevOverflow;
      previouslyFocused?.focus?.();
    };
  }, [themeId, onClose]);

  const loadPage = useCallback(
    async (targetPage: number, append: boolean, signal?: AbortSignal) => {
      if (!themeId) return;
      const seq = ++requestSeq.current;
      const isStale = () => signal?.aborted || seq !== requestSeq.current;
      if (append) setLoadingMore(true);
      else setLoading(true);
      setError(null);

      try {
        const res = await fetchThemeDrilldown(
          {
            weekId,
            themeId,
            selectedWeeks,
            ratingGroup,
            rating: exactRating,
            subtopic: selectedSubtopic,
            page: targetPage,
            limit: 15,
          },
          signal,
        );
        if (isStale()) return;
        setData(res);
        setPage(targetPage);
        setItems((prev) => {
          if (!append) return res.reviews.items;
          const seen = new Set(prev.map((r) => r.review_id));
          return [...prev, ...res.reviews.items.filter((r) => !seen.has(r.review_id))];
        });
      } catch (err) {
        if (isStale()) return;
        const msg =
          err instanceof ApiError && err.status === 404
            ? "This theme isn't available for the selected week."
            : "Couldn't load theme details. Please try again.";
        setError(msg);
      } finally {
        if (!isStale()) {
          setLoading(false);
          setLoadingMore(false);
        }
      }
    },
    [weekId, selectedWeeks, themeId, ratingGroup, exactRating, selectedSubtopic],
  );

  useEffect(() => {
    if (!themeId) return;
    const controller = new AbortController();
    void loadPage(1, false, controller.signal);
    return () => controller.abort();
  }, [themeId, loadPage]);

  if (!themeId) return null;

  const totalDist = data
    ? Object.values(data.rating_distribution).reduce((acc, v) => acc + v, 0)
    : 0;
  const maxSubtopicCount = data?.subtopics[0]?.count ?? 1;
  const topSubtopics = data?.subtopics.slice(0, 8) ?? [];

  const handleSelectRatingGroup = (group: RatingGroup) => {
    setExactRating(null);
    setRatingGroup(group);
  };

  const handleToggleExactRating = (star: number) => {
    setRatingGroup("all");
    setExactRating((prev) => (prev === star ? null : star));
  };

  const handleToggleSubtopic = (phrase: string) => {
    setSelectedSubtopic((prev) => (prev === phrase ? null : phrase));
  };

  const themeTone = ratingTone(data?.theme.avg_rating);

  return (
    <div className="drawer-backdrop" onClick={onClose} role="presentation">
      <aside
        ref={panelRef}
        className="drawer-panel"
        role="dialog"
        aria-modal="true"
        aria-label={data ? `Theme drill-down: ${data.theme.label}` : "Theme drill-down"}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="drawer-header">
          <div>
            <p className="drawer-eyebrow">Theme drill-down · {weekId}</p>
            <h2 className="drawer-title">{data?.theme.label ?? "Loading theme…"}</h2>
          </div>
          <button
            ref={closeBtnRef}
            type="button"
            className="drawer-close-btn"
            onClick={onClose}
            aria-label="Close drawer"
          >
            <CloseIcon />
          </button>
        </div>

        <div className="drawer-body">
          {error && !data ? (
            <div className="drawer-error-box">
              <p>{error}</p>
              <button
                type="button"
                className="btn-primary-pill"
                onClick={() => void loadPage(1, false)}
              >
                <RefreshIcon />
                <span>Retry</span>
              </button>
            </div>
          ) : !data && loading ? (
            <div className="drawer-skeleton">
              <div className="drawer-kpi-grid">
                {[0, 1, 2].map((i) => (
                  <div key={i} className="drawer-kpi-card">
                    <div className="skel skel-sm" style={{ width: "50%" }} />
                    <div className="skel skel-lg" style={{ width: "65%", marginTop: 8 }} />
                  </div>
                ))}
              </div>
              <div className="skel skel-md" style={{ width: "36%", marginTop: 24 }} />
              {[0, 1, 2, 3, 4].map((i) => (
                <div key={i} className="skel skel-sm" style={{ width: "100%", marginTop: 10 }} />
              ))}
            </div>
          ) : data ? (
            <>
              {/* KPI strip */}
              <div className="drawer-kpi-grid">
                <div className="drawer-kpi-card">
                  <span className="kpi-label">Reviews</span>
                  <span className="kpi-value">{formatNumber(data.theme.count)}</span>
                </div>
                <div className="drawer-kpi-card">
                  <span className="kpi-label">Avg rating</span>
                  <span className="kpi-value kpi-rating">
                    <span className={`tone-dot tone-${themeTone}`} />
                    {formatRating(data.theme.avg_rating)}★
                  </span>
                </div>
                <div className="drawer-kpi-card">
                  <span className="kpi-label">Severity</span>
                  <span className="kpi-value">{formatNumber(data.theme.severity_score)}</span>
                </div>
              </div>

              {/* Rating distribution */}
              <section className="drawer-section">
                <div className="drawer-section-head">
                  <h3 className="drawer-section-title">Rating distribution</h3>
                  <span className="drawer-section-hint">Click a bar to filter</span>
                </div>
                <div className="rating-dist-list">
                  {[1, 2, 3, 4, 5].map((star) => {
                    const count = data.rating_distribution[String(star)] ?? 0;
                    const pct = totalDist > 0 ? Math.round((count / totalDist) * 100) : 0;
                    const tone = star <= 2 ? "red" : star === 3 ? "amber" : "green";
                    const isActive = exactRating === star;
                    return (
                      <button
                        key={star}
                        type="button"
                        className={`rating-dist-row ${isActive ? "is-selected" : ""}`}
                        aria-pressed={isActive}
                        onClick={() => handleToggleExactRating(star)}
                      >
                        <span className="rating-dist-star">{star}★</span>
                        <span className="rating-dist-track">
                          <span
                            className={`rating-dist-fill tone-${tone}`}
                            style={{ width: `${pct}%` }}
                          />
                        </span>
                        <span className="rating-dist-meta">
                          {formatNumber(count)} · {pct}%
                        </span>
                      </button>
                    );
                  })}
                </div>
              </section>

              {/* Sub-topics */}
              {topSubtopics.length > 0 && (
                <section className="drawer-section">
                  <div className="drawer-section-head">
                    <h3 className="drawer-section-title">Sub-topics</h3>
                    <span className="drawer-section-hint">Select one to filter reviews</span>
                  </div>
                  <div className="subtopic-list">
                    {topSubtopics.map((st) => {
                      const active = selectedSubtopic === st.phrase;
                      const pct = Math.max(4, Math.round((st.count / maxSubtopicCount) * 100));
                      return (
                        <button
                          key={st.phrase}
                          type="button"
                          className={`subtopic-row ${active ? "is-selected" : ""}`}
                          aria-pressed={active}
                          onClick={() => handleToggleSubtopic(st.phrase)}
                        >
                          <div className="subtopic-row-top">
                            <span className="subtopic-phrase">{st.phrase}</span>
                            <span className="subtopic-meta">
                              {formatNumber(st.count)} · {formatRating(st.avg_rating)}★
                            </span>
                          </div>
                          <div className="subtopic-bar-track">
                            <div
                              className="subtopic-bar-fill"
                              style={{ width: `${pct}%` }}
                            />
                          </div>
                        </button>
                      );
                    })}
                  </div>
                </section>
              )}

              {/* Reviews */}
              <section className="drawer-section">
                <div className="drawer-section-head">
                  <h3 className="drawer-section-title">Reviews</h3>
                  <span className="drawer-section-hint">
                    Showing {items.length} of {formatNumber(data.reviews.total)}
                  </span>
                </div>

                <div className="rating-tabs" role="tablist" aria-label="Filter reviews by rating">
                  {RATING_TABS.map((tab) => (
                    <button
                      key={tab.id}
                      type="button"
                      role="tab"
                      aria-selected={exactRating === null && ratingGroup === tab.id}
                      className={`rating-tab-btn ${
                        exactRating === null && ratingGroup === tab.id ? "active" : ""
                      }`}
                      onClick={() => handleSelectRatingGroup(tab.id)}
                    >
                      {tab.label}
                    </button>
                  ))}
                </div>

                {(selectedSubtopic || exactRating !== null) && (
                  <div className="active-filters">
                    <span className="active-filters-label">Filtered by</span>
                    {selectedSubtopic && (
                      <button
                        type="button"
                        className="filter-chip"
                        onClick={() => setSelectedSubtopic(null)}
                      >
                        <span>{selectedSubtopic}</span>
                        <span aria-hidden="true">×</span>
                      </button>
                    )}
                    {exactRating !== null && (
                      <button
                        type="button"
                        className="filter-chip"
                        onClick={() => setExactRating(null)}
                      >
                        <span>{exactRating}★ only</span>
                        <span aria-hidden="true">×</span>
                      </button>
                    )}
                  </div>
                )}

                {loading ? (
                  <div className="drawer-reviews-loading">
                    {[0, 1, 2].map((i) => (
                      <div key={i} className="review-card">
                        <div className="skel skel-sm" style={{ width: "45%" }} />
                        <div className="skel skel-sm" style={{ width: "95%", marginTop: 10 }} />
                        <div className="skel skel-sm" style={{ width: "75%", marginTop: 6 }} />
                      </div>
                    ))}
                  </div>
                ) : items.length === 0 ? (
                  <div className="drawer-empty-reviews">
                    No reviews match the current filters.
                  </div>
                ) : (
                  <div className="review-list">
                    {items.map((rev) => {
                      const tone = ratingTone(rev.rating);
                      return (
                        <article key={rev.review_id} className="review-card">
                          <div className="review-card-top">
                            <div className="review-card-left">
                              <span className={`rating-badge tone-${tone}`}>
                                <span className={`tone-dot tone-${tone}`} />
                                {rev.rating}★
                              </span>
                              {rev.title && <h4 className="review-title">{rev.title}</h4>}
                            </div>
                            <span className="review-date">
                              {formatDateShort(rev.submitted_at)}
                            </span>
                          </div>
                          <p className="review-text">{rev.text}</p>
                          {rev.matched_phrases.length > 0 && (
                            <div className="phrase-pills">
                              {rev.matched_phrases.map((p) => (
                                <span key={p} className="phrase-pill">
                                  {p}
                                </span>
                              ))}
                            </div>
                          )}
                        </article>
                      );
                    })}
                  </div>
                )}

                {data.reviews.has_more && !loading && (
                  <div className="load-more-wrap">
                    <button
                      type="button"
                      className="btn-load-more"
                      disabled={loadingMore}
                      onClick={() => void loadPage(page + 1, true)}
                    >
                      {loadingMore ? "Loading…" : "Load more"}
                    </button>
                  </div>
                )}
              </section>
            </>
          ) : null}
        </div>
      </aside>
    </div>
  );
};
