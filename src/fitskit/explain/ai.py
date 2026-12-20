"""Optional AI "Explain" helper. Off by default; free options only.

Providers:
  ollama  runs a model on your own computer (free, no key, works offline once the model
          is downloaded; needs about 8 GB of RAM for a small model). https://ollama.com
  gemini  Google Gemini with YOUR OWN free API key in the GEMINI_API_KEY environment variable.
  fake    canned answers, for tests and demos without a network.

What is sent: header keyword text, numbers from a result, and error messages. Never pixel
data. Keys are only read from the environment, never saved. When the AI is off or fails,
the offline glossary answers instead, so a workshop never depends on it.

Turn it on with `fitskit ai use ollama` (or gemini), or with FITSKIT_AI=ollama for one session.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path

def config_dir() -> Path:
    """Where settings live: FITSKIT_HOME, else ~/.fitskit (read each time, so tests can move it)."""
    return Path(os.environ.get("FITSKIT_HOME") or Path.home() / ".fitskit")


def config_file() -> Path:
    return config_dir() / "config.json"


def last_error_file() -> Path:
    return config_dir() / "last_error.json"

DEFAULTS = {
    "ai": "off",
    "ollama_model": "llama3.2",            # about 2 GB; `ollama pull llama3.2`
    "ollama_host": "http://localhost:11434",
    "gemini_model": "gemini-3.5-flash-lite",  # change with: fitskit ai use gemini --model NAME
}
PROVIDERS = ("off", "ollama", "gemini", "fake")
MAX_CONTEXT = 4000  # characters of context sent, at most

SYSTEM = ("You are a patient astronomy teacher helping a beginner who is learning to process telescope "
          "images (FITS files) with a tool called fitskit. Explain in plain language in 3 to 6 short "
          "sentences. Say what the thing means and whether anything looks wrong and what to do about it. "
          "Do not invent numbers that are not given. If you are not sure, say so.")


class AIError(Exception):
    pass


# --------------------------------------------------------------- config --

def load_settings() -> dict:
    s = dict(DEFAULTS)
    try:
        s.update(json.loads(config_file().read_text(encoding="utf-8")))
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    if os.environ.get("FITSKIT_AI"):
        s["ai"] = os.environ["FITSKIT_AI"].lower()
    return s


def save_settings(**changes) -> dict:
    s = load_settings()
    s.update({k: v for k, v in changes.items() if v is not None})
    s.pop("gemini_api_key", None)  # never store keys
    config_dir().mkdir(parents=True, exist_ok=True)
    stored = {k: v for k, v in s.items() if k in DEFAULTS}
    config_file().write_text(json.dumps(stored, indent=2), encoding="utf-8")
    return s


def save_last_error(command: str, error: str):
    try:
        config_dir().mkdir(parents=True, exist_ok=True)
        last_error_file().write_text(json.dumps({"command": command, "error": error}), encoding="utf-8")
    except OSError:
        pass


def load_last_error() -> dict | None:
    try:
        return json.loads(last_error_file().read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return None


# ------------------------------------------------------------ providers --

def _post(url: str, payload: dict, headers: dict, timeout: float) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")[:300]
        raise AIError(f"HTTP {e.code}: {body}") from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise AIError(str(getattr(e, "reason", e))) from e


def ask_ollama(prompt: str, settings: dict, timeout: float = 120) -> str:
    host = settings["ollama_host"].rstrip("/")
    try:
        data = _post(f"{host}/api/generate", {"model": settings["ollama_model"], "system": SYSTEM,
                                              "prompt": prompt, "stream": False}, {}, timeout)
    except AIError as e:
        if "404" in str(e) or "not found" in str(e).lower():
            raise AIError(f"Ollama doesn't have the model '{settings['ollama_model']}'. "
                          f"Run: ollama pull {settings['ollama_model']}") from e
        raise AIError(f"can't reach Ollama at {host} ({e}). Is it installed and running? https://ollama.com") from e
    return str(data.get("response", "")).strip()


def ask_gemini(prompt: str, settings: dict, timeout: float = 60) -> str:
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise AIError("set your own free Gemini key first, e.g. in PowerShell: $env:GEMINI_API_KEY = \"...\" "
                      "(get one at https://aistudio.google.com/apikey)")
    model = settings["gemini_model"]
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {"system_instruction": {"parts": [{"text": SYSTEM}]},
               "contents": [{"role": "user", "parts": [{"text": prompt}]}],
               "generationConfig": {"maxOutputTokens": 400, "temperature": 0.3}}
    try:
        data = _post(url, payload, {"x-goog-api-key": key}, timeout)
    except AIError as e:
        if "404" in str(e):
            raise AIError(f"Gemini doesn't know the model '{model}'. Pick a current one, e.g. "
                          f"'fitskit ai use gemini --model gemini-3.6-flash'") from e
        if "429" in str(e):
            raise AIError("Gemini's free limit is used up for now; try again in a minute") from e
        raise AIError(f"Gemini: {e}") from e
    try:
        return "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"]).strip()
    except (KeyError, IndexError) as e:
        raise AIError(f"Gemini returned no answer ({str(data)[:200]})") from e


def ask_fake(prompt: str, settings: dict, timeout: float = 0) -> str:
    first = prompt.strip().splitlines()[0][:80]
    return f"(fake AI) A short explanation of: {first}"


ASK = {"ollama": ask_ollama, "gemini": ask_gemini, "fake": ask_fake}


def enabled(settings: dict | None = None) -> bool:
    return (settings or load_settings())["ai"] in ASK


def ask(prompt: str, settings: dict | None = None) -> str:
    """Send a text-only prompt to the chosen provider. Raises AIError when off or failing."""
    settings = settings or load_settings()
    provider = settings["ai"]
    if provider not in ASK:
        raise AIError("the AI helper is off. Turn it on with 'fitskit ai use ollama' or 'fitskit ai use gemini'")
    if not isinstance(prompt, str):
        raise TypeError("only text is ever sent")
    return ASK[provider](prompt[:MAX_CONTEXT + 500], settings)


# -------------------------------------------------------------- prompts --

def _clip(text: str) -> str:
    return text if len(text) <= MAX_CONTEXT else text[:MAX_CONTEXT] + "\n[...cut...]"


def header_summary(header, limit: int = 60) -> str:
    """Header cards as plain text lines (no pixel data)."""
    lines = []
    for card in header.cards:
        if card.keyword in ("COMMENT", "HISTORY", ""):
            continue
        lines.append(f"{card.keyword} = {str(card.value).strip()}  / {card.comment}")
        if len(lines) >= limit:
            break
    return "\n".join(lines)


def keyword_prompt(key: str, value=None, comment: str = "", glossary: str | None = None) -> str:
    return _clip(f"Explain the FITS header keyword {key}"
                 + (f" = {value}" if value not in (None, "") else "")
                 + (f" (the file's comment says: {comment})" if comment else "")
                 + (f". A glossary says: {glossary}" if glossary else "")
                 + ". Is this value normal for a small telescope CCD image?")


def result_prompt(step: str, numbers: dict, warnings: list[str], notes: dict | None = None) -> str:
    lines = [f"fitskit just ran the '{step}' step. Results:"]
    for k, v in numbers.items():
        lines.append(f"- {k} = {v}" + (f"  ({notes[k]})" if notes and k in notes else ""))
    if warnings:
        lines.append("Warnings: " + "; ".join(warnings))
    lines.append("Explain what these numbers say about the data, for a beginner.")
    return _clip("\n".join(lines))


def error_prompt(command: str, error: str) -> str:
    return _clip(f"A beginner ran this command:\n{command}\nand got this error:\n{error}\n"
                 "Explain what went wrong and exactly what to try next.")


def question_prompt(question: str, header_text: str = "", stats: dict | None = None) -> str:
    parts = [f"Question about a FITS image: {question}"]
    if stats:
        parts.append("Image statistics: " + ", ".join(f"{k}={v:.6g}" if isinstance(v, float) else f"{k}={v}"
                                                     for k, v in stats.items()))
    if header_text:
        parts.append("Header:\n" + header_text)
    return _clip("\n".join(parts))
