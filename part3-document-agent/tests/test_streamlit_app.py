from pathlib import Path

from streamlit.testing.v1 import AppTest


APP = Path(__file__).resolve().parents[1] / "app.py"


def test_streamlit_startup_rendering_rerun_and_reset(monkeypatch):
    monkeypatch.setenv("POINTSTAR_PROVIDER", "mock")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)

    app = AppTest.from_file(str(APP), default_timeout=15).run()
    assert not app.exception
    assert app.title[0].value == "Document Intelligence Agent"
    assert any("Provider: mock" in text.value for text in app.text)
    assert any("Session memory is active" in caption.value for caption in app.caption)
    thread = app.session_state["thread_id"]

    app.chat_input[0].set_value("Hi, my name is Aina.").run()
    app.chat_input[0].set_value("How much are day passes for 3 people?").run()
    assert not app.exception
    assert len(app.chat_message) == 4
    assert any("RM 90" in text.value for text in app.text)
    assert any("sample_document.md#day-passes" in caption.value for caption in app.caption)
    assert any(expander.label == "Agent Execution Trace" for expander in app.expander)
    assert any("Expression: 30 * 3" in text.value for text in app.text)
    reply = app.session_state["messages"][-1][1]

    app.run()
    assert len(app.chat_message) == 4
    assert app.session_state["messages"][-1][1].trace.processing_id == reply.trace.processing_id
    assert app.session_state["thread_id"] == thread
    app.chat_input[0].set_value("What is my name?").run()
    assert any("You told me your name is Aina." in text.value for text in app.text)

    app.button[0].click().run()
    assert not app.exception
    assert len(app.chat_message) == 0
    assert app.session_state["thread_id"] != thread
    app.chat_input[0].set_value("What is my name?").run()
    assert any("haven't told me" in text.value for text in app.text)


def test_streamlit_display_history_is_bounded(monkeypatch):
    monkeypatch.setenv("POINTSTAR_PROVIDER", "mock")
    app = AppTest.from_file(str(APP), default_timeout=15).run()
    for _ in range(9):
        app.chat_input[0].set_value("Hello").run()
    app.run()
    assert not app.exception
    assert len(app.session_state["messages"]) == len(app.chat_message) == 16
