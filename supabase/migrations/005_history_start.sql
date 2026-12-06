-- First day of an app's fully scraped history (set by the pipeline when it rebuilds themes).
-- The scraper keeps only the newest reviews up to a cap, so for busy apps older weeks are sparse.
-- The website leaves those weeks out of its chart, and growth is only shown once there are
-- 28 days of full history. Run once in the Supabase SQL Editor.
alter table apps add column if not exists history_start date;
