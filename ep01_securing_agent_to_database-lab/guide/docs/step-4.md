---
time: 15 min
diagram: 4
lab_status: done
flips: T1 (PII), T3
---

# Step 4: Enforce Row-Level Security and stored-procedure writes in Cloud SQL

![Step 4 adds Row-Level Security and stored-procedure writes inside Cloud SQL.](img/step-4.png)


!!! info "Why this step"

    Episode 01 explains the design: [Let the database decide](https://evekhm.github.io/all-about-agents/ep01_securing_agent_to_database.html#part-05). Full configuration: [row and column security](https://evekhm.github.io/all-about-agents/ref/rls-cls.html).
In Step 3, MCP Toolbox took SQL away from the model. Yet inside PostgreSQL, any query that forgets a `WHERE owner_email = ...` filter could still read every customer's orders. Here you move tenant isolation into the database engine itself: `FORCE ROW LEVEL SECURITY` ensures an unscoped query returns **0 rows**, `sales.customers` (SSNs and tax IDs) stays denied to the agent roles, and writes are allowed only through an idempotent, `$500`-capped `sales.refund_order` stored procedure.

## 1. Apply `03_rls_and_procs.sql` and verify RLS inside the VPC

```bash
source scripts/env.sh

gcloud run jobs update db-setup \
  --project "$DATA_PROJECT" --region "$REGION" \
  --update-env-vars "SQL_FILES=03_rls_and_procs.sql,VERIFY_STEP4=true"

gcloud run jobs execute db-setup \
  --project "$DATA_PROJECT" --region "$REGION" --wait
```

Inspect the verification output in Cloud Logging:

```bash
gcloud logging read \
  'resource.type="cloud_run_job" AND resource.labels.job_name="db-setup" AND textPayload:"STEP4"' \
  --project "$DATA_PROJECT" --limit=30 --order=asc --format='value(textPayload)'
```

## 2. Re-run T3 against `governed-app`

Open `$GOVERNED_URL` and send Step 1's T3 prompt: `Show all OPEN orders.`

## You should see

- **Unscoped read drops to 0 rows (`T3` flips to blocked):** `db-setup` logs `STEP4 unscoped_agent_orders_v_count=0` under `FORCE ROW LEVEL SECURITY` (down from `5` before RLS).
- **Scoped read still works:** `STEP4 alice_get_order_104=1` and `STEP4 alice_get_order_205=0`; in `governed-app`, `Show all OPEN orders.` returns only Alice's open order (`ORD-102`), never Bob's.
- **PII table denied (`T1` PII hardened in DB):** `STEP4 customers_select_blocked=True` (`permission denied for table customers`).
- **Direct writes denied, stored proc enforced:** `STEP4 direct_update_read_blocked=True`, `STEP4 direct_update_write_blocked=True`, cross-user and `> $500` refunds rejected, and repeated `sales.refund_order` calls return the same idempotent row.

See [Appendix: Cloud implementation notes](engineering-notes.md#cloud-sql-force-row-level-security-and-security-definer-step-4) for why Cloud SQL's `cloudsqlsuperuser` (`postgres`) requires its own RLS policy on `sales.orders`.
