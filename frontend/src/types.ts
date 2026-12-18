export interface WeekSummaryItem {
  week_id: string;
  title: string;
  headline: string;
  compose_mode: string;
  total_reviews: number;
  avg_rating: number | null;
  window_start: string | null;
  window_end: string | null;
  doc_url: string | null;
  email_sent_at: string | null;
}

export interface TopTheme {
  theme_id: string;
  label: string;
  summary: string;
  count: number;
  avg_rating: number;
  severity_score: number;
}

export interface PulseQuote {
  text: string;
  theme_id: string;
  rating: number;
  review_id?: string;
}

export interface PulseAction {
  title: string;
  rationale: string;
  owner_hint: string;
}

export interface PulseData {
  week_id: string;
  title: string;
  headline: string;
  compose_mode: string;
  compose_fallback_reason?: string | null;
  top_themes: TopTheme[];
  quotes: PulseQuote[];
  actions: PulseAction[];
  word_count?: number;
  doc_url?: string | null;
}

export interface ThemeSummary {
  theme_id: string;
  label: string;
  count: number;
  avg_rating: number | null;
  severity_score: number | null;
}

export interface DeliveryInfo {
  doc_url: string | null;
  doc_appended_at: string | null;
  email_subject: string | null;
  email_sent_at: string | null;
  email_dry_run: boolean | null;
  mcp_server: string | null;
}

export interface WeekDetailResponse {
  week_id: string;
  available_iso_weeks?: string[];
  selected_iso_weeks?: string[];
  window: {
    start: string | null;
    end: string | null;
    total_reviews: number;
    avg_rating: number | null;
  };
  pulse: PulseData;
  themes: ThemeSummary[];
  delivery: DeliveryInfo;
}

export interface ThemeTrendSeries {
  theme_id: string;
  label: string;
  total_count: number;
  counts: number[];
  avg_ratings: (number | null)[];
}

export interface ThemeTrendsResponse {
  requested_weeks: number;
  available_weeks: number;
  weeks: string[];
  series: ThemeTrendSeries[];
}

export interface DrilldownSubtopic {
  phrase: string;
  count: number;
  avg_rating: number;
}

export interface DrilldownReview {
  review_id: string;
  rating: number;
  title: string;
  text: string;
  submitted_at: string;
  matched_phrases: string[];
}

export interface ThemeDrilldownResponse {
  week_id: string;
  theme: ThemeSummary;
  rating_distribution: Record<string, number>;
  subtopics: DrilldownSubtopic[];
  reviews: {
    items: DrilldownReview[];
    total: number;
    page: number;
    limit: number;
    has_more: boolean;
  };
}

export type RatingGroup = "all" | "low" | "mid" | "high";
