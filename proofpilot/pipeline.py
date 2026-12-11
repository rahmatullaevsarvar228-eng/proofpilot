"""The ProofPilot agent: four steps, each followed by a human checkpoint.

Step 1  hypotheses   -> founder approves / edits          (checkpoint 1)
Step 2  desk research -> founder marks trusted sources    (checkpoint 2)
Step 3  interview kit -> founder approves the questions   (checkpoint 3)
Step 4  verdict       -> founder decides go / pivot / dig (checkpoint 4)

The model proposes; code checks; the founder decides.
"""
from __future__ import annotations

import json

from .qc import BIAS_CHECKS, guard_evidence, guard_verdicts, lint_question, split_responses
from .search import web_search

LANG_NAME = {"en": "English", "ru": "Russian", "uz": "Uzbek (Latin script)"}

SYSTEM = (
    "You are a careful startup research assistant. You never invent facts, numbers "
    "or URLs. You write hypotheses that can be proven wrong. You answer ONLY with "
    "valid JSON matching the requested schema. Write all human-readable text in {lang}."
)


def _sys(lang):
    return SYSTEM.format(lang=LANG_NAME.get(lang, "English"))


# ---------- Step 1 ----------
def generate_hypotheses(llm, idea: str, lang: str = "en") -> list[dict]:
    user = f"""Startup idea from the founder:
\"\"\"{idea.strip()}\"\"\"

Write 3 to 5 riskiest assumptions as testable hypotheses. Cover: who the customer is,
the problem and how painful it is, current alternatives, willingness to pay, and how to reach customers.
For each give:
- id: "H1", "H2"...
- statement: one specific, falsifiable sentence (who, what, how much)
- type: customer | problem | alternatives | willingness_to_pay | channel
- disproved_if: concrete observation that would show the hypothesis is FALSE
- assumptions: hidden auxiliary assumptions it relies on (short)
- search_queries: 2 web search queries in English, 3-6 words: the FIRST about the industry/problem in general without any location (e.g. "gig economy platforms student workers"), the SECOND about the same topic in the country (e.g. "Uzbekistan youth employment informal work")
Return: {{"hypotheses": [ ... ]}}"""
    data = llm.json(_sys(lang), user, step="1_hypotheses")
    hyps = data.get("hypotheses", data if isinstance(data, list) else [])
    for i, h in enumerate(hyps, 1):
        h.setdefault("id", f"H{i}")
        h["approved"] = True
    return hyps


# ---------- Step 2 ----------
def desk_research(llm, hypotheses: list[dict], lang: str = "en", searcher=None,
                  per_query: int = 4) -> dict:
    hyps = [h for h in hypotheses if h.get("approved", True)]
    queries = [q for h in hyps for q in h.get("search_queries", [])][:12]
    sources = [s.to_dict() for s in web_search(queries, per_query=per_query, searcher=searcher)]
    if not sources:
        return {"sources": [], "claims": [], "removed_citations": 0,
                "note": "No search results. Check internet access or rephrase queries."}
    src_txt = "\n".join(f"[{s['id']}] {s['title']} - {s['snippet']}" for s in sources)
    print("[proofpilot] sources: " + " | ".join(s["title"][:50] for s in sources[:12]), flush=True)
    hyp_txt = "\n".join(f"{h['id']}: {h['statement']}" for h in hyps)
    user = f"""Hypotheses:
{hyp_txt}

Search results (the ONLY evidence you may use):
{src_txt}

Go through the search results one by one. For each result that says something useful
for any hypothesis - directly, or as context (the industry in general, similar markets,
the country's economy, youth, labour market, internet or payments) - extract one claim.
Skip results with nothing useful. Aim for 4-10 claims in total.
Each claim:
- hypothesis_id: the hypothesis it informs most
- claim: one sentence, paraphrased, no numbers that are not in the snippet
- direction: for | against | neutral
- source_ids: list of ids like ["S3"] taken ONLY from the list above
- strength: strong (official statistics, research, many sources agree) | weak (indirect context, general page, single opinion, old)
Return: {{"claims": [ ... ]}}"""
    data = llm.json(_sys(lang), user, step="2_research")
    print("[proofpilot] raw claims: " + json.dumps(data, ensure_ascii=False)[:600], flush=True)
    raw = [c for c in data.get("claims", []) if c.get("source_ids")]  # "no evidence" lines come from code
    claims, removed = guard_evidence(raw, sources)
    covered = {c.get("hypothesis_id") for c in claims if c.get("source_ids")}
    for h in hyps:  # code, not the model, states where evidence is missing
        if h["id"] not in covered:
            claims.append({"hypothesis_id": h["id"], "claim": "No public evidence found - test it with customers",
                           "direction": "neutral", "source_ids": [], "strength": "unsupported"})
    cited = {i for c in claims for i in c.get("source_ids", [])}
    for s in sources:
        s["cited"] = s["id"] in cited
    return {"sources": sources, "claims": claims, "removed_citations": removed,
            "ignored_sources": sum(not s["cited"] for s in sources)}


def recheck_claims(research: dict) -> dict:
    """Re-apply the citation guard after the founder distrusts sources."""
    claims, removed = guard_evidence(research.get("claims", []), research.get("sources", []))
    return dict(research, claims=claims, removed_after_review=removed)


# ---------- Step 3 ----------
def build_interview_kit(llm, hypotheses: list[dict], research: dict, lang: str = "en") -> dict:
    hyps = [h for h in hypotheses if h.get("approved", True)]
    hyp_txt = "\n".join(f"{h['id']}: {h['statement']} | disproved if: {h.get('disproved_if','')}"
                        for h in hyps)
    user = f"""Hypotheses to test with real potential customers:
{hyp_txt}

Design a short customer-discovery kit:
1. screener: 2 questions that check the person belongs to the target group.
2. interview: 6-8 open questions about PAST behaviour and real experience
   (not "would you buy"), each linked to a hypothesis.
3. survey: 4-6 closed questions for a quick online form, each with options
   that include a "Don't know" option.
Rules: one idea per question, neutral wording, no negations, no jargon,
max 25 words, concrete time frame (e.g. "in the last month").
Each question: {{"id": "Q1", "hypothesis_id": "H1", "text": "...", "type": "open|closed|scale", "options": []}}
Return: {{"screener": [...], "interview": [...], "survey": [...]}}"""
    kit = llm.json(_sys(lang), user, step="3_interview_kit")
    return lint_kit(kit)


def lint_kit(kit: dict) -> dict:
    for part in ("screener", "interview", "survey"):
        for q in kit.get(part, []):
            q["issues"] = lint_question(q)
    return kit


# ---------- Step 4 ----------
def verdict(llm, hypotheses: list[dict], research: dict, responses_raw: str,
            lang: str = "en") -> dict:
    hyps = [h for h in hypotheses if h.get("approved", True)]
    responses = split_responses(responses_raw)
    n = len(responses)
    trusted = [c for c in research.get("claims", []) if c.get("strength") != "unsupported"]
    hyp_txt = "\n".join(f"{h['id']}: {h['statement']} | disproved if: {h.get('disproved_if','')}"
                        for h in hyps)
    resp_txt = "\n\n".join(f"[R{i}] {r[:1500]}" for i, r in enumerate(responses, 1))
    user = f"""Hypotheses:
{hyp_txt}

Desk research claims (already checked): {json.dumps(trusted, ensure_ascii=False)[:6000]}

Customer responses ({n} people):
{resp_txt or "(none)"}

For each hypothesis decide:
- hypothesis_id
- status: supported | refuted | insufficient
- reasoning: 2-3 sentences; cite responses as R1, R2 and claims by their source ids
- evidence_for: list of R/S ids
- evidence_against: list of R/S ids
- confidence: low | medium | high
- next_test: the cheapest next experiment to reduce uncertainty
Be strict: "supported" needs several independent responses AND no strong counter-evidence.
Also give "overall": one paragraph summary and "recommendation": go | pivot | more_research,
plus "red_flags": list of possible biases in this evidence.
Return: {{"verdicts": [...], "overall": "...", "recommendation": "...", "red_flags": [...]}}"""
    data = llm.json(_sys(lang), user, step="4_verdict")
    data["verdicts"] = guard_verdicts(data.get("verdicts", []), n)
    data["n_responses"] = n
    data["bias_checklist"] = BIAS_CHECKS.get(lang, BIAS_CHECKS["en"])
    if n < 5 and data.get("recommendation") == "go":
        data["recommendation"] = "more_research"
        data["guard_note"] = "Recommendation changed to more_research by code: fewer than 5 responses."
    return data
