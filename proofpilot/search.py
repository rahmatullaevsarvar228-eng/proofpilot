"""Free web search (DuckDuckGo via the `ddgs` package, no API key).

Sources are created here, by code, never by the model. The model can only
refer to a source by its id (S1, S2...), so it cannot invent a URL.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict


@dataclass
class Source:
    id: str
    title: str
    url: str
    snippet: str
    query: str
    trusted: bool = True  # the founder can switch this off at checkpoint 2

    def to_dict(self):
        return asdict(self)


def web_search(queries: list[str], per_query: int = 4, region: str = "wt-wt",
               searcher=None) -> list[Source]:
    """Run each query, de-duplicate by URL, number sources S1..Sn."""
    if searcher is None:
        from ddgs import DDGS
        ddgs = DDGS()

        def searcher(q, n):
            return ddgs.text(q, region=region, max_results=n)

    seen, out = set(), []
    for q in queries:
        try:
            results = searcher(q, per_query) or []
        except Exception:  # a failed query must not kill the run
            results = []
        for r in results:
            url = (r.get("href") or r.get("url") or "").strip()
            if not url.startswith("http") or url in seen:
                continue
            seen.add(url)
            out.append(Source(id=f"S{len(out) + 1}", title=(r.get("title") or url)[:160],
                              url=url, snippet=(r.get("body") or "")[:400], query=q))
    return out
