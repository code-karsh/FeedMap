export const pct = (v: number | null, signed = false) =>
  v === null ? "–" : `${signed && v > 0 ? "+" : ""}${Math.round(v * 100)}%`;
export const num = (v: number | null, digits = 1) => (v === null ? "–" : v.toFixed(digits));
export const date = (s: string) => new Date(s).toISOString().slice(0, 10);
