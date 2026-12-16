-- Apply once to the hp_gm_head database before deploying this GM web revision.
-- Existing single-item gift codes remain valid: NULL reward_bundle falls back to
-- item_id and quantity, and stats_applied defaults to false for old claims.

ALTER TABLE hp_gm_head.tk_gift_code
    ADD COLUMN reward_bundle MEDIUMTEXT NULL AFTER quantity;

ALTER TABLE hp_gm_head.tk_gift_claim
    ADD COLUMN stats_applied TINYINT(1) NOT NULL DEFAULT 0 AFTER status;
