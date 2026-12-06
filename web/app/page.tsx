import Link from "next/link";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { getApps, getThemes } from "@/lib/queries";

export const revalidate = 3600;

const GAPS = [
  ["Hinglish gets misread", "The original review is kept, an English gloss is added, and both are classified."],
  ["AI summaries invent claims", "Every PRD claim cites review IDs, and a verifier rejects unsupported ones."],
  ["The loop stops at the ticket", "The fix tracker compares complaints per app version, before and after a fix."],
  ["One app at a time", "The compare view lines up the same themes across an app pair."],
];

export default async function Home() {
  const apps = await getApps();
  const cards = await Promise.all(
    apps.map(async (app) => ({ app, top: (await getThemes(app.id))[0] ?? null })),
  );
  return (
    <div className="space-y-10">
      <section className="space-y-3">
        <h1 className="text-3xl font-semibold tracking-tight">
          Feedback tools are built for English. Indian users write in Hinglish.
        </h1>
        <p className="max-w-3xl text-muted-foreground">
          Feedmap turns what Indian users write about an app, in English, Hinglish, romanized Hindi
          and Indian languages, into a ranked roadmap: themes sized and scored, PRDs where every claim
          cites real reviews, tickets after human approval, and a tracker that checks whether
          complaints dropped after a fix.
        </p>
      </section>

      <section className="grid gap-4 sm:grid-cols-2">
        {cards.map(({ app, top }) => (
          <Link key={app.id} href={`/apps/${app.id}`}>
            <Card className="h-full transition hover:border-foreground/40">
              <CardHeader>
                <CardTitle>{app.name}</CardTitle>
                <CardDescription>
                  {top ? "Top theme right now" : "Themes appear once the pipeline has run"}
                </CardDescription>
              </CardHeader>
              {top && (
                <CardContent className="space-y-2">
                  <p className="font-medium">{top.name}</p>
                  <div className="flex gap-2">
                    <Badge variant="secondary">{top.volume} reviews</Badge>
                    <Badge variant="outline">priority {top.priority_score?.toFixed(2)}</Badge>
                  </div>
                </CardContent>
              )}
            </Card>
          </Link>
        ))}
      </section>

      <section>
        <h2 className="mb-3 text-xl font-semibold">Four gaps this fixes</h2>
        <div className="grid gap-3 sm:grid-cols-2">
          {GAPS.map(([title, body], i) => (
            <div key={title} className="rounded-md border p-4">
              <p className="font-medium">
                {i + 1}. {title}
              </p>
              <p className="mt-1 text-sm text-muted-foreground">{body}</p>
            </div>
          ))}
        </div>
      </section>

      <p className="text-sm">
        Have reviews of your own? <Link className="underline" href="/try">Try it on up to 30 pasted reviews</Link>.
      </p>
    </div>
  );
}
