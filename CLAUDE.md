# Feedmap

Feedmap turns what Indian users write about an app (English, Hinglish, romanized Hindi, Indian languages) into a ranked roadmap: themes sized and scored, PRDs where every claim cites real reviews, GitHub tickets after human approval, and a fix tracker that checks whether complaints dropped after a release.

Pitch: feedback tools are built for English text, but Indian users write in Hinglish. Feedmap is built for how India actually writes reviews.

This is a portfolio project built in 7 days. It must be free to run, live on the web, and honest in its evals.

## Gaps we fix (keep every feature tied to one of these)

1. Hinglish and romanized Hindi get misread by English-first tools -> language layer that keeps the original, adds an English gloss, and classifies on both.
2. AI summaries can invent claims -> every PRD claim cites review IDs, and a verifier agent rejects unsupported claims.
3. The loop stops at the ticket -> fix tracker compares complaint volume per app version, before and after a fix.
4. One app at a time -> competitor view with the same themes across an app pair.

## Architecture

- **Daily pipeline (Python, GitHub Actions cron):** scrape -> language layer -> classify -> embed + cluster -> prioritize -> PRD writer -> verifier. Writes everything to Supabase.
- **Website (Next.js on Vercel):** reads results from Supabase. Pages never wait on an LLM call.
- **Live API routes (Vercel):** only two: `/api/try` (analyze up to 30 pasted reviews) and `/api/tickets` (file an approved ticket to GitHub).
- No separate backend server.

## Stack

- Python 3.12, uv, LangGraph, Pydantic, google-genai SDK, BERTopic, google-play-scraper, pytest
- Gemini API (free tier): fast model for classification, smarter model for PRDs and verification. Read model IDs from env, never hardcode
- Gemini embeddings stored in Supabase Postgres with pgvector
- Langfuse for tracing (EU region, base URL https://cloud.langfuse.com)
- Next.js (App Router, TypeScript), Tailwind, shadcn/ui, Recharts, deployed on Vercel Hobby
- Cloudflare Turnstile on `/api/try`
- GitHub REST API for tickets, target repo `code-karsh/feedmap-demo-tickets`

## Repo layout

```
pipeline/        # scraper, language layer, classifier, clustering, priority, PRD graph
  graph.py       # LangGraph definition
  run_daily.py   # entry point for the cron job
evals/           # gold set, eval scripts, results JSON
  gold_set.csv   # hand-labelled by Utkarsh, never edit without asking
web/             # Next.js app
supabase/        # SQL migrations
.github/workflows/
  daily.yml      # cron pipeline
  ci.yml         # tests on every PR + 50-review eval slice when pipeline/ or evals/ change
```

## Apps (verify package IDs on the Play Store before first scrape)

- Pair 1: Swiggy `in.swiggy.android`, Zomato `com.application.zomato`
- Pair 2: Groww `com.nextbillion.groww`, Zerodha Kite `com.zerodha.kite3`

## Data model (Supabase)

- `apps`: id, package_id, name, pair_id
- `reviews`: review_id (unique, from Play Store), app_id, text, rating, review_date, app_version, thumbs_up, language, script, gloss_en, type, theme_id, severity (1-3), sentiment, embedding (vector)
- `themes`: id, app_id, name, description, volume, growth_14d, avg_rating, avg_severity, priority_score, updated_at
- `prds`: id, theme_id, markdown, claims (jsonb: list of {text, review_ids}), faithfulness, verified_at
- `tickets`: id, prd_id, status (draft | approved | filed), github_issue_url, created_at
- `eval_runs`: id, eval_name, metrics (jsonb), config (jsonb), created_at

## Pipeline rules

- **Language tags:** `en`, `hi_deva` (Hindi in Devanagari), `hi_latn` (romanized Hindi), `hinglish` (code-mixed), `other_indic`, `other`. Use cheap rules first (script detection), call Gemini only for unclear cases.
- **Never overwrite original review text.** The gloss goes in `gloss_en`.
- **Types:** `bug`, `feature_request`, `ux`, `pricing`, `service`, `praise`, `other`. All LLM outputs are structured JSON validated with Pydantic. Retry once on invalid JSON, then mark the review as `other`.
- **Priority score** (show this formula on the website):
  `0.40 * volume_norm + 0.25 * growth_norm + 0.20 * (5 - avg_rating) / 4 + 0.15 * severity_norm`
- **PRDs:** top 3 themes per app. Sections: problem, evidence, users affected, proposed fix, success metric. Every claim must cite 1 or more review IDs. The verifier checks each claim against its cited reviews and sends unsupported claims back for one rewrite. Claims still unsupported after that are dropped.
- **Tickets:** never file to GitHub without `status = approved`.

## Free tier limits (design around them)

- Gemini free tier is rate limited per project: batch reviews (20 to 50 per call), add exponential backoff on 429s, and cache results so nothing is processed twice.
- Supabase free projects pause after 7 days without database activity. The daily job keeps it awake.
- `/api/try`: Turnstile, max 30 reviews per request, max 5 requests per visitor per day. On quota errors, show a saved example instead of an error.
- GitHub Actions: keep the daily job under 30 minutes.

## Evals (results go to `eval_runs` and the website's Evals page)

- Classifier: macro F1 on `evals/gold_set.csv`, split by language. Always also run the English-only baseline prompt for comparison.
- PRD faithfulness: % of claims supported by cited reviews, before and after the verifier.
- Cost: rupees per 1,000 reviews, from Langfuse.
- CI runs the classifier eval on a fixed 50-review slice.

## Environment variables (in `.env`, never committed)

```
GEMINI_API_KEY=
GEMINI_MODEL_FAST=
GEMINI_MODEL_SMART=
GEMINI_EMBED_MODEL=
SUPABASE_URL=
SUPABASE_SECRET_KEY=
NEXT_PUBLIC_SUPABASE_URL=
NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=
LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=
LANGFUSE_BASE_URL=https://cloud.langfuse.com
GITHUB_TOKEN=
GITHUB_TICKETS_REPO=code-karsh/feedmap-demo-tickets
NEXT_PUBLIC_TURNSTILE_SITE_KEY=
TURNSTILE_SECRET_KEY=
ADMIN_TOKEN=
```

Optional pipeline limits (defaults in `pipeline/run_daily.py`): `CLASSIFY_LIMIT`, `EMBED_LIMIT`, `PRD_LIMIT`, `RUN_BUDGET_MINUTES`. Optional matching flag: `MATCH_SAME_TYPE` (off by default).

Keep `.env.example` in sync with this list.

## How to work in this repo

- Plan first for anything bigger than a small fix, and wait for approval.
- Work on one day's goal at a time. Commit after each working piece with a clear message.
- Write pytest tests for pipeline logic. Mock Gemini in unit tests so they don't use quota.
- Run tests and lint (ruff for Python, eslint for web) before saying something is done.
- Ask before adding a new dependency or a paid service.
- Never commit secrets, and never print keys in logs.
- Never edit `evals/gold_set.csv` or change eval metrics without asking. The numbers have to be honest.
- Keep the code simple and readable. A reviewer should understand any file in a few minutes.
- When a decision is made, add it to the Decisions log below.

## Commands

```
uv sync                              # install Python deps
uv run python pipeline/run_daily.py  # run the full pipeline locally
uv run pytest                        # tests
uv run python evals/classifier.py    # classifier eval
cd web && npm install && npm run dev # website locally
```

## 7-day plan

1. Repo setup, Supabase schema, scraper, daily cron
2. Language layer and classifier, Langfuse tracing
3. Embeddings, clustering, theme names, priority, classifier eval
4. LangGraph graph, PRD writer, verifier, approved ticket filing
5. Website: home, app dashboard, theme/PRD page, compare, fix tracker, try it, evals, case study
6. Faithfulness and cost evals, CI, deploy to Vercel
7. README, demo video, case study (stretch: MCP server with `top_themes(app)` and `search_feedback(query)`)

## Decisions log

- Region for Langfuse: EU.
- No voice features in v1.
- No separate backend: Vercel API routes only.
- Supabase uses the new keys: `SUPABASE_SECRET_KEY` (pipeline, server) and `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` (browser). No legacy anon or service_role keys.
- Scraper fetches `en` and `hi` reviews (country `in`). First run: last 90 days, max 3,000 per app and language. No reviewer names are stored.
- Embeddings are 768-dimensional.
- Gold set: ~230 reviews sampled per language group (en, hinglish, hi_latn, hi_deva, other_indic), at least 40% non-praise, template in `evals/gold_template.csv` with no model predictions. Utkarsh labels it and saves it as `evals/gold_set.csv`. Groups are chosen using the pipeline's own language tags, so reviews it mis-tagged are under-sampled; report this on the Evals page.
- Added review type `service` (real-world operation failed: late or missing orders, delivery partner behaviour, refunds, support not responding, food quality). `bug` now means the app itself is broken; refunds are `service`, `pricing` is fees, charges and offers. The gold set was labelled with this type. Migration 003 widens the check constraint; old reviews keep their type until reclassified.
- Eval baseline gets no `lang_hint` in its payload, so it is a real English-only prompt.
- CI runs the 50-review classifier eval slice only when `pipeline/` or `evals/` change (not on every PR), with an overall macro F1 floor of 0.6. A Gemini 429 makes that job warn and skip instead of failing.
- Daily job: after a daily-quota 429 (or 25 minutes of run time) every later Gemini call fails at once and the run finishes cleanly. Stage order is scrape, classify, embed, themes, PRDs, with per-run caps (`CLASSIFY_LIMIT` 1000, `EMBED_LIMIT` 900, `PRD_LIMIT` 4; the PRD cap is a guess, not measured) and a log of what is left. Per-minute 429s still back off, now at most 5 retries. The stop applies to all Gemini models, although Google counts quota per model.
- Reviews carry a `label_version` (migration 004). `pipeline.reclassify` only processes non-praise reviews with an older version, so it never repeats work. Bump `LABEL_VERSION` in `pipeline/classify.py` when labels change. Run migration 004 before merging code that writes it.
- Every Gemini request is counted per step (`pipeline.llm.call_summary`), retries included, because Google counts them against the 500-a-day free-tier limit. The ~350 calls that used most of the quota on 6 Dec were the initial full classification of all reviews, not a bug.
- Cost eval (`evals/cost.py`): "estimated cost on the paid tier", rupees per 1,000 reviews = classification (measured from Langfuse tokens) + embedding (estimated from text length). Paid list prices from aistudio.google.com/docs/pricing, USD to INR 93.10 (6 Dec 2026). The smart model price doubles on 1 Jan 2027. Langfuse is read through the v2 observations API.
- Growth and the weekly chart only use an app's fully scraped history. The scraper keeps the newest reviews up to a cap, so busy apps reach back only 1 to 2 weeks and older reviews are sparse. `coverage_start` (pipeline/priority.py) walks back week by week until a week has under 25% of the latest week; it is saved in `apps.history_start` (migration 005). Growth is None (and counts 0 in the priority score, formula unchanged) until there are 28 days of full history; the chart leaves out earlier weeks.
- Cross-app theme matching (`pipeline/match.py`) subtracts the mean embedding of all embedded reviews in the app pair before comparing theme centroids. Raw centroid cosine was 0.82 to 0.98 for every theme pair, so the 0.75 threshold matched unrelated themes. The threshold stays 0.75, now on centred vectors. `rebuild_matches` clears all old matches of the pair first.
- Cross-app matching uses optimal one-to-one assignment (Hungarian, scipy) on centred centroids. An optional same-dominant-review-type rule exists behind `MATCH_SAME_TYPE=1` and is OFF by default: with the current partial types it left one match and re-paired Swiggy's 'Delivery Delays' with Zomato's refund theme. Retest on the final types after `rebuild_themes` (8 Dec), compare matches with and without the rule, then decide.
- PRD evidence covers every language group, without costing relevance. Embedding runs non-English reviews first (they are about 13% of non-praise reviews and were waiting behind English). `sample_reviews` reserves up to 3 slots per non-English group (Hinglish, romanized Hindi, Devanagari, other Indic), but only for reviews that are `close` to the theme (nearer the centroid than 75% of its reviews); every sampled review carries `language` and `close`. The writer sees the language tag and is told never to cite a review just to cover a language. A group is required only if the sample has a close review in it. If a required group is not cited by any supported claim, the one existing rewrite also gets an `uncovered` hint (no extra rewrite). Gaps that remain are recorded, never forced: PRD markdown lists languages cited and gaps, and `prd_faithfulness` eval_runs carry a new `language_coverage` field (existing metrics unchanged). `other` is not treated as a language group.
- Decision (8 Dec): same-type matching rule stays OFF (`MATCH_SAME_TYPE` unset). After the final rebuild both settings gave 8 matches and the rule did not remove the wrong ones. Instead, each stored match is checked by the fast model (`pipeline/match.py: verify_matches`): theme names plus the 3 reviews nearest each centroid, JSON `{same_problem, reason}`; a "no" drops the match, a match the model cannot check is kept. First run dropped 2 of 8 (Zomato 'Excessive Delivery and Platform Charges' with Swiggy 'Unhelpful and Poor Customer Support'; Groww trading features with Zerodha chart loading). Costs one fast call per match per rebuild. Same model family judges and matches, so it checks consistency, not ground truth.
- Theme naming can use the fast model: `THEME_NAME_MODEL=fast` (default smart). Added after the smart model returned 503 "high demand" for hours on 8 Dec and a rebuild hung ~40 minutes in retries. `pipeline.llm.last_invalid` keeps the last raw output that failed validation, and theme naming prints it. Zomato theme 25 stays 'Untitled': the fast model returns malformed JSON for it every time (missing quote before `description`, temperature 0 so retries repeat).
- A PRD is saved only if its supported claims cite at least 5 distinct reviews (`MIN_CITED_REVIEWS` in `pipeline/graph.py`; fewer if the sample is smaller). Added 10 Dec after a PRD passed verification with all 10 claims citing one review. No extra rewrite and no change to eval metrics; a rejected theme is tried again on the next run.
- A theme where more than half the reviews have positive sentiment is hidden like a generic one (`is_generic`, `PRAISE_SHARE`), because happy reviews typed `service` or `pricing` formed praise themes in the problem rankings. Added 30 Dec; applies from the next theme rebuild. No Gemini calls and no eval metric changes.
