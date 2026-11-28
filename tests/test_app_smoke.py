"""Headless Streamlit run: both samples, every page, no exceptions."""

from __future__ import annotations

from streamlit.testing.v1 import AppTest

from components.sidebar import PAGES
from tests.conftest import ROOT


def test_pages_render_for_both_samples():
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
    app.run()
    assert not app.exception

    app.button(key="load_customers").click().run()
    assert not app.exception
    assert len(app.session_state["original_df"]) > 10
    sidebar_text = " ".join(caption.value for caption in app.sidebar.caption)
    assert "customers.csv" in sidebar_text

    for page in PAGES:
        app.sidebar.radio(key="page").set_value(page).run()
        assert not app.exception, page

    app.sidebar.radio(key="page").set_value("Dashboard").run()
    app.button(key="load_sales").click().run()
    assert not app.exception
    assert "price" in app.session_state["original_df"].columns

    for page in ("Data Explorer", "Data Quality Report", "Cleaning Studio", "Export"):
        app.sidebar.radio(key="page").set_value(page).run()
        assert not app.exception, page


def test_modules_do_not_import_streamlit():
    for path in (ROOT / "modules").glob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "import streamlit" not in text
        assert "from streamlit" not in text
