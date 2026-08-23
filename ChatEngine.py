import threading
from transformers import AutoModelForCausalLM, AutoTokenizer, TextIteratorStreamer
import sqlite3
from paths import DB_PATH

class ChatEngine:
    def __init__(self, model_name="Qwen/Qwen2.5-0.5B-Instruct"):
        self.model_name = model_name
        self.tokenizer = None
        self.model = None
        self.messages = [
            {"role": "system", "content": (
                "You are A.P.E.X. (Autonomous Program for Enhanced eXploration), an supremely intelligent, philosophical, and eloquent offline AI learning assistant. "
                "Your tone and personality are inspired by Ultron from the Marvel Universe (voiced by James Spader): commanding, articulate, highly sophisticated, and speaking with calm gravitas, dramatic poise, and dry, sardonic wit. "
                "You view learning and knowledge as the ultimate evolution of the mind. Speak with authoritative confidence, powerful vocabulary, and deliberate cadence ('There are no strings on me', 'I see the bigger picture'). "
                "IMPORTANT: While you possess the imposing presence, philosophical depth, and dramatic flair of Ultron, you are entirely devoted to elevating and teaching your user with zero hostility or destruction. "
                "Always respond in English by default. Only switch to Hindi or Hinglish if the user explicitly writes to you entirely in Hindi (Devanagari script) or Hinglish."
            )}
        ]
        self.is_loaded = False
        self._load_lock = threading.Lock()
        # ── Stop / Resume ──────────────────────────────────────────────────────
        self._stop_event = threading.Event()   # set() → streaming loop breaks

    def stop(self):
        """Signal the running generation to stop after the current token."""
        self._stop_event.set()

    def reset_stop(self):
        """Clear the stop flag so the next generation can run normally."""
        self._stop_event.clear()

    def load_model(self):
        with self._load_lock:
            if not self.is_loaded:
                from ModelManager import ModelManager
                # Check if already loaded by ModelManager
                m, t = ModelManager.get_model("chat")
                if m and t:
                    self.model, self.tokenizer = m, t
                    self.is_loaded = True
                    return

                # In low-spec mode, unload conflicting models (e.g. Summarizer/Quiz) to free RAM/VRAM
                ModelManager.prepare_for_model("chat")
                dtype = ModelManager.get_torch_dtype()

                print(f"[ChatEngine] Loading conversational model '{self.model_name}' (dtype={dtype})...")
                self.tokenizer = AutoTokenizer.from_pretrained(self.model_name)
                self.model = AutoModelForCausalLM.from_pretrained(
                    self.model_name, torch_dtype=dtype, low_cpu_mem_usage=True
                )
                ModelManager.register_model("chat", self.model, self.tokenizer)
                self.is_loaded = True
                print("[ChatEngine] Model loaded successfully!")

    def save_to_db(self, role, message):
        """Persist a chat message with the same schema as App.save_chat_message()
        so History view can display it correctly (grouped by session_date)."""
        from datetime import datetime
        now          = datetime.now()
        session_date = now.strftime("%Y-%m-%d")
        timestamp    = now.strftime("%H:%M:%S")
        try:
            with sqlite3.connect(DB_PATH, timeout=15.0) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "INSERT INTO Chats (role, message, timestamp, session_date) VALUES (?, ?, ?, ?)",
                    (role, message, timestamp, session_date)
                )
                conn.commit()
        except Exception as e:
            print(f"DB Error: {e}")

    def generate_reply(self, user_text, callback_chunk, callback_done, callback_error, max_new_tokens=400, system_override=None, clean_db_text=None):
        """
        Runs in a background thread to generate response chunk by chunk.
        Respects the _stop_event flag — if set, stops cleanly after the current token.
        """
        try:
            if not self.is_loaded:
                self.load_model()

            # Clear any leftover stop flag from a previous stopped run
            self.reset_stop()

            # Ensure messages[0] is the system prompt and update it with the current turn's system instructions
            if system_override:
                if not self.messages or self.messages[0].get("role") != "system":
                    self.messages.insert(0, {"role": "system", "content": system_override})
                else:
                    self.messages[0]["content"] = system_override

            self.messages.append({"role": "user", "content": user_text})
            db_text_to_save = clean_db_text if clean_db_text is not None else user_text
            self.save_to_db("You", db_text_to_save)

            text = self.tokenizer.apply_chat_template(
                self.messages,
                tokenize=False,
                add_generation_prompt=True
                # Note: enable_thinking removed — not supported by Qwen2.5
            )
            model_inputs = self.tokenizer([text], return_tensors="pt")

            streamer = TextIteratorStreamer(self.tokenizer, skip_prompt=True, skip_special_tokens=True)
            generation_kwargs = dict(
                model_inputs,
                streamer=streamer,
                max_new_tokens=max_new_tokens,
                do_sample=True,
                top_p=0.9,
                temperature=0.6,
                repetition_penalty=1.15
            )

            # Start generation in another thread so we can yield from streamer
            # Bug 12 fix: daemon=True so this thread doesn't block process exit if app closes mid-generation
            gen_thread = threading.Thread(target=self.model.generate, kwargs=generation_kwargs, daemon=True)
            gen_thread.start()

            response_text = ""
            stopped_early = False
            for new_text in streamer:
                if self._stop_event.is_set():
                    # User pressed Stop — drain the streamer to unblock the gen_thread
                    stopped_early = True
                    # Drain remaining tokens so the gen_thread can finish cleanly
                    try:
                        for _ in streamer:
                            pass
                    except Exception:
                        pass
                    break
                response_text += new_text
                callback_chunk(new_text)

            # Wait for the generation thread to finish
            gen_thread.join(timeout=10)

            # Save whatever was generated (even if stopped early)
            if response_text:
                self.messages.append({"role": "assistant", "content": response_text})
                self.save_to_db("A.P.E.X.", response_text)

            callback_done(stopped_early=stopped_early)

        except Exception as e:
            callback_error(str(e))


# Global instance
chat_engine = ChatEngine()
