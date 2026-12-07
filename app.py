"""
StudyMate – AI Study Assistant
Multi-file upload → Mid-semester (30) or Final exam (60) quiz from a large question bank
"""

import streamlit as st
import json
import random
import re
import time
from utils.pdf_loader import extract_text_from_pdf, truncate_text, chunk_text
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
    "quiz_answers": [],          # final (selected, correct) pairs after submit
    "quiz_user_answers": [],     # working answers while taking exam (None or 0-3)
    "quiz_active": False,
    "quiz_finished": False,
    "exam_mode": "Mid-semester",  # or "Final exam"
    "quiz_length": 30,
    "quiz_deadline": None,       # unix timestamp when timer ends
    "quiz_duration_sec": 15 * 60,
    "quiz_timed_out": False,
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


def _duration_for_mode(mode: str | None = None) -> int:
    """Mid-semester = 15 min, Final exam = 30 min."""
    m = mode if mode is not None else st.session_state.exam_mode
    return 15 * 60 if m == "Mid-semester" else 30 * 60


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
    st.session_state.quiz_user_answers = [None] * count
    st.session_state.quiz_active = True
    st.session_state.quiz_finished = False
    st.session_state.quiz_timed_out = False
    duration = _duration_for_mode()
    st.session_state.quiz_duration_sec = duration
    st.session_state.quiz_deadline = time.time() + duration
    return True


def reset_quiz_state():
    st.session_state.quiz_questions = []
    st.session_state.quiz_index = 0
    st.session_state.quiz_score = 0
    st.session_state.quiz_answers = []
    st.session_state.quiz_user_answers = []
    st.session_state.quiz_active = False
    st.session_state.quiz_finished = False
    st.session_state.quiz_deadline = None
    st.session_state.quiz_timed_out = False


def grade_quiz(timed_out: bool = False):
    """Score all user answers and mark quiz finished."""
    questions = st.session_state.quiz_questions or []
    user = st.session_state.quiz_user_answers or []
    # pad if needed
    while len(user) < len(questions):
        user.append(None)

    score = 0
    pairs = []
    for i, q in enumerate(questions):
        selected = user[i]
        correct = q["answer"]
        if selected is not None and selected == correct:
            score += 1
        # store selected as -1 if unanswered for review UI
        pairs.append((selected if selected is not None else -1, correct))

    st.session_state.quiz_score = score
    st.session_state.quiz_answers = pairs
    st.session_state.quiz_finished = True
    st.session_state.quiz_active = False
    st.session_state.quiz_timed_out = timed_out


def _format_remaining(seconds: float) -> str:
    s = max(0, int(seconds))
    m, sec = divmod(s, 60)
    return f"{m:02d}:{sec:02d}"



def split_materials_by_file(full_text: str, file_names: list) -> list[tuple[str, str]]:
    """
    Split combined document into (label, text) parts.
    Uses --- File: name --- markers when present.
    """
    import re as _re
    text = full_text or ""
    parts = _re.split(r"\n*--- File: (.+?) ---\n*", text)
    # parts[0] may be preamble; then name, body, name, body...
    result = []
    if len(parts) >= 3:
        i = 1
        while i + 1 < len(parts):
            name = parts[i].strip()
            body = parts[i + 1].strip()
            if body:
                result.append((name, body))
            i += 2
        # leftover preamble with content
        if parts[0].strip() and not result:
            result.append(("Notes", parts[0].strip()))
        elif parts[0].strip():
            result.insert(0, ("Other notes", parts[0].strip()))
    else:
        # No markers: one block, or split pasted + files poorly — single detailed summary
        label = ", ".join(file_names) if file_names else "All materials"
        if text.strip():
            result.append((label, text.strip()))
    return result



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


def build_question_bank(full_text: str, target: int, progress_callback=None):
    """
    Build bank in small batches using rotating document chunks.
    Stays under Groq free-tier token limits while covering all files.
    """
    BATCH = 8
    bank = []
    debugs = []
    chunks = chunk_text(full_text, chunk_size=10000, overlap=400)
    if not chunks:
        return [], []

    max_rounds = min(18, max(4, (target + BATCH - 1) // BATCH + 3))
    empty_streak = 0

    for round_i in range(max_rounds):
        if len(bank) >= target:
            break
        need = min(BATCH, target - len(bank))
        # Rotate through material so all uploaded files contribute
        piece = chunks[round_i % len(chunks)]
        avoid = [q["question"] for q in bank[-30:]] if bank else None
        if progress_callback:
            progress_callback(round_i + 1, max_rounds, len(bank), target)

        prompt = quiz_bank_prompt(piece, num_questions=need, avoid_questions=avoid)
        raw = ask_llm(prompt, SYSTEM)
        debugs.append(raw or "")

        if not raw or raw.startswith("⚠️"):
            empty_streak += 1
            if empty_streak >= 4:
                break
            continue

        batch = parse_question_bank(raw)
        existing = {q["question"][:100].lower() for q in bank}
        added = 0
        for q in batch:
            key = q["question"][:100].lower()
            if key not in existing:
                existing.add(key)
                bank.append(q)
                added += 1

        if added == 0:
            empty_streak += 1
            if empty_streak >= 4:
                break
        else:
            empty_streak = 0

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
        help="Mid-semester: 30 questions, 15 min · Final exam: 60 questions, 30 min",
    )
    st.session_state.exam_mode = mode
    st.session_state.quiz_length = 30 if mode == "Mid-semester" else 60
    timer_mins = 15 if mode == "Mid-semester" else 30
    st.caption(
        f"**{st.session_state.quiz_length}** random questions · **{timer_mins} min** timer "
        f"(auto-submits when time ends) · bank up to **100**."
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

# Keep under Groq free tier ~8k TPM (request was ~12k and failed)
context = truncate_text(st.session_state.document_text, max_chars=12000)
summary_context = truncate_text(st.session_state.document_text, max_chars=12000)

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

    if st.session_state.question_bank and len(st.session_state.question_bank) < 100:
        if st.button("➕ Expand question bank (add more questions)", use_container_width=True):
            target = min(100, max(70, len(st.session_state.question_bank) + 40))
            status = st.empty()
            def _progress2(round_i, max_rounds, have, tgt):
                status.info(f"Expanding bank… batch {round_i}/{max_rounds} — {have}/{tgt}")
            more, _debugs = build_question_bank(st.session_state.document_text, target, progress_callback=_progress2)
            existing = {q["question"][:100].lower() for q in st.session_state.question_bank}
            for q in more:
                key = q["question"][:100].lower()
                if key not in existing:
                    existing.add(key)
                    st.session_state.question_bank.append(q)
            st.session_state.question_bank = st.session_state.question_bank[:100]
            status.empty()
            st.success(f"Bank now has **{len(st.session_state.question_bank)}** questions.")
            st.rerun()

    if do_summary:
        with st.spinner("Creating detailed summaries for each file (this may take a minute)…"):
            sections = split_materials_by_file(
                st.session_state.document_text,
                st.session_state.file_names,
            )
            if not sections:
                st.warning("No material to summarize.")
            else:
                blocks = []
                status = st.empty()
                for i, (label, body) in enumerate(sections, 1):
                    status.info(f"Summarizing file {i}/{len(sections)}: {label}")
                    # stay under Groq free token limit per request
                    piece = truncate_text(body, max_chars=12000)
                    part = ask_llm(summary_prompt(piece, source_label=label), SYSTEM)
                    blocks.append(f"### 📄 {label}\n\n{part}")
                status.empty()
                answer = "\n\n---\n\n".join(blocks)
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
            bank, debugs = build_question_bank(st.session_state.document_text, target, progress_callback=_progress)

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
                got = len(st.session_state.quiz_questions)
                want = st.session_state.quiz_length
                if got < want:
                    st.warning(
                        f"Bank only has **{len(bank)}** questions (network/API limits). "
                        f"Starting **{got}** of {want} requested for {st.session_state.exam_mode}. "
                        f"Click the build button again later to grow the bank."
                    )
                else:
                    st.success(
                        f"Bank ready: **{len(bank)}** questions · "
                        f"**{st.session_state.exam_mode}**: {got} questions starting now."
                    )
                st.rerun()
            else:
                st.error("Bank built but could not start quiz.")

# Interactive quiz (Previous / Next / final Submit + timer)
if st.session_state.quiz_active and not st.session_state.quiz_finished:
    questions = st.session_state.quiz_questions or []
    idx = st.session_state.quiz_index
    total = len(questions)

    # Ensure user_answers list matches question count
    if len(st.session_state.quiz_user_answers) != total:
        st.session_state.quiz_user_answers = [None] * total

    # Timer: auto-submit when time is up
    deadline = st.session_state.quiz_deadline
    remaining = (deadline - time.time()) if deadline else 0
    if deadline and remaining <= 0:
        grade_quiz(timed_out=True)
        st.rerun()

    duration_label = "15 min" if st.session_state.exam_mode == "Mid-semester" else "30 min"
    st.caption(
        f"Mode: **{st.session_state.exam_mode}** · {duration_label} · "
        f"Bank size: {len(st.session_state.question_bank)}"
    )

    if total == 0 or idx >= total or idx < 0:
        st.warning("Quiz has no questions. Generate again.")
        if st.button("Back to main"):
            reset_quiz_state()
            st.rerun()
    else:
        # Timer display
        answered_n = sum(1 for a in st.session_state.quiz_user_answers if a is not None)
        tcol1, tcol2, tcol3 = st.columns(3)
        with tcol1:
            st.metric("Time left", _format_remaining(remaining))
        with tcol2:
            st.metric("Progress", f"{idx + 1} / {total}")
        with tcol3:
            st.metric("Answered", f"{answered_n} / {total}")

        if remaining <= 60:
            st.warning("⏰ Less than 1 minute left — exam will auto-submit when time runs out.")
        elif remaining <= 180:
            st.info("⏰ Under 3 minutes remaining.")

        st.progress((idx + 1) / total if total else 0)

        q = questions[idx]
        st.subheader(f"Question {idx + 1} of {total}")
        st.markdown(f"### {q['question']}")

        # Restore previous selection for this question if any
        prior = st.session_state.quiz_user_answers[idx]
        choice = st.radio(
            "Select your answer:",
            options=list(range(4)),
            format_func=lambda i: f"{chr(65 + i)}) {q['options'][i]}",
            key=f"quiz_q_{idx}",
            index=prior if prior is not None else None,
        )

        # Save choice as user moves (radio change on interaction)
        if choice is not None:
            st.session_state.quiz_user_answers[idx] = choice

        nav1, nav2, nav3 = st.columns([1, 1, 1])
        with nav1:
            prev_clicked = st.button(
                "← Previous",
                use_container_width=True,
                disabled=(idx <= 0),
                key=f"prev_{idx}",
            )
        with nav2:
            # Next on all but last; on last question still allow Next to stay / review
            next_clicked = st.button(
                "Next →",
                use_container_width=True,
                type="primary",
                disabled=(idx >= total - 1),
                key=f"next_{idx}",
            )
        with nav3:
            submit_clicked = st.button(
                "✅ Submit exam",
                use_container_width=True,
                key="final_submit",
            )

        if prev_clicked:
            if choice is not None:
                st.session_state.quiz_user_answers[idx] = choice
            st.session_state.quiz_index = max(0, idx - 1)
            st.rerun()

        if next_clicked:
            if choice is not None:
                st.session_state.quiz_user_answers[idx] = choice
            st.session_state.quiz_index = min(total - 1, idx + 1)
            st.rerun()

        if submit_clicked:
            if choice is not None:
                st.session_state.quiz_user_answers[idx] = choice
            unanswered = sum(1 for a in st.session_state.quiz_user_answers if a is None)
            if unanswered > 0:
                st.session_state["_confirm_submit"] = True
            else:
                grade_quiz(timed_out=False)
                st.rerun()

        # Confirm if some questions unanswered
        if st.session_state.get("_confirm_submit"):
            unanswered = sum(1 for a in st.session_state.quiz_user_answers if a is None)
            st.warning(
                f"You still have **{unanswered}** unanswered question(s). "
                "Unanswered will be marked wrong. Submit anyway?"
            )
            c_yes, c_no = st.columns(2)
            with c_yes:
                if st.button("Yes, submit now", type="primary", key="confirm_yes"):
                    st.session_state["_confirm_submit"] = False
                    grade_quiz(timed_out=False)
                    st.rerun()
            with c_no:
                if st.button("Keep answering", key="confirm_no"):
                    st.session_state["_confirm_submit"] = False
                    st.rerun()

        st.caption(
            "Use **Previous** / **Next** to move between questions. "
            "Click **Submit exam** when finished (or when the timer ends)."
        )

# Results
if st.session_state.quiz_finished:
    total = len(st.session_state.quiz_questions)
    score = st.session_state.quiz_score
    pct = int((score / total) * 100) if total else 0

    st.subheader(f"Results — {st.session_state.exam_mode}")
    if st.session_state.get("quiz_timed_out"):
        st.warning("⏰ Time ran out — your exam was submitted automatically.")
    st.metric("Score", f"{score} / {total} ({pct}%)")

    if pct >= 80:
        st.success("Great job! You know this material well.")
    elif pct >= 50:
        st.info("Solid effort. Review the ones you missed and try again.")
    else:
        st.warning("Keep studying — use summary and Q&A on weak areas.")

    with st.expander("Review your answers", expanded=True):
        for i, (selected, correct) in enumerate(st.session_state.quiz_answers):
            q = st.session_state.quiz_questions[i]
            if selected == -1:
                mark = "⬜"
                st.markdown(f"**{i + 1}. {q['question']}** {mark} *(unanswered)*")
                st.caption(f"Correct: {chr(65 + correct)}) {q['options'][correct]}")
            else:
                mark = "✅" if selected == correct else "❌"
                st.markdown(f"**{i + 1}. {q['question']}** {mark}")
                st.caption(f"Your answer: {chr(65 + selected)}) {q['options'][selected]}")
                if selected != correct:
                    st.caption(f"Correct: {chr(65 + correct)}) {q['options'][correct]}")
            if q.get("explanation"):
                st.caption(f"Explanation: {q['explanation']}")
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
