import { getLanguageMix } from "@/lib/queries";
import { LANGUAGE_LABELS } from "@/lib/types";

export const revalidate = 3600;

export default async function CaseStudy() {
  const mix = await getLanguageMix();
  const total = mix.reduce((s, m) => s + m.count, 0);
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
              Whether it improves classification is what the evals page measures against a
              hand-labelled set.
            </p>
          </>
        ) : (
          <p>The data appears once the pipeline has run.</p>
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
