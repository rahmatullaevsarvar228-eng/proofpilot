"""Runs the real UI with offline fakes - for UI tests/screenshots only.
streamlit run tests/demo_launcher.py"""
import os
import runpy
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("GEMINI_API_KEY", "offline-test")

import proofpilot.llm as llm_mod  # noqa: E402
import proofpilot.search as search_mod  # noqa: E402
from tests.fakes import FakeLLM, fake_searcher  # noqa: E402

_fake = FakeLLM()
llm_mod.LLM.from_env = classmethod(lambda cls, *a, **k: _fake)
_orig = search_mod.web_search
search_mod.web_search = lambda q, per_query=4, region="wt-wt", searcher=None: _orig(q, per_query, region, fake_searcher)
import proofpilot.pipeline as p  # noqa: E402
p.web_search = search_mod.web_search

runpy.run_path(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app.py"),
               run_name="__main__")
