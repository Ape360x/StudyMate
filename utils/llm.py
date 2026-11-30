"""
LLM helper for StudyMate.
Priority: Groq (free + fast) → OpenAI → simple offline fallback.
"""

import os
from typing import Optional
from dotenv import load_dotenv

load_dotenv()


def _call_groq(prompt: str, system: str = "") -> Optional[str]:
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        return None
    try:
        from groq import Groq
        client = Groq(api_key=api_key)
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        resp = client.chat.completions.create(
            model="openai/gpt-oss-120b",  # strong free model on Groq
            messages=messages,
            temperature=0.4,
            max_tokens=1024,
        )
        return resp.choices[0].message.content.strip()
    except Exception as e:
        print(f"[llm] Groq error: {e}")
        return None


def _call_openai(prompt: str, system: str = "") -> Optional[str]:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return None
    try:
        from openai import OpenAI
        client = OpenAI(api_key=api_key)
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        resp = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=messages,
            temperature=0.4,
            max_tokens=1024,
        )
        return resp.choices[0].message.content.strip()
    except Exception as e:
        print(f"[llm] OpenAI error: {e}")
        return None


def ask_llm(prompt: str, system: str = "You are a helpful study assistant.") -> str:
    """
    Try Groq first (recommended free option), then OpenAI, then a clear offline message.
    """
    result = _call_groq(prompt, system)
    if result:
        return result

    result = _call_openai(prompt, system)
    if result:
        return result

    return (
        "⚠️ No LLM API key found.\n\n"
        "Add a free key to use the AI features:\n"
        "1. Get a free Groq key → https://console.groq.com\n"
        "2. Create a `.env` file in the project root with:\n"
        "   GROQ_API_KEY=your_key_here\n\n"
        "Then restart the app."
    )
