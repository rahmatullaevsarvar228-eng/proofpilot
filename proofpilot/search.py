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


# tried one by one per query until one returns relevant results
BACKEND_ORDER = ["bing", "yahoo", "brave", "mojeek", "duckduckgo", "google", "yandex"]

STOP = {"the", "and", "for", "with", "from", "that", "this", "are", "how", "what", "who", "why",
        "in", "of", "to", "on", "a", "an", "by", "or", "vs", "per", "use", "using", "data"}


def _terms(text: str) -> set[str]:
    import re
    return {w for w in re.findall(r"[\w']+", text.lower()) if len(w) > 3 and w not in STOP}


def relevant(query: str, title: str, snippet: str) -> bool:
    """Code-side relevance check: at least 2 meaningful query words (or all, if the
    query is shorter) must appear in the title or snippet. Drops results that match
    a single generic word (e.g. 'part' from 'part-time' -> auto parts shops)."""
    q = _terms(query)
    if not q:
        return True
    hit = len(q & _terms(title + " " + snippet))
    return hit >= min(2, len(q))


def web_search(queries: list[str], per_query: int = 4, region: str = "us-en",
               searcher=None) -> list[Source]:
    """Run queries in parallel, de-duplicate by URL, number sources S1..Sn."""
    from concurrent.futures import ThreadPoolExecutor

    if searcher is None:
        from ddgs import DDGS

        def searcher(q, n):
            last_err = None
            for backend in BACKEND_ORDER:
                try:
                    res = DDGS(timeout=6).text(q, region=region, max_results=n * 2, backend=backend) or []
                except Exception as e:
                    last_err = e
                    print(f"[proofpilot] backend {backend}: error {type(e).__name__}", flush=True)
                    continue
                good = [r for r in res if relevant(q, r.get("title") or "", r.get("body") or "")]
                print(f"[proofpilot] backend {backend}: {len(res)} results, {len(good)} relevant", flush=True)
                if good:
                    return good
            if last_err:
                print(f"[proofpilot] search: no relevant results for {q!r} (last error: {str(last_err)[:120]})", flush=True)
            return []

    def safe(q):
        try:
            return searcher(q, per_query) or []
        except Exception as e:  # a failed query must not kill the run
            print(f"[proofpilot] search failed for {q!r}: {e}", flush=True)
            return []

    with ThreadPoolExecutor(max_workers=3) as pool:
        all_results = list(pool.map(safe, queries))

    seen, out = set(), []
    for q, results in zip(queries, all_results):
        for r in results:
            url = (r.get("href") or r.get("url") or "").strip()
            if not url.startswith("http") or url in seen or "wikipedia.org" in url:
                continue
            if not relevant(q, r.get("title") or "", r.get("body") or ""):
                continue
            seen.add(url)
            out.append(Source(id=f"S{len(out) + 1}", title=(r.get("title") or url)[:160],
                              url=url, snippet=(r.get("body") or "")[:400], query=q))
    return out
