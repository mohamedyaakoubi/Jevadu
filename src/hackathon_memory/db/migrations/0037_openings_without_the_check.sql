-- How often a visitor opened the pages of the public copy without the check of its entrance
-- (web/entrance.py), when the check cannot run in their browser: counted like whatever else a
-- visitor may do, one time and for good, so that no program can open them so again and again (23
-- December 2026).
ALTER TABLE visitor_uses DROP CONSTRAINT visitor_uses_kind_check;
ALTER TABLE visitor_uses ADD CONSTRAINT visitor_uses_kind_check
    CHECK (kind IN ('ai', 'embed', 'check', 'refresh', 'register', 'unchecked'));
