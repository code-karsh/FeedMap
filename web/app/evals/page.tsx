import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { pct } from "@/lib/format";
import { getEvalRuns } from "@/lib/queries";
import { LANGUAGE_LABELS } from "@/lib/types";

export const revalidate = 3600;

const LANGUAGE_ORDER = Object.keys(LANGUAGE_LABELS);
const languageOrder = (lang: string) => {
  const i = LANGUAGE_ORDER.indexOf(lang);
  return i === -1 ? LANGUAGE_ORDER.length : i;
};

type Score = { n: number; macro_f1: number; accuracy: number };
type Side = { overall: Score; by_language: Record<string, Score> };
type Priced = { inr_each: number | null; inr_each_from_2027_01_01: number | null; items: number };
type CostMetrics = {
  label: string;
  usd_inr: number;
  headline_inr_per_1000_reviews: number | null;
  classification: { inr_per_1000_reviews: number | null; reviews: number };
  embedding: { inr_per_1000_reviews: number };
  prd: Priced;
  theme_naming: Priced;
};
type ClassifierMetrics = { with_language_layer: Side; english_only_baseline: Side };

export default async function EvalsPage() {
  const runs = await getEvalRuns();
  const classifier = runs.find((r) => r.eval_name === "classifier");
  const prd = runs.filter((r) => r.eval_name === "prd_faithfulness");

  const sum = (key: string) => prd.reduce((s, r) => s + Number((r.metrics as Record<string, number>)[key] ?? 0), 0);
  const draftClaims = sum("draft_claims");
  const draftSupported = sum("draft_supported");
  const finalClaims = sum("final_claims");
  const rewriteClaims = sum("rewrite_claims");
  const rewriteSupported = sum("rewrite_supported");
  const rewrittenPrds = prd.filter((r) => Number((r.metrics as Record<string, number>).rewrite_claims ?? 0) > 0).length;
  const costRun = runs.find((r) => r.eval_name === "cost");
  const cost = costRun?.metrics as CostMetrics | undefined;
  const cls = classifier?.metrics as ClassifierMetrics | undefined;
  const withLayer = cls?.with_language_layer;
  const baseline = cls?.english_only_baseline;
  const rows = withLayer
    ? [
        ["Overall", withLayer.overall, baseline?.overall] as const,
        ...Object.entries(withLayer.by_language)
          .sort(([a], [b]) => languageOrder(a) - languageOrder(b)) // "Other" last
          .map(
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
          <>
            <div className="grid max-w-2xl grid-cols-2 gap-3 sm:grid-cols-4">
              {[
                ["PRDs", String(prd.length), ""],
                [
                  "First draft supported",
                  pct(draftSupported / draftClaims),
                  `${draftSupported} of ${draftClaims} claims`,
                ],
                [
                  "After one rewrite",
                  rewriteClaims > 0 ? pct(rewriteSupported / rewriteClaims) : "–",
                  rewriteClaims > 0
                    ? `${rewriteSupported} of ${rewriteClaims} claims, in ${rewrittenPrds} PRD${rewrittenPrds === 1 ? "" : "s"}`
                    : "no PRD needed one",
                ],
                ["Claims kept in PRDs", String(finalClaims), "unsupported claims dropped"],
              ].map(([k, v, sub]) => (
                <div key={k} className="rounded-md border p-3">
                  <p className="text-xs text-muted-foreground">{k}</p>
                  <p className="text-xl font-semibold">{v}</p>
                  {sub ? <p className="text-xs text-muted-foreground">{sub}</p> : null}
                </div>
              ))}
            </div>
            <p className="text-xs text-muted-foreground">
              A rewrite writes the whole PRD again, so its claim count can differ from the first
              draft&apos;s. Only claims the verifier accepts are kept.
            </p>
          </>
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
        <p className="text-sm text-muted-foreground">
          Estimated cost on the paid tier. Feedmap runs on the free tier and pays nothing; this prices
          the tokens it really used at Google&apos;s list prices.
        </p>
        {cost?.headline_inr_per_1000_reviews != null ? (
          <>
            <div className="grid max-w-xl grid-cols-3 gap-3">
              {[
                ["Total", `₹${cost.headline_inr_per_1000_reviews.toFixed(2)}`],
                ["Classification", `₹${cost.classification.inr_per_1000_reviews?.toFixed(2)}`],
                ["Embedding (estimated)", `₹${cost.embedding.inr_per_1000_reviews.toFixed(2)}`],
              ].map(([k, v]) => (
                <div key={k} className="rounded-md border p-3">
                  <p className="text-xs text-muted-foreground">{k}</p>
                  <p className="text-xl font-semibold">{v}</p>
                </div>
              ))}
            </div>
            <ul className="list-disc space-y-1 pl-5 text-xs text-muted-foreground">
              <li>
                Per 1,000 reviews scraped. Classification is measured from {cost.classification.reviews.toLocaleString("en-IN")}{" "}
                reviews in Langfuse traces. Embedding is estimated from text length, and only
                non-praise reviews are embedded.
              </li>
              <li>
                Themes and PRDs are a fixed cost per run, not per review: about ₹
                {cost.prd.inr_each?.toFixed(2)} per PRD (from {cost.prd.items} PRDs, a small sample)
                and ₹{cost.theme_naming.inr_each?.toFixed(2)} per theme name. The PRD and theme model
                gets more expensive on 1 January 2027 (₹{cost.prd.inr_each_from_2027_01_01?.toFixed(2)} per
                PRD).
              </li>
              <li>
                Rupees at ₹{cost.usd_inr} per US dollar. Traces recorded before thinking tokens
                were counted may understate the cost a little.
              </li>
            </ul>
          </>
        ) : (
          <p className="rounded-md border p-4 text-sm text-muted-foreground">
            Not measured yet. It comes from Langfuse token usage once the cost eval has run.
          </p>
        )}
      </section>
    </div>
  );
}
