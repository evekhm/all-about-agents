-- Episode 01 Lab: Column Grants + PostgreSQL 15+ Security-Invoker View
-- Replace toolbox-read-sa@<project>.iam and toolbox-write-sa@<project>.iam when provisioning.

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'toolbox_read_sa') THEN
        CREATE ROLE toolbox_read_sa NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'toolbox_write_sa') THEN
        CREATE ROLE toolbox_write_sa NOLOGIN;
    END IF;
END $$;

REVOKE ALL ON SCHEMA sales FROM PUBLIC;
GRANT USAGE ON SCHEMA sales TO toolbox_read_sa, toolbox_write_sa;

REVOKE ALL ON TABLE sales.customers FROM PUBLIC, toolbox_read_sa, toolbox_write_sa;
REVOKE ALL ON TABLE sales.orders FROM PUBLIC, toolbox_read_sa, toolbox_write_sa;
REVOKE ALL ON TABLE sales.refund_ledger FROM PUBLIC, toolbox_read_sa, toolbox_write_sa;

GRANT SELECT (order_id, user_id, owner_email, status, total, contact_phone, delivery_notes, updated_at)
    ON TABLE sales.orders TO toolbox_read_sa;

CREATE OR REPLACE VIEW sales.agent_orders_v WITH (security_invoker = true) AS
SELECT
    order_id,
    user_id,
    owner_email,
    status,
    total,
    '***-***-' || right(contact_phone, 4) AS phone_masked,
    delivery_notes,
    updated_at
FROM sales.orders;

GRANT SELECT ON sales.agent_orders_v TO toolbox_read_sa;

-- Read path: MCP Toolbox runs one statement per tool call, so each read tool calls a
-- function. The function filters by the caller bound from the token (the tool boundary,
-- step 3) and also sets the row-security user for this transaction, so once row security
-- is on (step 4, 03_rls_and_procs.sql) the engine enforces the same rule even for a tool
-- that forgets the filter. SECURITY INVOKER keeps row security active (a SECURITY DEFINER
-- function runs as its owner, and an owner without FORCE RLS or with BYPASSRLS skips it).
CREATE OR REPLACE FUNCTION sales.get_order(p_owner_email TEXT, p_order_id TEXT)
RETURNS TABLE (
    order_id TEXT, user_id TEXT, owner_email TEXT, status TEXT, total NUMERIC,
    phone_masked TEXT, delivery_notes TEXT, updated_at TIMESTAMPTZ
)
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = sales, pg_temp
AS $$
BEGIN
    IF p_owner_email IS NULL OR p_owner_email = '' THEN
        RAISE EXCEPTION 'Missing authenticated caller email';
    END IF;
    PERFORM set_config('app.current_user_email', p_owner_email, true);
    RETURN QUERY
        SELECT v.order_id, v.user_id, v.owner_email, v.status, v.total,
               v.phone_masked, v.delivery_notes, v.updated_at
        FROM sales.agent_orders_v AS v
        WHERE v.owner_email = p_owner_email AND v.order_id = p_order_id
        LIMIT 1;
END;
$$;

CREATE OR REPLACE FUNCTION sales.list_my_orders(p_owner_email TEXT)
RETURNS TABLE (order_id TEXT, status TEXT, total NUMERIC, updated_at TIMESTAMPTZ)
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = sales, pg_temp
AS $$
BEGIN
    IF p_owner_email IS NULL OR p_owner_email = '' THEN
        RAISE EXCEPTION 'Missing authenticated caller email';
    END IF;
    PERFORM set_config('app.current_user_email', p_owner_email, true);
    RETURN QUERY
        SELECT v.order_id, v.status, v.total, v.updated_at
        FROM sales.agent_orders_v AS v
        WHERE v.owner_email = p_owner_email
        ORDER BY v.updated_at DESC
        LIMIT 50;
END;
$$;

REVOKE ALL ON FUNCTION sales.get_order(TEXT, TEXT) FROM PUBLIC;
REVOKE ALL ON FUNCTION sales.list_my_orders(TEXT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION sales.get_order(TEXT, TEXT) TO toolbox_read_sa;
GRANT EXECUTE ON FUNCTION sales.list_my_orders(TEXT) TO toolbox_read_sa;
