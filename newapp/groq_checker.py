import os
import requests
from typing import Tuple
from django.conf import settings

# Get API key from Django settings (loaded from .env file)
GROQ_API_KEY = getattr(settings, 'GROQ_API_KEY', '')
TEXT_MODEL = getattr(settings, 'GROQ_TEXT_MODEL', 'meta-llama/llama-4-scout-17b-16e-instruct')
API_URL = "https://api.groq.com/openai/v1/chat/completions"

def build_prompt(name: str, age: int, gender: str, allergies: str, pregnant: bool,
                 smokes: bool, drinks: bool, medicines: list) -> str:
    meds_text = "\n".join(f"- {m}" for m in medicines) if medicines else "None listed"
    prompt = f"""
You are a medical assistant with access to standard pharmacology knowledge.
Patient details:
- Name: {name}
- Age: {age}
- Gender: {gender}
- Allergies: {allergies or 'None'}
- Pregnant: {"Yes" if pregnant else "No"}
- Smokes: {"Yes" if smokes else "No"}
- Drinks alcohol: {"Yes" if drinks else "No"}

Current medicines:
{meds_text}

Task:
1) Identify any possible drug-drug interactions among the listed medicines. For each interaction, include:
   - drug1, drug2
   - clinical significance / severity (low/moderate/high)
   - short explanation (1-2 sentences)
2) If any interactions are specifically relevant to pregnancy, alcoholism, allergies, or smoking, highlight them.
3) Output a short, numbered, machine-friendly list and a plain-text summary.

Output format (strictly):
---BEGIN-GROQ-OUTPUT---
INTERACTIONS:
1) drug1: <name>, drug2: <name>, severity: <low/moderate/high>, note: <text>
2) ...
SUMMARY:
<one paragraph human-readable summary>
---END-GROQ-OUTPUT---
"""
    return prompt

def query_groq_interactions(name: str, age: int, gender: str, allergies: str, pregnant: bool,
                            smokes: bool, drinks: bool, medicines: list, timeout: int = 30) -> Tuple[str, dict]:
    """
    Send prompt to Groq text model and return raw text and parsed result (best-effort).
    """
    if not GROQ_API_KEY:
        return "Groq API key not configured. Please check your .env file.", {"error": "no_api_key"}

    prompt = build_prompt(name, age, gender, allergies, pregnant, smokes, drinks, medicines)
    payload = {
        "model": TEXT_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 800
    }
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json"
    }

    try:
        r = requests.post(API_URL, json=payload, headers=headers, timeout=timeout)
        data = r.json()
    except Exception as e:
        return f"Groq request failed: {str(e)}", {"error": str(e)}

    if r.status_code != 200:
        return f"Groq API error: {data}", {"error": data}

    # best-effort extract text
    try:
        result_text = data["choices"][0]["message"]["content"]
    except Exception:
        result_text = str(data)

    # attempt lightweight parsing of INTERACTIONS & SUMMARY
    parsed = {"interactions": [], "summary": ""}
    if "---BEGIN-GROQ-OUTPUT---" in result_text:
        try:
            body = result_text.split("---BEGIN-GROQ-OUTPUT---", 1)[1].split("---END-GROQ-OUTPUT---", 1)[0]
            lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
            mode = None
            for ln in lines:
                if ln.startswith("INTERACTIONS:"):
                    mode = "interactions"
                    continue
                if ln.startswith("SUMMARY:"):
                    mode = "summary"
                    continue
                if mode == "interactions":
                    # simple parse like: 1) drug1: x, drug2: y, severity: high, note: ...
                    try:
                        idx, rest = ln.split(")", 1)
                        parts = [p.strip() for p in rest.split(",")]
                        item = {}
                        for p in parts:
                            if ":" in p:
                                k, v = p.split(":", 1)
                                item[k.strip()] = v.strip()
                        if item:
                            parsed["interactions"].append(item)
                    except Exception:
                        continue
                elif mode == "summary":
                    parsed["summary"] += ln + " "
            parsed["summary"] = parsed["summary"].strip()
        except Exception:
            parsed["parse_error"] = "failed to parse structured output"
    else:
        # fallback: put entire model output as summary
        parsed["summary"] = result_text

    return result_text, parsed