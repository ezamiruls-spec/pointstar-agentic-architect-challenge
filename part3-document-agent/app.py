"""Streamlit entry point for the Cedar Workspace document assistant."""

from uuid import uuid4

import streamlit as st

from document_agent.agent import QUESTION_LIMIT, DocumentAgent, Reply
from document_agent.document import DocumentError, load_document
from pointstar_shared.config import ConfigurationError, load_settings
from pointstar_shared.logging import configure_logging
from pointstar_shared.providers import create_provider


_HISTORY_MESSAGES = 16


def show_answer(reply: Reply) -> None:
    with st.chat_message("assistant"):
        st.text(reply.answer)
        trace = reply.trace
        if trace.sources:
            st.caption("Sources · " + ", ".join(trace.sources))
        with st.expander("Agent Execution Trace"):
            st.text(f"Route: {trace.route}")
            st.text("Steps: " + (" → ".join(trace.steps) or "none"))
            st.text("Retrieved: " + (", ".join(trace.sources) or "none"))
            st.text("Memory: " + (", ".join(trace.memory) or "not used"))
            st.text(f"Calculator: {trace.tool_outcome}")
            if trace.tool_outcome != "not_called":
                st.text(f"Expression: {trace.expression}")
                if trace.calculation:
                    st.text(f"Result: {trace.calculation}")
            st.text(f"Provider calls: {trace.provider_calls}")
            st.text(f"Duration: {trace.duration_ms:.1f} ms")
            st.text(f"Status: {trace.status}")
            if trace.error_type:
                st.text(f"Handled issue: {trace.error_type}")


def main() -> None:
    st.set_page_config(page_title="Document Intelligence Agent", layout="centered")
    st.title("Document Intelligence Agent")
    st.caption("PointStar Agentic Architect Challenge")

    if "agent" not in st.session_state:
        try:
            settings = load_settings()
            configure_logging(settings)
            document = load_document()
        except (ConfigurationError, DocumentError, OSError, UnicodeError):
            st.error("Could not load the document agent. Check the local settings and bundled guide.")
            st.stop()
        try:
            provider = create_provider(settings) if settings.provider == "gemini" else None
        except Exception:
            st.error("Could not initialize Gemini. Check the configuration or run in mock mode.")
            st.stop()
        st.session_state.agent = DocumentAgent(document, provider)
        st.session_state.mode = settings.provider
        st.session_state.thread_id = uuid4().hex
        st.session_state.messages = []

    agent = st.session_state.agent
    with st.sidebar:
        st.subheader("Conversation")
        st.text(f"Provider: {st.session_state.mode}")
        st.text(agent.document.title)
        st.caption("Session memory is active.")
        if st.button("New conversation", width="stretch"):
            agent.reset(st.session_state.thread_id)
            st.session_state.thread_id = uuid4().hex
            st.session_state.messages = []

    if not st.session_state.messages:
        st.info("Ask about opening hours, meeting rooms, or day passes.")
    for role, content in st.session_state.messages:
        if role == "user":
            with st.chat_message("user"):
                st.text(content)
        else:
            show_answer(content)

    if question := st.chat_input("Ask about the guide or enter a calculation", max_chars=QUESTION_LIMIT):
        with st.chat_message("user"):
            st.text(question)
        reply = agent.ask(st.session_state.thread_id, question)
        show_answer(reply)
        st.session_state.messages = [
            *st.session_state.messages, ("user", question), ("assistant", reply),
        ][-_HISTORY_MESSAGES:]


if __name__ == "__main__":
    main()
