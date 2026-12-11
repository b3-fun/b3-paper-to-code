from __future__ import annotations

from typing import Any

# Explicit DEMO_MODE=1 fixtures ONLY. Never used when DEMO_MODE is off.
# Each fixture carries real, pure-Python runnable algorithm + unittest + parameterized benchmark code.

DEMO_PAPERS: dict[str, dict[str, Any]] = {
    "1706.03762": {
        "paper": {
            "arxiv_id": "1706.03762",
            "versioned_id": "1706.03762v7",
            "title": "Attention Is All You Need",
            "authors": [
                "Ashish Vaswani",
                "Noam Shazeer",
                "Niki Parmar",
                "Jakob Uszkoreit",
                "Llion Jones",
                "Aidan N. Gomez",
                "Lukasz Kaiser",
                "Illia Polosukhin",
            ],
            "published": "2017-06-12",
            "updated": "2023-08-02",
            "categories": ["cs.CL", "cs.LG"],
            "primary_category": "cs.CL",
            "abs_url": "https://arxiv.org/abs/1706.03762",
            "pdf_url": "https://arxiv.org/pdf/1706.03762",
            "summary": (
                "The dominant sequence transduction models are based on complex recurrent or convolutional "
                "neural networks that include an encoder and a decoder. We propose a new simple network "
                "architecture, the Transformer, based solely on attention mechanisms, dispensing with "
                "recurrence and convolutions entirely."
            ),
        },
        "background": [
            {
                "title": "Transformer (deep learning)",
                "description": "Deep learning architecture introduced in 2017",
                "extract": (
                    "A transformer is a deep learning architecture that relies on parallel multi-head "
                    "self-attention rather than sequential recurrence, allowing constant path length "
                    "between arbitrary token positions."
                ),
                "url": "https://en.wikipedia.org/wiki/Transformer_(deep_learning)",
            },
            {
                "title": "Softmax function",
                "description": "Normalized exponential map from logits to probabilities",
                "extract": (
                    "The softmax function converts a vector of real-valued scores into a probability "
                    "distribution summing to 1. Scaling dot-product logits by 1/sqrt(d_k) prevents "
                    "softmax saturation as head dimension grows."
                ),
                "url": "https://en.wikipedia.org/wiki/Softmax_function",
            },
        ],
        "summary_markdown": (
            "### Core contribution\n"
            "Vaswani et al. replace recurrence with **scaled dot-product multi-head attention**, "
            "computing token interactions in parallel across h subspaces of width d_k = d_model / h.\n\n"
            "### Algorithmic mechanism\n"
            "Dividing dot-product logits q · k by √(d_k) keeps variance O(1), preventing softmax "
            "saturation and vanishing gradients as head dimension grows.\n\n"
            "### Benchmark setup\n"
            "Sweeps sequence length in pure Python to measure attention entropy and forward latency "
            "for scaled (1 / √(d_k)) vs unscaled dot-product attention."
        ),
        "equations": [
            {
                "name": "Scaled dot-product attention",
                "formula": "Attention(Q, K, V) = softmax((Q K^T) / (tau * sqrt(d_k)) + M) V",
                "description": "Divides dot products by sqrt(d_k) and temperature tau before causal mask M.",
            },
            {
                "name": "Multi-head projection",
                "formula": "MultiHead(Q, K, V) = Concat(head_1, ..., head_h) W^O",
                "description": "Projects d_model into h parallel subspaces of dimension d_k = d_model / h.",
            },
        ],
        "param_schema": [
            {
                "name": "d_model",
                "label": "Model dimension (d_model)",
                "type": "int",
                "min": 8,
                "max": 128,
                "step": 8,
                "default": 32,
                "description": "Total embedding dimension split evenly across attention heads.",
            },
            {
                "name": "num_heads",
                "label": "Attention heads (h)",
                "type": "int",
                "min": 1,
                "max": 8,
                "step": 1,
                "default": 4,
                "description": "Number of parallel attention heads (d_k = d_model // h).",
            },
            {
                "name": "seq_len",
                "label": "Max sequence length",
                "type": "int",
                "min": 8,
                "max": 48,
                "step": 4,
                "default": 24,
                "description": "Upper sequence length in the empirical sweep.",
            },
            {
                "name": "temperature",
                "label": "Softmax temperature",
                "type": "float",
                "min": 0.25,
                "max": 3.0,
                "step": 0.25,
                "default": 1.0,
                "description": "Logit scale multiplier; lower sharpens attention, higher flattens entropy.",
            },
            {
                "name": "causal",
                "label": "Causal mask",
                "type": "bool",
                "default": True,
                "description": "Mask future tokens (j > i) as in autoregressive decoder attention.",
            },
        ],
        "default_params": {
            "d_model": 32,
            "num_heads": 4,
            "seq_len": 24,
            "temperature": 1.0,
            "causal": True,
        },
        "algorithm_py": '''"""Pure-Python Multi-Head Scaled Dot-Product Attention (Vaswani et al., 2017)."""
from __future__ import annotations

import math
import random
from typing import List, Tuple

Matrix = List[List[float]]


def softmax_row(logits: List[float]) -> List[float]:
    if not logits:
        return []
    m = max(logits)
    exps = [math.exp(x - m) if x > -1e8 else 0.0 for x in logits]
    denom = sum(exps) or 1.0
    return [v / denom for v in exps]


def matmul(a: Matrix, b: Matrix) -> Matrix:
    cols = len(b[0])
    bt = [[b[r][c] for r in range(len(b))] for c in range(cols)]
    return [[sum(x * y for x, y in zip(row, col)) for col in bt] for row in a]


def scaled_dot_product_attention(
    q: Matrix,
    k: Matrix,
    v: Matrix,
    *,
    causal: bool = True,
    scale: bool = True,
    temperature: float = 1.0,
) -> Tuple[Matrix, Matrix]:
    seq_q = len(q)
    seq_k = len(k)
    d_k = len(q[0])
    denom = (math.sqrt(d_k) if scale else 1.0) * max(1e-4, float(temperature))

    weights: Matrix = []
    for i in range(seq_q):
        qi = q[i]
        row_logits: List[float] = []
        for j in range(seq_k):
            if causal and j > i:
                row_logits.append(-1e9)
            else:
                dot = sum(a * b for a, b in zip(qi, k[j]))
                row_logits.append(dot / denom)
        weights.append(softmax_row(row_logits))

    out = matmul(weights, v)
    return out, weights


def attention_entropy(weights: Matrix) -> float:
    total = 0.0
    for row in weights:
        total += -sum(p * math.log(max(p, 1e-12)) for p in row if p > 0.0)
    return total / max(1, len(weights))


def multi_head_attention(
    x: Matrix,
    *,
    num_heads: int = 4,
    causal: bool = True,
    scale: bool = True,
    temperature: float = 1.0,
    seed: int = 42,
) -> Tuple[Matrix, List[Matrix]]:
    seq_len = len(x)
    d_model = len(x[0])
    h = max(1, min(num_heads, d_model))
    while d_model % h != 0 and h > 1:
        h -= 1
    d_k = d_model // h

    rng = random.Random(seed)
    std = 1.0 / math.sqrt(d_model)

    def rand_proj() -> Matrix:
        return [[rng.gauss(0.0, std) for _ in range(d_model)] for _ in range(d_model)]

    q_all = matmul(x, rand_proj())
    k_all = matmul(x, rand_proj())
    v_all = matmul(x, rand_proj())
    w_o = rand_proj()

    concat: Matrix = [[] for _ in range(seq_len)]
    head_weights: List[Matrix] = []
    for head in range(h):
        lo, hi = head * d_k, (head + 1) * d_k
        qh = [row[lo:hi] for row in q_all]
        kh = [row[lo:hi] for row in k_all]
        vh = [row[lo:hi] for row in v_all]
        oh, wh = scaled_dot_product_attention(
            qh, kh, vh, causal=causal, scale=scale, temperature=temperature
        )
        head_weights.append(wh)
        for i in range(seq_len):
            concat[i].extend(oh[i])

    return matmul(concat, w_o), head_weights
''',
        "test_algorithm_py": '''"""Unit tests verifying Transformer scaled dot-product attention invariants."""
import math
import random
import unittest

from algorithm import attention_entropy, multi_head_attention, scaled_dot_product_attention


class TestAttention(unittest.TestCase):
    def setUp(self) -> None:
        rng = random.Random(7)
        self.x = [[rng.gauss(0.0, 1.0) for _ in range(16)] for _ in range(6)]

    def test_weights_sum_to_one_and_respect_causal_mask(self) -> None:
        out, weights = scaled_dot_product_attention(self.x, self.x, self.x, causal=True)
        self.assertEqual(len(out), 6)
        self.assertEqual(len(out[0]), 16)
        for i, row in enumerate(weights):
            self.assertAlmostEqual(sum(row), 1.0, places=6)
            for j in range(i + 1, len(row)):
                self.assertAlmostEqual(row[j], 0.0, places=8)

    def test_scaling_preserves_higher_entropy_at_large_dim(self) -> None:
        rng = random.Random(19)
        big = [[rng.gauss(0.0, 1.2) for _ in range(64)] for _ in range(8)]
        _, w_scaled = scaled_dot_product_attention(big, big, big, causal=False, scale=True)
        _, w_unscaled = scaled_dot_product_attention(big, big, big, causal=False, scale=False)
        self.assertGreater(attention_entropy(w_scaled), attention_entropy(w_unscaled))

    def test_multi_head_output_shape(self) -> None:
        out, heads = multi_head_attention(self.x, num_heads=4, causal=True)
        self.assertEqual(len(out), 6)
        self.assertEqual(len(out[0]), 16)
        self.assertEqual(len(heads), 4)
        self.assertTrue(all(math.isfinite(v) for row in out for v in row))


if __name__ == "__main__":
    unittest.main()
''',
        "benchmark_py": '''"""Parameterized empirical benchmark for Scaled Dot-Product Multi-Head Attention."""
from __future__ import annotations

import argparse
import json
import os
import random
import time

from algorithm import attention_entropy, multi_head_attention


def load_params() -> dict:
    parser = argparse.ArgumentParser()
    parser.add_argument("--params", default=None)
    args, _ = parser.parse_known_args()
    raw = args.params or os.getenv("PARAMS_JSON") or "{}"
    return json.loads(raw)


def main() -> None:
    p = load_params()
    d_model = max(8, int(p.get("d_model", 32)))
    num_heads = max(1, int(p.get("num_heads", 4)))
    max_seq = max(8, int(p.get("seq_len", 24)))
    temperature = float(p.get("temperature", 1.0))
    causal = bool(p.get("causal", True))

    steps = sorted(set([4, max(6, max_seq // 3), max(8, (2 * max_seq) // 3), max_seq]))
    scaled_pts = []
    unscaled_pts = []
    latencies = []

    for n in steps:
        rng = random.Random(100 + n)
        x = [[rng.gauss(0.0, 1.4) for _ in range(d_model)] for _ in range(n)]

        t0 = time.perf_counter()
        _, w_scaled = multi_head_attention(
            x, num_heads=num_heads, causal=causal, scale=True, temperature=temperature, seed=42
        )
        lat_ms = (time.perf_counter() - t0) * 1000.0
        latencies.append(lat_ms)

        _, w_unscaled = multi_head_attention(
            x, num_heads=num_heads, causal=causal, scale=False, temperature=temperature, seed=42
        )
        h_scaled = sum(attention_entropy(w) for w in w_scaled) / len(w_scaled)
        h_unscaled = sum(attention_entropy(w) for w in w_unscaled) / len(w_unscaled)
        scaled_pts.append({"x": n, "y": round(h_scaled, 4)})
        unscaled_pts.append({"x": n, "y": round(h_unscaled, 4)})
        print(f"seq_len={n:>2d} | scaled_H={h_scaled:.4f} | unscaled_H={h_unscaled:.4f} | fwd={lat_ms:.2f}ms")

    final_scaled = scaled_pts[-1]["y"]
    final_unscaled = unscaled_pts[-1]["y"]
    metrics = {
        "scaled_entropy_nats": round(final_scaled, 4),
        "unscaled_entropy_nats": round(final_unscaled, 4),
        "entropy_gain_pct": round(((final_scaled - final_unscaled) / max(1e-6, final_unscaled)) * 100.0, 2),
        "forward_ms": round(latencies[-1], 2),
        "head_dim_dk": d_model // max(1, min(num_heads, d_model)),
    }
    payload = {
        "chart_title": f"Attention Entropy vs Sequence Length (d={d_model}, h={num_heads}, tau={temperature})",
        "x_label": "Sequence Length (tokens)",
        "y_label": "Mean Head Entropy (nats)",
        "metrics": metrics,
        "series": [
            {"label": "Scaled (1/sqrt(d_k))", "points": scaled_pts},
            {"label": "Unscaled Dot-Product", "points": unscaled_pts},
        ],
    }
    print("B3_BENCHMARK_JSON:" + json.dumps(payload))


if __name__ == "__main__":
    main()
''',
    },
    "2106.09685": {
        "paper": {
            "arxiv_id": "2106.09685",
            "versioned_id": "2106.09685v2",
            "title": "LoRA: Low-Rank Adaptation of Large Language Models",
            "authors": [
                "Edward J. Hu",
                "Yelong Shen",
                "Phillip Wallis",
                "Zeyuan Allen-Zhu",
                "Yuanzhi Li",
                "Shean Wang",
                "Lu Wang",
                "Weizhu Chen",
            ],
            "published": "2021-06-17",
            "updated": "2021-10-16",
            "categories": ["cs.CL", "cs.AI", "cs.LG"],
            "primary_category": "cs.CL",
            "abs_url": "https://arxiv.org/abs/2106.09685",
            "pdf_url": "https://arxiv.org/pdf/2106.09685",
            "summary": (
                "An important paradigm of natural language processing consists of large-scale pre-training "
                "on general domain data and adaptation to particular tasks or domains. We propose Low-Rank "
                "Adaptation, or LoRA, which freezes the pre-trained model weights and injects trainable "
                "rank decomposition matrices into each layer of the Transformer architecture."
            ),
        },
        "background": [
            {
                "title": "Low-rank approximation",
                "description": "Approximating a matrix by a product of smaller factor matrices",
                "extract": (
                    "Low-rank approximation represents a d x k matrix update Delta W as the product B A "
                    "where B is d x r and A is r x k with r << min(d, k), cutting trainable parameters "
                    "from d*k to r*(d + k)."
                ),
                "url": "https://en.wikipedia.org/wiki/Low-rank_approximation",
            }
        ],
        "summary_markdown": (
            "### Core contribution\n"
            "LoRA freezes pre-trained weights W_0 and injects trainable low-rank matrices A and B "
            "into linear layers, cutting trainable parameters without hurting adaptation quality.\n\n"
            "### Algorithmic mechanism\n"
            "Weight updates factorize as ΔW = (α / r) · B · A with rank r ≪ d, initialized with "
            "B = 0 so forward passes compute x · (W_0 + ΔW) and merge cleanly at inference.\n\n"
            "### Benchmark setup\n"
            "Trains a linear layer under LoRA vs full fine-tuning via SGD to measure trainable "
            "parameter reduction, adapter memory footprint, forward latency, and MSE convergence."
        ),
        "equations": [
            {
                "name": "LoRA update rule",
                "formula": "W' = W_0 + (alpha / r) * B * A",
                "description": "Adds scaled low-rank decomposition B * A to frozen pre-trained weights W_0.",
            },
            {
                "name": "Forward pass",
                "formula": "h = x * W_0 + (alpha / r) * x * B * A",
                "description": "Evaluates the frozen projection plus the bottleneck rank-r adapter branch.",
            },
            {
                "name": "Parameter count",
                "formula": "P_LoRA = 2 * r * d  (r << d)",
                "description": "Trainable parameters shrink from d^2 in full fine-tuning to 2 * r * d.",
            },
        ],
        "param_schema": [
            {
                "name": "dim",
                "label": "Hidden dimension (d)",
                "type": "int",
                "min": 16,
                "max": 64,
                "step": 8,
                "default": 32,
                "description": "Square linear weight matrix dimension (d_in = d_out = d).",
            },
            {
                "name": "rank",
                "label": "LoRA rank (r)",
                "type": "int",
                "min": 1,
                "max": 16,
                "step": 1,
                "default": 4,
                "description": "Inner bottleneck rank r for low-rank factors A (r x d) and B (d x r).",
            },
            {
                "name": "steps",
                "label": "Optimization steps",
                "type": "int",
                "min": 20,
                "max": 100,
                "step": 10,
                "default": 50,
                "description": "Number of SGD iterations measured on the low-rank target shift.",
            },
            {
                "name": "enable_lora",
                "label": "Enable LoRA",
                "type": "bool",
                "default": True,
                "description": "Toggle low-rank adapter updates vs full dense fine-tuning.",
            },
        ],
        "default_params": {"dim": 32, "rank": 4, "alpha": 8.0, "lr": 0.04, "steps": 50, "enable_lora": True},
        "algorithm_py": '''"""Pure-Python LoRA Linear Layer with SGD training and weight merging (Hu et al., 2021)."""
from __future__ import annotations

import math
import random
from typing import List, Tuple

Matrix = List[List[float]]


def matvec(w: Matrix, x: List[float]) -> List[float]:
    return [sum(wij * xj for wij, xj in zip(row, x)) for row in w]


class LoRALinear:
    def __init__(self, d_in: int, d_out: int, rank: int, alpha: float = 8.0, seed: int = 42) -> None:
        self.d_in = d_in
        self.d_out = d_out
        self.rank = max(1, min(rank, min(d_in, d_out)))
        self.alpha = float(alpha)
        self.scale = self.alpha / self.rank
        rng = random.Random(seed)
        s0 = 1.0 / math.sqrt(d_in)
        self.w0: Matrix = [[rng.gauss(0.0, s0) for _ in range(d_in)] for _ in range(d_out)]
        self.a: Matrix = [[rng.gauss(0.0, 0.2) for _ in range(d_in)] for _ in range(self.rank)]
        self.b: Matrix = [[0.0 for _ in range(self.rank)] for _ in range(d_out)]

    def trainable_params(self) -> int:
        return self.rank * (self.d_in + self.d_out)

    def total_base_params(self) -> int:
        return self.d_in * self.d_out

    def forward(self, x: List[float]) -> List[float]:
        base = matvec(self.w0, x)
        ax = matvec(self.a, x)
        bax = matvec(self.b, ax)
        return [bv + self.scale * dv for bv, dv in zip(base, bax)]

    def merged_weights(self) -> Matrix:
        merged: Matrix = []
        for i in range(self.d_out):
            row = []
            for j in range(self.d_in):
                delta = sum(self.b[i][k] * self.a[k][j] for k in range(self.rank))
                row.append(self.w0[i][j] + self.scale * delta)
            merged.append(row)
        return merged

    def sgd_step(self, batch_x: List[List[float]], batch_y: List[List[float]], lr: float) -> float:
        grad_b: Matrix = [[0.0 for _ in range(self.rank)] for _ in range(self.d_out)]
        grad_a: Matrix = [[0.0 for _ in range(self.d_in)] for _ in range(self.rank)]
        total_loss = 0.0
        n = max(1, len(batch_x))
        for x, y in zip(batch_x, batch_y):
            base = matvec(self.w0, x)
            ax = matvec(self.a, x)
            bax = matvec(self.b, ax)
            pred = [bv + self.scale * dv for bv, dv in zip(base, bax)]
            err = [p - t for p, t in zip(pred, y)]
            total_loss += sum(e * e for e in err) / self.d_out
            coeff = (2.0 * self.scale) / (n * self.d_out)
            for i in range(self.d_out):
                ei = coeff * err[i]
                for k in range(self.rank):
                    grad_b[i][k] += ei * ax[k]
            for k in range(self.rank):
                g_ax = sum(err[i] * self.b[i][k] for i in range(self.d_out)) * coeff
                for j in range(self.d_in):
                    grad_a[k][j] += g_ax * x[j]

        for i in range(self.d_out):
            for k in range(self.rank):
                self.b[i][k] -= lr * grad_b[i][k]
        for k in range(self.rank):
            for j in range(self.d_in):
                self.a[k][j] -= lr * grad_a[k][j]
        return total_loss / n


def make_low_rank_task(
    layer: LoRALinear, *, true_rank: int = 4, n_samples: int = 32, seed: int = 99
) -> Tuple[List[List[float]], List[List[float]]]:
    rng = random.Random(seed)
    u = [[rng.gauss(0.0, 0.5) for _ in range(true_rank)] for _ in range(layer.d_out)]
    v = [[rng.gauss(0.0, 0.5) for _ in range(layer.d_in)] for _ in range(true_rank)]
    xs = [[rng.gauss(0.0, 1.0) for _ in range(layer.d_in)] for _ in range(n_samples)]
    ys = []
    for x in xs:
        base = matvec(layer.w0, x)
        vx = matvec(v, x)
        uvx = matvec(u, vx)
        ys.append([b + d for b, d in zip(base, uvx)])
    return xs, ys
''',
        "test_algorithm_py": '''"""Unit tests for LoRA zero-init identity, weight merge equivalence, and SGD convergence."""
import unittest

from algorithm import LoRALinear, make_low_rank_task, matvec


class TestLoRA(unittest.TestCase):
    def test_zero_init_matches_frozen_base(self) -> None:
        layer = LoRALinear(12, 12, rank=3, alpha=6.0, seed=11)
        x = [0.25 * (i - 5) for i in range(12)]
        self.assertEqual(layer.forward(x), matvec(layer.w0, x))

    def test_merged_weights_match_adapter_forward(self) -> None:
        layer = LoRALinear(12, 12, rank=4, alpha=8.0, seed=5)
        xs, ys = make_low_rank_task(layer, true_rank=3, n_samples=16, seed=13)
        for _ in range(10):
            layer.sgd_step(xs, ys, lr=0.05)
        merged = layer.merged_weights()
        for a, b in zip(layer.forward(xs[0]), matvec(merged, xs[0])):
            self.assertAlmostEqual(a, b, places=6)

    def test_loss_decreases_during_training(self) -> None:
        layer = LoRALinear(16, 16, rank=4, alpha=8.0, seed=7)
        xs, ys = make_low_rank_task(layer, true_rank=4, n_samples=20, seed=21)
        l0 = layer.sgd_step(xs, ys, lr=0.05)
        l_end = l0
        for _ in range(30):
            l_end = layer.sgd_step(xs, ys, lr=0.05)
        self.assertLess(l_end, l0 * 0.65)


if __name__ == "__main__":
    unittest.main()
''',
        "benchmark_py": '''"""Parameterized LoRA training convergence & compression benchmark."""
from __future__ import annotations

import argparse
import json
import os
import time

from algorithm import LoRALinear, make_low_rank_task


def load_params() -> dict:
    parser = argparse.ArgumentParser()
    parser.add_argument("--params", default=None)
    args, _ = parser.parse_known_args()
    raw = args.params or os.getenv("PARAMS_JSON") or "{}"
    return json.loads(raw)


def main() -> None:
    p = load_params()
    rank = max(1, int(p.get("rank", 4)))
    alpha = float(p.get("alpha", 8.0))
    dim = max(8, int(p.get("dim", 32)))
    lr = float(p.get("lr", 0.04))
    steps = max(10, int(p.get("steps", 50)))
    enable_lora = bool(p.get("enable_lora", True))

    layer = LoRALinear(dim, dim, rank=rank, alpha=alpha, seed=42)
    xs, ys = make_low_rank_task(layer, true_rank=min(4, dim), n_samples=16, seed=123)

    # Measure full dense baseline SGD update latency (updating full d x d weights)
    full_w = [list(row) for row in layer.w0]
    t_full0 = time.perf_counter()
    full_curve = []
    stride = max(1, steps // 8)
    for step in range(1, steps + 1):
        grad_w = [[0.0] * dim for _ in range(dim)]
        n = len(xs)
        loss_f = 0.0
        for x, y in zip(xs, ys):
            pred = [sum(wij * xj for wij, xj in zip(row, x)) for row in full_w]
            err = [pr - tg for pr, tg in zip(pred, y)]
            loss_f += sum(e * e for e in err) / dim
            coeff = 2.0 / (n * dim)
            for i in range(dim):
                ei = coeff * err[i]
                gw = grad_w[i]
                for j in range(dim):
                    gw[j] += ei * x[j]
        for i in range(dim):
            fw = full_w[i]
            gw = grad_w[i]
            for j in range(dim):
                fw[j] -= lr * gw[j]
        if step == 1 or step % stride == 0 or step == steps:
            full_curve.append({"x": step, "y": round(loss_f / n, 5)})
    full_ms = (time.perf_counter() - t_full0) * 1000.0

    # Measure LoRA adapter training (or full baseline when disabled)
    t0 = time.perf_counter()
    curve = []
    initial_loss = 0.0
    final_loss = 0.0
    if enable_lora:
        for step in range(1, steps + 1):
            loss = layer.sgd_step(xs, ys, lr=lr)
            if step == 1:
                initial_loss = loss
            final_loss = loss
            if step == 1 or step % stride == 0 or step == steps:
                curve.append({"x": step, "y": round(loss, 5)})
                print(f"step={step:>3d} | lora_mse={loss:.5f}")
        active_ms = (time.perf_counter() - t0) * 1000.0
    else:
        curve = full_curve
        initial_loss = full_curve[0]["y"]
        final_loss = full_curve[-1]["y"]
        active_ms = full_ms

    full_params = layer.total_base_params()
    active_params = layer.trainable_params() if enable_lora else full_params
    param_reduction_x = round(full_params / max(1, active_params), 2)
    # 6 bytes/param (FP16 trainable weights + FP32 optimizer/gradient state)
    full_mem_kb = round((full_params * 6.0) / 1024.0, 2)
    active_mem_kb = round((active_params * 6.0) / 1024.0, 2)
    mem_saved_pct = round((1.0 - (active_mem_kb / max(1e-9, full_mem_kb))) * 100.0, 1)
    step_speedup_x = round(full_ms / max(0.05, active_ms), 2)

    metrics = {
        "param_reduction_x": param_reduction_x,
        "memory_saved_pct": mem_saved_pct,
        "step_speedup_x": step_speedup_x,
        "loss_reduction_pct": round(((initial_loss - final_loss) / max(1e-9, initial_loss)) * 100.0, 1),
        "final_mse": round(final_loss, 5),
        "trainable_params": active_params,
        "full_params": full_params,
        "lora_memory_kb": active_mem_kb,
        "full_memory_kb": full_mem_kb,
        "lora_forward_ms": round(active_ms, 2),
        "full_forward_ms": round(full_ms, 2),
    }
    method_label = f"LoRA (r={layer.rank})" if enable_lora else "Full fine-tuning"
    payload = {
        "chart_title": f"LoRA vs Full Fine-tuning Convergence (d={dim}, r={layer.rank})",
        "x_label": "SGD Step",
        "y_label": "Adaptation MSE",
        "baseline_label": "Baseline (Full)",
        "method_label": method_label,
        "metrics": metrics,
        "comparison": [
            {
                "label": "Trainable params",
                "baseline": full_params,
                "method": active_params,
                "unit": "params",
                "lower_is_better": True,
            },
            {
                "label": "Peak memory",
                "baseline": full_mem_kb,
                "method": active_mem_kb,
                "unit": "KB",
                "lower_is_better": True,
            },
            {
                "label": "Forward latency",
                "baseline": round(full_ms, 2),
                "method": round(active_ms, 2),
                "unit": "ms",
                "lower_is_better": True,
            },
        ],
        "series": [
            {"label": method_label, "points": curve},
            {"label": "Baseline (Full)", "points": full_curve},
        ],
    }
    print("B3_BENCHMARK_JSON:" + json.dumps(payload))


if __name__ == "__main__":
    main()
''',
    },
    "2211.17192": {
        "paper": {
            "arxiv_id": "2211.17192",
            "versioned_id": "2211.17192v2",
            "title": "Fast Inference from Transformers via Speculative Decoding",
            "authors": ["Yaniv Leviathan", "Matan Kalman", "Yossi Matias"],
            "published": "2022-11-30",
            "updated": "2023-05-18",
            "categories": ["cs.LG", "cs.CL"],
            "primary_category": "cs.LG",
            "abs_url": "https://arxiv.org/abs/2211.17192",
            "pdf_url": "https://arxiv.org/pdf/2211.17192",
            "summary": (
                "Inference from large autoregressive models like Transformers is slow - decoding K tokens "
                "takes K serial runs of the model. We introduce speculative decoding - an algorithm to "
                "sample from autoregressive models faster without any changes to the outputs, by computing "
                "several tokens in parallel using a smaller approximation model."
            ),
        },
        "background": [
            {
                "title": "Rejection sampling",
                "description": "Exact sampling technique using a proposal distribution",
                "extract": (
                    "Rejection sampling draws candidates from a cheap proposal distribution q(x) and "
                    "accepts with probability min(1, p(x)/q(x)), resampling from the residual "
                    "norm(max(0, p - q)) on rejection to preserve exact target distribution p(x)."
                ),
                "url": "https://en.wikipedia.org/wiki/Rejection_sampling",
            }
        ],
        "summary_markdown": (
            "### Core contribution\n"
            "Leviathan et al. draft γ tokens cheaply from an approximation model q(x) and verify "
            "all γ positions in one parallel target forward pass p(x).\n\n"
            "### Algorithmic mechanism\n"
            "Exact rejection sampling with residual resampling norm(max(0, p - q)) guarantees the "
            "emitted token distribution matches p(x) identically.\n\n"
            "### Benchmark setup\n"
            "Verifies distribution equivalence via total variation distance and sweeps lookahead γ "
            "to measure tokens per pass and net wall-clock speedup."
        ),
        "equations": [
            {
                "name": "Acceptance probability",
                "formula": "P(accept x) = min(1, p(x) / q(x))",
                "description": "Accepts drafted token x without modifying target distribution p(x).",
            },
            {
                "name": "Residual correction",
                "formula": "p'(x) = norm(max(0, p(x) - q(x)))",
                "description": "Sampled on first rejection so marginal distribution equals p(x) exactly.",
            },
            {
                "name": "Expected speedup",
                "formula": "Speedup = (1 - alpha^(gamma + 1)) / ((1 - alpha) * (gamma * c + 1))",
                "description": "Closed-form speedup from acceptance rate alpha, lookahead gamma, and cost ratio c.",
            },
        ],
        "param_schema": [
            {
                "name": "gamma",
                "label": "Draft lookahead (γ)",
                "type": "int",
                "min": 1,
                "max": 12,
                "step": 1,
                "default": 5,
                "description": "Speculative draft tokens proposed per target verification pass.",
            },
            {
                "name": "alignment",
                "label": "Draft-target alignment",
                "type": "float",
                "min": 0.3,
                "max": 0.98,
                "step": 0.04,
                "default": 0.82,
                "description": "Controls overlap between draft q(x) and target p(x).",
            },
            {
                "name": "cost_ratio",
                "label": "Draft/target cost ratio (c)",
                "type": "float",
                "min": 0.01,
                "max": 0.25,
                "step": 0.02,
                "default": 0.05,
                "description": "Latency of one draft step divided by one target forward pass.",
            },
            {
                "name": "trials",
                "label": "Monte Carlo steps",
                "type": "int",
                "min": 200,
                "max": 2000,
                "step": 200,
                "default": 800,
                "description": "Simulated verification rounds for empirical measurement.",
            },
        ],
        "default_params": {"gamma": 5, "alignment": 0.82, "cost_ratio": 0.05, "trials": 800},
        "algorithm_py": '''"""Exact Speculative Decoding with Residual Rejection Sampling (Leviathan et al., 2022)."""
from __future__ import annotations

import random
from typing import List, Tuple


def normalize(probs: List[float]) -> List[float]:
    total = sum(probs)
    if total <= 0.0:
        return [1.0 / len(probs)] * len(probs)
    return [p / total for p in probs]


def sample_categorical(probs: List[float], rng: random.Random) -> int:
    u = rng.random()
    acc = 0.0
    for idx, p in enumerate(probs):
        acc += p
        if u <= acc:
            return idx
    return len(probs) - 1


def residual_distribution(p: List[float], q: List[float]) -> List[float]:
    diff = [max(0.0, pi - qi) for pi, qi in zip(p, q)]
    return normalize(diff)


def speculative_step(
    p: List[float],
    q: List[float],
    gamma: int,
    rng: random.Random,
) -> Tuple[List[int], int]:
    """Run one speculative verification block of length gamma; returns (emitted_tokens, accepted_count)."""
    drafted = [sample_categorical(q, rng) for _ in range(gamma)]
    emitted: List[int] = []
    accepted = 0
    for tok in drafted:
        accept_prob = min(1.0, p[tok] / max(q[tok], 1e-12))
        if rng.random() < accept_prob:
            emitted.append(tok)
            accepted += 1
        else:
            corr = residual_distribution(p, q)
            emitted.append(sample_categorical(corr, rng))
            return emitted, accepted
    # All gamma tokens accepted: sample bonus token from target distribution
    emitted.append(sample_categorical(p, rng))
    return emitted, accepted


def theoretical_acceptance(p: List[float], q: List[float]) -> float:
    return sum(min(pi, qi) for pi, qi in zip(p, q))


def make_distributions(alignment: float, vocab: int = 16) -> Tuple[List[float], List[float]]:
    a = max(0.05, min(0.999, float(alignment)))
    p = normalize([0.45 ** i for i in range(vocab)])
    uniform = [1.0 / vocab] * vocab
    q = normalize([a * pi + (1.0 - a) * ui for pi, ui in zip(p, uniform)])
    return p, q
''',
        "test_algorithm_py": '''"""Unit tests proving speculative decoding preserves target distribution p(x) identically."""
import random
import unittest

from algorithm import make_distributions, speculative_step, theoretical_acceptance


class TestSpeculativeDecoding(unittest.TestCase):
    def test_distribution_equivalence_single_step(self) -> None:
        p, q = make_distributions(alignment=0.65, vocab=8)
        rng = random.Random(42)
        counts = [0] * len(p)
        n = 6000
        for _ in range(n):
            emitted, _ = speculative_step(p, q, gamma=1, rng=rng)
            counts[emitted[0]] += 1
        empirical = [c / n for c in counts]
        tvd = 0.5 * sum(abs(a - b) for a, b in zip(empirical, p))
        self.assertLess(tvd, 0.03)

    def test_identical_draft_accepts_all_gamma(self) -> None:
        p, _ = make_distributions(alignment=0.9, vocab=8)
        rng = random.Random(7)
        emitted, accepted = speculative_step(p, p, gamma=4, rng=rng)
        self.assertEqual(accepted, 4)
        self.assertEqual(len(emitted), 5)

    def test_theoretical_acceptance_bounds(self) -> None:
        p, q = make_distributions(alignment=0.8, vocab=12)
        alpha = theoretical_acceptance(p, q)
        self.assertGreater(alpha, 0.75)
        self.assertLessEqual(alpha, 1.0)


if __name__ == "__main__":
    unittest.main()
''',
        "benchmark_py": '''"""Parameterized Speculative Decoding lookahead sweep benchmark."""
from __future__ import annotations

import argparse
import json
import os
import random

from algorithm import make_distributions, speculative_step, theoretical_acceptance


def load_params() -> dict:
    parser = argparse.ArgumentParser()
    parser.add_argument("--params", default=None)
    args, _ = parser.parse_known_args()
    raw = args.params or os.getenv("PARAMS_JSON") or "{}"
    return json.loads(raw)


def main() -> None:
    p_in = load_params()
    gamma_sel = max(1, int(p_in.get("gamma", 5)))
    alignment = float(p_in.get("alignment", 0.82))
    c = float(p_in.get("cost_ratio", 0.05))
    trials = max(100, int(p_in.get("trials", 800)))

    p, q = make_distributions(alignment=alignment, vocab=16)
    alpha = theoretical_acceptance(p, q)

    gammas = sorted(set([1, 2, 3, 5, 7, 10, gamma_sel]))
    emp_pts = []
    theory_pts = []
    sel_tokens_per_pass = 1.0
    sel_speedup = 1.0

    for g in gammas:
        rng = random.Random(2026 + g)
        tot_tok = 0
        for _ in range(trials):
            emitted, _ = speculative_step(p, q, gamma=g, rng=rng)
            tot_tok += len(emitted)
        avg_tok = tot_tok / trials
        emp_speedup = avg_tok / (g * c + 1.0)
        theory_tok = (1.0 - (alpha ** (g + 1))) / max(1e-9, 1.0 - alpha)
        theory_speedup = theory_tok / (g * c + 1.0)
        emp_pts.append({"x": g, "y": round(emp_speedup, 3)})
        theory_pts.append({"x": g, "y": round(theory_speedup, 3)})
        if g == gamma_sel:
            sel_tokens_per_pass = avg_tok
            sel_speedup = emp_speedup
        print(f"gamma={g:>2d} | tok/pass={avg_tok:.2f} | emp_speedup={emp_speedup:.2f}x | theory={theory_speedup:.2f}x")

    metrics = {
        "net_speedup_x": round(sel_speedup, 3),
        "tokens_per_target_pass": round(sel_tokens_per_pass, 3),
        "acceptance_rate_alpha": round(alpha, 4),
        "draft_overhead_pct": round(gamma_sel * c * 100.0, 2),
    }
    payload = {
        "chart_title": f"Speculative Decoding Speedup vs Lookahead (alpha={alpha:.2f}, c={c})",
        "x_label": "Draft Lookahead (gamma)",
        "y_label": "Net Speedup (x)",
        "metrics": metrics,
        "series": [
            {"label": "Empirical Speedup", "points": emp_pts},
            {"label": "Closed-Form Theory", "points": theory_pts},
        ],
    }
    print("B3_BENCHMARK_JSON:" + json.dumps(payload))


if __name__ == "__main__":
    main()
''',
    },
    "2305.18290": {
        "paper": {
            "arxiv_id": "2305.18290",
            "versioned_id": "2305.18290v3",
            "title": "Direct Preference Optimization: Your Language Model is Secretly a Reward Model",
            "authors": [
                "Rafael Rafailov",
                "Archit Sharma",
                "Eric Mitchell",
                "Stefano Ermon",
                "Christopher D. Manning",
                "Chelsea Finn",
            ],
            "published": "2023-05-29",
            "updated": "2024-07-29",
            "categories": ["cs.LG", "cs.AI", "cs.CL"],
            "primary_category": "cs.LG",
            "abs_url": "https://arxiv.org/abs/2305.18290",
            "pdf_url": "https://arxiv.org/pdf/2305.18290",
            "summary": (
                "While large-scale unsupervised language models learn broad world knowledge and some "
                "reasoning skills, achieving precise control of their behavior is difficult. We derive "
                "a simple closed-form objective for optimizing language models directly from human "
                "preferences without fitting a separate reward model or running PPO."
            ),
        },
        "background": [
            {
                "title": "Reinforcement learning from human feedback",
                "description": "Aligning models using human preference comparisons",
                "extract": (
                    "RLHF aligns language models using pairwise preference labels via the Bradley-Terry "
                    "model. DPO eliminates the explicit reward model by expressing reward in terms of "
                    "the log-probability ratio between policy and reference model."
                ),
                "url": "https://en.wikipedia.org/wiki/Reinforcement_learning_from_human_feedback",
            }
        ],
        "summary_markdown": (
            "### Core contribution\n"
            "Rafailov et al. reparameterize KL-constrained RLHF into a closed-form binary "
            "cross-entropy loss over preference pairs without fitting a separate reward model.\n\n"
            "### Algorithmic mechanism\n"
            "The optimal policy induces an implicit reward r(x, y) = β · log(π_θ(y|x) / π_ref(y|x)) "
            "substituted directly into the Bradley-Terry preference model.\n\n"
            "### Benchmark setup\n"
            "Optimizes a tabular softmax policy under the DPO loss to measure reward margin growth "
            "and KL divergence from π_ref as penalty β varies."
        ),
        "equations": [
            {
                "name": "DPO loss",
                "formula": "L_DPO = -E[ log sigma( beta * (log(pi(y_w)/pi_ref(y_w)) - log(pi(y_l)/pi_ref(y_l))) ) ]",
                "description": "Directly increases relative log-likelihood of preferred response y_w over y_l.",
            },
            {
                "name": "Implicit reward",
                "formula": "r_hat(x, y) = beta * log(pi_theta(y|x) / pi_ref(y|x))",
                "description": "Closed-form reward recovered from policy-to-reference log-ratio.",
            },
        ],
        "param_schema": [
            {
                "name": "beta",
                "label": "KL penalty (β)",
                "type": "float",
                "min": 0.05,
                "max": 1.0,
                "step": 0.05,
                "default": 0.2,
                "description": "Controls strength of KL anchor to reference policy pi_ref.",
            },
            {
                "name": "lr",
                "label": "Learning rate",
                "type": "float",
                "min": 0.05,
                "max": 1.0,
                "step": 0.05,
                "default": 0.35,
                "description": "Policy logit update step size.",
            },
            {
                "name": "steps",
                "label": "DPO steps",
                "type": "int",
                "min": 10,
                "max": 100,
                "step": 10,
                "default": 50,
                "description": "Gradient optimization iterations on preference pairs.",
            },
        ],
        "default_params": {"beta": 0.2, "lr": 0.35, "steps": 50},
        "algorithm_py": '''"""Pure-Python Direct Preference Optimization (Rafailov et al., 2023)."""
from __future__ import annotations

import math
from typing import List, Tuple


def log_softmax(logits: List[float]) -> List[float]:
    m = max(logits)
    lse = m + math.log(sum(math.exp(x - m) for x in logits))
    return [x - lse for x in logits]


def sigmoid(z: float) -> float:
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    ez = math.exp(z)
    return ez / (1.0 + ez)


def dpo_loss_and_grads(
    theta: List[float],
    ref_logits: List[float],
    pairs: List[Tuple[int, int]],
    beta: float,
) -> Tuple[float, List[float], float, float]:
    log_pi = log_softmax(theta)
    log_ref = log_softmax(ref_logits)
    probs = [math.exp(lp) for lp in log_pi]

    grads = [0.0] * len(theta)
    total_loss = 0.0
    total_margin = 0.0
    correct = 0
    n = max(1, len(pairs))

    for y_w, y_l in pairs:
        r_w = beta * (log_pi[y_w] - log_ref[y_w])
        r_l = beta * (log_pi[y_l] - log_ref[y_l])
        margin = r_w - r_l
        total_margin += margin
        if margin > 0:
            correct += 1
        # Stable -log(sigmoid(margin)) = log(1 + exp(-margin))
        loss = math.log1p(math.exp(-margin)) if margin >= 0 else -margin + math.log1p(math.exp(margin))
        total_loss += loss
        weight = -beta * (1.0 - sigmoid(margin)) / n
        # d(log_pi[y_w] - log_pi[y_l]) / d(theta_k) = (1[k==y_w] - p_k) - (1[k==y_l] - p_k) = 1[k==y_w] - 1[k==y_l]
        grads[y_w] += weight
        grads[y_l] -= weight

    kl = sum(p * (lp - lr) for p, lp, lr in zip(probs, log_pi, log_ref))
    return total_loss / n, grads, total_margin / n, kl
''',
        "test_algorithm_py": '''"""Unit tests verifying DPO objective monotonicity and implicit reward margin growth."""
import unittest

from algorithm import dpo_loss_and_grads


class TestDPO(unittest.TestCase):
    def test_dpo_reduces_loss_and_increases_margin(self) -> None:
        ref = [0.1, 0.2, 0.0, -0.1, 0.15, -0.05]
        theta = list(ref)
        pairs = [(0, 3), (1, 5), (0, 2), (4, 3)]
        l0, _, m0, _ = dpo_loss_and_grads(theta, ref, pairs, beta=0.25)
        for _ in range(30):
            _, grads, _, _ = dpo_loss_and_grads(theta, ref, pairs, beta=0.25)
            theta = [t - 0.4 * g for t, g in zip(theta, grads)]
        l1, _, m1, kl = dpo_loss_and_grads(theta, ref, pairs, beta=0.25)
        self.assertLess(l1, l0)
        self.assertGreater(m1, m0)
        self.assertGreaterEqual(kl, 0.0)


if __name__ == "__main__":
    unittest.main()
''',
        "benchmark_py": '''"""Parameterized DPO optimization curve benchmark."""
from __future__ import annotations

import argparse
import json
import os

from algorithm import dpo_loss_and_grads


def load_params() -> dict:
    parser = argparse.ArgumentParser()
    parser.add_argument("--params", default=None)
    args, _ = parser.parse_known_args()
    raw = args.params or os.getenv("PARAMS_JSON") or "{}"
    return json.loads(raw)


def main() -> None:
    p = load_params()
    beta = max(0.01, float(p.get("beta", 0.2)))
    lr = max(0.01, float(p.get("lr", 0.35)))
    steps = max(5, int(p.get("steps", 50)))

    ref = [0.0, 0.2, -0.1, 0.3, -0.2, 0.1, 0.05, -0.15]
    theta = list(ref)
    pairs = [(0, 3), (1, 2), (5, 4), (6, 7), (0, 4), (1, 7)]

    margin_pts = []
    kl_pts = []
    stride = max(1, steps // 10)
    final_loss, final_margin, final_kl = 0.0, 0.0, 0.0

    for s in range(1, steps + 1):
        loss, grads, margin, kl = dpo_loss_and_grads(theta, ref, pairs, beta=beta)
        theta = [t - lr * g for t, g in zip(theta, grads)]
        final_loss, final_margin, final_kl = loss, margin, kl
        if s == 1 or s % stride == 0 or s == steps:
            margin_pts.append({"x": s, "y": round(margin, 4)})
            kl_pts.append({"x": s, "y": round(kl, 4)})
            print(f"step={s:>3d} | dpo_loss={loss:.4f} | reward_margin={margin:.4f} | kl={kl:.4f}")

    metrics = {
        "final_dpo_loss": round(final_loss, 4),
        "reward_margin": round(final_margin, 4),
        "kl_divergence": round(final_kl, 4),
        "margin_per_kl": round(final_margin / max(1e-4, final_kl), 3),
    }
    payload = {
        "chart_title": f"DPO Reward Margin & KL Divergence (beta={beta}, lr={lr})",
        "x_label": "Optimization Step",
        "y_label": "Value (nats)",
        "metrics": metrics,
        "series": [
            {"label": "Implicit Reward Margin", "points": margin_pts},
            {"label": "KL(pi || pi_ref)", "points": kl_pts},
        ],
    }
    print("B3_BENCHMARK_JSON:" + json.dumps(payload))


if __name__ == "__main__":
    main()
''',
    },
}


def find_demo_fixture(query: str) -> dict[str, Any]:
    """Match an explicit DEMO_MODE query/arXiv ID to a built-in fixture."""
    q = (query or "").strip().lower()
    for arxiv_id, bundle in DEMO_PAPERS.items():
        if arxiv_id in q:
            return bundle
        title = bundle["paper"]["title"].lower()
        if any(tok in q for tok in title.split() if len(tok) >= 4):
            return bundle
    if "lora" in q or "low-rank" in q or "2305.14314" in q:
        return DEMO_PAPERS["2106.09685"]
    if "speculative" in q or "draft" in q:
        return DEMO_PAPERS["2211.17192"]
    if "dpo" in q or "preference" in q:
        return DEMO_PAPERS["2305.18290"]
    return DEMO_PAPERS["1706.03762"]


def search_demo_papers(query: str, max_results: int = 8) -> list[dict[str, Any]]:
    q = (query or "").strip().lower()
    scored: list[tuple[int, dict[str, Any]]] = []
    for bundle in DEMO_PAPERS.values():
        p = bundle["paper"]
        hay = f"{p['arxiv_id']} {p['title']} {p['summary']} {' '.join(p['categories'])}".lower()
        score = 0
        if q in hay:
            score += 5
        for tok in q.split():
            if tok and tok in hay:
                score += 1
        scored.append((score, p))
    scored.sort(key=lambda item: item[0], reverse=True)
    matched = [p for s, p in scored if s > 0] or [p for _, p in scored]
    return matched[:max_results]
