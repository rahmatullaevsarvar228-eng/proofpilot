"""Decision memo + audit trail export (Markdown)."""
from __future__ import annotations

from datetime import datetime, timezone


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def decision_memo(state: dict) -> str:
    L = []
    L.append("# ProofPilot decision memo")
    L.append(f"_Generated {now_iso()} - AI proposed, the founder decided._\n")
    L.append("## Idea\n" + state.get("idea", "").strip() + "\n")

    L.append("## Hypotheses (checkpoint 1)")
    for h in state.get("hypotheses", []):
        mark = "approved" if h.get("approved", True) else "rejected by founder"
        L.append(f"- **{h['id']}** ({mark}): {h['statement']}  \n  _Disproved if:_ {h.get('disproved_if','')}")

    res = state.get("research") or {}
    if res:
        L.append("\n## Desk research (checkpoint 2)")
        src = {s["id"]: s for s in res.get("sources", [])}
        for c in res.get("claims", []):
            ids = ", ".join(f"[{i}]({src[i]['url']})" for i in c.get("source_ids", []) if i in src)
            L.append(f"- {c.get('hypothesis_id')} · {c.get('direction')} · {c.get('strength')}: "
                     f"{c.get('claim')} {ids}")
        distrusted = [s for s in res.get("sources", []) if not s.get("trusted", True)]
        if distrusted:
            L.append(f"\nSources the founder marked untrusted: {len(distrusted)}")

    v = state.get("verdict") or {}
    if v:
        L.append(f"\n## Verdict ({v.get('n_responses', 0)} customer responses)")
        for x in v.get("verdicts", []):
            note = f" _({x['guard_note']})_" if x.get("guard_note") else ""
            L.append(f"- **{x.get('hypothesis_id')}: {x.get('status')}** "
                     f"(confidence {x.get('confidence')}) - {x.get('reasoning')}{note}  \n"
                     f"  Next test: {x.get('next_test')}")
        L.append(f"\n**AI recommendation:** {v.get('recommendation')}  \n{v.get('overall','')}")
        if v.get("red_flags"):
            L.append("\n**Red flags:** " + "; ".join(v["red_flags"]))

    if state.get("decision"):
        d = state["decision"]
        L.append(f"\n## Founder decision (checkpoint 4)\n**{d['choice']}** - {d.get('why','')}")

    L.append("\n## Audit trail")
    for e in state.get("audit", []):
        L.append(f"- {e['time']} · {e['who']} · {e['event']}")

    t = state.get("timer", {})
    if t:
        L.append("\n## Time spent with ProofPilot")
        for k, sec in t.items():
            L.append(f"- {k}: {sec/60:.1f} min")
        L.append(f"- **Total: {sum(t.values())/60:.1f} min**")

    u = state.get("usage")
    if u:
        L.append(f"\n## AI usage this run\n{u.calls} model calls, ~{u.prompt_tokens} input "
                 f"and ~{u.output_tokens} output tokens, all on free tiers.")
        models = sorted({f"{x['provider']}/{x['model']}" for x in u.log})
        L.append("Models: " + ", ".join(models))
    return "\n".join(L)
