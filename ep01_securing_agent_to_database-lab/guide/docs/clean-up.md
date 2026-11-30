---
time: 5 min
lab_status: ready
---

# Clean up

Tear down in reverse order when you're not using the lab, so it doesn't keep costing money:

```bash
for m in 02_governed_foundation 01_naive_prototype 00_projects; do
  (cd "infra/terraform/$m" && terraform destroy)
done
```

Deleted projects stay recoverable for 30 days before Google Cloud removes them. Each module is independent, so you can also destroy one step and rebuild it.

## What you've done

- Built an agent the common way and seen eight attacks succeed against it.
- Built a private network that has no way out to the internet.
- Seen, in a picture and in code, which control stops which threat.

Read the episode again with the lab in mind: [Episode 01](https://evekhm.github.io/all-about-agents/ep01_securing_agent_to_database.html).
