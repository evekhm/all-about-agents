# Episode 01 lab codelab

`codelab.md` is the lab guide's single source, written in [claat](https://github.com/googlecodelabs/tools)'s Markdown format. The images in `img/` are rendered from the lab's architecture diagram, one per step.

- **Published:** <https://evekhm.github.io/all-about-agents/ep01_securing_agent_to_database-lab/codelab/ep01-agent-db-lab/> (built by the GitHub Action `.github/workflows/ep01-codelab.yml` on every push to `main` that changes this folder).
- **Built output:** `ep01-agent-db-lab/` in this folder. The Action writes it; don't edit it by hand.

## Preview locally

```bash
go install github.com/googlecodelabs/tools/claat@latest   # once
cd ep01_securing_agent_to_database-lab/codelab
claat export codelab.md      # writes ep01-agent-db-lab/
claat serve                  # opens http://localhost:9090
```

## Edit

1. Change `codelab.md`. Keep claat's rules, which `tests/test_codelab.py` checks:
   - the metadata at the top is one paragraph, with no blank lines between fields;
   - each step's title (`## …`) is followed by `Duration: mm:ss`, for example `Duration: 15:00`;
   - info boxes use `<aside class="positive">` or `<aside class="negative">` with HTML inside;
   - no URLs in image alt text (claat turns those into iframes).
2. If the architecture changed, edit the boxes in `docs/lab_diagram.py` and run `.venv/bin/python docs/render_step_images.py` (needs Chrome).
3. Run `.venv/bin/pytest -q tests`, then push.
