export type App = {
  id: number;
  package_id: string;
  name: string;
  pair_id: number;
  /** First day of the fully scraped history (set by the pipeline). Older weeks are sparse. */
  history_start: string | null;
};

export type Theme = {
  id: number;
  app_id: number;
  name: string;
  description: string | null;
  volume: number;
  growth_14d: number | null;
  avg_rating: number | null;
  avg_severity: number | null;
  priority_score: number | null;
  is_generic: boolean;
  updated_at: string;
};

export type Claim = { text: string; review_ids: string[] };

export type Prd = {
  id: number;
  theme_id: number;
  markdown: string;
  claims: Claim[];
  faithfulness: number | null;
  verified_at: string | null;
};

export type Ticket = {
  id: number;
  prd_id: number;
  status: "draft" | "approved" | "filed";
  github_issue_url: string | null;
  fixed_in_version: string | null;
  created_at: string;
};

export type Review = {
  review_id: string;
  app_id: number;
  text: string;
  gloss_en: string | null;
  rating: number;
  review_date: string;
  app_version: string | null;
  language: string | null;
  type: string | null;
  severity: number | null;
};

export type EvalRun = {
  id: number;
  eval_name: string;
  metrics: Record<string, unknown>;
  config: Record<string, unknown> | null;
  created_at: string;
};

export const LANGUAGES = ["en", "hi_deva", "hi_latn", "hinglish", "other_indic", "other"] as const;
export const LANGUAGE_LABELS: Record<string, string> = {
  en: "English",
  hi_deva: "Hindi (Devanagari)",
  hi_latn: "Romanized Hindi",
  hinglish: "Hinglish",
  other_indic: "Other Indic",
  other: "Other",
};
