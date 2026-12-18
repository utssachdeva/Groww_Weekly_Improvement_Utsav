import React from "react";
import {
  AlertCircleIcon,
  CalendarXIcon,
  EmptyPulseIcon,
  RefreshIcon,
  TrendEmptyIcon,
} from "./Icons";

export const DashboardSkeleton: React.FC = () => (
  <div className="skeleton-page" aria-label="Loading weekly pulse">
    <div className="card summary-strip skeleton-strip">
      {Array.from({ length: 5 }).map((_, i) => (
        <div key={i} className="skeleton-col">
          <div className="skel skel-sm" style={{ width: i === 0 ? "55%" : "48%" }} />
          <div className="skel skel-md" style={{ width: i === 0 ? "85%" : "60%" }} />
        </div>
      ))}
    </div>

    <div className="skel skel-banner" />

    <div className="skeleton-grid">
      {Array.from({ length: 3 }).map((_, i) => (
        <div key={i} className="card skeleton-card">
          <div className="skel skel-pill" />
          <div className="skel skel-md" style={{ width: "78%" }} />
          <div className="skel skel-sm" style={{ width: "92%" }} />
          <div className="skel skel-sm" style={{ width: "68%" }} />
          <div className="skel skel-lg" style={{ width: "42%", marginTop: "auto" }} />
        </div>
      ))}
      <div className="card skeleton-chart-card">
        <div className="skel skel-sm" style={{ width: "45%" }} />
        <div className="skeleton-bars">
          {[38, 62, 48, 76, 56, 86].map((h, i) => (
            <div key={i} className="skel skeleton-bar" style={{ height: `${h}%` }} />
          ))}
        </div>
      </div>
    </div>
  </div>
);

export const EmptyWeeksState: React.FC = () => (
  <div className="card state-card">
    <EmptyPulseIcon />
    <h2 className="state-title">No saved pulses yet</h2>
    <p className="state-desc">
      Weekly pulses show up here as soon as the pipeline saves its first week of Play Store reviews.
    </p>
  </div>
);

export const EmptyTrendsState: React.FC = () => (
  <div className="trends-empty-box">
    <TrendEmptyIcon />
    <p className="trends-empty-title">No weekly data to chart yet</p>
    <p className="trends-empty-desc">Trends appear once at least one week is saved.</p>
  </div>
);

export const ErrorState: React.FC<{
  title: string;
  message?: string;
  onRetry: () => void;
}> = ({ title, message, onRetry }) => (
  <div className="card state-card" role="alert">
    <AlertCircleIcon />
    <h2 className="state-title">{title}</h2>
    <p className="state-desc">
      {message || "The server didn't respond. Check your connection, then try again."}
    </p>
    <button type="button" className="btn-primary-pill" onClick={onRetry}>
      <RefreshIcon />
      <span>Retry</span>
    </button>
  </div>
);

export const NotFoundState: React.FC<{ weekId: string }> = ({ weekId }) => (
  <div className="card state-card">
    <CalendarXIcon />
    <h2 className="state-title">This week isn&apos;t available</h2>
    <p className="state-desc">
      There&apos;s no saved pulse for {weekId}. Pick another week from the week selector.
    </p>
  </div>
);
