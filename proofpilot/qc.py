"""Deterministic quality checks. These run in code, not in the model,
so they behave the same on every run (reliability) and cannot be talked
out of their verdict by the model.

Rules for questions follow standard survey-design practice
(I. Devyatko, "Methods of Sociological Research"): one idea per question,
no leading wording, no negations, a "don't know" option, short wording.
"""
from __future__ import annotations

import re

DOUBLE_BARRELED = [r"\band\b", r"\bor\b", r"\bи\b", r"\bили\b", r"\bva\b", r"\byoki\b"]
LEADING = [
    r"don'?t you", r"wouldn'?t you", r"isn'?t it", r"agree that", r"obviously", r"of course",
    r"не правда ли", r"согласитесь", r"разве не", r"очевидно", r"конечно",
    r"shunday emasmi", r"rozi bo'?lasiz", r"albatta",
]
NEGATION = [r"\bnot\b", r"n't\b", r"\bне\b", r"\bни\b", r"\bemas\b", r"\bmas(mi)?\b"]
HYPOTHETICAL = [r"\bwould you\b", r"\bwill you\b", r"купили бы", r"стали бы", r"\bolasizmi\b"]
DONT_KNOW = ["don't know", "dont know", "not sure", "не знаю", "затрудняюсь", "bilmayman"]

MIN_RESPONSES = 5  # below this a hypothesis cannot be marked supported/refuted


def _hits(patterns, text):
    return [p for p in patterns if re.search(p, text, re.I)]


def lint_question(q: dict) -> list[str]:
    """Return a list of issue codes for one question dict
    {text, type: open|closed|scale, options: [...]}."""
    text = (q.get("text") or "").strip()
    issues = []
    if not text:
        return ["empty"]
    if _hits(DOUBLE_BARRELED, text) and text.count("?") <= 1:
        issues.append("double_barreled")
    if _hits(LEADING, text):
        issues.append("leading")
    if _hits(NEGATION, text):
        issues.append("negation")
    if _hits(HYPOTHETICAL, text):
        issues.append("hypothetical")  # people over-predict future behaviour
    if len(text.split()) > 25:
        issues.append("too_long")
    if q.get("type") in ("closed", "scale"):
        opts = [o.lower() for o in q.get("options") or []]
        if len(opts) < 2:
            issues.append("too_few_options")
        if not any(any(d in o for d in DONT_KNOW) for o in opts):
            issues.append("no_dont_know")
    return issues


ISSUE_TEXT = {
    "en": {
        "empty": "Empty question",
        "double_barreled": "May ask two things at once - split it",
        "leading": "Leading wording - pushes the answer",
        "negation": "Contains a negation - easy to misread",
        "hypothetical": "Asks about future behaviour - ask about past behaviour instead",
        "too_long": "Longer than 25 words",
        "too_few_options": "Closed question needs at least 2 options",
        "no_dont_know": "Add a \"Don't know\" option",
    },
    "ru": {
        "empty": "Пустой вопрос",
        "double_barreled": "Возможно, два вопроса в одном - разделите",
        "leading": "Наводящая формулировка",
        "negation": "Есть отрицание - легко понять неверно",
        "hypothetical": "Вопрос о будущем поведении - лучше спросить о прошлом",
        "too_long": "Длиннее 25 слов",
        "too_few_options": "Нужно минимум 2 варианта ответа",
        "no_dont_know": "Добавьте вариант «Не знаю»",
    },
    "uz": {
        "empty": "Bo'sh savol",
        "double_barreled": "Bitta savolda ikki fikr bo'lishi mumkin - ajrating",
        "leading": "Yo'naltiruvchi ifoda",
        "negation": "Inkor bor - noto'g'ri tushunish oson",
        "hypothetical": "Kelajakdagi xatti-harakat haqida - o'tmish haqida so'rang",
        "too_long": "25 so'zdan uzun",
        "too_few_options": "Kamida 2 ta javob varianti kerak",
        "no_dont_know": "\"Bilmayman\" variantini qo'shing",
    },
}


def split_responses(raw: str) -> list[str]:
    """Responses are separated by a line with --- or by blank lines."""
    raw = (raw or "").strip()
    if not raw:
        return []
    parts = re.split(r"\n\s*-{3,}\s*\n", raw) if re.search(r"\n\s*-{3,}\s*\n", raw) \
        else re.split(r"\n\s*\n", raw)
    return [p.strip() for p in parts if len(p.strip()) > 10]


def guard_evidence(claims: list[dict], sources: list[dict]) -> tuple[list[dict], int]:
    """Keep only source ids that really exist and are trusted.
    A claim left with no valid source is relabelled 'unsupported'.
    Returns (checked_claims, number_of_removed_citations)."""
    valid = {s["id"] for s in sources if s.get("trusted", True)}
    removed = 0
    out = []
    for c in claims:
        ids = [i for i in c.get("source_ids", []) if i in valid]
        removed += len(c.get("source_ids", [])) - len(ids)
        c = dict(c, source_ids=ids)
        if not ids:
            c["strength"] = "unsupported"
        out.append(c)
    return out, removed


def guard_verdicts(verdicts: list[dict], n_responses: int) -> list[dict]:
    """With too few responses no hypothesis may be called supported or refuted."""
    out = []
    for v in verdicts:
        v = dict(v)
        if n_responses < MIN_RESPONSES and v.get("status") in ("supported", "refuted"):
            v["model_status"] = v["status"]
            v["status"] = "insufficient"
            v["guard_note"] = f"Only {n_responses} responses (< {MIN_RESPONSES}); downgraded by code."
        out.append(v)
    return out


BIAS_CHECKS = {
    "en": [
        ("Confirmation bias", "Did we look for evidence AGAINST each hypothesis?"),
        ("Survivorship bias", "Who did we not hear from (people who said no, never replied)?"),
        ("Small sample", "Are conclusions drawn from fewer than 5 conversations?"),
        ("Friends and family", "Were respondents mostly people who know the founder?"),
        ("Stated vs real behaviour", "Do answers describe what people did, or what they say they would do?"),
        ("Texas sharpshooter", "Were hypotheses fixed before the interviews, not adjusted after?"),
    ],
    "ru": [
        ("Предвзятость подтверждения", "Искали ли мы данные ПРОТИВ каждой гипотезы?"),
        ("Ошибка выжившего", "Кого мы не услышали (отказались, не ответили)?"),
        ("Малая выборка", "Выводы сделаны меньше чем по 5 разговорам?"),
        ("Друзья и семья", "Отвечали в основном знакомые основателя?"),
        ("Слова и поведение", "Ответы о том, что люди делали, или о том, что они сделали бы?"),
        ("Техасский стрелок", "Гипотезы зафиксированы до интервью, а не подогнаны после?"),
    ],
    "uz": [
        ("Tasdiqlash xatosi", "Har bir gipotezaga QARSHI dalil izladikmi?"),
        ("Omon qolganlar xatosi", "Kimni eshitmadik (rad etganlar, javob bermaganlar)?"),
        ("Kichik tanlama", "Xulosalar 5 tadan kam suhbatga asoslanganmi?"),
        ("Do'stlar va oila", "Javob beruvchilar asosan tanishlarmi?"),
        ("So'z va xatti-harakat", "Javoblar odamlar nima qilgani haqidami yoki nima qilishi haqidami?"),
        ("Texaslik mergan", "Gipotezalar suhbatdan oldin belgilanganmi?"),
    ],
}
