import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { pct } from "@/lib/format";
import { getEvalRuns } from "@/lib/queries";
import { LANGUAGE_LABELS } from "@/lib/types";

export const revalidate = 3600;

type LangRow = { multilingual?: number; baseline?: number; n?: number };

export default async function EvalsPage() {
  const runs = await getEvalRuns();
  const classifier = runs.find((r) => r.eval_name === "classifier");
  const prd = runs.filter((r) => r.eval_name === "prd_faithfulness");

  const sum = (key: string) => prd.reduce((s, r) => s + Number((r.metrics as Record<string, number>)[key] ?? 0), 0);
  const draftClaims = sum("draft_claims");
  const draftSupported = sum("draft_supported");
  const finalClaims = sum("final_claims");
  const byLang = (classifier?.metrics as { by_language?: Record<string, LangRow> } | undefined)?.by_language;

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
          Measured on a hand-labelled gold set. The multilingual prompt (original text plus English
          gloss) is compared with an English-only baseline prompt.
        </p>
        {byLang ? (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Language</TableHead>
                <TableHead className="text-right">Reviews</TableHead>
                <TableHead className="text-right">Multilingual F1</TableHead>
                <TableHead className="text-right">English-only baseline F1</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {Object.entries(byLang).map(([lang, v]) => (
                <TableRow key={lang}>
                  <TableCell>{LANGUAGE_LABELS[lang] ?? lang}</TableCell>
                  <TableCell className="text-right">{v.n ?? "–"}</TableCell>
                  <TableCell className="text-right">{v.multilingual?.toFixed(2) ?? "–"}</TableCell>
                  <TableCell className="text-right">{v.baseline?.toFixed(2) ?? "–"}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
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
