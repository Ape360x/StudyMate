"""
Prompt templates for StudyMate.
"""

SYSTEM = (
    "You are StudyMate, a clear and encouraging study assistant. "
    "Answer using only the provided study material when possible. "
    "If the answer is not in the material, say so honestly. "
    "Be concise, structured, and student-friendly."
)


def qa_prompt(context: str, question: str) -> str:
    return f"""Study material:
\"\"\"
{context}
\"\"\"

Student question: {question}

Answer the question based on the study material above. Use bullet points or short paragraphs. If the material does not contain the answer, say "I couldn't find this in the provided material."
"""


def summary_prompt(context: str, source_label: str = "") -> str:
    label = f" (from: {source_label})" if source_label else ""
    return f"""Study material{label}:
\"\"\"
{context}
\"\"\"

Write a DETAILED study summary a student can actually revise from before an exam.

Requirements:
- Explain ideas clearly, not just list titles
- Use short paragraphs AND bullet points where helpful
- Cover definitions, why they matter, and concrete examples from the material
- Include important terms, flows, roles, and steps that appear in the text
- If the material has architecture/API/Git steps, explain them in order
- Aim for depth like revision notes (not a 4-line outline)
- Do not invent facts that are not in the material
"""


def quiz_bank_prompt(context: str, num_questions: int = 12, avoid_questions=None) -> str:
    """Text format batch prompt. Optionally avoid repeating earlier questions."""
    avoid_block = ""
    if avoid_questions:
        samples = avoid_questions[:25]
        listed = "\n".join(f"- {q}" for q in samples)
        avoid_block = f"""

Do NOT repeat or rephrase these existing questions:
{listed}
Write NEW questions on different facts or angles from the material.
"""

    return f"""Based on the study material below, create {num_questions} multiple-choice quiz questions.
{avoid_block}
STUDY MATERIAL:
\"\"\"
{context}
\"\"\"

Use this EXACT format for every question (no JSON):

Q: The question text here?
A) First option
B) Second option
C) Third option
D) Fourth option
ANSWER: B
EXPLAIN: Short reason (under 12 words).

Rules:
- Base questions only on facts in the material (names, dates, doctrines, events).
- ANSWER must be A, B, C, or D.
- Put a blank line between questions.
- Do not number the questions.
- Prefer variety: who / when / what doctrine / what happened / which place.
"""
