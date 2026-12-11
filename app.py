"""ProofPilot - Streamlit UI. Run: streamlit run app.py"""
from __future__ import annotations

import os
import time

import pandas as pd
import streamlit as st

from proofpilot import pipeline
from proofpilot.i18n import EXAMPLE_IDEA, T
from proofpilot.llm import LLM, LLMError, Usage
from proofpilot.qc import ISSUE_TEXT, lint_question
from proofpilot.report import decision_memo, now_iso

st.set_page_config(page_title="ProofPilot", page_icon="🧭", layout="wide")

st.markdown("""<style>
.block-container {padding-top: 1.6rem; max-width: 1150px;}
.pp-card {border:1px solid rgba(128,128,128,.25); border-radius:10px; padding:.8rem 1rem; margin-bottom:.6rem;}
.pp-badge {display:inline-block; padding:.05rem .5rem; border-radius:999px; font-size:.78rem; font-weight:600;}
.b-for {background:#e3f1e8; color:#1d6b3a;} .b-against {background:#fbe5e5; color:#9b1c1c;}
.b-neutral {background:#eceff3; color:#444;} .b-unsupported {background:#fff3d6; color:#8a5a00;}
.b-supported {background:#e3f1e8; color:#1d6b3a;} .b-refuted {background:#fbe5e5; color:#9b1c1c;}
.b-insufficient {background:#fff3d6; color:#8a5a00;}
.pp-step {font-size:.85rem; opacity:.75;}
</style>""", unsafe_allow_html=True)

ss = st.session_state
defaults = dict(lang="en", idea="", hypotheses=[], research=None, kit=None, verdict=None,
                decision=None, cp=0, audit=[], timer={}, t_start=time.time(), usage=Usage())
for k, v in defaults.items():
    ss.setdefault(k, v)


def log(event, who="founder"):
    ss.audit.append({"time": now_iso(), "who": who, "event": event})


def lap(step_name):
    """Record wall-clock time spent on a step (AI + human review)."""
    now = time.time()
    ss.timer[step_name] = ss.timer.get(step_name, 0) + (now - ss.t_start)
    ss.t_start = now


# ---------------- Sidebar ----------------
with st.sidebar:
    lang = st.selectbox("Language / Язык / Til", ["en", "ru", "uz"],
                        format_func=lambda x: {"en": "English", "ru": "Русский", "uz": "O'zbekcha"}[x],
                        index=["en", "ru", "uz"].index(ss.lang))
    ss.lang = lang
    t = T[lang]
    st.subheader(t["keys"])

    def secret(name):
        try:
            return st.secrets.get(name)
        except Exception:
            return None

    srv_gem, srv_groq = secret("GEMINI_API_KEY") or os.getenv("GEMINI_API_KEY"), \
        secret("GROQ_API_KEY") or os.getenv("GROQ_API_KEY")
    if secret("TAVILY_API_KEY") and not os.getenv("TAVILY_API_KEY"):
        os.environ["TAVILY_API_KEY"] = secret("TAVILY_API_KEY")
    gem = st.text_input("Gemini API key (free tier)", type="password") or srv_gem
    groq = st.text_input("Groq API key (free tier)", type="password") or srv_groq
    st.caption(t["keys_help"])
    if (srv_gem or srv_groq) and not st.session_state.get("_keys_typed"):
        st.caption("✓ " + t["server_keys"])
    st.divider()
    usage_box = st.empty()
    if st.button(t["reset"]):
        for k in list(ss.keys()):
            del ss[k]
        st.rerun()


def get_llm():
    llm = LLM.from_env(gem, groq)
    llm.usage = ss.usage
    return llm


st.title("🧭 " + t["title"])
st.markdown(f"<span class='pp-step'>{t['tagline']}</span>", unsafe_allow_html=True)
have_keys = bool(gem or groq)
if not have_keys:
    st.info(t["no_keys"])

progress = ["✅" if ss.cp > i else ("🟡" if ss.cp == i else "⚪") for i in range(4)]
tabs = [st.expander(f"{progress[i]}  {t['s' + str(i + 1)]}",
                    expanded=(ss.cp == i) or (i == 3 and ss.cp >= 3)) for i in range(4)]


def run(fn, *a, **kw):
    try:
        with st.spinner("..."):
            return fn(*a, **kw)
    except LLMError as e:
        st.error(str(e))
    except Exception as e:  # surface, never crash silently
        st.error(f"{type(e).__name__}: {e}")
    return None


# ---------------- Step 1 ----------------
with tabs[0]:
    c1, c2 = st.columns([4, 1])
    with c2:
        if st.button(t["example"]):
            ss.idea = EXAMPLE_IDEA[lang]
    with c1:
        ss.idea = st.text_area(t["idea"], value=ss.idea, height=120)
    if st.button(t["gen_h"], type="primary", disabled=not (have_keys and ss.idea.strip())):
        h = run(pipeline.generate_hypotheses, get_llm(), ss.idea, lang)
        if h:
            ss.hypotheses = h
            log(f"AI proposed {len(h)} hypotheses", who="ai")
    if ss.hypotheses:
        st.caption(t["h_help"])
        df = pd.DataFrame([{"approved": h.get("approved", True), "id": h["id"],
                            "statement": h.get("statement", ""),
                            "disproved_if": h.get("disproved_if", ""),
                            "assumptions": h.get("assumptions", "") if isinstance(h.get("assumptions"), str)
                            else "; ".join(h.get("assumptions") or [])} for h in ss.hypotheses])
        ed = st.data_editor(df, hide_index=True, width="stretch", disabled=["id"],
                            column_config={"approved": st.column_config.CheckboxColumn("✓", width="small"),
                                           "statement": st.column_config.TextColumn(width="large"),
                                           "disproved_if": st.column_config.TextColumn(width="large")},
                            key="h_editor")
        if st.button(t["approve_h"], type="primary"):
            for h, row in zip(ss.hypotheses, ed.to_dict("records")):
                edited = row["statement"] != h.get("statement")
                h.update(approved=bool(row["approved"]), statement=row["statement"],
                         disproved_if=row["disproved_if"])
                if edited:
                    log(f"edited {h['id']}")
            kept = sum(h["approved"] for h in ss.hypotheses)
            log(f"checkpoint 1: approved {kept}/{len(ss.hypotheses)} hypotheses")
            lap("1 hypotheses")
            ss.cp = max(ss.cp, 1)
            st.rerun()

# ---------------- Step 2 ----------------
with tabs[1]:
    if ss.cp < 1:
        st.info(t["locked"])
    else:
        if st.button(t["run_r"], type="primary", disabled=not have_keys):
            r = run(pipeline.desk_research, get_llm(), ss.hypotheses, lang)
            if r:
                ss.research = r
                log(f"AI found {len(r['sources'])} sources, {len(r['claims'])} claims", who="ai")
        r = ss.research
        if r:
            if r.get("note"):
                st.warning(r["note"])
            if r.get("removed_citations"):
                st.warning(f"{r['removed_citations']} {t['removed']}")
            st.caption(t["r_help"])
            shown = [s for s in r["sources"] if s.get("cited", True)]
            if r.get("ignored_sources"):
                with st.expander(f"{r['ignored_sources']} search results were not cited (off-topic) - show"):
                    for s_ in r["sources"]:
                        if not s_.get("cited", True):
                            st.caption(f"{s_['id']} · [{s_['title']}]({s_['url']}) - {s_['snippet'][:160]}")
            sdf = pd.DataFrame([{"trusted": s.get("trusted", True), "id": s["id"], "title": s["title"],
                                 "url": s["url"]} for s in shown])
            sed = st.data_editor(sdf, hide_index=True, width="stretch",
                                 disabled=["id", "title", "url"],
                                 column_config={"trusted": st.column_config.CheckboxColumn("✓", width="small"),
                                                "url": st.column_config.LinkColumn()},
                                 key="s_editor")
            src = {s["id"]: s for s in r["sources"]}
            for h in [h for h in ss.hypotheses if h.get("approved", True)]:
                st.markdown(f"**{h['id']}** · {h['statement']}")
                for c in [c for c in r["claims"] if c.get("hypothesis_id") == h["id"]]:
                    d = c.get("direction", "neutral")
                    badge = "unsupported" if c.get("strength") == "unsupported" else d
                    links = " ".join(f"[{i}]({src[i]['url']})" for i in c.get("source_ids", []) if i in src)
                    st.markdown(f"<div class='pp-card'><span class='pp-badge b-{badge}'>"
                                f"{t['dir'].get(d, d)} · {c.get('strength')}</span> {c.get('claim')}</div>",
                                unsafe_allow_html=True)
                    if links:
                        st.caption(links)
            if st.button(t["approve_r"], type="primary"):
                trust = {row["id"]: bool(row["trusted"]) for row in sed.to_dict("records")}
                for s in r["sources"]:
                    s["trusted"] = trust.get(s["id"], True)
                ss.research = pipeline.recheck_claims(r)
                n_off = sum(not v for v in trust.values())
                log(f"checkpoint 2: marked {n_off} of {len(trust)} sources as untrusted")
                lap("2 evidence")
                ss.cp = max(ss.cp, 2)
                st.rerun()

# ---------------- Step 3 ----------------
with tabs[2]:
    if ss.cp < 2:
        st.info(t["locked"])
    else:
        if st.button(t["gen_k"], type="primary", disabled=not have_keys):
            k = run(pipeline.build_interview_kit, get_llm(), ss.hypotheses, ss.research or {}, lang)
            if k:
                ss.kit = k
                n_issue = sum(bool(q["issues"]) for p in k.values() if isinstance(p, list) for q in p)
                log(f"AI drafted questions; code flagged {n_issue} wording issues", who="ai")
        if ss.kit:
            st.caption(t["k_help"])
            for part in ("screener", "interview", "survey"):
                qs = ss.kit.get(part, [])
                if not qs:
                    continue
                st.markdown(f"#### {part.capitalize()}")
                for q in qs:
                    new = st.text_input(f"{q.get('id')} · {q.get('hypothesis_id', '')}",
                                        value=q.get("text", ""), key=f"q_{part}_{q.get('id')}")
                    if new != q.get("text"):
                        q["text"] = new
                        q["edited"] = True
                    q["issues"] = lint_question(q)
                    if q.get("options"):
                        st.caption(" | ".join(q["options"]))
                    if q["issues"]:
                        st.warning(" · ".join(ISSUE_TEXT[lang][i] for i in q["issues"]))
            kit_md = "\n".join(f"## {p}\n" + "\n".join(
                f"- {q.get('text')}" + (f"  \n  ({' / '.join(q['options'])})" if q.get("options") else "")
                for q in ss.kit.get(p, [])) for p in ("screener", "interview", "survey"))
            st.download_button(t["kit_dl"], kit_md, file_name="interview_kit.md")
            if st.button(t["approve_k"], type="primary"):
                edited = sum(q.get("edited", False) for p in ("screener", "interview", "survey")
                             for q in ss.kit.get(p, []))
                log(f"checkpoint 3: approved questions ({edited} rewritten by founder)")
                lap("3 interview kit")
                ss.cp = max(ss.cp, 3)
                st.rerun()

# ---------------- Step 4 ----------------
with tabs[3]:
    if ss.cp < 3:
        st.info(t["locked"])
    else:
        up = st.file_uploader("answers.txt", type=["txt", "md"])
        default_txt = up.read().decode("utf-8", "ignore") if up else ss.get("responses", "")
        st.caption("🔒 " + {"en": "Do not paste names or phone numbers. Write 'Respondent 1, student, 20'.",
                            "ru": "Не вставляйте имена и телефоны. Пишите «Респондент 1, студент, 20».",
                            "uz": "Ism va telefon raqamlarini kiritmang. 'Respondent 1, talaba, 20' deb yozing."}[lang])
        ss.responses = st.text_area(t["resp"], value=default_txt, height=220, key="responses_box")
        if st.button(t["run_v"], type="primary", disabled=not have_keys):
            v = run(pipeline.verdict, get_llm(), ss.hypotheses, ss.research or {}, ss.responses, lang)
            if v:
                ss.verdict = v
                log(f"AI analysed {v['n_responses']} responses; recommends {v.get('recommendation')}", who="ai")
        v = ss.verdict
        if v:
            if v.get("guard_note"):
                st.warning(v["guard_note"])
            for x in v.get("verdicts", []):
                s = x.get("status", "insufficient")
                st.markdown(f"<div class='pp-card'><span class='pp-badge b-{s}'>"
                            f"{x.get('hypothesis_id')} · {t['status'].get(s, s)} · {x.get('confidence')}</span>"
                            f"<br>{x.get('reasoning')}<br><i>→ {x.get('next_test')}</i>"
                            + (f"<br><small>⚠ {x['guard_note']}</small>" if x.get("guard_note") else "")
                            + "</div>", unsafe_allow_html=True)
            st.markdown(f"**AI:** `{v.get('recommendation')}` - {v.get('overall', '')}")
            if v.get("red_flags"):
                st.markdown("**⚠** " + " · ".join(v["red_flags"]))
            st.markdown(f"##### {t['bias']}")
            for name, q in v["bias_checklist"]:
                st.checkbox(f"**{name}** - {q}", key=f"bias_{name}")
            st.markdown(f"#### {t['decide']}")
            choice = st.radio(" ", [t["go"], t["pivot"], t["more"]], label_visibility="collapsed")
            why = st.text_input(t["why"], key="why")
            if st.button(t["save_d"], type="primary", disabled=not why.strip()):
                ss.decision = {"choice": choice, "why": why}
                log(f"checkpoint 4: founder decided '{choice}'")
                lap("4 verdict and decision")
                ss.cp = 4
                st.rerun()
            if ss.decision:
                memo = decision_memo(dict(idea=ss.idea, hypotheses=ss.hypotheses, research=ss.research,
                                          verdict=ss.verdict, decision=ss.decision, audit=ss.audit,
                                          timer=ss.timer, usage=ss.usage))
                st.download_button(t["memo"], memo, file_name="proofpilot_decision_memo.md", type="primary")
                with st.expander("Preview"):
                    st.markdown(memo)

# sidebar usage is filled last so it reflects calls made in this run
with usage_box.container():
    st.caption(f"**{t['usage']}**: {ss.usage.calls} calls · "
               f"~{ss.usage.prompt_tokens + ss.usage.output_tokens:,} tokens · $0")
    if ss.timer:
        st.caption(f"**{t['time']}**: {sum(ss.timer.values())/60:.1f} min")
