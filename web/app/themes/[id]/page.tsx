import Link from "next/link";
import { notFound } from "next/navigation";
import { TicketControls } from "@/components/ticket-controls";
import { Badge } from "@/components/ui/badge";
import { date, num, pct } from "@/lib/format";
import { getApp, getPrd, getReviewsByIds, getTheme, getTicket } from "@/lib/queries";
import { LANGUAGE_LABELS } from "@/lib/types";

export const revalidate = 3600;

export default async function ThemePage({ params }: { params: Promise<{ id: string }> }) {
  const id = Number((await params).id);
  const theme = Number.isInteger(id) ? await getTheme(id) : null;
  if (!theme) notFound();
  const [app, prd] = await Promise.all([getApp(theme.app_id), getPrd(theme.id)]);
  const ticket = prd ? await getTicket(prd.id) : null;
  const reviews = prd ? await getReviewsByIds([...new Set(prd.claims.flatMap((c) => c.review_ids))]) : {};

  return (
    <div className="space-y-6">
      <div>
        <Link href={`/apps/${theme.app_id}`} className="text-sm text-muted-foreground hover:underline">
          ← {app?.name}
        </Link>
        <h1 className="mt-1 text-2xl font-semibold">{theme.name}</h1>
        {theme.description && <p className="text-muted-foreground">{theme.description}</p>}
        <div className="mt-2 flex flex-wrap gap-2">
          <Badge variant="secondary">{theme.volume} reviews</Badge>
          <Badge variant="secondary">growth {pct(theme.growth_14d, true)}</Badge>
          <Badge variant="secondary">avg rating {num(theme.avg_rating)}</Badge>
          <Badge>priority {num(theme.priority_score, 2)}</Badge>
        </div>
      </div>

      {!prd ? (
        <p className="rounded-md border p-4 text-sm text-muted-foreground">
          No PRD for this theme yet. PRDs are written for each app&apos;s top 3 themes.
        </p>
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <Badge variant="outline">
              first-draft faithfulness {prd.faithfulness === null ? "–" : pct(prd.faithfulness)}
            </Badge>
            <span className="text-muted-foreground">
              Share of the writer&apos;s first-draft claims the verifier accepted. Claims below are
              the ones that survived verification.
            </span>
          </div>

          <ClaimsView prd={prd} reviews={reviews} />

          <TicketControls
            ticketId={ticket?.id ?? null}
            status={ticket?.status ?? null}
            issueUrl={ticket?.github_issue_url ?? null}
            fixedIn={ticket?.fixed_in_version ?? null}
          />
        </>
      )}
    </div>
  );
}

const SECTION_ORDER = ["Problem", "Evidence", "Users affected", "Proposed fix", "Success metric"];

function ClaimsView({
  prd,
  reviews,
}: {
  prd: NonNullable<Awaited<ReturnType<typeof getPrd>>>;
  reviews: Awaited<ReturnType<typeof getReviewsByIds>>;
}) {
  // The stored markdown has the sections; claims carry the citations. Show markdown
  // headings in order and match each bullet to its claim by text.
  const sections: { title: string; claims: typeof prd.claims }[] = [];
  let current: { title: string; claims: typeof prd.claims } | null = null;
  for (const line of prd.markdown.split("\n")) {
    const h = line.match(/^## (.+)/);
    if (h && SECTION_ORDER.includes(h[1])) {
      current = { title: h[1], claims: [] };
      sections.push(current);
    } else if (current && line.startsWith("- ")) {
      const claim = prd.claims.find((c) => line.startsWith(`- ${c.text}`));
      if (claim) current.claims.push(claim);
    }
  }
  return (
    <div className="space-y-6">
      {sections.map((s) => (
        <section key={s.title}>
          <h2 className="mb-2 text-lg font-medium">{s.title}</h2>
          <ul className="space-y-3">
            {s.claims.map((c, i) => (
              <li key={i} className="rounded-md border p-3">
                <p>{c.text}</p>
                <details className="mt-2 text-sm">
                  <summary className="cursor-pointer text-muted-foreground">
                    {c.review_ids.length} cited review{c.review_ids.length > 1 ? "s" : ""}
                  </summary>
                  <ul className="mt-2 space-y-2">
                    {c.review_ids.map((rid) => {
                      const r = reviews[rid];
                      return (
                        <li key={rid} className="rounded bg-muted/50 p-2">
                          {r ? (
                            <>
                              <p className="text-xs text-muted-foreground">
                                {LANGUAGE_LABELS[r.language ?? "other"]} · {r.rating}★ · {date(r.review_date)}
                                {r.app_version ? ` · v${r.app_version}` : ""} · {rid.slice(0, 8)}
                              </p>
                              <p className="mt-1">{r.text}</p>
                              {r.gloss_en && r.gloss_en !== r.text && (
                                <p className="mt-1 text-muted-foreground">English: {r.gloss_en}</p>
                              )}
                            </>
                          ) : (
                            <p className="text-muted-foreground">Review {rid.slice(0, 8)} not found</p>
                          )}
                        </li>
                      );
                    })}
                  </ul>
                </details>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
