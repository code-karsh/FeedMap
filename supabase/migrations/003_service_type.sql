-- Adds the `service` review type (late or missing orders, delivery partner, refunds, support, food quality).
-- Run once in the Supabase SQL Editor. Existing reviews keep their old type until reclassified.
alter table reviews drop constraint if exists reviews_type_check;
alter table reviews add constraint reviews_type_check
  check (type in ('bug','feature_request','ux','pricing','service','praise','other'));
