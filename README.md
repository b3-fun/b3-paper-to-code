# b3-paper-to-code

<a href="https://b3iq.org/deploy?repo=https://github.com/b3-fun/b3-paper-to-code">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/deploy-on-b3iq-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="./assets/deploy-on-b3iq-light.svg">
    <img alt="Deploy on B3IQ" src="./assets/deploy-on-b3iq-dark.svg">
  </picture>
</a>

Give it an arXiv paper ID (`1706.03762`, `2106.09685`, `2305.14314`) or a search query. It pulls the paper from arXiv, gathers concept definitions from Wikipedia, writes a self-contained Python implementation with unit tests and a parameterized benchmark, verifies the code inside an isolated Firecracker sandbox, repairs failing tests on its own, and plots the empirical results as SVG.

Once the baseline passes, you can drag hyperparameter sliders in the browser or edit `algorithm.py` directly and re-run the benchmark in a fresh `code-interpreter` sandbox. Every run records sandbox startup and execution time, computes deltas against the baseline, and saves to SQLite.

You don't need an OpenAI key, an arXiv key, or external CDN access to run it.

## Deploy on B3IQ

One command from any machine with Node 22+:

```sh
npx b3iq deploy https://github.com/b3-fun/b3-paper-to-code
```

Or click the button above to deploy directly from GitHub. Inside B3IQ, the service authenticates against `http://127.0.0.1:7700` through its sandbox grant (`spend_cap_usd: 25`), runs with `egress: deny`, and mounts a persistent 2 GiB volume at `/data`.

## What runs on B3IQ (0 external keys)

| Capability | B3IQ primitive | Purpose |
| --- | --- | --- |
| Paper lookup | `io.b3os/arxiv` (`search`, `get-papers`) | Fetches Atom 1.0 XML metadata, authors, categories, and abstracts |
| Concept context | `io.b3os/wikipedia` (`search`, `get-summary`) | Retrieves concise background definitions for key terms in the paper |
| Code synthesis & repair | `b3os/default` (`/v1/infer/chat/completions`) | Generates `algorithm.py`, `test_algorithm.py`, `benchmark.py`, equations, and slider schemas; patches failures from stderr |
| Isolated execution | `sandbox/runner` (`code-interpreter`, `egress: deny`) | Runs `unittest` and parameterized benchmarks with zero network access and zero secrets, destroyed in `finally` after every run |
| State persistence | Mounted Volume (`/data/notebooks.db`) | SQLite in WAL mode (`synchronous = NORMAL`) storing notebooks, runs, metrics, SVG charts, and SSE event history |
| Smoke evaluations | `evals` (`repro-smoke`) | Validates schema, executable functions, and reproducibility rubric via `POST /api/eval` |

## Pipeline flow

1. **Fetch paper**: `POST /api/notebooks` accepts either a bare arXiv ID (`2211.17192`), an `arxiv.org` URL, or a topic string. Explicit IDs call `io.b3os/arxiv/get-papers@1`; topic queries call `io.b3os/arxiv/search@1`.
2. **Pull background**: Key technical terms from the title and abstract are resolved through `io.b3os/wikipedia/search@1` and `get-summary@1`.
3. **Synthesize**: `b3os/default` generates pure-Python code (`algorithm.py`, `test_algorithm.py`, `benchmark.py`), extracted equations, and typed hyperparameter ranges.
4. **Verify and self-repair**: The orchestrator creates a fresh `code-interpreter` microVM (`1 vCPU / 1024 MiB`, `egress: deny`), writes the three files under `/workspace`, runs `python3 -m unittest discover`, and executes `benchmark.py --params '...'`. If tests or the benchmark exit non-zero, stderr goes back to `b3os/default` for up to `max_repair_attempts` patches, each re-tested in a clean microVM.
5. **Tweak and re-run**: `POST /api/notebooks/{id}/rerun` launches a new sandbox with updated parameters (and optional `algorithm.py` edits), records `sandbox_create_ms` and `sandbox_exec_ms`, renders an updated SVG plot, and computes per-metric deltas against the baseline run.

## Local development

Requirements: Python 3.12+ and `uv` (or a standard `venv`).

Run against a live B3IQ gateway:

```sh
export B3IQ_API_URL=https://control-plane.b3iq.org
export B3IQ_API_KEY=your-b3iq-api-key
uv run --with-requirements requirements.txt uvicorn app.main:app --reload --port 8000
```

Run an offline UI preview using built-in classic paper fixtures (Attention `1706.03762`, LoRA `2106.09685`, Speculative Decoding `2211.17192`, DPO `2305.18290`). In demo mode, hyperparameter sweeps still execute real Python locally:

```sh
DEMO_MODE=1 uv run --with-requirements requirements.txt uvicorn app.main:app --reload --port 8000
```

Open `http://127.0.0.1:8000`. Press `/` to focus the paper input, or `Cmd/Ctrl + Enter` inside an open notebook to re-run with your current slider values.

## API reference

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/healthz` | Liveness and SQLite readiness probe |
| `GET` | `/api/config` | Auth mode, active model, classic paper quick-picks |
| `GET` | `/api/papers/search?q=...` | Searches arXiv via `io.b3os/arxiv` and parses Atom XML |
| `POST` | `/api/notebooks` | Starts an async paper reproduction (`{ arxiv_id_or_query, max_repair_attempts }`) |
| `GET` | `/api/notebooks/{id}/stream` | Server-Sent Events stream with full SQLite replay (`Last-Event-ID` supported) |
| `GET` | `/api/notebooks` | Lists saved notebooks with test status and run counts |
| `GET` | `/api/notebooks/{id}` | Full notebook payload, generated code, equations, runs, and events |
| `POST` | `/api/notebooks/{id}/rerun` | Runs `benchmark.py` with new `params` and optional `code_override` in a fresh sandbox |
| `GET` | `/api/notebooks/{id}/export.py` | Downloads a standalone Python script bundling algorithm, tests, and benchmark |
| `GET` | `/api/notebooks/{id}/export.json` | Downloads full notebook JSON and run history |
| `DELETE` | `/api/notebooks/{id}` | Cancels any active run and deletes the notebook from SQLite |
| `POST` | `/api/eval` | Synchronous endpoint used by the `repro-smoke` eval suite in `b3iq.yaml` |

## Testing and evals

Run the unit and mocked B3IQ integration suite:

```sh
uv run --with fastapi --with uvicorn --with httpx --with pytest pytest -v
```

The suite covers Atom XML parsing, SVG XSS sanitization, SQLite WAL persistence, mocked B3IQ action/inference/sandbox contracts, automatic self-repair after a failing test, sandbox teardown guarantees, honest 503 error reporting, and subprocess execution of exported `.py` scripts.

`evals/cases.jsonl` defines four benchmark papers evaluated against `evals/schema/eval-output.json` and `evals/rubrics/reproducibility.md` whenever `b3iq eval` runs.

## License

Apache-2.0. See [LICENSE](./LICENSE).
