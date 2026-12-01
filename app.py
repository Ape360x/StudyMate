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


def _normalize_question(item):
    """Validate and normalize one question object. Returns None if invalid."""
    if not isinstance(item, dict):
        return None
    q = item.get("question")
    opts = item.get("options")
    ans = item.get("answer")
    exp = item.get("explanation", "")

    if not isinstance(q, str) or not q.strip():
        return None
    if not isinstance(opts, list) or len(opts) < 2:
        return None

    opts = [str(o).strip() for o in opts][:4]
    while len(opts) < 4:
        opts.append("N/A")

    if isinstance(ans, str):
        ans = ans.strip().upper()
        if ans in ("A", "B", "C", "D"):
            ans = ord(ans) - 65
        else:
            try:
                ans = int(ans)
            except Exception:
                return None
    if not isinstance(ans, int) or not (0 <= ans <= 3):
        return None

    return {
        "question": q.strip(),
        "options": opts,
        "answer": ans,
        "explanation": str(exp).strip() if exp else "",
    }


def parse_question_bank(raw: str) -> list:
    """
    Extract questions from LLM response.
    Handles full JSON arrays AND truncated arrays (common with free APIs).
    """
    if not raw or not isinstance(raw, str):
        return []

    cleaned = []

    # 1) Try a complete JSON array
    fence = re.search(r"```(?:json)?\s*(\[[\s\S]*?\])\s*```", raw, re.IGNORECASE)
    candidate = fence.group(1) if fence else None
    if not candidate:
        match = re.search(r"\[[\s\S]*\]", raw)
        if match:
            candidate = match.group(0)

    if candidate:
        for attempt in (candidate, re.sub(r",\s*([}\]])", r"\1", candidate)):
            try:
                data = json.loads(attempt)
                if isinstance(data, list):
                    for item in data:
                        norm = _normalize_question(item)
                        if norm:
                            cleaned.append(norm)
                    if cleaned:
                        return cleaned
            except Exception:
                pass

    # 2) Truncated response: extract every complete {...} object that has "question"
    #    This recovers the good questions even when the array is cut off mid-way.
    for obj_str in re.findall(r"\{(?:[^{}]|\{[^{}]*\})*\}", raw):
        if '"question"' not in obj_str and "'question'" not in obj_str:
            continue
        try:
            fixed = re.sub(r",\s*}", "}", obj_str)
            item = json.loads(fixed)
            norm = _normalize_question(item)
            if norm:
                cleaned.append(norm)
        except Exception:
            continue

    # Deduplicate by question text
    seen = set()
    unique = []
    for q in cleaned:
        key = q["question"][:100]
        if key not in seen:
            seen.add(key)
            unique.append(q)
    return unique


def start_new_quiz():
    bank = st.session_state.question_bank
    if len(bank) < 1:
        return False
    # Prefer 10 questions, but accept fewer if the bank is small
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
        with st.spinner("Building question bank (this may take 20–45 seconds)..."):
            # 20 questions is more reliable on sparse slide decks
            prompt = quiz_bank_prompt(context, num_questions=15)
            raw = ask_llm(prompt, SYSTEM)
            bank = parse_question_bank(raw)

            if len(bank) < 3:
                st.error(
                    "Could not generate enough good questions from this document.\n\n"
                    "Possible reasons:\n"
                    "- The PDF is mostly slides with very little text\n"
                    "- The AI returned invalid formatting\n"
                    "- API key / rate limit issue\n\n"
                    "Try: click the button again, or paste the key notes as text instead of the PDF."
                )
                with st.expander("Debug – raw AI response"):
                    st.code(raw[:3000] if raw else "(empty response)")
            else:
                st.session_state.question_bank = bank
                if start_new_quiz():
                    st.success(f"Question bank ready ({len(bank)} questions). Starting quiz with 10 random ones…")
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
