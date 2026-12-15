<p align="center">
  <img src="./assets/hero-banner.png" alt="Paper to Code on B3IQ" width="880" />
</p>

<p align="center">
  <a href="https://b3iq.org/deploy?repo=https://github.com/b3-fun/b3-paper-to-code">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="./assets/deploy-on-b3iq-dark.svg">
      <source media="(prefers-color-scheme: light)" srcset="./assets/deploy-on-b3iq-light.svg">
      <img alt="Deploy on B3IQ" src="./assets/deploy-on-b3iq-dark.svg" height="38">
    </picture>
  </a>&nbsp;&nbsp;
  <a href="https://paper-to-code.b3iq.app">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="./assets/try-live-demo-dark.svg">
      <source media="(prefers-color-scheme: light)" srcset="./assets/try-live-demo-light.svg">
      <img alt="Try Live Demo" src="./assets/try-live-demo-dark.svg" height="38">
    </picture>
  </a>
</p>

<p align="center">
  <a href="https://paper-to-code.b3iq.app"><b>Live App</b></a> &middot;
  <a href="#live-walkthrough">Demo</a> &middot;
  <a href="#architecture">Architecture</a> &middot;
  <a href="#b3iq-vs-diy-stack">B3IQ vs. DIY</a> &middot;
  <a href="#quickstart">Quickstart</a> &middot;
  <a href="https://b3iq.org/platform/templates">All Templates</a>
</p>

Enter an arXiv ID (`1706.03762`, `2106.09685`, `2305.14314`) or topic to pull the paper, synthesize a clean Python implementation plus tests, and verify it inside an `egress: deny` Firecracker microVM. Edit code or drag hyperparameter sliders to re-run benchmarks live with baseline deltas.

<p align="center">
  <img src="./assets/preview.png" alt="Paper to Code live on B3IQ" width="880" />
</p>

## Live Walkthrough

<p align="center">
  <img src="./assets/demo.gif" alt="Paper to Code animated walkthrough on paper-to-code.b3iq.app" width="880" />
</p>

<p align="center"><em>Reproducing an arXiv paper into verified Python code and running live parameter sweeps on paper-to-code.b3iq.app.</em></p>

## Architecture

<p align="center">
  <img src="./assets/architecture.png" alt="Paper to Code B3IQ architecture" width="880" />
</p>

<p align="center"><em>Pulls arXiv and Wikipedia metadata, generates runnable Python, and self-repairs inside an isolated Firecracker VM.</em></p>

## B3IQ vs. DIY Stack

<p align="center">
  <img src="./assets/stack-comparison.png" alt="B3IQ vs. DIY Stack — Paper to Code" width="880" />
</p>

<p align="center"><em>Right-sized 512 MiB B3IQ service with Qwen 3.5 9B FP8 token parity (Dec 2026 list prices; solo hobby free tiers differ). Methodology and raw JSON in <a href="https://github.com/b3-fun/b3-platform-benchmarks">b3-fun/b3-platform-benchmarks</a>.</em></p>

<details>
<summary><strong>View full 3-tier cost breakdown (Solo / Team / Scale)</strong></summary>

<br/>

| Stack | Vendors | External Keys | Solo (100/mo) | Team (1,000/mo · 4 devs) | Scale (10,000/mo · 5 devs) |
| :--- | :---: | :---: | ---: | ---: | ---: |
| **B3IQ Platform** (`512 MiB` · `b3iq.yaml`) | **1** | **0** | `$6.17` | **`$10.83`** | `$57.38` |
| **Vercel + Turso + Browserless + OpenRouter** | 4 | 3 | `$0.27` | `$136.75` | `$181.50` |
| **Railway + E2B + Browserless + OpenRouter** | 4 | 3 | `$5.28` | `$198.08` | `$225.83` |

</details>

## Quickstart

```bash
# Deploy directly from GitHub on B3IQ (zero secrets required)
npx b3iq deploy https://github.com/b3-fun/b3-paper-to-code

# Local tests & offline demo
uv run --with-requirements requirements.txt --with pytest --with pytest-asyncio pytest -v
DEMO_MODE=1 uv run --with-requirements requirements.txt uvicorn app.main:app --port 8000
```

<details>
<summary><strong>Interactive sweeps, API & CI evals</strong></summary>

<br/>

- **Live code & sweeps:** Edit `algorithm.py` or adjust hyperparameter sliders and press `Cmd/Ctrl + Enter` to run a fresh Firecracker benchmark.
- **Endpoints:** `GET /healthz`, `GET /api/papers/search?q=...`, `POST /api/notebooks`, `GET /api/notebooks/{id}/stream` (SSE), `POST /api/notebooks/{id}/rerun`, `GET /api/notebooks/{id}/export.{py,json}`, `POST /api/eval`.
- **Storage & cleanup:** `2 GiB` `/data/notebooks.db` persists runs and SVG plots; sandboxes are destroyed in `finally`.
- **CI evals:** `b3iq.yaml` runs `repro-smoke` (`evals/cases.jsonl`) verifying schema and executable reproduction quality.

</details>

---

Apache-2.0 · Built on [B3IQ](https://b3iq.org) · [Browse all templates](https://b3iq.org/platform/templates)
