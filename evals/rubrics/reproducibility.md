# Paper-to-Code Reproducibility Rubric

Evaluate the output produced by `POST /api/eval` for an arXiv paper reproduction request.

Score from `0.0` to `1.0` across four equal criteria (`0.25` each):

1. **Paper Grounding (0.25)**: `paper_title`, `summary_markdown`, and `equations` accurately match the requested arXiv paper and capture its actual mathematical mechanism without fabricating unrelated claims.
2. **Executable Implementation Quality (0.25)**: `algorithm_py` implements the core algorithmic mechanism in clean, self-contained Python (no network fetches, no unimplemented stubs or `TODO` placeholders).
3. **Verification Rigor (0.25)**: `test_algorithm_py` tests real mathematical invariants or behavioral properties of the algorithm, and `tests_passed` is `true` after sandbox verification.
4. **Empirical Benchmark & Parameterization (0.25)**: `benchmark_py` accepts configurable hyperparameters, produces meaningful quantitative `metrics` matching the paper's tradeoff axes, and yields a valid `<svg` chart in `svg_chart`.
