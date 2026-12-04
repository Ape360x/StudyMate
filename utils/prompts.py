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


def summary_prompt(context: str) -> str:
    return f"""Study material:
\"\"\"
{context}
\"\"\"

Write a clear, well-structured summary of the key points in this material.
- Use short paragraphs or bullet points
- Highlight the most important concepts
- Keep it useful for quick revision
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
