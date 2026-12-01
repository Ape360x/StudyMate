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


def quiz_bank_prompt(context: str, num_questions: int = 15) -> str:
    """Ask the model to return a JSON array of questions. Kept short to avoid truncation."""
    return f"""Based on the study material below, create {num_questions} multiple-choice quiz questions.

STUDY MATERIAL:
\"\"\"
{context}
\"\"\"

RULES:
1. Return ONLY a valid JSON array. Nothing else.
2. Each item must be:
{{"question":"...?","options":["A text","B text","C text","D text"],"answer":0,"explanation":"Short reason."}}
3. "answer" is 0, 1, 2, or 3.
4. Use concrete facts from the material (names, dates, doctrines, events).
5. Keep explanations under 15 words so the response is not cut off.

JSON array:
"""
