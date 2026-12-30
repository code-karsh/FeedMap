/** Fix tracker maths: complaint rate per app version, before vs after a fix version. */

export function parseVersion(v: string | null): number[] | null {
  if (!v) return null;
  const parts = v.split(".").map((p) => parseInt(p, 10));
  return parts.some(Number.isNaN) ? null : parts;
}

export function compareVersions(a: number[], b: number[]): number {
  for (let i = 0; i < Math.max(a.length, b.length); i++) {
    const d = (a[i] ?? 0) - (b[i] ?? 0);
    if (d !== 0) return d;
  }
  return 0;
}

export type VersionRow = { version: string; reviews: number; complaints: number; rate: number };

export function versionRows(all: (string | null)[], inTheme: (string | null)[]): VersionRow[] {
  const total = new Map<string, number>();
  const hits = new Map<string, number>();
  for (const v of all) if (v && parseVersion(v)) total.set(v, (total.get(v) ?? 0) + 1);
  for (const v of inTheme) if (v && parseVersion(v)) hits.set(v, (hits.get(v) ?? 0) + 1);
  return [...total.entries()]
    .map(([version, reviews]) => {
      const complaints = hits.get(version) ?? 0;
      return { version, reviews, complaints, rate: complaints / reviews };
    })
    .sort((a, b) => compareVersions(parseVersion(a.version)!, parseVersion(b.version)!));
}

export const MIN_REVIEWS_PER_SIDE = 100;
// Below this a version's rate is noise (one complaint out of one review is 100%).
// Only the chart drops them; the before/after totals still count every review.
export const MIN_REVIEWS_PER_VERSION = 30;

export function beforeAfter(rows: VersionRow[], fixVersion: string) {
  const fix = parseVersion(fixVersion);
  if (!fix) return null;
  const side = (pick: (c: number) => boolean) => {
    const sel = rows.filter((r) => pick(compareVersions(parseVersion(r.version)!, fix)));
    const reviews = sel.reduce((s, r) => s + r.reviews, 0);
    const complaints = sel.reduce((s, r) => s + r.complaints, 0);
    return { reviews, complaints, rate: reviews ? complaints / reviews : 0 };
  };
  const before = side((c) => c < 0);
  const after = side((c) => c >= 0);
  const change = before.rate > 0 ? (after.rate - before.rate) / before.rate : null;
  const enough = before.reviews >= MIN_REVIEWS_PER_SIDE && after.reviews >= MIN_REVIEWS_PER_SIDE;
  return { before, after, change, enough };
}
