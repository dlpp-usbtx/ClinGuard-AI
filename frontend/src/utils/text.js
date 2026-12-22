/** Small, dependency-free text helpers shared by the UI. */

function escapeRegex(value) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/**
 * Split `text` into plain / highlighted parts for every quote that appears
 * verbatim in it (case-insensitive, whitespace-tolerant, Unicode-aware).
 * @returns {{text: string, hit: boolean}[]}
 */
export function splitHighlight(text, quotes) {
  const source = String(text ?? "");
  const patterns = Array.from(
    new Set((quotes || []).map((q) => String(q ?? "").trim()).filter(Boolean))
  )
    .sort((a, b) => b.length - a.length)
    .map((q) => escapeRegex(q).replace(/\s+/g, "\\s+"));

  if (!patterns.length) return [{ text: source, hit: false }];

  let regex;
  try {
    regex = new RegExp(patterns.join("|"), "giu");
  } catch {
    return [{ text: source, hit: false }];
  }

  const parts = [];
  let last = 0;
  let match;
  while ((match = regex.exec(source)) !== null) {
    if (match[0].length === 0) {
      regex.lastIndex += 1;
      continue;
    }
    if (match.index > last) parts.push({ text: source.slice(last, match.index), hit: false });
    parts.push({ text: match[0], hit: true });
    last = match.index + match[0].length;
  }
  if (last < source.length) parts.push({ text: source.slice(last), hit: false });
  return parts.length ? parts : [{ text: source, hit: false }];
}

/** Seconds -> "mm:ss" (or "hh:mm:ss" for long audio). */
export function formatTime(seconds) {
  const total = Math.max(0, Math.floor(Number(seconds) || 0));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  const mm = String(m).padStart(2, "0");
  const ss = String(s).padStart(2, "0");
  return h > 0 ? `${h}:${mm}:${ss}` : `${mm}:${ss}`;
}

export function truncateHash(hash, visible = 12) {
  const value = String(hash || "");
  if (value.length <= visible * 2 + 1) return value;
  return `${value.slice(0, visible)}…${value.slice(-6)}`;
}

/** Compact number formatting: 26.67 -> "26.67", 1500 -> "1 500"? keep plain dot decimals. */
export function formatNumber(value, digits = 2) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
  const number = Number(value);
  return Number.isInteger(number) ? String(number) : number.toFixed(digits).replace(/\.?0+$/, "");
}

/** RFC4122-ish unique id (crypto.randomUUID when available). */
export function uid(prefix = "id") {
  try {
    if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
      return `${prefix}_${crypto.randomUUID()}`;
    }
  } catch {
    /* ignore */
  }
  return `${prefix}_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 10)}`;
}
