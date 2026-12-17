-- Phase 4.2 Prepared Migration 01: Schema-Qualified Idempotent Foreign Keys & Justified Indexes
-- DO NOT EXECUTE WITHOUT FINAL USER CONFIRMATION.

BEGIN;

DO $$
BEGIN
    -- Protect historical student registration records from accidental opportunity deletion.
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint c
        JOIN pg_class t ON t.oid = c.conrelid
        JOIN pg_namespace n ON n.oid = t.relnamespace
        WHERE n.nspname = 'public'
          AND t.relname = 'registrations'
          AND c.conname = 'fk_registrations_opportunity'
    ) THEN
        ALTER TABLE public.registrations
            ADD CONSTRAINT fk_registrations_opportunity
            FOREIGN KEY (opportunity_id) REFERENCES public.opportunities(opportunity_id)
            ON DELETE RESTRICT;
    END IF;

    -- Bookmarks can cascade cleanly if an opportunity is hard-deleted.
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint c
        JOIN pg_class t ON t.oid = c.conrelid
        JOIN pg_namespace n ON n.oid = t.relnamespace
        WHERE n.nspname = 'public'
          AND t.relname = 'saved_opportunities'
          AND c.conname = 'fk_saved_opportunities_opportunity'
    ) THEN
        ALTER TABLE public.saved_opportunities
            ADD CONSTRAINT fk_saved_opportunities_opportunity
            FOREIGN KEY (opportunity_id) REFERENCES public.opportunities(opportunity_id)
            ON DELETE CASCADE;
    END IF;

    -- Ephemeral OTP codes cascade cleanly if a user account is deleted.
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint c
        JOIN pg_class t ON t.oid = c.conrelid
        JOIN pg_namespace n ON n.oid = t.relnamespace
        WHERE n.nspname = 'public'
          AND t.relname = 'otp_codes'
          AND c.conname = 'fk_otp_codes_user'
    ) THEN
        ALTER TABLE public.otp_codes
            ADD CONSTRAINT fk_otp_codes_user
            FOREIGN KEY (user_id) REFERENCES public.users(id)
            ON DELETE CASCADE;
    END IF;
END $$;

-- Only missing indexes (registrations and saved_opportunities already have
-- composite UNIQUE indexes with user_id as the leading B-tree column).
CREATE INDEX IF NOT EXISTS idx_achievements_user_id ON public.achievements(user_id);
CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON public.sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_notifications_audience_read ON public.notifications(audience, is_read);
CREATE INDEX IF NOT EXISTS idx_sources_tier ON public.source_registry(tier, is_active);

COMMIT;
