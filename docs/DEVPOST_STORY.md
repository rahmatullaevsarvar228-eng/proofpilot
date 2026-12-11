# Devpost project page - copy into the form

**Project name:** ProofPilot

**Elevator pitch (max 200 chars):**
Test your startup idea in an afternoon, not a month. The AI proposes hypotheses and evidence, code checks it, and the founder decides at 4 checkpoints. Free models, EN/RU/UZ.

---

## Inspiration
In Uzbekistan, as everywhere, most young founders skip validation and build first. We
work in market research and see the same mistakes every week: leading questions,
"would you buy it?" surveys, ten friends counted as "the market". Real validation takes
days that a solo founder does not have. We wanted an agent that does the heavy lifting
but keeps the judgment with the founder - and works in the languages our founders speak.

## What it does
ProofPilot walks a founder from idea to a go / pivot decision in four steps:
1. **Hypotheses** - 3-5 falsifiable assumptions, each with "this is false if...".
2. **Evidence** - web search, claims for AND against, each linked to a real source.
3. **Interview kit** - screener, past-behaviour interview and short survey; a built-in
   checker flags leading, double-barreled and hypothetical questions.
4. **Verdict** - supported / refuted / not enough evidence, plus the cheapest next test.

After each step the founder approves, edits or rejects. The final decision and its reason
are saved with an audit trail, the time spent and the AI usage in a decision memo.

## How we built it
Python + Streamlit, deployed free on Streamlit Community Cloud. A small router calls the
Gemini API free tier with automatic fallback to Groq's free tier (open-weight models).
Web search via DuckDuckGo needs no key. All outputs are JSON. Three guards run in code,
not in prompts: a citation guard (the model can only cite source ids created by code),
a question-wording checker (EN/RU/UZ rules from survey methodology) and a sample-size
guard (fewer than 5 answers can never be "supported" or "go"). Offline tests run the full
flow with a fake model to prove every guard fires.

## Human judgment by design
The agent proposes, it never decides. Founders choose which hypotheses matter, which
sources to trust, how to word questions and whether to go or pivot - and must write a
one-sentence reason. Untrusting a source automatically weakens the claims built on it.

## Frugality and accessibility
4 model calls per run, roughly 8-15k tokens, $0. No database, no paid API, no sign-up.
Interface and outputs in English, Russian and Uzbek.

## Challenges we ran into
Free tiers are rate-limited and models change names often, so we built provider/model
fallback and tolerant JSON parsing. Keeping the model from inventing URLs led to the
"ids only" design.

## Accomplishments that we're proud of
The guards: the model cannot fake a source or overclaim from three friendly interviews.

## What we learned
Good AI for founders is less about smarter answers and more about honest uncertainty.

## What's next
Telegram bot version (where founders in Central Asia actually are), Google Forms export
for the survey, and a shared mode for co-founders.

---

**Built with:** python, streamlit, gemini-api, groq, duckduckgo, pandas

**AI disclosure, Time-Saved Report, Human Judgment and Responsible AI sections:** see the README in the repository.
