-- Which version of the label set classified each review (see LABEL_VERSION in pipeline/classify.py).
-- Run once in the Supabase SQL Editor BEFORE the pipeline or pipeline.reclassify runs new code.
-- Existing reviews stay null, which means "classified before `service` existed".
alter table reviews add column if not exists label_version smallint;
