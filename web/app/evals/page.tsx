import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { pct } from "@/lib/format";
import { getEvalRuns } from "@/lib/queries";
import { LANGUAGE_LABELS } from "@/lib/types";

export const revalidate = 3600;

type Score = { n: number; macro_f1: number; accuracy: number };
type Side = { overall: Score; by_language: Record<string, Score> };
type ClassifierMetrics = { with_language_layer: Side; english_only_baseline: Side };

export default async function EvalsPage() {
  const runs = await getEvalRuns();
  const classifier = runs.find((r) => r.eval_name === "classifier");
  const prd = runs.filter((r) => r.eval_name === "prd_faithfulness");

  const sum = (key: string) => prd.reduce((s, r) => s + Number((r.metrics as Record<string, number>)[key] ?? 0), 0);
  const draftClaims = sum("draft_claims");
  const draftSupported = sum("draft_supported");
  const finalClaims = sum("final_claims");
  const cls = classifier?.metrics as ClassifierMetrics | undefined;
  const withLayer = cls?.with_language_layer;
  const baseline = cls?.english_only_baseline;
  const rows = withLayer
    ? [
        ["Overall", withLayer.overall, baseline?.overall] as const,
        ...Object.entries(withLayer.by_language).map(
          ([lang, v]) => [LANGUAGE_LABELS[lang] ?? lang, v, baseline?.by_language[lang]] as const,
        ),
      ]
    : [];

  return (
    <div className="space-y-10">
      <div>
        <h1 className="text-2xl font-semibold">Evals</h1>
        <p className="max-w-2xl text-sm text-muted-foreground">
          Every number here comes from a stored run. If an eval has not run, it says so.
        </p>
      </div>

      <section className="space-y-2">
        <h2 className="text-lg font-medium">Classifier: macro F1 by language</h2>
        <p className="text-sm text-muted-foreground">
          Measured on a hand-labelled gold set of {withLayer?.overall.n ?? "–"} reviews. The language
          layer (script rules, a language hint, an English gloss and Hinglish-aware instructions) is
          compared with an English-only baseline prompt that gets no language help.
        </p>
        {withLayer ? (
          <>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Language</TableHead>
                  <TableHead className="text-right">Reviews</TableHead>
                  <TableHead className="text-right">With language layer</TableHead>
                  <TableHead className="text-right">English-only baseline</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map(([label, w, b]) => (
                  <TableRow key={label}>
                    <TableCell>{label}</TableCell>
                    <TableCell className="text-right">{w.n}</TableCell>
                    <TableCell className="text-right">{w.macro_f1.toFixed(2)}</TableCell>
                    <TableCell className="text-right">{b?.macro_f1.toFixed(2) ?? "–"}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <ul className="list-disc space-y-1 pl-5 text-xs text-muted-foreground">
              <li>
                The layer helps most on Hindi in Devanagari and romanized Hindi. The baseline is ahead
                on English and Hinglish, and the groups are small, so those gaps may be noise.
              </li>
              <li>
                Macro F1 averages over the types that appear in the gold labels of each row. There are
                no confidence intervals.
              </li>
              <li>
                Reviews were sampled per language using the pipeline&apos;s own language tags, so
                reviews it mis-tagged are under-sampled. Groups with very few reviews (such as
                &quot;Other&quot;) are not meaningful.
              </li>
            </ul>
          </>
        ) : (
          <p className="rounded-md border p-4 text-sm text-muted-foreground">
            Not run yet. It needs the hand-labelled gold set.
          </p>
        )}
      </section>

      <section className="space-y-2">
        <h2 className="text-lg font-medium">PRD faithfulness</h2>
        <p className="text-sm text-muted-foreground">
          Share of PRD claims that the cited reviews support, as judged by the verifier. Before is the
          writer&apos;s first draft; after is what survives the rewrite and drop steps.
        </p>
        {draftClaims > 0 ? (
          <div className="grid max-w-xl grid-cols-3 gap-3">
            {[
              ["PRDs", String(prd.length)],
              ["First draft supported", pct(draftSupported / draftClaims)],
              ["Claims kept after verifier", `${finalClaims} of ${draftClaims}`],
            ].map(([k, v]) => (
              <div key={k} className="rounded-md border p-3">
                <p className="text-xs text-muted-foreground">{k}</p>
                <p className="text-xl font-semibold">{v}</p>
              </div>
            ))}
          </div>
        ) : (
          <p className="rounded-md border p-4 text-sm text-muted-foreground">
            No PRDs have been written yet.
          </p>
        )}
        <p className="text-xs text-muted-foreground">
          Caveat: the writer and the verifier are the same model with different prompts, so this
          measures consistency, not independent truth.
        </p>
      </section>

      <section className="space-y-2">
        <h2 className="text-lg font-medium">Cost per 1,000 reviews</h2>
        <p className="rounded-md border p-4 text-sm text-muted-foreground">
          Not measured yet. It will come from Langfuse token usage once the cost eval has run.
        </p>
      </section>
    </div>
  );
}
