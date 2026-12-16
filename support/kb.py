"""Tiny knowledge base with lexical (TF-IDF) retrieval.

Honest scope: this is deliberately dependency-free and deterministic so it runs offline and
in CI. In production you would swap `search` for embeddings or a managed service
(e.g. Amazon Bedrock Knowledge Bases) behind the same interface. What matters here is the
RETRIEVAL CONTRACT: return sources with ids, return NOTHING when nothing is relevant, and let
the agent cite or say "I don't know".
"""

from __future__ import annotations

import math
import re
from collections import Counter
from pathlib import Path

KB_DIR = Path(__file__).parent / "kb"
STOP = set("a an and are as at be by can do does for from how i if in is it long me my of on or the to we what when with you your will take takes".split())
MIN_SCORE = 1.2


def _terms(text: str) -> list[str]:
    out = []
    for w in re.findall(r"[a-z0-9]+", text.lower()):
        if w in STOP:
            continue
        out.append(w[:-1] if len(w) > 3 and w.endswith("s") else w)
    return out


class KnowledgeBase:
    def __init__(self, directory: Path = KB_DIR) -> None:
        self.chunks: list[dict[str, str]] = []
        for f in sorted(directory.glob("*.md")):
            for line in f.read_text().splitlines():
                if line.strip():
                    self.chunks.append({"source": f.stem, "text": line.strip()})
        self._tf = [Counter(_terms(c["text"] + " " + c["source"])) for c in self.chunks]
        df = Counter(t for tf in self._tf for t in tf)
        n = len(self.chunks)
        self._idf = {t: math.log(1 + n / d) for t, d in df.items()}

    def search(self, query: str, k: int = 3) -> list[dict[str, object]]:
        q = set(_terms(query))
        scored = []
        for chunk, tf in zip(self.chunks, self._tf):
            score = sum(self._idf[t] for t in q if t in tf)
            if score >= MIN_SCORE:
                coverage = sum(t in tf for t in q) / len(q)  # share of the question's words found here
                scored.append({"source": chunk["source"], "text": chunk["text"],
                               "score": round(score, 2), "coverage": round(coverage, 2)})
        return sorted(scored, key=lambda c: -c["score"])[:k]
