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
    """Cheap code-side pre-filter: at least one meaningful query word must appear in the
    title or snippet. The model then cites only on-topic sources, and the UI shows
    only cited sources."""
    q = _terms(query)
    if not q:
        return True
    hit = len(q & _terms(title + " " + snippet))
    return hit >= 1


def web_search(queries: list[str], per_query: int = 4, region: str = "us-en",
               searcher=None) -> list[Source]:
    use_wiki = searcher is None  # tests pass a fake searcher and stay offline
    """Run queries in parallel, de-duplicate by URL, number sources S1..Sn."""
    from concurrent.futures import ThreadPoolExecutor

    if searcher is None:
        import os
        import requests
        from ddgs import DDGS

        def tavily(q, n):
            """Tavily search API: built for AI agents. Works keyless (free, rate-limited)
            or with a free key (TAVILY_API_KEY, 1,000 credits/month, no card)."""
            headers = {"Content-Type": "application/json"}
            key = os.getenv("TAVILY_API_KEY")
            if key:
                headers["Authorization"] = f"Bearer {key}"
            else:
                headers["X-Tavily-Access-Mode"] = "keyless"
            r = requests.post("https://api.tavily.com/search", headers=headers, timeout=20,
                              json={"query": q, "max_results": n, "search_depth": "basic"})
            r.raise_for_status()
            return [{"title": x.get("title"), "href": x.get("url"), "body": x.get("content")}
                    for x in r.json().get("results", [])]

        def searcher(q, n):
            try:
                res = tavily(q, n)
                print(f"[proofpilot] tavily: {len(res)} results for {q!r}", flush=True)
                if res:
                    return res
            except Exception as e:
                print(f"[proofpilot] tavily failed: {str(e)[:150]}", flush=True)
            last_err = None
            for backend in BACKEND_ORDER:
                try:
                    res = DDGS(timeout=5).text(q, region=region, max_results=n * 2, backend=backend) or []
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

    def wiki(q, n=2):
        """Wikipedia search API: free, no key, reliable from cloud hosts."""
        import re
        import requests
        try:
            r = requests.get("https://en.wikipedia.org/w/api.php", timeout=8,
                             headers={"User-Agent": "ProofPilot/1.0 (hackathon demo)"},
                             params={"action": "query", "list": "search", "srsearch": q,
                                     "srlimit": n, "format": "json"})
            hits = r.json().get("query", {}).get("search", [])
            return [{"title": h["title"] + " - Wikipedia",
                     "href": "https://en.wikipedia.org/wiki/" + h["title"].replace(" ", "_"),
                     "body": re.sub(r"<[^>]+>", "", h.get("snippet", ""))} for h in hits]
        except Exception as e:
            print(f"[proofpilot] wikipedia failed for {q!r}: {e}", flush=True)
            return []

    def safe(q):
        try:
            web = searcher(q, per_query) or []
            return web + (wiki(q) if use_wiki else [])
        except Exception as e:  # a failed query must not kill the run
            print(f"[proofpilot] search failed for {q!r}: {e}", flush=True)
            return []

    with ThreadPoolExecutor(max_workers=3) as pool:
        all_results = list(pool.map(safe, queries))

    seen, out = set(), []
    for q, results in zip(queries, all_results):
        for r in results:
            url = (r.get("href") or r.get("url") or "").strip()
            if not url.startswith("http") or url in seen:
                continue
            seen.add(url)
            out.append(Source(id=f"S{len(out) + 1}", title=(r.get("title") or url)[:160],
                              url=url, snippet=(r.get("body") or "")[:400], query=q))
    return out
