-- Dynamic data masking (pg_columnmask) on production, plus the app_dev user.
-- The stored data does NOT change. Each user sees what the policy allows:
--   postgres (admin) -> real values
--   app_dev          -> masked values
-- Branches copy all of this: users, grants and the masking policy.
-- Safe to re-run.
-- Undo: CALL pgcolumnmask.drop_masking_policy('mask_customer_pii', 'customers');
--       DROP OWNED BY app_dev; DROP ROLE app_dev; DROP EXTENSION pg_columnmask;

CREATE EXTENSION IF NOT EXISTS pg_columnmask;
-- DATABASE USER FOR THE AGENT app_dev!!!
-- app_dev is the user a developer or AI agent signs in with on a branch.
-- IAM sign-in only (rds_iam), no password, no admin rights.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_dev') THEN
        CREATE ROLE app_dev LOGIN;
    END IF;
END $$;
GRANT rds_iam TO app_dev;
GRANT USAGE, CREATE ON SCHEMA public TO app_dev;
GRANT SELECT, INSERT, UPDATE, DELETE ON customers, orders, order_items TO app_dev;

-- app_dev owns the orders tables so it can run migrations on them.
-- It does NOT own customers, so it can't drop or change the masking policy.
-- postgres stays a member of app_dev so seed.sql can still drop and rebuild everything.
GRANT app_dev TO postgres;
ALTER TABLE orders OWNER TO app_dev;
ALTER TABLE order_items OWNER TO app_dev;

-- Re-create the policy so this file stays re-runnable.
DO $$
BEGIN
    CALL pgcolumnmask.drop_masking_policy('mask_customer_pii', 'customers');
EXCEPTION WHEN OTHERS THEN NULL;  -- first run: nothing to drop
END $$;
-- HIDING PERSONAL INFO!
CALL pgcolumnmask.create_masking_policy(
    'mask_customer_pii',
    'customers',
    '{
        "full_name":   "pgcolumnmask.mask_text(full_name, ''*'', 1, 0, false)",
        "email":       "pgcolumnmask.mask_email(email, ''*'', true, false)",
        "phone":       "pgcolumnmask.mask_text(phone, ''*'', 0, 4, false)",
        "address":     "pgcolumnmask.mask_text(address, ''*'', 0, 0, false)",
        "card_number": "pgcolumnmask.mask_text(card_number, ''*'', 0, 4, false)"
    }'::jsonb,
    ARRAY['app_dev']::name[],
    100,
    NULL
);
