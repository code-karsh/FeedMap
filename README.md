# Feedmap

Feedmap turns what Indian users write about an app into a ranked product roadmap. It reads
reviews in English, Hinglish, romanized Hindi, Devanagari Hindi and other Indian languages. It
groups them into themes, scores and ranks the themes, writes a PRD for the top ones where every
claim cites real reviews, drafts GitHub tickets for a human to approve, and then checks whether
complaints dropped after a fix shipped.

**Live site:** https://feed-map.vercel.app · **Demo video:** TODO · **Case study:** `/case-study` on the site

Feedback tools are built for English text, but Indian users write in Hinglish. Feedmap is built
for how India actually writes reviews.

## The problem, and the four gaps it fixes

| # | Gap | What Feedmap does |
|---|-----|-------------------|
| 1 | Hinglish and romanized Hindi get misread by English-first tools | A language layer keeps the original text, adds an English gloss, and classifies on both |
| 2 | AI summaries can invent claims | Every PRD claim cites review IDs, and a verifier rejects claims the cited reviews do not support |
| 3 | The loop stops at the ticket | A fix tracker compares complaint volume per app version, before and after a fix |
| 4 | Tools look at one app at a time | A compare view shows the same themes across an app pair |

Apps covered today: Swiggy and Zomato (food delivery), Groww and Zerodha Kite (investing),
about 10,700 reviews as of 6 December 2026.

## How it works

```
GitHub Actions cron (daily)
  scrape -> language layer + classify -> embed -> cluster into themes -> priority score
         -> PRD writer -> verifier                       (Python, LangGraph)
                          |
                          v
                Supabase Postgres + pgvector
                          ^
                          |  reads only; pages never wait on an LLM
                 Next.js website (Vercel)
                          |
          two live API routes: /api/try  and  /api/tickets
```

- **Pipeline** (`pipeline/`): scrapes Google Play reviews, tags language with cheap script rules
  first and Gemini only for unclear cases, classifies each review, embeds non-praise reviews,
  clusters them with HDBSCAN, names themes, ranks them, and writes and verifies PRDs.
  Everything is cached so nothing is processed twice.
- **Review types:** `bug` (the app is broken), `feature_request`, `ux`, `pricing` (fees,
  charges, offers), `service` (the real-world operation failed: late or missing orders,
  delivery partner behaviour, refunds, support, food quality), `praise`, `other`.
- **Priority score**, shown on the site:
  `0.40 * volume_norm + 0.25 * growth_norm + 0.20 * (5 - avg_rating) / 4 + 0.15 * severity_norm`
- **PRDs:** top 3 themes per app, with problem, evidence, users affected, proposed fix and
  success metric. A claim the verifier cannot support gets one rewrite, then is dropped.
- **Tickets:** drafted automatically, filed to GitHub only after a person approves them.
- **Website** (`web/`): Next.js App Router, Tailwind, shadcn/ui, Recharts. `/api/try` analyses up
  to 30 pasted reviews behind Cloudflare Turnstile (5 requests per visitor per day, with a saved
  example if the free quota runs out).
- **Cost:** it runs on free tiers only: Gemini free tier, Supabase, Vercel Hobby, GitHub
  Actions, Langfuse.

## Run it yourself

You need Python 3.12 with [uv](https://docs.astral.sh/uv/), Node 22, a Supabase project and a
Gemini API key.

1. `uv sync`
2. Copy `.env.example` to `.env` (and the web values to `web/.env.local`). The file says which
   variables the website needs on Vercel.
3. In the Supabase SQL Editor, run the migrations in order:
   `supabase/migrations/001_init.sql`, `002_web.sql`, `003_service_type.sql`,
   `004_label_version.sql`, `005_history_start.sql`.
4. Run the pipeline: `uv run python -m pipeline.run_daily`
5. Run the website: `cd web && npm install && npm run dev`

Other commands:

```
uv run pytest                              # tests (Gemini is mocked)
uv run ruff check .                        # lint
uv run python -m evals.classifier          # classifier eval on the gold set
uv run python -m evals.classifier --slice 50   # the 50-review slice CI runs
uv run python -m evals.cost                # estimated cost from Langfuse traces
uv run python -m pipeline.reclassify       # re-label old reviews after a label change
```

Free-tier notes: Gemini allows 500 requests a day per model, so each daily run is capped
(classify 1,000 reviews, embed 900, write 4 PRDs) and stops cleanly when a daily quota
error comes back. The daily job also keeps the Supabase project from pausing.

## Evals

Every number on the site's Evals page comes from a stored run.

### Classifier: macro F1 by language

Hand-labelled gold set of 228 reviews, with and without the language layer. The baseline is an
English-only prompt that gets no language hint. Run on 6 December 2026.

| Language | Reviews | With language layer | English-only baseline |
|----------|--------:|--------------------:|----------------------:|
| Overall | 228 | 0.810 | 0.773 |
| English | 71 | 0.772 | 0.814 |
| Hindi (Devanagari) | 42 | 0.905 | 0.855 |
| Romanized Hindi | 59 | 0.696 | 0.629 |
| Hinglish | 21 | 0.633 | 0.696 |
| Other Indic | 33 | 0.679 | 0.692 |

Read this honestly: the layer helps most on Devanagari and romanized Hindi, while the baseline
is ahead on English and Hinglish. The groups are small and there are no confidence intervals,
so the English, Hinglish and other-Indic gaps may be noise. Reviews were sampled using the
pipeline's own language tags, so reviews it mis-tagged are under-sampled.

- 50-review CI slice (8 December 2026, after relabelling 321 reviews): macro F1 **0.654 with the
  language layer, 0.863 for the English-only baseline**. The CI floor of 0.6 passed, but the
  baseline is ahead overall and on English (0.759 vs 0.969), Devanagari and Hinglish (0.458 vs
  0.708); the layer is ahead only on romanized Hindi (0.833 vs 0.800), tied on other Indic. The
  slice is tiny (4 to 18 reviews per language), so this is a warning sign, not a verdict. The
  full 228-review run above is the better estimate, and it also had the baseline ahead on
  English and Hinglish. Nothing was tuned after seeing these numbers.
- Gold-set labelling notes: 228 reviews, sampled to cover every language group with at least
  30% complaints per group. Language labels were done by the labeller using script-based rules.
  Type labels were drafted by an AI, then reviewed row by row by the labeller, who changed 32 of
  228 (14%). No second-person agreement check was done. Known ambiguous areas are `hi_latn` vs
  `hinglish`, `service` vs `bug`, and mixed praise-plus-complaint reviews. Some groups are tiny
  (`ux` and `other` have 2 reviews each), so per-group scores for them are not meaningful.

### PRD faithfulness

Share of PRD claims supported by their cited reviews, before and after the verifier:
**TODO** (needs more PRDs than the 2 written so far). The writer and the verifier are the same
model with different prompts, so this measures consistency, not independent truth.

### Cost

Estimated cost on the paid tier (the project itself pays nothing), at Google's list prices and
₹93.10 per US dollar:

| Part | Cost |
|------|------|
| Classification, measured (11,393 reviews) | ₹24.56 per 1,000 reviews |
| Embedding, estimated from text length | ₹0.12 per 1,000 reviews |
| **Total** | **₹24.68 per 1,000 reviews** |
| PRD (2 measured, small sample) | about ₹2.70 each |

The model used for PRDs gets more expensive on 1 January 2027 (about ₹5.39 per PRD).

## Deploying the website

1. Import the GitHub repo in Vercel (Hobby plan) and set **Root Directory** to `web`.
2. Add these environment variables: `GEMINI_API_KEY`, `GEMINI_MODEL_FAST`, `SUPABASE_URL`,
   `SUPABASE_SECRET_KEY`, `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`,
   `GITHUB_TOKEN`, `GITHUB_TICKETS_REPO`, `ADMIN_TOKEN`, `NEXT_PUBLIC_TURNSTILE_SITE_KEY`,
   `TURNSTILE_SECRET_KEY`. The Langfuse keys are for the pipeline only.
3. Run every SQL file in `supabase/migrations/` in order before the first deploy.
4. The pipeline runs in GitHub Actions, not on Vercel. Add its secrets to the repo settings.
5. Before sharing the link, check: the Turnstile site key's allowed domains include the Vercel
   URL; `/api/try` works with a real Turnstile token; one ticket is approved and filed to
   `GITHUB_TICKETS_REPO` end to end; the Vercel URL replaces the README's live-site TODO.

## Limitations

- Review text from Google Play only; no other sources yet.
- The Fix tracker shows one demo ticket (Swiggy, fix version 4.122.0). No real fix shipped, so its
  before/after change is not a finding. Scraped history is only a few weeks and older app
  versions have few reviews.
- Themes and PRDs improve with more reviews per app. Some PRDs are still pending the free quota.
- Cross-app theme matches compare theme centroids after subtracting the pair's mean embedding,
  because raw Gemini embeddings of these reviews are all alike. With only a few themes per app
  the match list is short and a match can be loose.
- The gold set is a single labeller, so the classifier numbers carry that labeller's judgement.

## Repo layout

```
pipeline/   scraper, language layer, classifier, clustering, priority, PRD graph
evals/      gold set, eval scripts, results JSON
web/        Next.js site
supabase/   SQL migrations
.github/workflows/   daily.yml (cron pipeline), ci.yml (tests + eval slice)
```
