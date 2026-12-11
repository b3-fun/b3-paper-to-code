from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from typing import Any

ATOM_NS = {"atom": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}

# Matches modern (YYMM.NNNNN[vN]) and legacy (cat/NNNNNNN[vN]) arXiv IDs
_ARXIV_ID_RE = re.compile(
    r"(?:arxiv\.org/(?:abs|pdf|html)/|arxiv:\s*)?"
    r"(?P<id>(?:[0-9]{4}\.[0-9]{4,5}|[a-z-]+(?:\.[A-Z]{2})?/[0-9]{7})(?:v[0-9]{1,3})?)"
    r"(?:\.pdf)?\b",
    re.IGNORECASE,
)

CLASSIC_PAPERS: list[dict[str, str]] = [
    {
        "arxiv_id": "1706.03762",
        "short_title": "Attention Is All You Need",
        "tag": "Transformers",
        "year": "2017",
    },
    {
        "arxiv_id": "2106.09685",
        "short_title": "LoRA: Low-Rank Adaptation",
        "tag": "Fine-tuning",
        "year": "2021",
    },
    {
        "arxiv_id": "2211.17192",
        "short_title": "Speculative Decoding",
        "tag": "Inference",
        "year": "2022",
    },
    {
        "arxiv_id": "2305.18290",
        "short_title": "Direct Preference Optimization",
        "tag": "Alignment",
        "year": "2023",
    },
    {
        "arxiv_id": "2305.14314",
        "short_title": "QLoRA: Quantized LLMs",
        "tag": "Quantization",
        "year": "2023",
    },
    {
        "arxiv_id": "2205.14135",
        "short_title": "FlashAttention",
        "tag": "Systems",
        "year": "2022",
    },
]

_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "based",
        "by",
        "can",
        "data",
        "deep",
        "for",
        "from",
        "in",
        "into",
        "is",
        "it",
        "its",
        "large",
        "learning",
        "method",
        "methods",
        "model",
        "models",
        "more",
        "network",
        "networks",
        "neural",
        "new",
        "of",
        "on",
        "or",
        "our",
        "paper",
        "performance",
        "propose",
        "proposed",
        "results",
        "show",
        "state",
        "study",
        "such",
        "task",
        "tasks",
        "than",
        "that",
        "the",
        "their",
        "these",
        "this",
        "to",
        "training",
        "using",
        "via",
        "we",
        "which",
        "with",
        "without",
    }
)


def _clean_ws(text: str | None) -> str:
    if not text:
        return ""
    return re.sub(r"\s+", " ", text).strip()


def extract_arxiv_id(raw: str) -> str | None:
    """Extract a canonical arXiv ID from a bare ID, arXiv: prefix, or arxiv.org URL."""
    text = (raw or "").strip()
    if not text:
        return None
    # If the user entered a bare ID or URL (few tokens), extract directly
    match = _ARXIV_ID_RE.search(text)
    if not match:
        return None
    candidate = match.group("id")
    # Only treat as an explicit ID lookup if the string is mostly the ID/URL
    stripped = _ARXIV_ID_RE.sub("", text).strip(" \t\n\r/:#?=&")
    if len(stripped) <= 12 or "arxiv.org" in text.lower() or text.lower().startswith("arxiv:"):
        return candidate
    return None


def strip_version(arxiv_id: str) -> str:
    return re.sub(r"v\d+$", "", arxiv_id.strip())


def parse_arxiv_atom(payload: Any) -> list[dict[str, Any]]:
    """Parse Atom 1.0 XML from io.b3os/arxiv/{search,get-papers} into clean paper dicts."""
    if isinstance(payload, dict):
        if isinstance(payload.get("papers"), list):
            return [p for p in payload["papers"] if isinstance(p, dict)]
        atom_xml = payload.get("atom") or payload.get("xml") or ""
    elif isinstance(payload, str):
        atom_xml = payload
    else:
        return []

    atom_xml = atom_xml.strip()
    if not atom_xml:
        return []

    try:
        root = ET.fromstring(atom_xml)
    except ET.ParseError:
        return []

    entries = root.findall("atom:entry", ATOM_NS)
    if not entries:
        entries = root.findall("entry")

    papers: list[dict[str, Any]] = []
    for entry in entries:
        entry_id = _clean_ws(entry.findtext("atom:id", default="", namespaces=ATOM_NS) or entry.findtext("id", ""))
        title = _clean_ws(entry.findtext("atom:title", default="", namespaces=ATOM_NS) or entry.findtext("title", ""))
        summary = _clean_ws(
            entry.findtext("atom:summary", default="", namespaces=ATOM_NS) or entry.findtext("summary", "")
        )
        published = _clean_ws(
            entry.findtext("atom:published", default="", namespaces=ATOM_NS) or entry.findtext("published", "")
        )
        updated = _clean_ws(
            entry.findtext("atom:updated", default="", namespaces=ATOM_NS) or entry.findtext("updated", "")
        )

        # Skip error entries returned by arXiv API when an ID is invalid
        if not title or title.lower() == "error":
            continue

        authors: list[str] = []
        for author_el in entry.findall("atom:author", ATOM_NS) or entry.findall("author"):
            name = _clean_ws(
                author_el.findtext("atom:name", default="", namespaces=ATOM_NS) or author_el.findtext("name", "")
            )
            if name:
                authors.append(name)

        categories: list[str] = []
        for cat_el in entry.findall("atom:category", ATOM_NS) or entry.findall("category"):
            term = (cat_el.attrib.get("term") or "").strip()
            if term and term not in categories:
                categories.append(term)

        primary_el = entry.find("arxiv:primary_category", ATOM_NS)
        primary_category = (
            (primary_el.attrib.get("term") or "").strip()
            if primary_el is not None
            else (categories[0] if categories else "")
        )

        abs_url = ""
        pdf_url = ""
        for link_el in entry.findall("atom:link", ATOM_NS) or entry.findall("link"):
            href = (link_el.attrib.get("href") or "").strip()
            rel = (link_el.attrib.get("rel") or "").strip()
            link_title = (link_el.attrib.get("title") or "").strip().lower()
            if not href:
                continue
            if link_title == "pdf" or "/pdf/" in href:
                pdf_url = href
            elif rel == "alternate" or "/abs/" in href:
                abs_url = href

        raw_id = extract_arxiv_id(entry_id) or extract_arxiv_id(abs_url) or entry_id.rsplit("/", 1)[-1]
        canonical_id = strip_version(raw_id) if raw_id else ""
        if canonical_id and not abs_url:
            abs_url = f"https://arxiv.org/abs/{canonical_id}"
        if canonical_id and not pdf_url:
            pdf_url = f"https://arxiv.org/pdf/{canonical_id}"

        papers.append(
            {
                "arxiv_id": canonical_id,
                "versioned_id": raw_id,
                "title": title,
                "authors": authors,
                "published": published[:10] if len(published) >= 10 else published,
                "updated": updated[:10] if len(updated) >= 10 else updated,
                "summary": summary,
                "categories": categories,
                "primary_category": primary_category,
                "abs_url": abs_url,
                "pdf_url": pdf_url,
            }
        )

    return papers


def extract_concept_terms(title: str, abstract: str, limit: int = 3) -> list[str]:
    """Derive 2-3 high-signal concept phrases for Wikipedia background lookup."""
    text = f"{title}. {abstract}".lower()
    known_concepts: list[tuple[str, str]] = [
        ("attention", "Attention (machine learning)"),
        ("transformer", "Transformer (deep learning)"),
        ("low-rank", "Low-rank approximation"),
        ("lora", "Fine-tuning (deep learning)"),
        ("quantization", "Quantization (signal processing)"),
        ("speculative", "Rejection sampling"),
        ("rejection sampling", "Rejection sampling"),
        ("preference optimization", "Reinforcement learning from human feedback"),
        ("bradley-terry", "Bradley–Terry model"),
        ("kl divergence", "Kullback–Leibler divergence"),
        ("softmax", "Softmax function"),
        ("diffusion", "Diffusion model"),
        ("flashattention", "Memory hierarchy"),
        ("reinforcement learning", "Reinforcement learning"),
        ("bayesian", "Bayesian inference"),
        ("monte carlo", "Monte Carlo method"),
        ("gradient descent", "Gradient descent"),
        ("singular value", "Singular value decomposition"),
    ]
    terms: list[str] = []
    for needle, wiki_query in known_concepts:
        if needle in text and wiki_query not in terms:
            terms.append(wiki_query)
            if len(terms) >= limit:
                return terms

    # Fallback: extract distinctive title words/bigrams
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z0-9-]{2,}", title) if w.lower() not in _STOPWORDS]
    if len(words) >= 2:
        phrase = " ".join(words[:3])
        if phrase not in terms:
            terms.append(phrase)
    for w in words:
        if w not in terms and len(terms) < limit:
            terms.append(w)

    return terms[:limit]
