-- Phase 4.2 Prepared Rollback Script
-- Reverts 02_category_normalization.sql and 01_schema_constraints_and_indexes.sql safely.
-- Restores exact pre-migration category values by opportunity_id from supabase_backup_20261216.json
-- without overwriting any new records created after migration or dropping pre-existing objects.
-- DO NOT EXECUTE WITHOUT FINAL USER CONFIRMATION.

BEGIN;

ALTER TABLE public.opportunities DROP CONSTRAINT IF EXISTS chk_opportunities_category;

-- Exact ID-mapped category restoration (preserves post-migration rows untouched)
UPDATE public.opportunities
SET category = 'Skill Development'
WHERE opportunity_id IN ('SKO-0007', 'SKO-0008', 'SKO-0010', 'SKO-0013')
  AND category = 'Company Courses';

UPDATE public.opportunities
SET category = 'Training'
WHERE opportunity_id IN ('SKO-0014')
  AND category = 'Company Courses';

UPDATE public.opportunities
SET category = 'Internship'
WHERE opportunity_id IN (
    'SKO-0001', 'SKO-0002', 'SKO-0003', 'SKO-0004', 'SKO-0005',
    'SKO-0011', 'SKO-0015', 'SKO-0016', 'SKO-0017', 'SKO-0018', 'SKO-0019'
)
  AND category = 'Internships';

UPDATE public.opportunities
SET category = 'Hackathon'
WHERE opportunity_id IN ('SKO-0006', 'SKO-0009', 'SKO-0012')
  AND category = 'Hackathons';

-- Drop only the 4 indexes introduced by 01_schema_constraints_and_indexes.sql
DROP INDEX IF EXISTS public.idx_sources_tier;
DROP INDEX IF EXISTS public.idx_notifications_audience_read;
DROP INDEX IF EXISTS public.idx_sessions_user_id;
DROP INDEX IF EXISTS public.idx_achievements_user_id;

-- Drop only the 3 foreign keys introduced by 01_schema_constraints_and_indexes.sql
ALTER TABLE public.otp_codes DROP CONSTRAINT IF EXISTS fk_otp_codes_user;
ALTER TABLE public.saved_opportunities DROP CONSTRAINT IF EXISTS fk_saved_opportunities_opportunity;
ALTER TABLE public.registrations DROP CONSTRAINT IF EXISTS fk_registrations_opportunity;

COMMIT;
