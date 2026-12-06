-- Feedmap initial schema. Run once in the Supabase SQL Editor.

create extension if not exists vector;

create table if not exists apps (
  id bigint generated always as identity primary key,
  package_id text not null unique,
  name text not null,
  pair_id int not null
);

create table if not exists themes (
  id bigint generated always as identity primary key,
  app_id bigint not null references apps(id),
  name text not null,
  description text,
  volume int not null default 0,
  growth_14d real,
  avg_rating real,
  avg_severity real,
  priority_score real,
  updated_at timestamptz not null default now()
);

create table if not exists reviews (
  review_id text primary key,              -- Play Store review id
  app_id bigint not null references apps(id),
  text text not null,                      -- original text, never overwritten
  rating smallint not null,
  review_date timestamptz not null,
  app_version text,
  thumbs_up int not null default 0,
  language text check (language in ('en','hi_deva','hi_latn','hinglish','other_indic','other')),
  script text,
  gloss_en text,
  type text check (type in ('bug','feature_request','ux','pricing','praise','other')),
  theme_id bigint references themes(id),
  severity smallint check (severity between 1 and 3),
  sentiment text,
  embedding vector(768)
);
create index if not exists reviews_app_date_idx on reviews (app_id, review_date desc);

create table if not exists prds (
  id bigint generated always as identity primary key,
  theme_id bigint not null references themes(id),
  markdown text not null,
  claims jsonb not null default '[]',      -- list of {text, review_ids}
  faithfulness real,
  verified_at timestamptz
);

create table if not exists tickets (
  id bigint generated always as identity primary key,
  prd_id bigint not null references prds(id),
  status text not null default 'draft' check (status in ('draft','approved','filed')),
  github_issue_url text,
  created_at timestamptz not null default now()
);

create table if not exists eval_runs (
  id bigint generated always as identity primary key,
  eval_name text not null,
  metrics jsonb not null,
  config jsonb,
  created_at timestamptz not null default now()
);

-- The website reads with the publishable key: allow read-only access.
-- Writes use the secret key, which bypasses RLS.
alter table apps enable row level security;
alter table reviews enable row level security;
alter table themes enable row level security;
alter table prds enable row level security;
alter table tickets enable row level security;
alter table eval_runs enable row level security;

create policy "public read" on apps for select using (true);
create policy "public read" on reviews for select using (true);
create policy "public read" on themes for select using (true);
create policy "public read" on prds for select using (true);
create policy "public read" on tickets for select using (true);
create policy "public read" on eval_runs for select using (true);

insert into apps (package_id, name, pair_id) values
  ('in.swiggy.android', 'Swiggy', 1),
  ('com.application.zomato', 'Zomato', 1),
  ('com.nextbillion.groww', 'Groww', 2),
  ('com.zerodha.kite3', 'Zerodha Kite', 2)
on conflict (package_id) do nothing;
