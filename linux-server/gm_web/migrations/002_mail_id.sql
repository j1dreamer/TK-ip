-- Apply once to hp_gm_head after 001_reward_bundles.sql when updating manually.
-- The normal updater checks information_schema and adds this column idempotently.
ALTER TABLE hp_gm_head.tk_gift_claim
    ADD COLUMN mail_id BIGINT NULL AFTER delivered_at;
