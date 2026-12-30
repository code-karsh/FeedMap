import Link from "next/link";
import { notFound } from "next/navigation";
import { LanguageChart, WeeklyChart } from "@/components/charts";
import { PriorityFormula } from "@/components/priority-formula";
import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { num, pct } from "@/lib/format";
import { getApp, getComplaintsByWeek, getLanguageMix, getThemeCoverage, getThemes } from "@/lib/queries";
import { LANGUAGE_LABELS } from "@/lib/types";

export const revalidate = 3600;

export default async function AppPage({ params }: { params: Promise<{ id: string }> }) {
  const id = Number((await params).id);
  const app = Number.isInteger(id) ? await getApp(id) : null;
  if (!app) notFound();

  const [themes, mix, weekly, coverage] = await Promise.all([
    getThemes(app.id),
    getLanguageMix(app.id),
    getComplaintsByWeek(app.id, app.history_start),
    getThemeCoverage(app.id),
  ]);
  const noGrowth = themes.length > 0 && themes.every((t) => t.growth_14d === null);
  const growthFrom = app.history_start
    ? new Date(new Date(app.history_start).getTime() + 28 * 864e5).toISOString().slice(0, 10)
    : null;

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-semibold">{app.name}</h1>
        <p className="text-sm text-muted-foreground">
          Themes ranked by priority. Praise is left out; themes are problems and requests.
        </p>
      </div>

      <PriorityFormula />

      {themes.length === 0 ? (
        <p className="rounded-md border p-4 text-sm text-muted-foreground">
          No themes yet. They appear after the daily pipeline has embedded and clustered this
          app&apos;s reviews.
        </p>
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Theme</TableHead>
              <TableHead className="text-right">Reviews</TableHead>
              <TableHead className="hidden text-right md:table-cell">14-day growth</TableHead>
              <TableHead className="hidden text-right sm:table-cell">Avg rating</TableHead>
              <TableHead className="hidden text-right md:table-cell">Avg severity</TableHead>
              <TableHead className="text-right">Priority</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {themes.map((t) => (
              <TableRow key={t.id}>
                <TableCell className="min-w-40 whitespace-normal">
                  <Link href={`/themes/${t.id}`} className="font-medium underline-offset-2 hover:underline">
                    {t.name}
                  </Link>
                  {t.description && <p className="hidden sm:block text-xs text-muted-foreground">{t.description}</p>}
                </TableCell>
                <TableCell className="text-right">{t.volume}</TableCell>
                <TableCell className="hidden text-right md:table-cell">{pct(t.growth_14d, true)}</TableCell>
                <TableCell className="hidden text-right sm:table-cell">{num(t.avg_rating)}</TableCell>
                <TableCell className="hidden text-right md:table-cell">{num(t.avg_severity)}</TableCell>
                <TableCell className="text-right">
                  <Badge>{num(t.priority_score, 2)}</Badge>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}

      {themes.length > 0 && (
        <div className="space-y-1 text-xs text-muted-foreground">
          {coverage.total > coverage.embedded && (
            <p>
              Themes are built from {coverage.embedded.toLocaleString("en-IN")} of{" "}
              {coverage.total.toLocaleString("en-IN")} problem and request reviews. The rest wait for
              the free embedding limit (900 reviews a day), and more themes appear as that clears.
            </p>
          )}
          {noGrowth && (
            <p>
              14-day growth is blank for now. It needs 28 days of fully scraped reviews, and the
              scrape of {app.name} only reaches back to {app.history_start}
              {growthFrom ? `, so it starts on ${growthFrom}` : ""}. Until then it adds nothing to the
              priority score.
            </p>
          )}
        </div>
      )}

      <div className="grid gap-8 md:grid-cols-2">
        <section>
          <h2 className="mb-2 font-medium">Languages in the reviews</h2>
          <LanguageChart data={mix.map((m) => ({ label: LANGUAGE_LABELS[m.language], count: m.count }))} />
        </section>
        <section>
          <h2 className="mb-2 font-medium">Complaints and requests per week</h2>
          <WeeklyChart data={weekly} />
          <p className="mt-1 text-xs text-muted-foreground">The current, unfinished week is left out.</p>
          {app.history_start && (
            <p className="mt-1 text-xs text-muted-foreground">
              Weeks before {app.history_start} are left out. The scrape keeps the newest reviews up
              to a cap, so older weeks are sparse and would look like a sudden spike.
            </p>
          )}
        </section>
      </div>
    </div>
  );
}
