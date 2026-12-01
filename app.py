"""
StudyMate – AI Study Assistant
Upload notes or PDF → Ask questions • Summarize • Interactive Quiz
"""

import streamlit as st
import json
import random
import re
from utils.pdf_loader import extract_text_from_pdf, truncate_text
from utils.llm import ask_llm
from utils.prompts import SYSTEM, qa_prompt, summary_prompt, quiz_bank_prompt

# ──────────────────────────────────────────────
# Page setup
# ──────────────────────────────────────────────
st.set_page_config(
    page_title="StudyMate",
    page_icon="📚",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
    .block-container { padding-top: 1.5rem; padding-left: 2rem; padding-right: 2rem; }
</style>
""", unsafe_allow_html=True)

# ──────────────────────────────────────────────
# Session state
# ──────────────────────────────────────────────
if "document_text" not in st.session_state:
    st.session_state.document_text = ""
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []
if "question_bank" not in st.session_state:
    st.session_state.question_bank = []
if "quiz_questions" not in st.session_state:
    st.session_state.quiz_questions = []
if "quiz_index" not in st.session_state:
    st.session_state.quiz_index = 0
if "quiz_score" not in st.session_state:
    st.session_state.quiz_score = 0
if "quiz_answers" not in st.session_state:
    st.session_state.quiz_answers = []
if "quiz_active" not in st.session_state:
    st.session_state.quiz_active = False
if "quiz_finished" not in st.session_state:
    st.session_state.quiz_finished = False


def parse_question_bank(raw: str) -> list:
    """Extract a JSON array of questions from the LLM response."""
    match = re.search(r"\[[\s\S]*\]", raw)
    if not match:
        return []
    try:
        data = json.loads(match.group(0))
        if not isinstance(data, list):
            return []
        cleaned = []
        for item in data:
            if not isinstance(item, dict):
                continue
            q = item.get("question")
            opts = item.get("options")
            ans = item.get("answer")
            exp = item.get("explanation", "")
            if (
                isinstance(q, str)
                and isinstance(opts, list)
                and len(opts) == 4
                and isinstance(ans, int)
                and 0 <= ans <= 3
            ):
                cleaned.append({
                    "question": q.strip(),
                    "options": [str(o).strip() for o in opts],
                    "answer": ans,
                    "explanation": str(exp).strip(),
                })
        return cleaned
    except Exception:
        return []


def start_new_quiz():
    bank = st.session_state.question_bank
    if len(bank) < 1:
        return False
    count = min(10, len(bank))
    st.session_state.quiz_questions = random.sample(bank, count)
    st.session_state.quiz_index = 0
    st.session_state.quiz_score = 0
    st.session_state.quiz_answers = []
    st.session_state.quiz_active = True
    st.session_state.quiz_finished = False
    return True


def reset_quiz_state():
    st.session_state.quiz_questions = []
    st.session_state.quiz_index = 0
    st.session_state.quiz_score = 0
    st.session_state.quiz_answers = []
    st.session_state.quiz_active = False
    st.session_state.quiz_finished = False


# ──────────────────────────────────────────────
# Sidebar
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
                st.session_state.question_bank = []
                reset_quiz_state()
            st.success(f"Loaded ({len(text):,} characters)")

    with tab2:
        pasted = st.text_area("Paste notes or lecture text", height=180, placeholder="Paste your notes here...")
        if st.button("Use this text", use_container_width=True):
            if pasted.strip():
                st.session_state.document_text = pasted.strip()
                st.session_state.chat_history = []
                st.session_state.question_bank = []
                reset_quiz_state()
                st.success("Text loaded")
            else:
                st.warning("Please paste some text first.")

    if st.session_state.document_text:
        st.divider()
        st.subheader("Document status")
        st.write(f"**Characters:** {len(st.session_state.document_text):,}")
        if st.session_state.question_bank:
            st.write(f"**Question bank:** {len(st.session_state.question_bank)} questions")
        if st.button("Clear document", type="secondary", use_container_width=True):
            st.session_state.document_text = ""
            st.session_state.chat_history = []
            st.session_state.question_bank = []
            reset_quiz_state()
            st.rerun()

    st.divider()
    st.caption("Free LLM: add GROQ_API_KEY in Streamlit secrets.")


# ──────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────
st.title("StudyMate")
st.write("Upload your notes or a PDF, then ask questions, get a summary, or take an interactive quiz.")

if not st.session_state.document_text:
    st.info("👈 Add a PDF or paste notes in the sidebar to get started.")
    st.stop()

context = truncate_text(st.session_state.document_text)

# Action buttons (only when not in quiz)
if not st.session_state.quiz_active and not st.session_state.quiz_finished:
    col1, col2, col3 = st.columns(3)
    with col1:
        do_summary = st.button("📝 Summarize", use_container_width=True)
    with col2:
        do_quiz = st.button("🧠 Generate & Start Quiz", use_container_width=True)
    with col3:
        clear_chat = st.button("🗑️ Clear chat", use_container_width=True)

    if clear_chat:
        st.session_state.chat_history = []
        st.rerun()

    if do_summary:
        with st.spinner("Creating summary..."):
            prompt = summary_prompt(context)
            answer = ask_llm(prompt, SYSTEM)
            st.session_state.chat_history.append(("📝 Summary", answer))

    if do_quiz:
        with st.spinner("Building question bank (20–40 seconds)..."):
            prompt = quiz_bank_prompt(context, num_questions=30)
            raw = ask_llm(prompt, SYSTEM)
            bank = parse_question_bank(raw)

            if len(bank) < 5:
                st.error("Could not generate enough good questions. Try again or use a longer document.")
            else:
                st.session_state.question_bank = bank
                if start_new_quiz():
                    st.success(f"Question bank ready ({len(bank)} questions). Starting quiz…")
                    st.rerun()

# Interactive Quiz
if st.session_state.quiz_active and not st.session_state.quiz_finished:
    questions = st.session_state.quiz_questions
    idx = st.session_state.quiz_index
    total = len(questions)
    q = questions[idx]

    st.subheader(f"Question {idx + 1} of {total}")
    st.progress(idx / total if total else 0)
    st.markdown(f"### {q['question']}")

    choice = st.radio(
        "Select your answer:",
        options=list(range(4)),
        format_func=lambda i: f"{chr(65 + i)}) {q['options'][i]}",
        key=f"quiz_q_{idx}",
        index=None,
    )

    if st.button("Submit Answer", type="primary", disabled=choice is None):
        correct = choice == q["answer"]
        st.session_state.quiz_answers.append((choice, q["answer"]))
        if correct:
            st.session_state.quiz_score += 1
            st.success(f"✅ Correct! {q['explanation']}")
        else:
            letter = chr(65 + q["answer"])
            st.error(f"❌ Incorrect. Correct answer: **{letter}) {q['options'][q['answer']]}**")
            if q["explanation"]:
                st.info(q["explanation"])

        if idx + 1 < total:
            st.session_state.quiz_index += 1
            st.rerun()
        else:
            st.session_state.quiz_finished = True
            st.session_state.quiz_active = False
            st.rerun()

# Results
if st.session_state.quiz_finished:
    total = len(st.session_state.quiz_questions)
    score = st.session_state.quiz_score
    pct = int((score / total) * 100) if total else 0

    st.subheader("Quiz Results")
    st.metric("Score", f"{score} / {total} ({pct}%)")

    if pct >= 80:
        st.success("Great job! You know this material well.")
    elif pct >= 50:
        st.info("Solid effort. Review the ones you missed and try again.")
    else:
        st.warning("Keep studying — try the summary and ask questions on weak areas.")

    with st.expander("Review your answers"):
        for i, (selected, correct) in enumerate(st.session_state.quiz_answers):
            q = st.session_state.quiz_questions[i]
            mark = "✅" if selected == correct else "❌"
            st.markdown(f"**{i+1}. {q['question']}** {mark}")
            st.caption(f"Your answer: {chr(65+selected)}) {q['options'][selected]}")
            if selected != correct:
                st.caption(f"Correct: {chr(65+correct)}) {q['options'][correct]}")
            st.divider()

    c1, c2 = st.columns(2)
    with c1:
        if st.button("🔄 Take another 10 questions", use_container_width=True):
            if start_new_quiz():
                st.rerun()
    with c2:
        if st.button("Back to main", use_container_width=True):
            reset_quiz_state()
            st.rerun()

# Chat history
if not st.session_state.quiz_active:
    for role, message in st.session_state.chat_history:
        with st.chat_message("assistant" if role != "You" else "user"):
            if role not in ("You",):
                st.markdown(f"**{role}**")
            st.markdown(message)

    if not st.session_state.quiz_finished:
        question = st.chat_input("Ask a question about your material...")
        if question:
            st.session_state.chat_history.append(("You", question))
            with st.spinner("Thinking..."):
                prompt = qa_prompt(context, question)
                answer = ask_llm(prompt, SYSTEM)
                st.session_state.chat_history.append(("StudyMate", answer))
            st.rerun()
