import os

from streamlit.testing.v1 import AppTest

LAUNCHER = os.path.join(os.path.dirname(__file__), "demo_launcher.py")


def _click(at, label_part):
    for b in at.button:
        if label_part in b.label:
            b.click()
            return at.run(timeout=30)
    raise AssertionError(f"button {label_part!r} not found: {[b.label for b in at.button]}")


def test_ui_walkthrough():
    at = AppTest.from_file(LAUNCHER, default_timeout=30).run()
    assert not at.exception
    at = _click(at, "Load example")
    at = _click(at, "Generate hypotheses")
    at = _click(at, "Checkpoint 1")
    at = _click(at, "Search public evidence")
    assert any("removed by the code guard" in w.value for w in at.warning)
    at = _click(at, "Checkpoint 2")
    at = _click(at, "Build interview kit")
    assert any("Leading wording" in w.value for w in at.warning)
    at = _click(at, "Checkpoint 3")
    at.text_area(key="responses_box").input("A: yes I looked for shifts\n---\nB: I use Telegram groups only").run()
    at = _click(at, "Analyse answers")
    assert any("fewer than 5" in w.value for w in at.warning)
    at.text_input(key="why").input("Only 2 interviews so far").run()
    at = _click(at, "Save decision")
    assert not at.exception
    assert at.session_state["cp"] == 4
