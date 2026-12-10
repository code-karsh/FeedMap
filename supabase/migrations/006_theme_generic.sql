-- Themes whose reviews are mostly type 'other' (vague dissatisfaction, no specific problem).
-- Hidden from the compare page and skipped for PRDs. Set by pipeline.themes on every rebuild.
alter table themes add column if not exists is_generic boolean not null default false;
