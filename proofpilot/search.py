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


TEXT_BACKENDS = "duckduckgo, brave, google, bing, mojeek, yahoo"  # no encyclopedia-only backends


def web_search(queries: list[str], per_query: int = 4, region: str = "us-en",
               searcher=None) -> list[Source]:
    """Run queries in parallel, de-duplicate by URL, number sources S1..Sn."""
    from concurrent.futures import ThreadPoolExecutor

    if searcher is None:
        from ddgs import DDGS

        def searcher(q, n):
            return DDGS(timeout=8).text(q, region=region, max_results=n, backend=TEXT_BACKENDS)

    def safe(q):
        try:
            return searcher(q, per_query) or []
        except Exception as e:  # a failed query must not kill the run
            print(f"[proofpilot] search failed for {q!r}: {e}", flush=True)
            return []

    with ThreadPoolExecutor(max_workers=6) as pool:
        all_results = list(pool.map(safe, queries))

    seen, out = set(), []
    for q, results in zip(queries, all_results):
        for r in results:
            url = (r.get("href") or r.get("url") or "").strip()
            if not url.startswith("http") or url in seen or "wikipedia.org" in url:
                continue
            seen.add(url)
            out.append(Source(id=f"S{len(out) + 1}", title=(r.get("title") or url)[:160],
                              url=url, snippet=(r.get("body") or "")[:400], query=q))
    return out
