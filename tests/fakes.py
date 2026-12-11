"""Offline fakes used ONLY by tests and screenshots (never in the deployed app)."""
from proofpilot.llm import Usage


class FakeLLM:
    def __init__(self):
        self.usage = Usage()

    def json(self, system, user, step):
        self.usage.add("fake", "fake-model", step, len(user) // 4, 200, 0.01)
        if step == "1_hypotheses":
            return {"hypotheses": [
                {"id": "H1", "statement": "Students in Tashkent aged 18-25 look for one-day paid shifts at least twice a month.",
                 "type": "customer", "disproved_if": "Fewer than 3 of 10 students looked for a shift in the last month.",
                 "assumptions": "Students have free days during the semester",
                 "search_queries": ["Uzbekistan youth part-time employment statistics", "Tashkent students part-time jobs"]},
                {"id": "H2", "statement": "Cafe and event managers struggle to fill last-minute shifts within 24 hours.",
                 "type": "problem", "disproved_if": "Most managers fill shifts through their own Telegram groups in under 2 hours.",
                 "assumptions": "Demand for shift workers is irregular",
                 "search_queries": ["Tashkent HoReCa staff shortage", "event staffing Uzbekistan"]},
                {"id": "H3", "statement": "Employers will pay a 10% commission per filled shift.",
                 "type": "willingness_to_pay", "disproved_if": "Employers say Telegram channels are free and good enough.",
                 "assumptions": "The time saved is worth more than 10%",
                 "search_queries": ["staffing app commission Central Asia", "gig work platforms Uzbekistan"]},
            ]}
        if step == "2_research":
            return {"claims": [
                {"hypothesis_id": "H1", "claim": "Youth unemployment is a recognised issue in Uzbekistan.",
                 "direction": "for", "source_ids": ["S1"], "strength": "strong"},
                {"hypothesis_id": "H2", "claim": "Many employers hire through Telegram groups.",
                 "direction": "against", "source_ids": ["S2", "S99"], "strength": "weak"},
                {"hypothesis_id": "H3", "claim": "Invented claim with a fake source.",
                 "direction": "for", "source_ids": ["S42"], "strength": "strong"},
            ]}
        if step == "3_interview_kit":
            return {"screener": [{"id": "Q1", "hypothesis_id": "H1", "text": "How old are you?",
                                  "type": "closed", "options": ["18-21", "22-25", "Other"]}],
                    "interview": [{"id": "Q2", "hypothesis_id": "H1",
                                   "text": "Tell me about the last time you looked for a short paid job.", "type": "open"},
                                  {"id": "Q3", "hypothesis_id": "H3",
                                   "text": "Wouldn't you agree that a 10% fee is fair and cheap?", "type": "open"}],
                    "survey": [{"id": "Q4", "hypothesis_id": "H2",
                                "text": "In the last month, how many shifts did you fail to fill?",
                                "type": "closed", "options": ["0", "1-2", "3+", "Don't know"]}]}
        if step == "4_verdict":
            return {"verdicts": [
                {"hypothesis_id": "H1", "status": "supported", "reasoning": "R1 and R2 looked for shifts.",
                 "evidence_for": ["R1", "R2"], "evidence_against": [], "confidence": "medium",
                 "next_test": "Landing page with a sign-up form"},
                {"hypothesis_id": "H3", "status": "refuted", "reasoning": "R3 uses free Telegram groups.",
                 "evidence_for": [], "evidence_against": ["R3"], "confidence": "low",
                 "next_test": "Ask 5 employers to pre-pay"}],
                "overall": "Early signal for student demand.", "recommendation": "go",
                "red_flags": ["Respondents were friends of the founder"]}
        raise AssertionError(step)


def fake_searcher(q, n):
    base = abs(hash(q)) % 1000
    return [{"title": f"Result {base}-{i} for {q}", "href": f"https://example.org/{base}/{i}",
             "body": f"Snippet about {q}"} for i in range(2)]
