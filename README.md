# Paper to Code

**Executable arXiv paper reproduction workbench on B3IQ.** Enter any arXiv ID (`1706.03762`, `2106.09685`, `2305.14314`) or topic — the agent pulls the paper via `io.b3os/arxiv`, grounds terms with `io.b3os/wikipedia`, synthesizes pure-Python algorithm + tests + parameterized benchmark, verifies and self-repairs inside an isolated `code-interpreter` Firecracker microVM (`egress: deny`), and lets you tweak hyperparameters live.

<p>
<a href="https://b3iq.org/deploy?repo=https://github.com/b3-fun/b3-paper-to-code">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/deploy-on-b3iq-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="./assets/deploy-on-b3iq-light.svg">
    <img alt="Deploy on B3IQ" src="./assets/deploy-on-b3iq-dark.svg" height="38">
  </picture>
</a>
&nbsp;
<a href="https://paper-to-code.b3iq.app">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/try-live-demo-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="./assets/try-live-demo-light.svg">
    <img alt="Try Live Demo" src="./assets/try-live-demo-dark.svg" height="38">
  </picture>
</a>
</p>

> **Try it live:** [paper-to-code.b3iq.app](https://paper-to-code.b3iq.app) · **Browse all templates:** [b3iq.org/platform/templates](https://b3iq.org/platform/templates)

<br/>

![Paper to Code live on B3IQ](./assets/preview.png)

### Live Walkthrough (Captured with B3IQ Render)

![Paper to Code animated demo on paper-to-code.b3iq.app](./assets/demo.gif)

---

### Architecture

![Paper to Code B3IQ Architecture](./assets/architecture.svg)

| B3IQ Primitive | Role in Paper to Code | Keys Needed |
| :--- | :--- | :--- |
| **Action Packs (`arxiv` + `wikipedia`)** | Fetches Atom XML metadata, abstracts, and technical concept definitions | None |
| **Platform Inference (`b3os/default`)** | Synthesizes `algorithm.py`, `test_algorithm.py`, `benchmark.py`, and self-repair patches | None |
| **Firecracker Sandboxes (`code-interpreter`)** | Runs `unittest` and parameterized benchmarks with `egress: deny`, destroyed in `finally` | None |
| **SQLite Volume (`2 GiB`)** | Persists notebooks, sweep runs, SVG plots, and SSE replay at `/data/notebooks.db` | None |

---

### Quickstart

```bash
# Deploy directly from GitHub on B3IQ (zero secrets required)
npx b3iq deploy https://github.com/b3-fun/b3-paper-to-code

# Or run locally with tests
uv run --with fastapi --with uvicorn --with httpx --with pytest pytest -v
DEMO_MODE=1 uv run --with-requirements requirements.txt uvicorn app.main:app --port 8000
```

<details>
<summary><strong>API, Exports & Evals</strong></summary>

- **Interactive sweeps:** Drag hyperparameter sliders or edit `algorithm.py` live and press `Cmd/Ctrl + Enter` to execute a fresh Firecracker benchmark with baseline deltas.
- **Endpoints:** `GET /healthz`, `GET /api/papers/search?q=...`, `POST /api/notebooks`, `GET /api/notebooks/{id}/stream` (SSE), `POST /api/notebooks/{id}/rerun`, `GET /api/notebooks/{id}/export.{py,json}`, `POST /api/eval`.
- **CI Evals:** `b3iq.yaml` runs `repro-smoke` (`evals/cases.jsonl`) verifying schema, executable code, and reproducibility rubric.

</details>

Apache-2.0 · Built with [B3IQ](https://b3iq.org)
