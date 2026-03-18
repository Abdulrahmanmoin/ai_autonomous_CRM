"""
Knowledge Base Search Module

Loads product documentation and searches for relevant sections
given a customer query. Uses simple text matching for the prototype.
"""

import os
import re
from dataclasses import dataclass
from pathlib import Path


@dataclass
class SearchResult:
    section_title: str
    content: str
    relevance_score: float


class KnowledgeBase:
    def __init__(self, docs_path: str | None = None):
        if docs_path is None:
            docs_path = os.path.join(
                os.path.dirname(__file__), "..", "..", "context", "product-docs.md"
            )
        self.docs_path = docs_path
        self.sections: list[dict[str, str]] = []
        self._load()

    def _load(self):
        """Load and parse product-docs.md into sections."""
        path = Path(self.docs_path)
        if not path.exists():
            raise FileNotFoundError(f"Product docs not found: {self.docs_path}")

        text = path.read_text(encoding="utf-8")
        raw_sections = re.split(r"\n## ", text)

        for raw in raw_sections:
            raw = raw.strip()
            if not raw:
                continue
            lines = raw.split("\n", 1)
            title = lines[0].strip("# ").strip()
            body = lines[1].strip() if len(lines) > 1 else ""
            if title and body:
                self.sections.append({"title": title, "content": body})

    def search(self, query: str, max_results: int = 5) -> list[SearchResult]:
        """Search product docs for sections relevant to the query."""
        if not query or not query.strip():
            return []

        query_lower = query.lower()
        keywords = set(re.findall(r"\b[a-z]{3,}\b", query_lower))

        scored: list[tuple[float, dict[str, str]]] = []
        for section in self.sections:
            section_text = (section["title"] + " " + section["content"]).lower()
            if not keywords:
                continue

            # Count keyword matches
            matches = sum(1 for kw in keywords if kw in section_text)
            # Bonus for exact phrase match
            phrase_bonus = 0.3 if query_lower in section_text else 0.0
            # Bonus for title match
            title_bonus = 0.2 if any(kw in section["title"].lower() for kw in keywords) else 0.0

            score = (matches / len(keywords)) + phrase_bonus + title_bonus
            if score > 0:
                scored.append((score, section))

        scored.sort(key=lambda x: x[0], reverse=True)

        results = []
        for score, section in scored[:max_results]:
            results.append(
                SearchResult(
                    section_title=section["title"],
                    content=section["content"],
                    relevance_score=round(min(score, 1.0), 2),
                )
            )
        return results

    def format_results_for_llm(self, results: list[SearchResult]) -> str:
        """Format search results as context string for the LLM."""
        if not results:
            return "No relevant documentation found."

        parts = []
        for r in results:
            parts.append(f"### {r.section_title}\n{r.content}")
        return "\n\n---\n\n".join(parts)
