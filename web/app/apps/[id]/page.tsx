import Link from "next/link";
import { notFound } from "next/navigation";
import { LanguageChart, WeeklyChart } from "@/components/charts";
import { PriorityFormula } from "@/components/priority-formula";
import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { num, pct } from "@/lib/format";
import { getApp, getComplaintsByWeek, getLanguageMix, getThemes } from "@/lib/queries";
import { LANGUAGE_LABELS } from "@/lib/types";

export const revalidate = 3600;

export default async function AppPage({ params }: { params: Promise<{ id: string }> }) {
  const id = Number((await params).id);
  const app = Number.isInteger(id) ? await getApp(id) : null;
  if (!app) notFound();

  const [themes, mix, weekly] = await Promise.all([
    getThemes(app.id),
    getLanguageMix(app.id),
    getComplaintsByWeek(app.id),
  ]);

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
              <TableHead className="text-right">14-day growth</TableHead>
              <TableHead className="text-right">Avg rating</TableHead>
              <TableHead className="text-right">Avg severity</TableHead>
              <TableHead className="text-right">Priority</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {themes.map((t) => (
              <TableRow key={t.id}>
                <TableCell>
                  <Link href={`/themes/${t.id}`} className="font-medium underline-offset-2 hover:underline">
                    {t.name}
                  </Link>
                  {t.description && <p className="text-xs text-muted-foreground">{t.description}</p>}
                </TableCell>
                <TableCell className="text-right">{t.volume}</TableCell>
                <TableCell className="text-right">{pct(t.growth_14d, true)}</TableCell>
                <TableCell className="text-right">{num(t.avg_rating)}</TableCell>
                <TableCell className="text-right">{num(t.avg_severity)}</TableCell>
                <TableCell className="text-right">
                  <Badge>{num(t.priority_score, 2)}</Badge>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}

      <div className="grid gap-8 md:grid-cols-2">
        <section>
          <h2 className="mb-2 font-medium">Languages in the reviews</h2>
          <LanguageChart data={mix.map((m) => ({ label: LANGUAGE_LABELS[m.language], count: m.count }))} />
        </section>
        <section>
          <h2 className="mb-2 font-medium">Complaints and requests per week</h2>
          <WeeklyChart data={weekly} />
        </section>
      </div>
    </div>
  );
}
