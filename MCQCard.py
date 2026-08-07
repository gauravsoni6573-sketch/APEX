import customtkinter as ctk
import tkinter.filedialog as fd
from App import save_quiz_attempt

# Theme references
SURFACE2_COLOR = "#141829"
SURFACE3_COLOR = "#1B2038"
GOLD   = "#F5C842"
TEAL   = "#2DD4BF"
PURPLE = "#8B5CF6"
RED    = "#F87171"
TEXT_COLOR  = "#E8EAF0"
MUTED_COLOR = "#6B7280"

class MCQCardWidget(ctk.CTkFrame):
    def __init__(self, parent, quizzes, note_id, source_label, app):
        super().__init__(parent, fg_color=SURFACE2_COLOR, corner_radius=14, border_color=PURPLE, border_width=1)
        
        self.app = app
        self.quizzes = quizzes
        self.note_id = note_id
        
        self.current_q_index = 0
        self.score = 0
        self.answered_set = set()
        self.attempts_data = []

        self.grid_columnconfigure(0, weight=1)

        # Header
        _mcq_hdr = ctk.CTkFrame(self, fg_color="transparent")
        _mcq_hdr.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 4))
        ctk.CTkLabel(
            _mcq_hdr, text="◈  Interactive Quiz",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            text_color=PURPLE).pack(side="left")

        self.quiz_counter_label = ctk.CTkLabel(
            _mcq_hdr, text="Question  —  / —",
            font=ctk.CTkFont(size=13, weight="bold"), text_color=MUTED_COLOR)
        self.quiz_counter_label.pack(side="left", padx=18)

        self.score_label = ctk.CTkLabel(
            _mcq_hdr, text="Score: 0 / 0",
            font=ctk.CTkFont(size=13, weight="bold"), text_color=TEAL)
        self.score_label.pack(side="right")

        self.quiz_question_label = ctk.CTkLabel(
            self, text="",
            font=ctk.CTkFont(family="Segoe UI", size=18, weight="bold"),
            text_color=TEXT_COLOR, wraplength=680, justify="left", anchor="w")
        self.quiz_question_label.grid(row=1, column=0, sticky="w", padx=20, pady=(8, 16))

        self.options_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.options_frame.grid(row=2, column=0, sticky="ew", padx=20)
        self.options_frame.grid_columnconfigure(0, weight=1)

        self.option_buttons = []
        for letter in ["A", "B", "C", "D"]:
            btn = ctk.CTkButton(
                self.options_frame, text=f"  {letter}.  ---", anchor="w",
                font=ctk.CTkFont(family="Segoe UI", size=15, weight="bold"),
                fg_color=SURFACE3_COLOR, hover_color="#232942",
                text_color=TEXT_COLOR, corner_radius=10, height=48,
                state="disabled", border_color="#1C2244", border_width=1)
            btn.pack(fill="x", pady=5)
            self.option_buttons.append(btn)

        self.quiz_result_label = ctk.CTkLabel(
            self, text="",
            font=ctk.CTkFont(size=14, weight="bold"), text_color=TEAL)
        self.quiz_result_label.grid(row=3, column=0, pady=(12, 0))

        self.mcq_nav = ctk.CTkFrame(self, fg_color="transparent")
        self.mcq_nav.grid(row=4, column=0, sticky="ew", padx=20, pady=(12, 8))

        self.prev_q_button = ctk.CTkButton(
            self.mcq_nav, text="← Prev",
            font=ctk.CTkFont(size=13, weight="bold"), width=110, height=36,
            fg_color=SURFACE3_COLOR, hover_color="#232942", text_color=TEXT_COLOR,
            corner_radius=8, command=self.prev_question, state="disabled")
        self.prev_q_button.pack(side="left")

        self.next_q_button = ctk.CTkButton(
            self.mcq_nav, text="Next →",
            font=ctk.CTkFont(size=13, weight="bold"), width=110, height=36,
            fg_color=TEAL, hover_color="#14B8A6", text_color="#000000",
            corner_radius=8, command=self.next_question, state="disabled")
        self.next_q_button.pack(side="right")

        self.export_button = ctk.CTkButton(
            self.mcq_nav, text="↓ Export Quiz",
            font=ctk.CTkFont(size=12, weight="bold"), width=110, height=36,
            fg_color="transparent", hover_color=SURFACE2_COLOR,
            text_color=MUTED_COLOR, border_color=MUTED_COLOR, border_width=1,
            corner_radius=8, command=self.export_flashcards)
        self.export_button.pack(side="right", padx=(12, 0))

        self.copy_button = ctk.CTkButton(
            self.mcq_nav, text="📋 Copy Quiz",
            font=ctk.CTkFont(size=12, weight="bold"), width=110, height=36,
            fg_color="transparent", hover_color=SURFACE2_COLOR,
            text_color=MUTED_COLOR, border_color=MUTED_COLOR, border_width=1,
            corner_radius=8, command=self.copy_flashcards)
        self.copy_button.pack(side="right", padx=(12, 0))

        self.quiz_source_label = ctk.CTkLabel(
            self, text=source_label,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=MUTED_COLOR)
        self.quiz_source_label.grid(row=5, column=0, pady=(0, 14))

        self.display_question(0)

    def display_question(self, index):
        already_answered = index in self.answered_set
        q     = self.quizzes[index]
        total = len(self.quizzes)
        options = q.get('options', [])

        while len(options) < 4:
            options.append("---")

        self.quiz_counter_label.configure(text=f"Question  {index + 1}  /  {total}")
        self.score_label.configure(text=f"Score: {self.score} / {len(self.answered_set)}")
        self.quiz_question_label.configure(text=f"Q{index + 1}: {q['question']}")
        self.quiz_result_label.configure(text="")

        letters      = ["A", "B", "C", "D"]
        correct_text = q['answer']

        user_answer = None
        if already_answered:
            for attempt in self.attempts_data:
                if attempt['question'] == q['question']:
                    user_answer = attempt['user_answer']
                    break

        for i, btn in enumerate(self.option_buttons):
            opt_text = options[i]
            if already_answered:
                if opt_text == correct_text:
                    btn.configure(
                        text=f"  {letters[i]}.  {opt_text}  ✓",
                        state="disabled",
                        fg_color="#10AC84", text_color="#000000",
                        hover_color="#10AC84", border_color="#10AC84")
                elif opt_text == user_answer and opt_text != correct_text:
                    btn.configure(
                        text=f"  {letters[i]}.  {opt_text}  ✗",
                        state="disabled",
                        fg_color="#4A1A1A", text_color=RED,
                        hover_color="#4A1A1A", border_color=RED)
                else:
                    btn.configure(
                        text=f"  {letters[i]}.  {opt_text}",
                        state="disabled",
                        fg_color=SURFACE2_COLOR, text_color=MUTED_COLOR,
                        hover_color="#232942", border_color="#1C2244")
            else:
                btn.configure(
                    text=f"  {letters[i]}.  {opt_text}",
                    state="normal",
                    fg_color=SURFACE2_COLOR, text_color=TEXT_COLOR,
                    hover_color="#232942", border_color="#1C2244",
                    command=lambda idx=i: self.check_answer(idx))

        if already_answered:
            if user_answer == correct_text:
                self.quiz_result_label.configure(text="✅  Correct!", text_color=TEAL)
            else:
                self.quiz_result_label.configure(
                    text=f"❌  Wrong. The answer was: {correct_text}", text_color=RED)

        self.prev_q_button.configure(state="normal" if index > 0 else "disabled")
        self.next_q_button.configure(
            state="normal" if (already_answered and index < total - 1) else "disabled")

    def check_answer(self, selected_idx):
        if self.current_q_index in self.answered_set: return
        self.answered_set.add(self.current_q_index)

        q            = self.quizzes[self.current_q_index]
        correct_text = q['answer']
        options      = q.get('options', [])
        while len(options) < 4:
            options.append("---")
        letters      = ["A", "B", "C", "D"]
        selected_opt = options[selected_idx]
        is_correct   = (selected_opt == correct_text)

        if is_correct:
            self.app.set_status(
                f"Correct!  Q{self.current_q_index + 1} ✔  —  Score: {self.score + 1}/{len(self.answered_set)}",
                state="ok")
        else:
            self.app.set_status(
                f"Wrong answer — correct was: “{correct_text}”",
                state="warn", step=f"Q{self.current_q_index + 1} → Incorrect")

        for i, btn in enumerate(self.option_buttons):
            opt = options[i]
            if opt == correct_text:
                btn.configure(fg_color="#10AC84", text_color="#000000",
                              hover_color="#10AC84", border_color="#10AC84",
                              text=f"  {letters[i]}.  {opt}  ✓",
                              state="disabled")
            elif i == selected_idx and not is_correct:
                btn.configure(fg_color="#4A1A1A", text_color=RED,
                              hover_color="#4A1A1A", border_color=RED,
                              text=f"  {letters[i]}.  {opt}  ✗",
                              state="disabled")
            else:
                btn.configure(fg_color=SURFACE2_COLOR, text_color=MUTED_COLOR,
                              hover_color="#232942", border_color="#1C2244",
                              state="disabled")

        if is_correct:
            self.score += 1
            self.quiz_result_label.configure(text="✅  Correct!", text_color=TEAL)
        else:
            self.quiz_result_label.configure(
                text=f"❌  Wrong. The answer was: {correct_text}", text_color=RED)

        self.attempts_data.append({
            'question':       q['question'],
            'correct_answer': correct_text,
            'user_answer':    selected_opt,
            'is_correct':     is_correct
        })

        total = len(self.quizzes)
        self.score_label.configure(text=f"Score: {self.score} / {len(self.answered_set)}")

        if self.current_q_index < total - 1:
            self.next_q_button.configure(state="normal")
        else:
            pct = int((self.score / total) * 100)
            self.quiz_result_label.configure(
                text=f"🎉 Quiz complete! Final score: {self.score}/{total} ({pct}%)",
                text_color=GOLD)

        if len(self.answered_set) == total:
            try:
                title_lbl = getattr(self, 'quiz_source_label', None)
                source_title = title_lbl.cget("text") if title_lbl else "Interactive Quiz"
                if source_title.startswith("☑ MCQ generated on: "):
                    source_title = source_title.replace("☑ MCQ generated on: ", "").rstrip(".")
                
                self.note_id = save_quiz_attempt(
                    self.note_id, self.score, total,
                    self.attempts_data, title=source_title or "Interactive Quiz")
                
                if hasattr(self.app, '_progress_dirty'):
                    self.app._progress_dirty = True
                self.app.set_status(
                    f"Quiz complete — {self.score}/{total} saved to Progress database",
                    state="ok", step="Quiz Attempt → DB Save → Done")
                self.app.after(6000, lambda: self.app.set_status("A.P.E.X. Ready"))
            except Exception as e:
                print(f"Error saving quiz attempt: {e}")
                self.app.set_status(f"Quiz progress save failed: {e}", state="error")
            
            # Show Post-Quiz Analysis Banner
            self._show_post_quiz_analysis()

    def _show_post_quiz_analysis(self):
        if hasattr(self, '_analysis_banner') and self._analysis_banner.winfo_exists():
            self._analysis_banner.destroy()

        wrong_attempts = [a for a in self.attempts_data if not a['is_correct']]
        
        self._analysis_banner = ctk.CTkFrame(self, fg_color="#181D33", corner_radius=12, border_color="#38BDF8" if not wrong_attempts else RED, border_width=1)
        self._analysis_banner.grid(row=5, column=0, sticky="ew", padx=20, pady=(4, 12))
        
        # Move source label to row 6
        self.quiz_source_label.grid(row=6, column=0, pady=(0, 14))

        hdr = ctk.CTkFrame(self._analysis_banner, fg_color="transparent")
        hdr.pack(fill="x", padx=16, pady=(12, 6))
        
        ctk.CTkLabel(
            hdr, text="◈  Post-Quiz Topic Analysis & Weak Areas",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            text_color=GOLD if not wrong_attempts else RED
        ).pack(side="left")

        if wrong_attempts:
            missed_concepts = list(set([a['correct_answer'] for a in wrong_attempts][:4]))
            missed_str = ", ".join(missed_concepts) if missed_concepts else "Core concepts"
            ctk.CTkLabel(
                self._analysis_banner,
                text=f"💡 Weak Topics / Missed Concepts: {missed_str}\nWe've saved this analysis to your Progress dashboard for focused practice.",
                font=ctk.CTkFont(size=13),
                text_color=TEXT_COLOR, justify="left", anchor="w"
            ).pack(fill="x", padx=16, pady=(0, 10))

            btn_frame = ctk.CTkFrame(self._analysis_banner, fg_color="transparent")
            btn_frame.pack(fill="x", padx=16, pady=(0, 14))

            def go_progress():
                self.app.switch_view("progress")
                if hasattr(self.app, 'load_progress'):
                    self.app.load_progress(force_refresh=True)

            ctk.CTkButton(
                btn_frame, text="📊 View in Progress",
                font=ctk.CTkFont(size=12, weight="bold"), height=32,
                fg_color=SURFACE3_COLOR, hover_color="#232942", text_color=GOLD,
                command=go_progress
            ).pack(side="left", padx=(0, 10))

            prompt_explain = f"A.P.E.X., I just finished a quiz and got these answers wrong: {missed_str}. Please explain the concepts clearly and give me a quick mnemonic or trick!"
            ctk.CTkButton(
                btn_frame, text="🤖 Explain Weak Areas",
                font=ctk.CTkFont(size=12, weight="bold"), height=32,
                fg_color=SURFACE3_COLOR, hover_color="#232942", text_color=TEAL,
                command=lambda: self.app.trigger_auto_chat(prompt_explain)
            ).pack(side="left", padx=(0, 10))

            prompt_map = f"A.P.E.X., please generate a conceptual mind map breakdown for the topics where I missed: {missed_str}"
            ctk.CTkButton(
                btn_frame, text="🗺️ Concept Mind Map",
                font=ctk.CTkFont(size=12, weight="bold"), height=32,
                fg_color=SURFACE3_COLOR, hover_color="#232942", text_color=PURPLE,
                command=lambda: self.app.trigger_auto_chat(prompt_map)
            ).pack(side="left")
        else:
            ctk.CTkLabel(
                self._analysis_banner,
                text="🌟 Flawless Mastery! You answered every question correctly on this topic. Your score of 100% is saved in Progress.",
                font=ctk.CTkFont(size=13),
                text_color=TEAL, justify="left", anchor="w"
            ).pack(fill="x", padx=16, pady=(0, 10))

            btn_frame = ctk.CTkFrame(self._analysis_banner, fg_color="transparent")
            btn_frame.pack(fill="x", padx=16, pady=(0, 14))

            def go_progress():
                self.app.switch_view("progress")
                if hasattr(self.app, 'load_progress'):
                    self.app.load_progress(force_refresh=True)

            ctk.CTkButton(
                btn_frame, text="📊 View Topic Mastery in Progress",
                font=ctk.CTkFont(size=12, weight="bold"), height=32,
                fg_color=TEAL, hover_color="#14B8A6", text_color="#000000",
                command=go_progress
            ).pack(side="left")

    def next_question(self):
        if self.current_q_index < len(self.quizzes) - 1:
            self.current_q_index += 1
            self.display_question(self.current_q_index)

    def prev_question(self):
        if self.current_q_index > 0:
            self.current_q_index -= 1
            self.display_question(self.current_q_index)

    def copy_flashcards(self):
        if not self.quizzes: return
        letters = ["A", "B", "C", "D"]
        lines = ["--- A.P.E.X. Generated MCQ Quiz ---\n\n"]
        for i, q in enumerate(self.quizzes, 1):
            lines.append(f"Q{i}: {q['question']}\n")
            for j, opt in enumerate(q['options']):
                marker = "  ← correct" if opt == q['answer'] else ""
                lines.append(f"   {letters[j]}) {opt}{marker}\n")
            lines.append(f"Answer: {q['answer']}\n\n")
        
        self.clipboard_clear()
        self.clipboard_append("".join(lines))

    def export_flashcards(self):
        if not self.quizzes: return
        filepath = fd.asksaveasfilename(
            defaultextension=".txt",
            filetypes=[("Text Files", "*.txt"), ("All Files", "*.*")],
            title="Export Quiz")
        if filepath:
            letters = ["A", "B", "C", "D"]
            with open(filepath, "w", encoding="utf-8") as f:
                f.write("--- A.P.E.X. Generated MCQ Quiz ---\n\n")
                for i, q in enumerate(self.quizzes, 1):
                    f.write(f"Q{i}: {q['question']}\n")
                    for j, opt in enumerate(q['options']):
                        marker = "  ← correct" if opt == q['answer'] else ""
                        f.write(f"   {letters[j]}) {opt}{marker}\n")
                    f.write(f"Answer: {q['answer']}\n\n")
