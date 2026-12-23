"""Headless smoke test of every UI page (no model calls)."""
import pytest

st_testing = pytest.importorskip("streamlit.testing.v1")


@pytest.mark.parametrize("page", ["Assistant", "Workflow", "Common benchmark", "Run explorer", "Results"])
def test_page_renders(page):
    at = st_testing.AppTest.from_file("../app.py", default_timeout=60)
    at.run()
    at.sidebar.radio[0].set_value(page).run()
    assert not at.exception, [e.message for e in at.exception]


def test_workflow_scripted_replay_from_ui():
    at = st_testing.AppTest.from_file("../app.py", default_timeout=180)
    at.run()
    at.sidebar.radio[0].set_value("Workflow").run()
    btn = next(b for b in at.button if b.label == "Run replay")
    btn.click().run()
    assert not at.exception, [e.message for e in at.exception]
    assert any("stopped_before_E14" in c.value for c in at.code)
