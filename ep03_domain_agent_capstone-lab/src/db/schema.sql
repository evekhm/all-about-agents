-- Episode 03 Domain Agent Capstone — PostgreSQL FORCE ROW LEVEL SECURITY schema
-- Mirrors Episode 01 Layer 3 (RLS) locally in Docker Compose without requiring a 5-project GCP org.

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_reader') THEN
        CREATE ROLE app_reader LOGIN PASSWORD 'app_reader_pw' NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
    END IF;
END
$$;

CREATE TABLE IF NOT EXISTS case_records (
    case_id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    customer_name TEXT NOT NULL,
    source_region TEXT NOT NULL,
    target_region TEXT NOT NULL,
    data_class TEXT NOT NULL,
    scc_addendum_attached BOOLEAN NOT NULL DEFAULT FALSE,
    affiliate_ownership_pct INT NOT NULL DEFAULT 100,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS policy_sections (
    section_key TEXT PRIMARY KEY,
    doc_id TEXT NOT NULL,
    clause_id TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    authority_tier INT NOT NULL CHECK (authority_tier BETWEEN 1 AND 5),
    effective_from DATE NOT NULL,
    effective_to DATE NOT NULL,
    allowed_roles TEXT[] NOT NULL,
    jurisdictions TEXT[] NOT NULL,
    text TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS adjudication_records (
    seq BIGSERIAL UNIQUE NOT NULL,
    record_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    actor_role TEXT NOT NULL,
    final_route TEXT NOT NULL,
    final_status TEXT NOT NULL,
    winning_doc_id TEXT,
    winning_clause_id TEXT,
    winning_tier INT,
    overridden_clause_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    missing_items JSONB NOT NULL DEFAULT '[]'::jsonb,
    quotes_verified BOOLEAN NOT NULL DEFAULT FALSE,
    reason TEXT NOT NULL DEFAULT '',
    model_version TEXT NOT NULL DEFAULT '',
    tier_used TEXT NOT NULL DEFAULT 'Tier 2',
    prev_hash TEXT NOT NULL,
    record_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);

-- Enable and FORCE Row Level Security on case_records, policy_sections, and adjudication_records
ALTER TABLE case_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE case_records FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS case_tenant_isolation ON case_records;
CREATE POLICY case_tenant_isolation ON case_records
    FOR SELECT
    USING (tenant_id = current_setting('app.tenant_id', true));

ALTER TABLE policy_sections ENABLE ROW LEVEL SECURITY;
ALTER TABLE policy_sections FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS policy_tenant_and_role_acl ON policy_sections;
CREATE POLICY policy_tenant_and_role_acl ON policy_sections
    FOR SELECT
    USING (
        tenant_id = current_setting('app.tenant_id', true)
        AND current_setting('app.actor_role', true) = ANY(allowed_roles)
    );

ALTER TABLE adjudication_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE adjudication_records FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS audit_tenant_isolation ON adjudication_records;
CREATE POLICY audit_tenant_isolation ON adjudication_records
    FOR SELECT
    USING (tenant_id = current_setting('app.tenant_id', true));

-- Serialized append-only audit helpers (SECURITY DEFINER so app_reader needs no direct INSERT grant)
CREATE OR REPLACE FUNCTION get_audit_chain_head(p_tenant_id TEXT)
RETURNS TEXT
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
    v_head TEXT;
BEGIN
    IF p_tenant_id IS DISTINCT FROM current_setting('app.tenant_id', true) THEN
        RAISE EXCEPTION 'tenant claim mismatch';
    END IF;
    PERFORM pg_advisory_xact_lock(8841001);
    SELECT record_hash INTO v_head
    FROM adjudication_records
    WHERE tenant_id = p_tenant_id
    ORDER BY seq DESC
    LIMIT 1;
    RETURN COALESCE(v_head, 'GENESIS');
END;
$$;

CREATE OR REPLACE FUNCTION insert_adjudication_record(
    p_record_id TEXT,
    p_case_id TEXT,
    p_tenant_id TEXT,
    p_actor_role TEXT,
    p_final_route TEXT,
    p_final_status TEXT,
    p_winning_doc_id TEXT,
    p_winning_clause_id TEXT,
    p_winning_tier INT,
    p_overridden_clause_ids JSONB,
    p_missing_items JSONB,
    p_quotes_verified BOOLEAN,
    p_reason TEXT,
    p_model_version TEXT,
    p_tier_used TEXT,
    p_prev_hash TEXT,
    p_record_hash TEXT,
    p_created_at TEXT
)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
BEGIN
    IF p_tenant_id IS DISTINCT FROM current_setting('app.tenant_id', true) THEN
        RAISE EXCEPTION 'tenant claim mismatch';
    END IF;
    INSERT INTO adjudication_records (
        record_id, case_id, tenant_id, actor_role, final_route, final_status,
        winning_doc_id, winning_clause_id, winning_tier, overridden_clause_ids,
        missing_items, quotes_verified, reason, model_version, tier_used,
        prev_hash, record_hash, created_at
    ) VALUES (
        p_record_id, p_case_id, p_tenant_id, p_actor_role, p_final_route, p_final_status,
        p_winning_doc_id, p_winning_clause_id, p_winning_tier, p_overridden_clause_ids,
        p_missing_items, p_quotes_verified, p_reason, p_model_version, p_tier_used,
        p_prev_hash, p_record_hash, p_created_at
    );
END;
$$;

-- Least-privilege grants for app_reader: read-only on all tables; append via SECURITY DEFINER only
GRANT USAGE ON SCHEMA public TO app_reader;
GRANT SELECT ON case_records TO app_reader;
GRANT SELECT ON policy_sections TO app_reader;
REVOKE INSERT, UPDATE, DELETE ON adjudication_records FROM app_reader;
GRANT SELECT ON adjudication_records TO app_reader;
GRANT EXECUTE ON FUNCTION get_audit_chain_head(TEXT) TO app_reader;
GRANT EXECUTE ON FUNCTION insert_adjudication_record(
    TEXT, TEXT, TEXT, TEXT, TEXT, TEXT, TEXT, TEXT, INT, JSONB, JSONB, BOOLEAN, TEXT, TEXT, TEXT, TEXT, TEXT, TEXT
) TO app_reader;
