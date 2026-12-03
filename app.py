"""Flask GUI for the Odoo helpdesk voice agent.

Flow: browser mic -> /api/voice (faster-whisper, CPU) -> agent (Ollama)
      -> JSON {question, reply, audio_url} -> edge-tts mp3 played in page.
Typed questions (/api/chat) get a text-only reply (audio_url is null).
"""
import asyncio
import os
import re
import tempfile
import uuid
from pathlib import Path

import edge_tts
from faster_whisper import WhisperModel
from flask import Flask, jsonify, render_template, request, send_from_directory

# ----------------------------------------------------------------------
# >>> INTEGRATION POINT: the ONLY place you adapt your existing agent <<<
# Your agent.py exposes `agent` (create_agent(...)). Keep this import
# if app.py sits in the same folder as agent.py and tools.py.
from agent import agent


def ask_agent(question: str) -> str:
    """Send a question to the agent and return its final text answer."""
    result = agent.invoke({"messages": [{"role": "user", "content": question}]})
    return result["messages"][-1].content
# ----------------------------------------------------------------------

# --- Configuration ----------------------------------------------------------

WHISPER_MODEL = os.getenv("WHISPER_MODEL", "small")   # tiny/base/small/medium
STT_LANGUAGE = os.getenv("STT_LANGUAGE") or None       # e.g. "ar"; None = auto-detect
VOICE_AR = os.getenv("VOICE_AR", "ar-EG-SalmaNeural")
VOICE_EN = os.getenv("VOICE_EN", "en-US-AriaNeural")

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024
AUDIO_DIR = Path(tempfile.mkdtemp(prefix="helpdesk_tts_"))

print(f"Loading faster-whisper '{WHISPER_MODEL}' on CPU ...")
stt = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8")


# --- Helpers ----------------------------------------------------------------


def transcribe(path: str) -> str:
    """Transcribe an audio file to text (voice-activity filter enabled)."""
    segments, _ = stt.transcribe(path, language=STT_LANGUAGE, vad_filter=True)
    return " ".join(s.text.strip() for s in segments).strip()


def clean_for_speech(text: str) -> str:
    """Strip code fences and markdown symbols so the voice does not read them."""
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"[*_`#>|]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def synthesize(text: str):
    """Turn a reply into an mp3 and return its URL path (None if nothing to say)."""
    speech = clean_for_speech(text)
    if not speech:
        return None
    # Arabic voice if the reply contains Arabic letters, otherwise English.
    voice = VOICE_AR if re.search(r"[\u0600-\u06FF]", speech) else VOICE_EN
    name = f"{uuid.uuid4().hex}.mp3"
    asyncio.run(edge_tts.Communicate(speech[:2000], voice).save(str(AUDIO_DIR / name)))
    return f"/audio/{name}"


def answer(question: str, speak: bool = True):
    """Ask the agent and return the JSON response.

    speak=True (voice questions) adds an edge-tts mp3; speak=False (typed
    questions) returns text only and never calls edge-tts.
    """
    try:
        reply = ask_agent(question)
    except Exception as e:  # Ollama down, Odoo down, etc.
        return jsonify(error=f"Agent error: {e}", question=question), 500
    audio_url = None
    if speak:
        try:
            audio_url = synthesize(reply)
        except Exception as e:  # edge-tts needs internet
            print("TTS failed:", e)
    return jsonify(question=question, reply=reply, audio_url=audio_url)


# --- Routes -----------------------------------------------------------------


@app.get("/")
def index():
    """Serve the single-page chat UI."""
    return render_template("index.html")


@app.post("/api/chat")
def chat():
    """Answer a typed question (text-only reply): JSON {"text": "..."}."""
    q = (request.get_json(silent=True) or {}).get("text", "").strip()
    if not q:
        return jsonify(error="Empty question"), 400
    return answer(q, speak=False)  # typed question: no TTS


@app.post("/api/voice")
def voice():
    """Answer a recorded question: multipart upload with an "audio" file."""
    f = request.files.get("audio")
    if not f:
        return jsonify(error="No audio"), 400
    # Pick a file extension from the browser's recording format.
    suffix = ".webm" if "webm" in (f.mimetype or "") else (".ogg" if "ogg" in (f.mimetype or "") else ".mp4")
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        f.save(tmp.name)
    try:
        q = transcribe(tmp.name)
    except Exception as e:
        return jsonify(error=f"Transcription failed: {e}"), 500
    finally:
        os.unlink(tmp.name)
    if not q:
        return jsonify(error="Could not hear anything, try again"), 400
    return answer(q)


@app.get("/audio/<name>")
def audio(name):
    """Serve a generated mp3 from the temp directory."""
    return send_from_directory(AUDIO_DIR, name, mimetype="audio/mpeg")


if __name__ == "__main__":
    # Mic access works on http://localhost / 127.0.0.1 only (secure context).
    app.run(host="127.0.0.1", port=5000, debug=False)