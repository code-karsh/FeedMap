import Link from "next/link";
import { getEvalRuns, getLanguageMix } from "@/lib/queries";
import { LANGUAGE_LABELS } from "@/lib/types";

export const revalidate = 3600;

type Score = { n: number; macro_f1: number };
type Side = { overall: Score; by_language: Record<string, Score> };
type ClassifierMetrics = { with_language_layer: Side; english_only_baseline: Side };
type CostMetrics = { headline_inr_per_1000_reviews: number | null };

export default async function CaseStudy() {
  const mix = await getLanguageMix();
  const total = mix.reduce((s, m) => s + m.count, 0);
  const runs = await getEvalRuns();
  const cls = runs.find((r) => r.eval_name === "classifier")?.metrics as ClassifierMetrics | undefined;
  const cost = runs.find((r) => r.eval_name === "cost")?.metrics as CostMetrics | undefined;
  const f1 = (side: Side | undefined, lang: string) => side?.by_language[lang]?.macro_f1.toFixed(2);
  return (
    <article className="prose-sm mx-auto max-w-2xl space-y-6 leading-relaxed">
      <h1 className="text-2xl font-semibold">Case study: reading how India actually writes reviews</h1>

      <section className="space-y-2">
        <h2 className="text-lg font-medium">The problem</h2>
        <p>
          Most feedback tools assume English. Indian users write in English, Hindi, romanized Hindi
          and Hinglish, often in one sentence. &quot;bohot khatiya app he sirf thug karta he&quot; is
          a pricing complaint, and an English-first tool reads it as noise.
        </p>
      </section>

      <section className="space-y-2">
        <h2 className="text-lg font-medium">What it does</h2>
        <ul className="list-disc space-y-1 pl-5">
          <li>Keeps the original review, adds an English gloss, and classifies on both.</li>
          <li>Clusters reviews into themes per app and scores them with a visible formula.</li>
          <li>Writes PRDs where every claim cites review IDs, and a verifier checks each claim.</li>
          <li>Files a GitHub ticket only after a human approves it.</li>
          <li>Tracks complaint share per app version before and after a fix.</li>
        </ul>
      </section>

      <section className="space-y-2">
        <h2 className="text-lg font-medium">What the data looks like</h2>
        {total > 0 ? (
          <>
            <p>{total.toLocaleString()} Play Store reviews across four apps, by detected language:</p>
            <ul className="list-disc pl-5">
              {mix.map((m) => (
                <li key={m.language}>
                  {LANGUAGE_LABELS[m.language]}: {m.count.toLocaleString()} ({((m.count / total) * 100).toFixed(1)}%)
                </li>
              ))}
            </ul>
            <p>
              Most reviews are English, so the Hinglish layer matters for a minority of reviews.
              The next section shows whether it improves classification.
            </p>
          </>
        ) : (
          <p>The data appears once the pipeline has run.</p>
        )}
      </section>

      <section className="space-y-2">
        <h2 className="text-lg font-medium">Does the language layer help?</h2>
        {cls ? (
          <>
            <p>
              Mixed. On a hand-labelled set of {cls.with_language_layer.overall.n} reviews, the
              classifier scores {cls.with_language_layer.overall.macro_f1.toFixed(2)} macro F1 with the
              language layer and {cls.english_only_baseline.overall.macro_f1.toFixed(2)} with an
              English-only prompt that gets no language help.
            </p>
            <ul className="list-disc space-y-1 pl-5">
              <li>
                It helps on Hindi written in Devanagari ({f1(cls.with_language_layer, "hi_deva")} vs{" "}
                {f1(cls.english_only_baseline, "hi_deva")}) and on romanized Hindi (
                {f1(cls.with_language_layer, "hi_latn")} vs {f1(cls.english_only_baseline, "hi_latn")}).
              </li>
              <li>
                It does not help on English ({f1(cls.with_language_layer, "en")} vs{" "}
                {f1(cls.english_only_baseline, "en")}) or on Hinglish (
                {f1(cls.with_language_layer, "hinglish")} vs {f1(cls.english_only_baseline, "hinglish")}).
                The groups are small, 21 to 71 reviews, and there are no confidence intervals, so
                those gaps may be noise. The Hinglish result is the opposite of what the project
                set out to show, and it is reported as it came out.
              </li>
            </ul>
            <p>
              Details and caveats are on the{" "}
              <Link className="underline" href="/evals">
                evals page
              </Link>
              .
              {cost?.headline_inr_per_1000_reviews != null
                ? ` Estimated cost on the paid tier is about ₹${cost.headline_inr_per_1000_reviews.toFixed(0)} per 1,000 reviews; the project itself runs free.`
                : ""}
            </p>
          </>
        ) : (
          <p>The classifier eval has not run yet. Its results appear here once it has.</p>
        )}
      </section>

      <section className="space-y-2">
        <h2 className="text-lg font-medium">What went wrong along the way</h2>
        <ul className="list-disc space-y-1 pl-5">
          <li>
            The Gemini free tier allows 1,000 embedding requests a day, and each text counts as one.
            An early run spent most of that on praise reviews, which are never clustered. Embeddings
            now skip praise and stop at a daily cap.
          </li>
          <li>
            The first set of review types missed a whole category. Late or missing orders, delivery
            partner behaviour, refunds, support that never answers and bad food fit neither{" "}
            <code>bug</code> nor <code>pricing</code>. In the hand-labelled gold set, 29 of the 228
            reviews fall in it, so a <code>service</code> type was added and existing reviews are
            being relabelled with it.
          </li>
          <li>
            The free tier allows 500 classifier requests a day, and the first full classification
            of about 10,500 reviews used most of one day&apos;s allowance. Every Gemini request is
            now counted per step, and the daily job stops cleanly when a daily quota error comes
            back instead of retrying until it times out.
          </li>
          <li>
            About three quarters of all reviews are praise. The roadmap only needs problems and
            requests, so themes are built from the remaining quarter.
          </li>
          <li>
            The PRD writer and verifier are the same model with different prompts, so the
            faithfulness number measures consistency, not independent truth.
          </li>
        </ul>
      </section>
    </article>
  );
}
