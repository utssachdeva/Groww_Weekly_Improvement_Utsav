export function formatDateShort(isoOrDate: string | null | undefined): string {
  if (!isoOrDate) return "—";
  const d = new Date(isoOrDate.length === 10 ? `${isoOrDate}T00:00:00Z` : isoOrDate);
  if (Number.isNaN(d.getTime())) return isoOrDate;
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  }).format(d);
}

export function formatDateWindow(start: string | null, end: string | null): string {
  if (!start && !end) return "—";
  if (start && end) return `${formatDateShort(start)} — ${formatDateShort(end)}`;
  return formatDateShort(start ?? end);
}

export function formatTimestampIST(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const datePart = new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "Asia/Kolkata",
  }).format(d);
  const timePart = new Intl.DateTimeFormat("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
    timeZone: "Asia/Kolkata",
  }).format(d);
  return `${datePart}, ${timePart} IST`;
}

export function formatNumber(n: number | null | undefined): string {
  if (n == null || Number.isNaN(n)) return "—";
  return Math.round(n).toLocaleString("en-US");
}

export function formatRating(n: number | null | undefined): string {
  if (n == null || Number.isNaN(n)) return "—";
  return n.toFixed(1);
}

export function ratingTone(rating: number | null | undefined): "red" | "amber" | "green" {
  if (rating == null || rating <= 2.9) return "red";
  if (rating < 4.0) return "amber";
  return "green";
}

export function ownerTone(owner: string | null | undefined): "support" | "product" | "growth" | "neutral" {
  const lc = (owner ?? "").toLowerCase();
  if (lc.includes("support") || lc.includes("cx") || lc.includes("ops")) return "support";
  if (lc.includes("product") || lc.includes("eng") || lc.includes("tech")) return "product";
  if (lc.includes("growth") || lc.includes("marketing") || lc.includes("comms")) return "growth";
  return "neutral";
}

export function safeExternalUrl(url: string | null | undefined): string | null {
  if (!url) return null;
  try {
    return new URL(url).protocol === "https:" ? url : null;
  } catch {
    return null;
  }
}

export function shortWeekLabel(isoWeek: string): string {
  const match = isoWeek.match(/W\d{2}$/);
  return match ? match[0] : isoWeek;
}
