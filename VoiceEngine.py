"""
VoiceEngine.py — Microphone voice input with multilingual support.

Uses:
  - sounddevice  : record audio from mic (works on Python 3.14, no C build needed)
  - scipy        : save WAV buffer
  - SpeechRecognition : send audio to Google Web Speech API for transcription

Languages supported: English (en-IN), Hindi (hi-IN), Hinglish (hi-IN + fallback)
"""

import threading
import io
import numpy as np

import wave

# ── Availability flags ────────────────────────────────────────────────────────
try:
    import sounddevice as sd
    SOUNDDEVICE_AVAILABLE = True
except ImportError:
    SOUNDDEVICE_AVAILABLE = False

try:
    import speech_recognition as sr
    SPEECH_AVAILABLE = True
except ImportError:
    SPEECH_AVAILABLE = False

MIC_AVAILABLE = SOUNDDEVICE_AVAILABLE and SPEECH_AVAILABLE


class VoiceEngine:
    """
    Records from system mic using sounddevice, then transcribes via
    Google Web Speech API (free, internet required for transcription only).

    All heavy work runs in a daemon thread; callbacks fire on the calling thread
    via the `after_callback` dispatcher (pass `root.after` for Tkinter apps).
    """

    SAMPLE_RATE = 16000   # 16 kHz mono — optimal for speech recognition
    MAX_SECONDS = 12      # hard cap on recording length
    SILENCE_THRESHOLD = 0.008   # RMS below this = silence
    SILENCE_PATIENCE  = 1.8     # seconds of silence before auto-stop

    def __init__(self):
        self._is_listening = False
        self._lock = threading.Lock()

    @property
    def is_listening(self):
        return self._is_listening

    def stop_listening(self):
        """Thread-safe public method to stop recording.
        Bug 4 fix: use this instead of writing _is_listening directly from outside,
        which bypasses the threading.Lock and can cause a race condition.
        """
        with self._lock:
            self._is_listening = False

    def start_listening(self, on_result, on_error, on_start=None,
                        language_hint="auto", after_fn=None):
        """
        Start recording from the default system microphone.

        Args:
            on_result(text)     — called with transcribed text
            on_error(msg)       — called with human-readable error string
            on_start()          — called immediately when recording begins
            language_hint       — "en" | "hi" | "hinglish" | "auto"
            after_fn            — e.g. root.after — used to deliver callbacks
                                  safely on the Tkinter main thread.
                                  If None, callbacks are called directly.
        """
        if not MIC_AVAILABLE:
            missing = []
            if not SOUNDDEVICE_AVAILABLE: missing.append("sounddevice")
            if not SPEECH_AVAILABLE:      missing.append("SpeechRecognition")
            msg = f"Mic unavailable. Missing: {', '.join(missing)}"
            on_error(msg)
            return

        with self._lock:
            if self._is_listening:
                return
            self._is_listening = True

        def _deliver(fn, *args):
            if after_fn:
                after_fn(0, lambda: fn(*args))
            else:
                fn(*args)

        thread = threading.Thread(
            target=self._listen_thread,
            args=(on_result, on_error, on_start, language_hint, _deliver),
            daemon=True
        )
        thread.start()

    def _listen_thread(self, on_result, on_error, on_start, language_hint, deliver):
        try:
            if on_start:
                deliver(on_start)

            # ── Record audio ──────────────────────────────────────────────────
            audio_frames = self._record_with_silence_detection()

            if audio_frames is None or len(audio_frames) == 0:
                deliver(on_error, "No audio captured. Check your microphone.")
                return

            audio_np = np.concatenate(audio_frames, axis=0)

            # Convert to int16 for WAV
            audio_int16 = (audio_np * 32767).astype(np.int16)

            # Write to in-memory WAV buffer using stdlib wave
            wav_buffer = io.BytesIO()
            with wave.open(wav_buffer, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(self.SAMPLE_RATE)
                wf.writeframes(audio_int16.tobytes())
            wav_buffer.seek(0)

            # ── Transcribe ────────────────────────────────────────────────────
            recognizer = sr.Recognizer()
            with sr.AudioFile(wav_buffer) as source:
                audio_data = recognizer.record(source)

            text = self._transcribe(recognizer, audio_data, language_hint)
            deliver(on_result, text)

        except sr.UnknownValueError:
            deliver(on_error, "Could not understand. Please speak clearly and try again.")
        except sr.RequestError as e:
            deliver(on_error, f"Speech service error: {e}. Check internet connection.")
        except Exception as e:
            deliver(on_error, f"Voice input error: {e}")
        finally:
            with self._lock:
                self._is_listening = False

    def _record_with_silence_detection(self):
        """
        Records until silence is detected or MAX_SECONDS reached.
        Returns list of numpy float32 chunks.
        """
        chunk_size = int(self.SAMPLE_RATE * 0.1)   # 100 ms chunks
        max_chunks = int(self.MAX_SECONDS / 0.1)
        silence_chunks_needed = int(self.SILENCE_PATIENCE / 0.1)

        frames = []
        silence_count = 0
        speech_started = False

        try:
            with sd.InputStream(samplerate=self.SAMPLE_RATE, channels=1,
                                dtype='float32', blocksize=chunk_size) as stream:
                for _ in range(max_chunks):
                    chunk, _ = stream.read(chunk_size)
                    rms = float(np.sqrt(np.mean(chunk ** 2)))

                    if rms > self.SILENCE_THRESHOLD:
                        speech_started = True
                        silence_count = 0
                        frames.append(chunk.copy())
                    elif speech_started:
                        frames.append(chunk.copy())
                        silence_count += 1
                        if silence_count >= silence_chunks_needed:
                            break   # enough silence after speech → done
                    # if speech hasn't started yet, keep waiting (don't append silence)
        except Exception as e:
            print(f"[VoiceEngine] Audio input stream error: {e}")
            return None

        return frames if frames else None

    def _transcribe(self, recognizer, audio_data, language_hint):
        """
        Try Google Web Speech API with multiple language codes.
        ALWAYS tries English first — only falls back to Hindi if English fails.
        """
        # English is ALWAYS tried first, regardless of language_hint.
        # Hindi is only attempted as a last resort when English gives nothing.
        if language_hint == "hi":
            # Explicit Hindi mode: try Hindi first, then English as fallback
            lang_order = ["hi-IN", "en-IN", "en-US"]
        else:
            # Default / auto / hinglish: English first, Hindi only as fallback
            lang_order = ["en-IN", "en-US", "hi-IN"]

        last_exc = None
        for lang in lang_order:
            try:
                text = recognizer.recognize_google(audio_data, language=lang)
                if text and text.strip():
                    return text.strip()
            except sr.UnknownValueError as e:
                last_exc = e
                continue
            except Exception as e:
                last_exc = e
                continue

        if last_exc:
            raise last_exc
        raise sr.UnknownValueError()


# ─────────────────────────────────────────────────────────────────────────────
# Language Detection
# ─────────────────────────────────────────────────────────────────────────────

_HINGLISH_WORDS = {
    "kya", "hai", "nahi", "hota", "karo", "bata", "batao", "samjhao",
    "acha", "theek", "thik", "kyun", "kaisa", "kaise", "matlab",
    "mujhe", "mera", "meri", "mere", "tumhara", "apna", "woh", "yeh",
    "isko", "usko", "toh", "aur", "lekin", "par", "mein", "ka", "ki",
    "ke", "se", "ko", "ne", "bhi", "hi", "hain", "hun", "tha", "thi",
    "likho", "dikhao", "sikhao", "samjha", "puchna", "janana",
    "banao", "likha", "padho", "iska", "uska", "sab", "kuch", "bahut",
    "thoda", "zyada", "kam", "accha", "bura", "sahi", "galat",
    "kaise", "kaun", "kab", "kahan", "kitna", "kitne", "batana",
    "seekhna", "padhna", "samajhna", "bolo", "bolna", "sunna",
}

_DEVANAGARI_START = 0x0900
_DEVANAGARI_END   = 0x097F


def detect_language(text: str) -> str:
    """
    Returns: 'hindi' | 'hinglish' | 'english'

    MVP PRESENTATION BUILD: always returns 'english' for maximum stability
    and speed. Full multilingual detection logic is preserved below, commented
    out — remove the early return to restore Hinglish/Hindi support.
    """
    return "english"   # MVP: force English-only mode

    # ── Full detection logic (restore post-presentation) ─────────────────────
    # if not text:
    #     return "english"
    # total_alpha = sum(1 for ch in text if ch.isalpha())
    # devanagari_count = sum(
    #     1 for ch in text
    #     if _DEVANAGARI_START <= ord(ch) <= _DEVANAGARI_END
    # )
    # if total_alpha > 0:
    #     deva_ratio = devanagari_count / total_alpha
    #     if deva_ratio > 0.70:
    #         return "hindi"
    #     if devanagari_count > 0:
    #         return "hinglish"
    # words_lower = {w.strip(".,?!;:\"'") for w in text.lower().split()}
    # if len(words_lower & _HINGLISH_WORDS) >= 2:
    #     return "hinglish"
    # return "english"


def get_language_instruction(lang: str) -> str:
    """Language instruction to inject into the AI system prompt."""
    if lang == "hindi":
        return (
            "\n\nIMPORTANT: The user has written ENTIRELY in Hindi (Devanagari script). "
            "You MUST respond in Hindi using Devanagari script. "
            "Only use English words for technical terms that have no Hindi equivalent."
        )
    elif lang == "hinglish":
        return (
            "\n\nIMPORTANT: The user is writing in Hinglish (a mix of Hindi and English). "
            "Respond in a natural Hinglish style — use Roman script, "
            "mix Hindi and English conversationally as the user does. "
            "Do NOT switch to full Devanagari script."
        )
    elif lang == "english":
        return (
            "\n\nIMPORTANT: The user has written in English. "
            "You MUST respond entirely in English. Do NOT use Hindi or Devanagari script."
        )
    return ""


# Global singleton
voice_engine = VoiceEngine()


# \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
# TTS Engine \u2014 Professional Male Voice Output
# \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500

try:
    import pyttsx3
    TTS_AVAILABLE = True
except ImportError:
    TTS_AVAILABLE = False


class TTSEngine:
    """
    Text-to-speech engine using pyttsx3 (fully offline, Windows SAPI).

    Voice profile:
      - Male voice (David / Mark / Zira fallback)
      - Rate  : 168 WPM \u2014 natural, confident, easy to follow
      - Volume: 1.0 (maximum clarity)

    All speech runs in a daemon thread so the GUI is never blocked.
    Call stop() to interrupt any active utterance immediately.
    """

    # Preferred male SAPI voice names (in priority order, case-insensitive substrings)
    # Note: 'mark' is placed first as Microsoft Mark Desktop offers a deeper, more resonant baritone fitting Ultron.
    _MALE_VOICE_KEYWORDS = ["mark", "david", "james", "george", "richard",
                             "daniel", "male", "man", "guy"]

    def __init__(self):
        self._lock        = threading.Lock()
        self._is_speaking = False
        self._stop_flag   = False
        self._engine      = None          # lazy-initialised per thread
        self._thread      = None
        self._on_done_cb  = None

    # \u2500\u2500 Public API \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
    @property
    def is_speaking(self):
        return self._is_speaking

    def speak(self, text: str, on_done=None, after_fn=None):
        """
        Speak *text* in a background thread.

        Args:
            text      \u2014 plain-text string to synthesise (markdown stripped)
            on_done() \u2014 optional callback fired when speech finishes or is stopped
            after_fn  \u2014 root.after, used to deliver on_done safely on the main thread
        """
        if not TTS_AVAILABLE or not text or not text.strip():
            if on_done:
                on_done()
            return

        # Stop any currently-running speech before starting new
        self.stop()

        with self._lock:
            self._is_speaking = True
            self._stop_flag   = False
            self._on_done_cb  = on_done

        clean = self._clean_text(text)

        def _deliver_done():
            if on_done:
                if after_fn:
                    after_fn(0, on_done)
                else:
                    on_done()

        self._thread = threading.Thread(
            target=self._speak_thread,
            args=(clean, _deliver_done),
            daemon=True
        )
        self._thread.start()

    def stop(self):
        """Immediately stop any active speech."""
        with self._lock:
            if not self._is_speaking:
                return
            self._stop_flag = True

        # pyttsx3 stop() must be called from the thread that owns the engine.
        # We set the flag and let the speak thread check it; additionally we
        # attempt a direct stop in case the engine is mid-runAndWait().
        try:
            if self._engine:
                self._engine.stop()
        except Exception:
            pass

    # \u2500\u2500 Internal \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
    def _speak_thread(self, text, deliver_done):
        try:
            # pyttsx3 engines are NOT thread-safe; create a fresh one each call
            engine = pyttsx3.init()
            self._engine = engine

            # \u2500\u2500 Configure voice \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
            # ──── Configure voice ──────────────────────────────────────────────
            voices = engine.getProperty("voices")
            selected = self._pick_voice(voices)
            if selected:
                engine.setProperty("voice", selected.id)

            # Rate: 142 WPM — deep, measured, deliberate, and commanding (Ultron cadence)
            engine.setProperty("rate",   142)
            # Volume: full
            engine.setProperty("volume", 1.0)

            # Check stop flag before we even start
            if self._stop_flag:
                return

            engine.say(text)
            engine.runAndWait()

        except Exception:
            pass   # never crash the main app due to TTS issues
        finally:
            with self._lock:
                self._is_speaking = False
                self._engine      = None
            deliver_done()

    def _pick_voice(self, voices):
        """Return the best available male SAPI voice, or None to use default."""
        if not voices:
            return None
        for keyword in self._MALE_VOICE_KEYWORDS:
            for v in voices:
                if keyword in v.name.lower():
                    return v
        # Fallback: first voice in list
        return voices[0]

    @staticmethod
    def _clean_text(text: str) -> str:
        """Strip markdown symbols so TTS doesn't read them literally."""
        import re
        # Remove markdown headers, bold, italic, bullets, code ticks
        text = re.sub(r"[*_`#~>]", "", text)
        # Remove emoji sequences (anything outside basic ASCII + Latin)
        text = re.sub(r"[^\x00-\x7F\u00C0-\u024F\u0900-\u097F]+", " ", text)
        # Collapse multiple spaces / newlines
        text = re.sub(r"\s{2,}", " ", text).strip()
        # Trim very long text \u2014 cap at ~1200 chars to avoid hour-long speeches
        if len(text) > 1200:
            text = text[:1200].rsplit(" ", 1)[0] + "."
        return text


# Global singleton
tts_engine = TTSEngine()

