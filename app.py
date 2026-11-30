"""
StudyMate – AI Study Assistant
Upload notes or PDF → Ask questions • Summarize • Generate quizzes
"""

import streamlit as st
from utils.pdf_loader import extract_text_from_pdf, truncate_text
from utils.llm import ask_llm
from utils.prompts import SYSTEM, qa_prompt, summary_prompt, quiz_prompt

# ──────────────────────────────────────────────
# Page setup
# ──────────────────────────────────────────────
st.set_page_config(
    page_title="StudyMate",
    page_icon="📚",
    layout="centered",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
    .stApp { max-width: 860px; margin: 0 auto; }
    .block-container { padding-top: 1.5rem; }
</style>
""", unsafe_allow_html=True)

# ──────────────────────────────────────────────
# Session state
# ──────────────────────────────────────────────
if "document_text" not in st.session_state:
    st.session_state.document_text = ""
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []


# ──────────────────────────────────────────────
# Sidebar – document input
# ──────────────────────────────────────────────
with st.sidebar:
    st.title("📚 StudyMate")
    st.caption("Your AI study assistant")

    st.subheader("1. Add your material")
    tab1, tab2 = st.tabs(["Upload PDF", "Paste text"])

    with tab1:
        uploaded = st.file_uploader("Choose a PDF", type=["pdf"])
        if uploaded is not None:
            with st.spinner("Reading PDF..."):
                text = extract_text_from_pdf(uploaded.read())
                st.session_state.document_text = text
                st.session_state.chat_history = []
            st.success(f"Loaded ({len(text):,} characters)")

    with tab2:
        pasted = st.text_area("Paste notes or lecture text", height=180, placeholder="Paste your notes here...")
        if st.button("Use this text", use_container_width=True):
            if pasted.strip():
                st.session_state.document_text = pasted.strip()
                st.session_state.chat_history = []
                st.success("Text loaded")
            else:
                st.warning("Please paste some text first.")

    if st.session_state.document_text:
        st.divider()
        st.subheader("Document status")
        st.write(f"**Characters:** {len(st.session_state.document_text):,}")
        if st.button("Clear document", type="secondary", use_container_width=True):
            st.session_state.document_text = ""
            st.session_state.chat_history = []
            st.rerun()

    st.divider()
    st.caption("Free LLM: add `GROQ_API_KEY` in a `.env` file for best results.")


# ──────────────────────────────────────────────
# Main area
# ──────────────────────────────────────────────
st.title("StudyMate")
st.write("Upload your notes or a PDF, then ask questions, get a summary, or generate a quiz.")

if not st.session_state.document_text:
    st.info("👈 Add a PDF or paste notes in the sidebar to get started.")
    st.stop()

# Truncate for the model
context = truncate_text(st.session_state.document_text)

# Action buttons
col1, col2, col3 = st.columns(3)
with col1:
    do_summary = st.button("📝 Summarize", use_container_width=True)
with col2:
    do_quiz = st.button("🧠 Generate Quiz", use_container_width=True)
with col3:
    clear_chat = st.button("🗑️ Clear chat", use_container_width=True)

if clear_chat:
    st.session_state.chat_history = []
    st.rerun()

# Handle summary
if do_summary:
    with st.spinner("Creating summary..."):
        prompt = summary_prompt(context)
        answer = ask_llm(prompt, SYSTEM)
        st.session_state.chat_history.append(("📝 Summary", answer))

# Handle quiz
if do_quiz:
    with st.spinner("Generating quiz..."):
        prompt = quiz_prompt(context, num_questions=5)
        answer = ask_llm(prompt, SYSTEM)
        st.session_state.chat_history.append(("🧠 Quiz", answer))

# Chat history
for role, message in st.session_state.chat_history:
    with st.chat_message("assistant" if role != "You" else "user"):
        if role not in ("You",):
            st.markdown(f"**{role}**")
        st.markdown(message)

# Question input
question = st.chat_input("Ask a question about your material...")

if question:
    st.session_state.chat_history.append(("You", question))
    with st.spinner("Thinking..."):
        prompt = qa_prompt(context, question)
        answer = ask_llm(prompt, SYSTEM)
        st.session_state.chat_history.append(("StudyMate", answer))
    st.rerun()
