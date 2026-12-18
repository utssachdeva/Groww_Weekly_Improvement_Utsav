import type {
  RatingGroup,
  ThemeDrilldownResponse,
  ThemeTrendsResponse,
  WeekDetailResponse,
  WeekSummaryItem,
} from "./types";

const API_BASE = (import.meta.env.VITE_API_URL ?? "").replace(/\/+$/, "");

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function fetchJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { Accept: "application/json" },
    signal,
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = (await res.json()) as { detail?: string };
      if (body?.detail) detail = body.detail;
    } catch {
      // ignore non-JSON error body
    }
    throw new ApiError(res.status, detail);
  }

  return (await res.json()) as T;
}

export async function fetchWeeks(signal?: AbortSignal): Promise<WeekSummaryItem[]> {
  const data = await fetchJson<{ weeks: WeekSummaryItem[] }>("/api/weeks", signal);
  return data.weeks ?? [];
}

export async function fetchWeekDetail(
  weekId: string,
  selectedWeeks?: string[],
  signal?: AbortSignal,
): Promise<WeekDetailResponse> {
  const qs = new URLSearchParams();
  if (selectedWeeks && selectedWeeks.length > 0) {
    qs.set("weeks", selectedWeeks.join(","));
  }
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return fetchJson<WeekDetailResponse>(
    `/api/weeks/${encodeURIComponent(weekId)}${suffix}`,
    signal,
  );
}

export async function fetchThemeTrends(
  selectedWeeks?: string[],
  signal?: AbortSignal,
): Promise<ThemeTrendsResponse> {
  const qs = new URLSearchParams();
  if (selectedWeeks && selectedWeeks.length > 0) {
    qs.set("selected_weeks", selectedWeeks.join(","));
  } else {
    qs.set("weeks", "52");
  }
  return fetchJson<ThemeTrendsResponse>(`/api/analytics/themes?${qs.toString()}`, signal);
}

export interface DrilldownParams {
  weekId: string;
  themeId: string;
  selectedWeeks?: string[];
  ratingGroup?: RatingGroup;
  rating?: number | null;
  subtopic?: string | null;
  page?: number;
  limit?: number;
}

export async function fetchThemeDrilldown(
  params: DrilldownParams,
  signal?: AbortSignal,
): Promise<ThemeDrilldownResponse> {
  const qs = new URLSearchParams();
  if (params.selectedWeeks && params.selectedWeeks.length > 0) {
    qs.set("weeks", params.selectedWeeks.join(","));
  }
  if (params.rating != null) {
    qs.set("rating", String(params.rating));
  } else if (params.ratingGroup && params.ratingGroup !== "all") {
    qs.set("rating_group", params.ratingGroup);
  }
  if (params.subtopic) {
    qs.set("subtopic", params.subtopic);
  }
  qs.set("page", String(params.page ?? 1));
  qs.set("limit", String(params.limit ?? 20));

  const query = qs.toString();
  return fetchJson<ThemeDrilldownResponse>(
    `/api/weeks/${encodeURIComponent(params.weekId)}/themes/${encodeURIComponent(params.themeId)}?${query}`,
    signal,
  );
}
