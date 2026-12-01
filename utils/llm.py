"""
LLM helper for StudyMate.
Priority: Groq (free + fast) → OpenAI → clear offline message.
Reads keys from:
  1. Streamlit secrets (for Streamlit Cloud)
  2. Environment variables / .env (for local)
"""

import os
from typing import Optional
from dotenv import load_dotenv

load_dotenv()


def _get_secret(name: str) -> Optional[str]:
    """Read from Streamlit secrets first, then environment."""
    # Streamlit Cloud
    try:
        import streamlit as st
        if hasattr(st, "secrets") and name in st.secrets:
            val = st.secrets[name]
            if val:
                return str(val).strip()
    except Exception:
        pass

    # Local .env / environment
    val = os.getenv(name)
    if val:
        return val.strip()
    return None


def _call_groq(prompt: str, system: str = "") -> Optional[str]:
    api_key = _get_secret("GROQ_API_KEY")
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
            model="llama-3.3-70b-versatile",
            messages=messages,
            temperature=0.4,
            max_tokens=2048,
        )
        return resp.choices[0].message.content.strip()
    except Exception as e:
        print(f"[llm] Groq error: {e}")
        return None


def _call_openai(prompt: str, system: str = "") -> Optional[str]:
    api_key = _get_secret("OPENAI_API_KEY")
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
            max_tokens=2048,
        )
        return resp.choices[0].message.content.strip()
    except Exception as e:
        print(f"[llm] OpenAI error: {e}")
        return None


def ask_llm(prompt: str, system: str = "You are a helpful study assistant.") -> str:
    """
    Try Groq first, then OpenAI, then a clear offline message.
    """
    result = _call_groq(prompt, system)
    if result:
        return result

    result = _call_openai(prompt, system)
    if result:
        return result

    return (
        "⚠️ No LLM API key found.\n\n"
        "On Streamlit Cloud:\n"
        "1. Manage app → Settings → Secrets\n"
        "2. Add this (with your real key):\n\n"
        "GROQ_API_KEY = \"gsk_your_key_here\"\n\n"
        "3. Save, then reboot/refresh the app.\n\n"
        "Locally: put the same key in a .env file."
    )
