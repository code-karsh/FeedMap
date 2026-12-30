import { supabase } from "./supabase";
import type { App, EvalRun, Prd, Review, Theme, Ticket } from "./types";
import { LANGUAGES } from "./types";

const PAGE = 1000; // Supabase returns at most 1000 rows per request

async function fetchAll<T>(
  build: (from: number, to: number) => PromiseLike<{ data: T[] | null; error: unknown }>,
): Promise<T[]> {
  const rows: T[] = [];
  for (;;) {
    const { data, error } = await build(rows.length, rows.length + PAGE - 1);
    if (error) throw error;
    rows.push(...(data ?? []));
    if (!data || data.length < PAGE) return rows;
  }
}

export async function getApps(): Promise<App[]> {
  const { data } = await supabase.from("apps").select("*").order("id");
  return (data ?? []) as App[];
}

export async function getApp(id: number): Promise<App | null> {
  const { data } = await supabase.from("apps").select("*").eq("id", id).maybeSingle();
  return data as App | null;
}

/** An app's themes, ranked. Generic ones (mostly type `other`, no real problem) are left out. */
export async function getThemes(appId: number): Promise<Theme[]> {
  const { data } = await supabase
    .from("themes")
    .select("*")
    .eq("app_id", appId)
    .eq("is_generic", false)
    .gt("volume", 0)
    .order("priority_score", { ascending: false });
  return (data ?? []) as Theme[];
}

export async function getTheme(id: number): Promise<Theme | null> {
  const { data } = await supabase.from("themes").select("*").eq("id", id).maybeSingle();
  return data as Theme | null;
}

export async function getPrd(themeId: number): Promise<Prd | null> {
  const { data } = await supabase.from("prds").select("*").eq("theme_id", themeId).maybeSingle();
  return data as Prd | null;
}

export async function getTicket(prdId: number): Promise<Ticket | null> {
  const { data } = await supabase.from("tickets").select("*").eq("prd_id", prdId).maybeSingle();
  return data as Ticket | null;
}

export async function getReviewsByIds(ids: string[]): Promise<Record<string, Review>> {
  if (ids.length === 0) return {};
  const { data } = await supabase
    .from("reviews")
    .select("review_id,app_id,text,gloss_en,rating,review_date,app_version,language,type,severity")
    .in("review_id", ids);
  return Object.fromEntries(((data ?? []) as Review[]).map((r) => [r.review_id, r]));
}

export async function getLanguageMix(appId?: number): Promise<{ language: string; count: number }[]> {
  return Promise.all(
    LANGUAGES.map(async (language) => {
      let q = supabase
        .from("reviews")
        .select("review_id", { count: "exact", head: true })
        .eq("language", language);
      if (appId) q = q.eq("app_id", appId);
      const { count } = await q;
      return { language, count: count ?? 0 };
    }),
  );
}

/** Monday (UTC) of the week containing `d`, as YYYY-MM-DD. */
function mondayOf(d: Date): string {
  const m = new Date(d);
  m.setUTCDate(m.getUTCDate() - ((m.getUTCDay() + 6) % 7));
  return m.toISOString().slice(0, 10);
}

/**
 * Non-praise reviews per ISO week, for the dashboard chart. Weeks before the app's fully scraped
 * history (`historyStart`) are left out: the scrape keeps only the newest reviews up to a cap,
 * so older weeks are sparse and would look like a sudden spike. The current week is left out too:
 * it is unfinished and would look like a sudden drop.
 */
export async function getComplaintsByWeek(
  appId: number,
  historyStart: string | null = null,
): Promise<{ week: string; count: number }[]> {
  const rows = await fetchAll<{ review_date: string }>((from, to) =>
    supabase
      .from("reviews")
      .select("review_date")
      .eq("app_id", appId)
      .neq("type", "praise")
      .order("review_date")
      .range(from, to),
  );
  // The first week that starts on or after the history start; the week before it is partial.
  let firstWeek = "";
  if (historyStart) {
    const start = new Date(historyStart);
    firstWeek = mondayOf(start) >= historyStart ? mondayOf(start) : mondayOf(new Date(start.getTime() + 7 * 864e5));
  }
  const thisWeek = mondayOf(new Date());
  const buckets = new Map<string, number>();
  for (const r of rows) {
    const key = mondayOf(new Date(r.review_date));
    if (key < firstWeek || key >= thisWeek) continue;
    buckets.set(key, (buckets.get(key) ?? 0) + 1);
  }
  return [...buckets.entries()].sort().map(([week, count]) => ({ week, count }));
}

/** How many problem and request reviews exist for an app, and how many are embedded (clustered). */
export async function getThemeCoverage(appId: number): Promise<{ embedded: number; total: number }> {
  const base = () =>
    supabase.from("reviews").select("review_id", { count: "exact", head: true }).eq("app_id", appId).neq("type", "praise");
  const [total, embedded] = await Promise.all([base(), base().not("embedding", "is", null)]);
  return { embedded: embedded.count ?? 0, total: total.count ?? 0 };
}

export async function getMatches(themeIds: number[]) {
  if (themeIds.length === 0) return [];
  const { data } = await supabase
    .from("theme_matches")
    .select("theme_a,theme_b,similarity")
    .in("theme_a", themeIds);
  return (data ?? []) as { theme_a: number; theme_b: number; similarity: number }[];
}

/** (theme review versions, all review versions) for the fix tracker. */
export async function getVersionCounts(appId: number, themeId: number) {
  const all = await fetchAll<{ app_version: string | null }>((from, to) =>
    supabase.from("reviews").select("app_version").eq("app_id", appId).order("review_id").range(from, to),
  );
  const inTheme = await fetchAll<{ app_version: string | null }>((from, to) =>
    supabase
      .from("reviews")
      .select("app_version")
      .eq("theme_id", themeId)
      .order("review_id")
      .range(from, to),
  );
  return { all: all.map((r) => r.app_version), inTheme: inTheme.map((r) => r.app_version) };
}

export async function getFiledTickets() {
  const { data } = await supabase
    .from("tickets")
    .select("*, prds(theme_id, themes(id, name, app_id))")
    .not("fixed_in_version", "is", null)
    .order("created_at", { ascending: false });
  return (data ?? []) as unknown as (Ticket & {
    prds: { theme_id: number; themes: { id: number; name: string; app_id: number } };
  })[];
}

export async function getEvalRuns(): Promise<EvalRun[]> {
  const { data } = await supabase
    .from("eval_runs")
    .select("*")
    .order("created_at", { ascending: false })
    .limit(500);
  return (data ?? []) as EvalRun[];
}
