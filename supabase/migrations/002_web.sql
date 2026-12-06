-- Website support. Run once in the Supabase SQL Editor after 001_init.sql.

-- Same-topic themes across the two apps of a pair (compare page).
create table if not exists theme_matches (
  theme_a bigint not null references themes(id) on delete cascade,
  theme_b bigint not null references themes(id) on delete cascade,
  similarity real not null,
  primary key (theme_a, theme_b)
);

-- Version in which a fix shipped (fix tracker). Set by the admin from the website.
alter table tickets add column if not exists fixed_in_version text;

-- /api/try usage per visitor per day. Only the secret key touches this table.
create table if not exists try_usage (
  visitor text not null,
  day date not null,
  requests int not null default 0,
  primary key (visitor, day)
);

alter table theme_matches enable row level security;
alter table try_usage enable row level security;
create policy "public read" on theme_matches for select using (true);
-- try_usage has no policy on purpose: the publishable key cannot read or write it.
