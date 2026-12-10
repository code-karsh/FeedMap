import Link from "next/link";
import { notFound } from "next/navigation";
import { Badge } from "@/components/ui/badge";
import { getApps, getMatches, getThemes } from "@/lib/queries";
import { num, pct } from "@/lib/format";
import type { Theme } from "@/lib/types";

export const revalidate = 3600;

function ThemeCell({ t }: { t: Theme | undefined }) {
  if (!t) return <div className="p-3 text-sm text-muted-foreground">No matching theme</div>;
  return (
    <div className="p-3">
      <Link href={`/themes/${t.id}`} className="font-medium hover:underline">
        {t.name}
      </Link>
      <p className="text-xs text-muted-foreground">
        {t.volume} reviews · growth {pct(t.growth_14d, true)} · {num(t.avg_rating)}★ · priority{" "}
        {num(t.priority_score, 2)}
      </p>
    </div>
  );
}

export default async function ComparePage({ params }: { params: Promise<{ pair: string }> }) {
  const pair = Number((await params).pair);
  const apps = (await getApps()).filter((a) => a.pair_id === pair);
  if (apps.length !== 2) notFound();
  const [a, b] = apps;
  const [allA, allB] = await Promise.all([getThemes(a.id), getThemes(b.id)]);
  // Generic themes (mostly type `other`) are left out of the comparison.
  const themesA = allA.filter((t) => !t.is_generic);
  const themesB = allB.filter((t) => !t.is_generic);
  const matches = await getMatches(themesA.map((t) => t.id));
  const byA = new Map(themesA.map((t) => [t.id, t]));
  const byB = new Map(themesB.map((t) => [t.id, t]));
  const matchedA = new Set(matches.map((m) => m.theme_a));
  const matchedB = new Set(matches.map((m) => m.theme_b));
  const rows = matches.filter((m) => byA.has(m.theme_a) && byB.has(m.theme_b));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">
          {a.name} vs {b.name}
        </h1>
        <p className="text-sm text-muted-foreground">
          Themes are clustered separately for each app, then matched when their reviews are about
          the same thing.
        </p>
      </div>

      {themesA.length + themesB.length === 0 ? (
        <p className="rounded-md border p-4 text-sm text-muted-foreground">
          No themes yet. They appear after the daily pipeline has run.
        </p>
      ) : (
        <>
          <section>
            <h2 className="mb-2 font-medium">Same problem in both apps</h2>
            {rows.length === 0 ? (
              <p className="text-sm text-muted-foreground">No matching themes found yet.</p>
            ) : (
              <div className="divide-y rounded-md border">
                {rows.map((m) => (
                  <div key={`${m.theme_a}-${m.theme_b}`} className="grid sm:grid-cols-2">
                    <ThemeCell t={byA.get(m.theme_a)} />
                    <ThemeCell t={byB.get(m.theme_b)} />
                    <div className="px-3 pb-2 sm:col-span-2">
                      <Badge variant="outline">similarity {m.similarity.toFixed(2)}</Badge>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          <div className="grid gap-6 sm:grid-cols-2">
            {[
              [a.name, themesA.filter((t) => !matchedA.has(t.id))],
              [b.name, themesB.filter((t) => !matchedB.has(t.id))],
            ].map(([name, list]) => (
              <section key={name as string}>
                <h2 className="mb-2 font-medium">Only in {name as string}</h2>
                <div className="divide-y rounded-md border">
                  {(list as Theme[]).length === 0 && (
                    <p className="p-3 text-sm text-muted-foreground">None</p>
                  )}
                  {(list as Theme[]).map((t) => (
                    <ThemeCell key={t.id} t={t} />
                  ))}
                </div>
              </section>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
