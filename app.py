"""
StudyMate – AI Study Assistant
Multi-file upload → Mid-semester (30) or Final exam (60) quiz from a large question bank
"""

import streamlit as st
import json
import random
import re
from utils.pdf_loader import extract_text_from_pdf, truncate_text
from utils.llm import ask_llm
from utils.prompts import SYSTEM, qa_prompt, summary_prompt, quiz_bank_prompt

st.set_page_config(
    page_title="StudyMate",
    page_icon="📚",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
<style>
    .block-container { padding-top: 1.5rem; padding-left: 2rem; padding-right: 2rem; }
</style>
""",
    unsafe_allow_html=True,
)

# ──────────────────────────────────────────────
# Session state
# ──────────────────────────────────────────────
defaults = {
    "document_text": "",
    "file_names": [],
    "chat_history": [],
    "question_bank": [],
    "quiz_questions": [],
    "quiz_index": 0,
    "quiz_score": 0,
    "quiz_answers": [],
    "quiz_active": False,
    "quiz_finished": False,
    "exam_mode": "Mid-semester",  # or "Final exam"
    "quiz_length": 30,
    "_last_pdf_ids": [],
}
for k, v in defaults.items():
    if k not in st.session_state:
        st.session_state[k] = v


def _normalize_question(item):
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


def _parse_text_format(raw: str) -> list:
    cleaned = []
    blocks = re.split(r"(?=^Q:)", raw, flags=re.MULTILINE)
    for block in blocks:
        block = block.strip()
        if not block.startswith("Q:"):
            continue
        q_match = re.search(r"^Q:\s*(.+)", block, re.MULTILINE)
        if not q_match:
            continue
        question = q_match.group(1).strip()
        # stop question at first option line if multi-line bleed
        if "\nA)" in question:
            question = question.split("\nA)")[0].strip()

        opts = []
        for letter in "ABCD":
            m = re.search(rf"^{letter}\)\s*(.+)$", block, re.MULTILINE)
            if m:
                opts.append(m.group(1).strip())
        if len(opts) < 2:
            continue
        while len(opts) < 4:
            opts.append("N/A")

        ans_match = re.search(r"^ANSWER:\s*([A-Da-d0-3])", block, re.MULTILINE)
        if not ans_match:
            continue
        ans_raw = ans_match.group(1).upper()
        if ans_raw in "ABCD":
            ans = ord(ans_raw) - 65
        else:
            try:
                ans = int(ans_raw)
            except Exception:
                continue
        if not (0 <= ans <= 3):
            continue

        exp_match = re.search(r"^EXPLAIN:\s*(.+)$", block, re.MULTILINE)
        exp = exp_match.group(1).strip() if exp_match else ""

        cleaned.append(
            {
                "question": question,
                "options": opts[:4],
                "answer": ans,
                "explanation": exp,
            }
        )
    return cleaned


def parse_question_bank(raw: str) -> list:
    if not raw or not isinstance(raw, str):
        return []

    text_qs = _parse_text_format(raw)
    if len(text_qs) >= 3:
        return text_qs

    cleaned = []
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

    all_qs = text_qs + cleaned
    seen = set()
    unique = []
    for q in all_qs:
        key = q["question"][:100]
        if key not in seen:
            seen.add(key)
            unique.append(q)
    return unique


def start_new_quiz(length: int | None = None):
    bank = st.session_state.question_bank
    if len(bank) < 1:
        return False
    n = length if length is not None else st.session_state.quiz_length
    count = min(n, len(bank))
    if count < 1:
        return False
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


def target_bank_size(doc_text: str) -> int:
    """Aim for a large bank; cap at 100."""
    n = len(doc_text or "")
    if n < 2000:
        return 40
    if n < 8000:
        return 60
    if n < 20000:
        return 80
    return 100


def build_question_bank(context: str, target: int, progress_callback=None):
    """Build bank in batches of 12 to avoid truncation. Cap 100."""
    BATCH = 12
    bank = []
    debugs = []
    max_rounds = min(12, max(1, (target + BATCH - 1) // BATCH))

    for round_i in range(max_rounds):
        if len(bank) >= target:
            break
        need = min(BATCH, target - len(bank))
        avoid = [q["question"] for q in bank] if bank else None
        if progress_callback:
            progress_callback(round_i + 1, max_rounds, len(bank), target)

        prompt = quiz_bank_prompt(context, num_questions=need, avoid_questions=avoid)
        raw = ask_llm(prompt, SYSTEM)
        debugs.append(raw or "")
        batch = parse_question_bank(raw)

        existing = {q["question"][:100].lower() for q in bank}
        for q in batch:
            key = q["question"][:100].lower()
            if key not in existing:
                existing.add(key)
                bank.append(q)

        if len(batch) < 2 and round_i > 0:
            break

    return bank[:100], debugs


# ──────────────────────────────────────────────
# Sidebar – multi-file material
# ──────────────────────────────────────────────
with st.sidebar:
    st.title("📚 StudyMate")
    st.caption("Your AI study assistant")

    st.subheader("1. Add your materials")
    st.caption("Upload multiple PDFs and/or paste notes. Everything is combined.")

    tab1, tab2 = st.tabs(["Upload PDFs", "Paste text"])

    with tab1:
        uploaded_files = st.file_uploader(
            "Choose one or more PDFs",
            type=["pdf"],
            accept_multiple_files=True,
        )
        if uploaded_files:
            ids = [f"{f.name}-{f.size}" for f in uploaded_files]
            if ids != st.session_state.get("_last_pdf_ids"):
                with st.spinner("Reading PDFs..."):
                    parts = []
                    names = []
                    for f in uploaded_files:
                        text = extract_text_from_pdf(f.read())
                        parts.append(f"--- File: {f.name} ---\n{text}")
                        names.append(f.name)
                    # Keep any previously pasted text
                    pasted_only = ""
                    if st.session_state.document_text and not st.session_state.file_names:
                        pasted_only = st.session_state.document_text
                    combined = "\n\n".join(parts)
                    if pasted_only.strip():
                        combined = pasted_only.strip() + "\n\n" + combined
                    st.session_state.document_text = combined
                    st.session_state.file_names = names
                    st.session_state.question_bank = []
                    reset_quiz_state()
                    st.session_state._last_pdf_ids = ids
                st.success(f"Loaded {len(names)} file(s)")
            else:
                for n in st.session_state.file_names:
                    st.caption(f"• {n}")

    with tab2:
        pasted = st.text_area(
            "Paste notes (added to your materials)",
            height=160,
            placeholder="Paste lecture notes here…",
        )
        if st.button("Add this text", use_container_width=True):
            if pasted.strip():
                if st.session_state.document_text.strip():
                    st.session_state.document_text = (
                        st.session_state.document_text.strip()
                        + "\n\n--- Pasted notes ---\n"
                        + pasted.strip()
                    )
                else:
                    st.session_state.document_text = pasted.strip()
                st.session_state.question_bank = []
                reset_quiz_state()
                st.success("Text added to materials")
            else:
                st.warning("Paste some text first.")

    if st.session_state.document_text:
        st.divider()
        st.subheader("Materials status")
        st.write(f"**Characters:** {len(st.session_state.document_text):,}")
        if st.session_state.file_names:
            st.write("**Files:**")
            for n in st.session_state.file_names:
                st.caption(f"• {n}")
        if st.session_state.question_bank:
            st.write(f"**Question bank:** {len(st.session_state.question_bank)}")
        if st.button("Clear all materials", type="secondary", use_container_width=True):
            st.session_state.document_text = ""
            st.session_state.file_names = []
            st.session_state.chat_history = []
            st.session_state.question_bank = []
            st.session_state._last_pdf_ids = []
            reset_quiz_state()
            st.rerun()

    st.divider()
    st.subheader("2. Exam mode")
    mode = st.radio(
        "Choose quiz type",
        options=["Mid-semester", "Final exam"],
        index=0 if st.session_state.exam_mode == "Mid-semester" else 1,
        help="Mid-semester: 30 questions · Final exam: 60 questions (from the shared bank)",
    )
    st.session_state.exam_mode = mode
    st.session_state.quiz_length = 30 if mode == "Mid-semester" else 60
    st.caption(
        f"This run will use **{st.session_state.quiz_length}** random questions "
        f"from a bank of up to **100** built from all your materials."
    )

    st.divider()
    st.caption("API key: Streamlit Secrets or local .env → GROQ_API_KEY")


# ──────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────
st.title("StudyMate")
st.write(
    "Upload one or more PDFs / paste notes, pick **Mid-semester** or **Final exam**, "
    "then generate a quiz from a large shared question bank."
)

if not st.session_state.document_text:
    st.info("👈 Add at least one PDF or paste notes in the sidebar to get started.")
    st.stop()

context = truncate_text(st.session_state.document_text)

# Action buttons
if not st.session_state.quiz_active and not st.session_state.quiz_finished:
    col1, col2, col3 = st.columns(3)
    with col1:
        do_summary = st.button("📝 Summarize", use_container_width=True)
    with col2:
        label = f"🧠 Build bank & start {st.session_state.quiz_length}-Q quiz"
        do_quiz = st.button(label, use_container_width=True, type="primary")
    with col3:
        clear_chat = st.button("🗑️ Clear chat", use_container_width=True)

    if clear_chat:
        st.session_state.chat_history = []
        st.rerun()

    if do_summary:
        with st.spinner("Creating summary…"):
            answer = ask_llm(summary_prompt(context), SYSTEM)
            st.session_state.chat_history.append(("📝 Summary", answer))

    if do_quiz:
        target = target_bank_size(st.session_state.document_text)
        # Ensure bank is large enough for the chosen quiz length
        target = max(target, min(100, st.session_state.quiz_length + 20))

        status = st.empty()
        status.info(
            f"**{st.session_state.exam_mode}**: building bank (target ~{target}), "
            f"then starting {st.session_state.quiz_length} questions…"
        )

        def _progress(round_i, max_rounds, have, tgt):
            status.info(
                f"Generating question bank… batch {round_i}/{max_rounds} — {have}/{tgt} so far"
            )

        # Reuse existing bank if already big enough
        if len(st.session_state.question_bank) >= st.session_state.quiz_length:
            bank = st.session_state.question_bank
            debugs = []
            status.empty()
        else:
            bank, debugs = build_question_bank(context, target, progress_callback=_progress)

        if len(bank) < 5:
            status.empty()
            st.error(
                "Could not generate enough good questions.\n\n"
                "Try again, add more materials, or paste key notes as text."
            )
            with st.expander("Debug – raw AI response"):
                for i, raw in enumerate(debugs, 1):
                    st.markdown(f"**Batch {i}**")
                    st.code((raw or "(empty)")[:2500])
        else:
            st.session_state.question_bank = bank
            status.empty()
            if start_new_quiz(st.session_state.quiz_length):
                st.success(
                    f"Bank ready: **{len(bank)}** questions · "
                    f"**{st.session_state.exam_mode}**: {len(st.session_state.quiz_questions)} questions starting now."
                )
                st.rerun()
            else:
                st.error("Bank built but could not start quiz.")

# Interactive quiz
if st.session_state.quiz_active and not st.session_state.quiz_finished:
    questions = st.session_state.quiz_questions or []
    idx = st.session_state.quiz_index
    total = len(questions)

    st.caption(f"Mode: **{st.session_state.exam_mode}** · Bank size: {len(st.session_state.question_bank)}")

    if total == 0 or idx >= total:
        st.warning("Quiz has no questions. Generate again.")
        if st.button("Back to main"):
            reset_quiz_state()
            st.rerun()
    else:
        q = questions[idx]
        st.subheader(f"Question {idx + 1} of {total}")
        st.progress(idx / total)
        st.markdown(f"### {q['question']}")

        choice = st.radio(
            "Select your answer:",
            options=list(range(4)),
            format_func=lambda i: f"{chr(65 + i)}) {q['options'][i]}",
            key=f"quiz_q_{idx}",
            index=None,
        )

        submitted = st.button(
            "Submit Answer",
            type="primary",
            disabled=choice is None,
            key=f"submit_{idx}",
        )

        if submitted and choice is not None:
            correct = choice == q["answer"]
            st.session_state.quiz_answers.append((choice, q["answer"]))
            if correct:
                st.session_state.quiz_score += 1
                st.success(f"✅ Correct! {q['explanation']}")
            else:
                letter = chr(65 + q["answer"])
                st.error(
                    f"❌ Incorrect. Correct: **{letter}) {q['options'][q['answer']]}**"
                )
                if q["explanation"]:
                    st.info(q["explanation"])

            if idx + 1 < total:
                st.session_state.quiz_index += 1
            else:
                st.session_state.quiz_finished = True
                st.session_state.quiz_active = False
            st.rerun()

# Results
if st.session_state.quiz_finished:
    total = len(st.session_state.quiz_questions)
    score = st.session_state.quiz_score
    pct = int((score / total) * 100) if total else 0

    st.subheader(f"Results — {st.session_state.exam_mode}")
    st.metric("Score", f"{score} / {total} ({pct}%)")

    if pct >= 80:
        st.success("Great job! You know this material well.")
    elif pct >= 50:
        st.info("Solid effort. Review the ones you missed and try again.")
    else:
        st.warning("Keep studying — use summary and Q&A on weak areas.")

    with st.expander("Review your answers"):
        for i, (selected, correct) in enumerate(st.session_state.quiz_answers):
            q = st.session_state.quiz_questions[i]
            mark = "✅" if selected == correct else "❌"
            st.markdown(f"**{i + 1}. {q['question']}** {mark}")
            st.caption(f"Your answer: {chr(65 + selected)}) {q['options'][selected]}")
            if selected != correct:
                st.caption(f"Correct: {chr(65 + correct)}) {q['options'][correct]}")
            st.divider()

    c1, c2, c3 = st.columns(3)
    with c1:
        if st.button("🔄 Another set (same mode)", use_container_width=True):
            if start_new_quiz(st.session_state.quiz_length):
                st.rerun()
            else:
                st.warning("Not enough questions in the bank.")
    with c2:
        other = 60 if st.session_state.quiz_length == 30 else 30
        other_label = "Final exam (60)" if other == 60 else "Mid-semester (30)"
        if st.button(f"Switch to {other_label}", use_container_width=True):
            st.session_state.exam_mode = "Final exam" if other == 60 else "Mid-semester"
            st.session_state.quiz_length = other
            if len(st.session_state.question_bank) >= min(10, other):
                if start_new_quiz(other):
                    st.rerun()
            else:
                reset_quiz_state()
                st.info("Bank too small for that mode — click Build bank again.")
                st.rerun()
    with c3:
        if st.button("Back to main", use_container_width=True):
            reset_quiz_state()
            st.rerun()

# Chat
if not st.session_state.quiz_active:
    for role, message in st.session_state.chat_history:
        with st.chat_message("assistant" if role != "You" else "user"):
            if role not in ("You",):
                st.markdown(f"**{role}**")
            st.markdown(message)

    if not st.session_state.quiz_finished:
        question = st.chat_input("Ask a question about your materials…")
        if question:
            st.session_state.chat_history.append(("You", question))
            with st.spinner("Thinking…"):
                answer = ask_llm(qa_prompt(context, question), SYSTEM)
                st.session_state.chat_history.append(("StudyMate", answer))
            st.rerun()
