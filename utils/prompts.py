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


def quiz_bank_prompt(context: str, num_questions: int = 30) -> str:
    """Ask the model to return a JSON array of questions."""
    return f"""Study material:
\"\"\"
{context}
\"\"\"

Create exactly {num_questions} multiple-choice quiz questions based ONLY on the material above.

Return a valid JSON array. Each item must have this exact structure:
{{
  "question": "The question text?",
  "options": ["Option A text", "Option B text", "Option C text", "Option D text"],
  "answer": 0,
  "explanation": "Short explanation of the correct answer."
}}

Rules:
- "answer" is the index of the correct option (0, 1, 2, or 3)
- Questions must test understanding, not just copying sentences
- Mix easy and medium difficulty
- Do not include any text outside the JSON array
"""
