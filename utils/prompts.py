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


def quiz_bank_prompt(context: str, num_questions: int = 20) -> str:
    """Ask the model to return a JSON array of questions. More forgiving prompt."""
    return f"""Based on the study material below, create {num_questions} multiple-choice quiz questions.

STUDY MATERIAL:
\"\"\"
{context}
\"\"\"

IMPORTANT INSTRUCTIONS:
1. Return ONLY a valid JSON array. No other text before or after.
2. Each question object must look exactly like this:
{{
  "question": "Clear question text?",
  "options": ["First option", "Second option", "Third option", "Fourth option"],
  "answer": 0,
  "explanation": "Brief reason why this is correct."
}}
3. "answer" must be 0, 1, 2, or 3 (the index of the correct option).
4. Base every question on facts from the material (names, dates, doctrines, events, Bible references).
5. Make questions useful for a student revising this content.
6. Prefer concrete facts (who, when, what doctrine, what happened) over vague questions.

Return the JSON array now:
"""
