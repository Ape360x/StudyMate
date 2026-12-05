"""
LLM helper for StudyMate.
Reads keys from Streamlit secrets (cloud) and .env (local).
Retries on timeout / connection errors.
"""

import os
import time
from typing import Optional
from dotenv import load_dotenv

load_dotenv()


def _get_secret(name: str) -> Optional[str]:
    try:
        import streamlit as st
        if hasattr(st, "secrets") and name in st.secrets:
            val = st.secrets[name]
            if val:
                return str(val).strip()
    except Exception:
        pass
    val = os.getenv(name)
    if val:
        return val.strip()
    return None


def _call_groq_once(prompt: str, system: str = "") -> Optional[str]:
    api_key = _get_secret("GROQ_API_KEY")
    if not api_key:
        return None
    from groq import Groq
    client = Groq(api_key=api_key, timeout=120.0)
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    resp = client.chat.completions.create(
        model="openai/gpt-oss-120b",
        messages=messages,
        temperature=0.4,
        max_tokens=3000,
    )
    return resp.choices[0].message.content.strip()


def _call_groq(prompt: str, system: str = "") -> Optional[str]:
    api_key = _get_secret("GROQ_API_KEY")
    if not api_key:
        return None
    last_err = None
    for attempt in range(3):
        try:
            return _call_groq_once(prompt, system)
        except Exception as e:
            last_err = e
            print(f"[llm] Groq error (try {attempt + 1}/3): {e}")
            time.sleep(1.5 * (attempt + 1))
    print(f"[llm] Groq failed after retries: {last_err}")
    return None


def _call_openai(prompt: str, system: str = "") -> Optional[str]:
    api_key = _get_secret("OPENAI_API_KEY")
    if not api_key:
        return None
    try:
        from openai import OpenAI
        client = OpenAI(api_key=api_key, timeout=120.0)
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        resp = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=messages,
            temperature=0.4,
            max_tokens=3000,
        )
        return resp.choices[0].message.content.strip()
    except Exception as e:
        print(f"[llm] OpenAI error: {e}")
        return None


def ask_llm(prompt: str, system: str = "You are a helpful study assistant.") -> str:
    result = _call_groq(prompt, system)
    if result:
        return result
    result = _call_openai(prompt, system)
    if result:
        return result
    return (
        "⚠️ No LLM API key found or the API timed out.\n\n"
        "Check GROQ_API_KEY in Streamlit Secrets or .env, and try again on a more stable network."
    )
