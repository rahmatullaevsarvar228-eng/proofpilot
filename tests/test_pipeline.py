from proofpilot import pipeline
from proofpilot.llm import parse_json
from proofpilot.qc import guard_verdicts, lint_question, split_responses
from proofpilot.report import decision_memo
from tests.fakes import FakeLLM, fake_searcher


def test_full_run_with_guards():
    llm = FakeLLM()
    hyps = pipeline.generate_hypotheses(llm, "IshDay idea", "en")
    assert len(hyps) == 3 and all(h["approved"] for h in hyps)

    res = pipeline.desk_research(llm, hyps, "en", searcher=fake_searcher)
    ids = {s["id"] for s in res["sources"]}
    assert len(res["sources"]) == 12  # 6 queries x 2 results, de-duplicated
    # invented source ids S99 and S42 must be removed by code
    assert res["removed_citations"] == 2
    for c in res["claims"]:
        assert set(c["source_ids"]) <= ids
    fake = [c for c in res["claims"] if c["hypothesis_id"] == "H3"][0]
    assert fake["strength"] == "unsupported"

    # founder distrusts S1 -> the claim relying only on S1 becomes unsupported
    res["sources"][0]["trusted"] = False
    res = pipeline.recheck_claims(res)
    assert [c for c in res["claims"] if c["hypothesis_id"] == "H1"][0]["strength"] == "unsupported"

    kit = pipeline.build_interview_kit(llm, hyps, res, "en")
    leading = kit["interview"][1]
    assert "leading" in leading["issues"]
    assert "no_dont_know" in kit["screener"][0]["issues"]
    assert kit["survey"][0]["issues"] == []

    v = pipeline.verdict(llm, hyps, res, "Person one says yes\n---\nPerson two says yes too", "en")
    assert v["n_responses"] == 2
    assert all(x["status"] == "insufficient" for x in v["verdicts"])  # < 5 responses
    assert v["recommendation"] == "more_research"
    assert llm.usage.calls == 4

    memo = decision_memo(dict(idea="IshDay", hypotheses=hyps, research=res, verdict=v,
                              decision={"choice": "Dig deeper", "why": "only 2 interviews"},
                              audit=[{"time": "t", "who": "founder", "event": "x"}],
                              timer={"1 hypotheses": 120}, usage=llm.usage))
    assert "Founder decision" in memo and "Audit trail" in memo and "Total: 2.0 min" in memo


def test_enough_responses_keep_status():
    out = guard_verdicts([{"status": "supported"}], 6)
    assert out[0]["status"] == "supported"


def test_lint_multilingual():
    assert "leading" in lint_question({"text": "Согласитесь, это удобно?", "type": "open"})
    assert "negation" in lint_question({"text": "Почему вы не пользуетесь приложением?", "type": "open"})
    assert "hypothetical" in lint_question({"text": "Would you pay for this app?", "type": "open"})
    assert lint_question({"text": "Oxirgi oyda nechta smena topdingiz?", "type": "open"}) == []


def test_split_and_parse():
    assert len(split_responses("aaaaaaaaaaaa\n\nbbbbbbbbbbbbb\n\ncccccccccccc")) == 3
    assert parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json('Sure! {"a": [1,2]} done') == {"a": [1, 2]}


def test_relevance_filter():
    from proofpilot.search import relevant
    q = "Tashkent students part-time jobs survey"
    assert relevant(q, "Part-time jobs for students in Tashkent", "")
    assert not relevant(q, "Discount Auto Parts Online", "Buy car parts")
    assert not relevant(q, "Student definition", "a person who is studying")
    assert relevant(q, "Youth employment in Uzbekistan", "students in Tashkent")
