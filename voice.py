"""Command-line voice chat with the helpdesk agent.

Press Enter, speak for a few seconds, and the agent answers out loud
(faster-whisper for speech to text, edge-tts for text to speech, ffplay to
play the reply). Requires ffplay (ffmpeg) to be installed.
"""

import asyncio, subprocess
import sounddevice as sd
import soundfile as sf
from faster_whisper import WhisperModel
import edge_tts
from agent import agent

# --- Speech-to-text model ---------------------------------------------------

stt = WhisperModel("medium", device="cpu", compute_type="int8")

# --- Audio helpers ----------------------------------------------------------


def record(seconds=6, fs=16000):
    """Record mono audio from the default microphone; returns (samples, rate)."""
    print("تكلم...")
    audio = sd.rec(int(seconds * fs), samplerate=fs, channels=1)
    sd.wait()
    return audio, fs

async def speak(text):
    """Synthesize `text` to reply.mp3 and play it with ffplay."""
    tts = edge_tts.Communicate(text, voice="ar-EG-SalmaNeural")
    await tts.save("reply.mp3")
    subprocess.run(["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", "reply.mp3"])

# --- Main loop --------------------------------------------------------------

while True:  # runs until interrupted (Ctrl+C)
    input("دوس Enter واتكلم...")
    audio, fs = record()
    audio = audio.flatten().astype("float32")
    segments, _ = stt.transcribe(audio, language="ar")
    text = "".join(s.text for s in segments)
    print("you:", text)
    if not text.strip():
        continue
    result = agent.invoke({"messages": [{"role": "user", "content": text}]})
    reply = result["messages"][-1].content
    print("bot:", reply)
    asyncio.run(speak(reply))
