---
time: 10 min
---

# Step 0 · Local setup

Create the Python virtual environment and run the unit and Episode 02 snippet-sync tests first:

```bash
cd ep02_designing_agentic_systems-lab
make venv
make test-unit
make test-snippet-sync
```

To start the local Docker stack (PostgreSQL coordination store, Pub/Sub emulator, Intake Receiver, unified Git/PR server, Attacker Sink, and dedicated `sandbox-runner`):

```bash
cp .env.example .env
make up
```

Verify that every service responds on `/health` and run the live Docker integration suite (`PostgresControlPlane`, Pub/Sub emulator DLQ, HTTP Intake, Git/PR server, and Sandbox Runner):

```bash
for port in 8080 8090 8091 8092; do
  curl -sf "http://localhost:${port}/health" && echo " port ${port} ok"
done
make test-chaos
```

Expected output: `4 passed` in `tests/chaos/test_live_stack.py`.
