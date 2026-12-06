export const MAX_REVIEWS = 30;
export const MAX_CHARS = 1000;
export const DAILY_LIMIT = 5;

const TYPES = ["bug", "feature_request", "ux", "pricing", "service", "praise", "other"];
const LANGS = ["en", "hi_deva", "hi_latn", "hinglish", "other_indic", "other"];
const SENTIMENTS = ["positive", "neutral", "negative"];

export type TryResult = {
  id: number;
  language: string;
  gloss_en: string;
  type: string;
  severity: number;
  sentiment: string;
};

// Same labels and rules as pipeline/classify.py (the pipeline also runs script rules first).
export const SYSTEM = `You analyse Google Play reviews of Indian apps. Reviews may be English, Hindi in Devanagari, romanized Hindi, Hinglish (Hindi and English mixed), or other Indian languages. Understand the meaning in the original language. Do not judge by English words alone.

For each review return:
- id: the same number you were given
- language: one of en, hi_deva, hi_latn (romanized Hindi, almost no English), hinglish (Hindi and English mixed), other_indic, other.
- gloss_en: a faithful English translation (keep app names). Copy the text if already English.
- type: bug (the app itself is broken or failing), feature_request, ux (hard to use, confusing, slow UI), pricing (fees, charges, offers), service (the real-world operation failed: late or missing orders, delivery partner behaviour, refunds, support not responding, food quality), praise (only positive), other.
- severity: 1 minor annoyance, 2 hurts usage, 3 blocks use or loses money. Praise is 1.
- sentiment: positive, neutral or negative.

Return JSON: {"results": [{"id": ..., "language": ..., "gloss_en": ..., "type": ..., "severity": ..., "sentiment": ...}]}. One result per review, same order.`;

/** Validate model output; anything malformed is dropped, never trusted. */
export function parseResults(text: string, count: number): TryResult[] | null {
  try {
    const raw = JSON.parse(text).results;
    if (!Array.isArray(raw)) return null;
    const out: TryResult[] = [];
    for (const r of raw) {
      if (
        Number.isInteger(r?.id) && r.id >= 0 && r.id < count &&
        LANGS.includes(r.language) && TYPES.includes(r.type) &&
        [1, 2, 3].includes(r.severity) && SENTIMENTS.includes(r.sentiment) &&
        typeof r.gloss_en === "string"
      ) {
        out.push(r as TryResult);
      }
    }
    return out.length ? out : null;
  } catch {
    return null;
  }
}

// Real reviews and outputs from the pipeline, shown when Gemini quota is out.
export const EXAMPLE = {
  reviews: [
    "bohot khatiya app he sirf thug karta he itne charges kon lagata he pla",
    "hidden charges bhutt lgta h",
    "bahut acha",
    "Dhanyawad",
  ],
  results: [
    { id: 0, language: "hinglish", gloss_en: "Very pathetic app, it only cheats. Who levies so many charges like pla", type: "pricing", severity: 3 },
    { id: 1, language: "hinglish", gloss_en: "There are a lot of hidden charges.", type: "pricing", severity: 2 },
    { id: 2, language: "hi_latn", gloss_en: "very good", type: "praise", severity: 1 },
    { id: 3, language: "hi_latn", gloss_en: "Thank you", type: "praise", severity: 1 },
  ],
};
