---
time: 2 min
---

# Clean up

Stop and remove all local Docker containers and volumes:

```bash
make down
```

Remove the local Python virtual environment if desired:

```bash
rm -rf .venv guide/site
```
