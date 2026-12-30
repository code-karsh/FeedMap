import Link from "next/link";
import { VersionChart } from "@/components/charts";
import { Badge } from "@/components/ui/badge";
import { pct } from "@/lib/format";
import { getApp, getFiledTickets, getVersionCounts } from "@/lib/queries";
import { beforeAfter, MIN_REVIEWS_PER_SIDE, MIN_REVIEWS_PER_VERSION, versionRows } from "@/lib/tracker";

export const revalidate = 3600;

export default async function TrackerPage() {
  const tickets = await getFiledTickets();
  const items = await Promise.all(
    tickets.map(async (t) => {
      const theme = t.prds.themes;
      const [app, counts] = await Promise.all([getApp(theme.app_id), getVersionCounts(theme.app_id, theme.id)]);
      const rows = versionRows(counts.all, counts.inTheme);
      return { t, theme, app, rows, result: beforeAfter(rows, t.fixed_in_version!) };
    }),
  );

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Fix tracker</h1>
        <p className="text-sm text-muted-foreground">
          After a fix ships, did the complaints drop? For each ticket with a fix version, this
          compares the share of reviews in the theme, per app version, before and after.
        </p>
      </div>

      {items.length === 0 && (
        <p className="rounded-md border p-4 text-sm text-muted-foreground">
          Nothing to track yet. Once a ticket is filed, set the version the fix shipped in on its
          theme page and it shows up here.
        </p>
      )}

      {items.map(({ t, theme, app, rows, result }) => (
        <section key={t.id} className="space-y-3 rounded-md border p-4">
          <div className="flex flex-wrap items-center gap-2">
            <Link href={`/themes/${theme.id}`} className="font-medium hover:underline">
              {app?.name}: {theme.name}
            </Link>
            <Badge variant="outline">fix in v{t.fixed_in_version}</Badge>
            {t.github_issue_url && (
              <a className="text-sm underline" href={t.github_issue_url} target="_blank" rel="noreferrer">
                issue
              </a>
            )}
          </div>
          {result && (
            <p className="text-sm">
              Before: {pct(result.before.rate)} of {result.before.reviews} reviews. After:{" "}
              {pct(result.after.rate)} of {result.after.reviews} reviews.{" "}
              {result.enough && result.change !== null ? (
                <strong>
                  Change in complaint rate: {pct(result.change, true)}
                </strong>
              ) : (
                <span className="text-muted-foreground">
                  Too little data to conclude (needs {MIN_REVIEWS_PER_SIDE}+ reviews on each side).
                </span>
              )}
            </p>
          )}
          <VersionChart data={rows.filter((r) => r.reviews >= MIN_REVIEWS_PER_VERSION)} />
          <p className="text-xs text-muted-foreground">
            The chart shows versions with {MIN_REVIEWS_PER_VERSION} or more reviews (
            {rows.filter((r) => r.reviews >= MIN_REVIEWS_PER_VERSION).length} of {rows.length}). The
            before and after figures count every review.
          </p>
        </section>
      ))}
    </div>
  );
}
