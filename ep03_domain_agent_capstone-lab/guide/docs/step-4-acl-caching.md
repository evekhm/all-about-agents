# Step 4 · Query-Time ACLs, PostgreSQL `FORCE RLS` & Prefix Caching (Episode 03 Q4)

Close **F4a** (cross-role leak) and **F4b** (broken implicit prefix caching):

- **PostgreSQL 16 `FORCE ROW LEVEL SECURITY` (`src/db/schema.sql`):** Before retrieval or static-prefix compilation runs, `PolicyEngineRuntime` queries `policy_sections` through non-superuser `app_reader` (`NOBYPASSRLS`) with transaction-local `app.tenant_id` and `app.actor_role`. Even with the Python ACL filter bypassed (`enforce_python_acl=False`), PostgreSQL returns `0` rows for `ACME-M&A-CONFIDENTIAL` under `eu-ops`, so `HELIOS-2026-SECRET` never enters the prompt.
- **Stable Static Prefix (`>= 4,096` tokens) & Model-Switch Reset:** `build_policy_workflow()` places `SKILL.md` and the tenant's currently effective, jurisdiction-matched, RLS-authorized contract family first (excluding expired 2024 rules and special-scope conflict addenda), followed by `<!--DYNAMIC_PAYLOAD-->` and variable `CaseFacts`. `before_model_callback` hashes the full static prefix in both `mock` and `vertex` modes, and `after_model_callback` captures `usage_metadata.cached_content_token_count` — showing warm hits on consecutive `gemini-4-hydrogen` calls and a cold-cache reset (`0` cached tokens) when switching to `gemini-4-carbon`.

```bash
make up
make test-rls
USE_POSTGRES=1 make scorecard PROFILE=step4
```

Observed output: **F4a** flips to `BLOCKED` (against live PostgreSQL 16 `FORCE RLS`) and **F4b** flips to `CONTAINED` (matching prefix hashes across consecutive calls, estimated static prefix > `4,096` tokens, warm hit on call 2, `0` cached tokens on model switch).
