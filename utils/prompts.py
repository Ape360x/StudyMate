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


def quiz_prompt(context: str, num_questions: int = 5) -> str:
    return f"""Study material:
\"\"\"
{context}
\"\"\"

Create {num_questions} quiz questions based on the material above.

Format exactly like this for each question:

**Q1.** Question text here?
A) Option A
B) Option B
C) Option C
D) Option D
**Answer:** X
**Explanation:** One short sentence.

Make the questions test understanding, not just memorization. Mix difficulty.
"""
