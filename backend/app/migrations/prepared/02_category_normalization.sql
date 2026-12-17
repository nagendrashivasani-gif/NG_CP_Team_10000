-- Phase 4.2 Prepared Migration 02: Schema-Qualified Category Normalization & CHECK Constraint
-- Normalizes legacy categories to: 'Company Courses', 'Internships', 'Events', 'Hackathons'
-- DO NOT EXECUTE WITHOUT FINAL USER CONFIRMATION.

BEGIN;

UPDATE public.opportunities
SET category = 'Company Courses'
WHERE category IN ('Skill Development', 'Training', 'Course', 'Courses');

UPDATE public.opportunities
SET category = 'Internships'
WHERE category IN ('Internship');

UPDATE public.opportunities
SET category = 'Events'
WHERE category IN ('Event');

UPDATE public.opportunities
SET category = 'Hackathons'
WHERE category IN ('Hackathon');

ALTER TABLE public.opportunities DROP CONSTRAINT IF EXISTS chk_opportunities_category;
ALTER TABLE public.opportunities
    ADD CONSTRAINT chk_opportunities_category
    CHECK (category IN ('Company Courses', 'Internships', 'Events', 'Hackathons'));

COMMIT;
