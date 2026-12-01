# StudyMate 📚

**AI Study Assistant** – Upload notes or a PDF, then ask questions, get summaries, and generate quizzes.

Built for **Build Your First AI App 2026** (Yasir Insights).

## Features

- Upload PDF or paste lecture notes
- Ask questions about the content
- One-click summary
- Auto-generate 10-question quizzes from a 30 question bank
- Clean Streamlit interface
- Works with free LLMs (Groq recommended)

## Quick Start

```bash
cd studymate
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Optional but recommended – free Groq key
# 1. Go to https://console.groq.com and create an API key
# 2. Create a .env file:
echo "GROQ_API_KEY=your_key_here" > .env

streamlit run app.py
```

## How it works

1. You upload a PDF or paste text.
2. The text is sent to an LLM with carefully designed prompts.
3. The model answers questions, writes summaries, or creates quizzes using only your material.

No vector database is used in the MVP so it stays simple and reliable for typical lecture notes and short PDFs.

## Tech Stack

- **UI:** Streamlit
- **PDF:** pypdf
- **LLM:** Groq (Llama 3.3 70B) or OpenAI (optional)
- **Language:** Python 3

## Project Structure

```
studymate/
├── app.py                 # Main Streamlit app
├── requirements.txt
├── README.md
├── .env.example
└── utils/
    ├── llm.py             # LLM calls (Groq → OpenAI → fallback)
    ├── pdf_loader.py      # PDF text extraction
    └── prompts.py         # Prompt templates
```

## Notes for judges

- Beginner-friendly and fully functional
- Clear problem: students struggle to revise large notes quickly
- Solution: instant Q&A + summary + quiz from their own material
- Free to run (Groq free tier is enough)

---

Made for the Build Your First AI App 2026 hackathon.
