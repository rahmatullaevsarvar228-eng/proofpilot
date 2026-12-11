# ProofPilot

**Test a startup idea in an afternoon, not a month.**
ProofPilot is an AI agent for early-stage founders. It turns an idea into testable
hypotheses, finds public evidence for and against them, drafts an unbiased customer
interview kit and turns real answers into a verdict. **The model proposes, code checks,
the founder decides** - at four human checkpoints.

Built for the *AI Agents for Founders Challenge - HETIC 2026* by
Sarvar Rakhmatullaev and Marjona Bobomurodova (Tashkent, Uzbekistan).

![Architecture](docs/architecture.png)

---

## English summary

Founders often skip validation because it takes days: writing hypotheses, searching
for market data, writing interview questions, then making sense of messy answers.
ProofPilot compresses this into one guided flow, works in **English, Russian and
Uzbek**, runs **only on free model tiers** and leaves every decision to a human.

| Step | The agent does | The founder decides (checkpoint) | Code guard |
|---|---|---|---|
| 1 · Hypotheses | 3-5 falsifiable assumptions, each with "disproved if" | edit, reject, approve | - |
| 2 · Evidence | web search, claims FOR and AGAINST each hypothesis | untick untrusted sources | **Citation guard**: URLs come from search, the model can only cite ids; invented ids are removed |
| 3 · Interview kit | screener, past-behaviour interview, short survey | rewrite, approve | **Question checker**: leading, double-barreled, negation, hypothetical, missing "don't know" |
| 4 · Verdict | status per hypothesis, cheapest next test | go / pivot / dig deeper + reason | **Sample-size guard**: < 5 answers cannot be "supported" or "go" |

Output: a **decision memo** (Markdown) with hypotheses, evidence links, verdicts, the
founder's decision, an **audit trail** of who decided what, the **time spent** and the
**number of AI calls and tokens** used.

---

## Try it

**Online:** see the link on the Devpost page. Paste a free Gemini or Groq key in the
sidebar (or use the demo key if the host configured one), press *Load example* and go.

**Locally:**
```bash
git clone <repo-url> && cd proofpilot
pip install -r requirements.txt
export GEMINI_API_KEY=...      # free key from https://aistudio.google.com
export GROQ_API_KEY=...        # optional fallback, free key from https://console.groq.com
streamlit run app.py
```
Optional: `GEMINI_MODEL` / `GROQ_MODEL` to pin a model (free-tier model names change).

**Deploy for free:** Streamlit Community Cloud → New app → this repo → `app.py`;
add the keys under *Settings → Secrets*:
```toml
GEMINI_API_KEY = "..."
GROQ_API_KEY = "..."
```

**Tests (offline, no keys needed):**
```bash
pip install pytest && python -m pytest -q
```
The tests run the whole flow with a fake model and fake search and check that every guard fires.

---

## Architecture

```
app.py                  Streamlit UI, 4 steps, checkpoints, audit log, timer
proofpilot/pipeline.py  the agent: prompts + orchestration of the 4 steps
proofpilot/llm.py       free-tier router: Gemini -> Groq, retries, JSON parsing, usage count
proofpilot/search.py    free web + Wikipedia search (no key); code numbers sources S1..Sn
proofpilot/qc.py        deterministic guards: citations, question wording, sample size, bias list
proofpilot/report.py    decision memo + audit trail export
proofpilot/i18n.py      EN / RU / UZ interface
tests/                  offline tests with fakes (never used by the deployed app)
```

Design choices:
- **The model never writes a URL.** Search results are numbered by code; the model can
  only refer to `S3`. A claim that cites a non-existent or untrusted source is relabelled
  *unsupported* by code.
- **Checks that matter run in code, not in the prompt**, so they behave the same on every
  run and cannot be argued away by the model.
- **JSON-only outputs** with tolerant parsing and provider/model fallback make runs reliable
  on rate-limited free tiers.
- **No database.** All state lives in the user's browser session and disappears when they close it.

---

## Human Judgment - what the agent does, what humans decide, and why

| Decision | Who | Why a human |
|---|---|---|
| Which assumptions are worth testing | Founder (checkpoint 1) | Only the founder knows the strategy, constraints and risk appetite. The agent proposes; it does not prioritise. |
| Which sources to trust | Founder (checkpoint 2) | Source quality depends on local context (e.g. a Telegram channel may be the best source in Uzbekistan). Distrusted sources automatically weaken the claims that depend on them. |
| Exact wording of questions | Founder (checkpoint 3) | Founders know their customers' language; the code flags wording risks but does not block. |
| Talking to customers | Founder | The agent never contacts people. Real conversations are the evidence. |
| Go / pivot / dig deeper | Founder (checkpoint 4) | A business decision with consequences for money and people. The AI recommendation is advisory; the founder must write a one-sentence reason, saved in the memo. |

The agent is deliberately **strict about uncertainty**: with fewer than five answers it
cannot declare a hypothesis supported or recommend "go". The founder can still decide to
go - but the memo records that the evidence was thin.

---

## AI Disclosure Statement

**At runtime (inside the product)** - free tiers only, no paid credits:

| Purpose | Provider | Model (default, configurable) | Tier |
|---|---|---|---|
| Steps 1-4 reasoning | Google Gemini API | `gemini-3.5-flash-lite`, fallbacks `gemini-3.1-flash-lite`, `gemini-3.6-flash`, `gemini-3.8-flash` | Free tier (Google AI Studio key) |
| Fallback | Groq | `openai/gpt-oss-120b`, `llama-3.3-70b-versatile` (open-weight) | Free tier |
| Web search | Tavily Search API (keyless free access, or free key: 1,000 credits/month, no card); fallback `ddgs` metasearch + Wikipedia API | - | Free |

**Volume per full run (one idea):** 4 model calls (one per step), plus up to 3 retries per
call on rate limits. Estimated **8,000-15,000 tokens per run** (input + output); the exact
count for each run is shown in the sidebar and written into the decision memo. A free
tier with ~100 requests/day per model is enough for ~25 runs per day.

**During development:** the team used Claude (Anthropic) as a coding and writing
assistant to draft code, tests, documentation and the architecture diagram. All design
decisions, the research method and testing were done and reviewed by the team.
No paid model is used by the product at runtime.

Open-source components: Streamlit, pandas, requests, ddgs (all declared in `requirements.txt`).

---

## Time-Saved Report

**Task:** validate one startup idea before building - from idea to a go / pivot decision,
excluding the time of the customer conversations themselves.

| Activity | Manual (estimate) | With ProofPilot (measured, run 1: IshDay) |
|---|---|---|
| Write testable hypotheses | 45-60 min | 0.7 min |
| Desk research with sources | 3-5 h | 1.2 min |
| Write interview guide and survey, check wording | 60-90 min | 1.1 min |
| Synthesise interviews into a decision | 2-3 h | 1.2 min |
| **Total** | **≈ 7-10 h** | **4.1 min** (4 model calls, ~9,200 tokens, $0) |

Method: the manual column is our estimate based on the team's experience in market
research fieldwork (questionnaire design and quality control). The ProofPilot column is
the timer from the decision memo of a real run on the live app (12 Dec 2026), which
records wall-clock time per step including the founder's review. Honest limits: the
time of the customer conversations themselves is excluded, and in run 1 the step-4
input was 3 sample answers marked "(demo)" - the next runs use real interviews.
Even with generous review time, the desk work shrinks from a working day to well under an hour.
See `docs/time_saved_runs.md`.

---

## Responsible AI

**Data and privacy**
- Nothing is stored on the server: no database, no logs of ideas or answers. Closing the tab deletes the session.
- API keys typed by the user stay in their session only.
- Free model tiers may use submitted text to improve the provider's products. The app warns
  users: **do not paste names, phone numbers or other personal data of respondents** - use
  "Respondent 1, student, 20" instead.
- The demo uses public web data and the founders' own idea (IshDay).

**Known limitations**
- Desk research uses search snippets, not full articles; it can miss paywalled or offline data.
- Free tiers are rate-limited; under heavy load a run can fail and must be retried.
- The wording checker is rule-based (EN / RU / UZ keywords): it can raise false alarms
  (e.g. "and" in a single-idea question) and miss subtle bias.
- Model output quality in Uzbek is lower than in English.

**Biases we design against**
- *Confirmation bias*: the agent must search and report evidence **against** each hypothesis.
- *Friends-and-family and small samples*: sample-size guard and a bias checklist the founder ticks before deciding.
- *Stated vs real behaviour*: interview questions ask about past behaviour, "would you buy" is flagged.

**Failure cases and how the app reacts**
| Failure | Reaction |
|---|---|
| Model invents a source | Citation removed by code, claim marked *unsupported*, warning shown |
| Model is over-confident with few answers | Status downgraded to *not enough evidence* by code |
| Provider down / quota exhausted | Automatic fallback to the next free model; clear error if all fail |
| Search returns nothing | Step 2 shows a warning; the founder can rephrase the hypotheses |
| Invalid JSON from the model | Tolerant parser, then next model |

---

## License
MIT
