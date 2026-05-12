import customtkinter as ctk
import threading
import tkinter.filedialog as fd
from App import setup_database, summarize_only, generate_quiz_only
import os
from customtkinter import filedialog
import fitz
import docx
import time
import ctypes
import tkinter as tk

try:
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("APEX.LearningAssistant.v2")
except Exception:
    pass

# --- Theme Configuration ---
ctk.set_appearance_mode("Dark")
BG_COLOR = "#0A0C12"
SURFACE_COLOR = "#111420"
SURFACE2_COLOR = "#181D2E"
GOLD = "#F5C842"
TEAL = "#2DD4BF"
PURPLE = "#8B5CF6"
RED = "#F87171"
TEXT_COLOR = "#E8EAF0"
MUTED_COLOR = "#6B7280"

class LearningAssistantApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        # Window Setup
        self.title("A.P.E.X. - Artificial Processing Educational eXpert")
        self.geometry("1100x800")
        self.configure(fg_color=BG_COLOR)
        
        try:
            self._icon_img = tk.PhotoImage(file="icon.png")
            self.iconphoto(True, self._icon_img)
        except Exception:
            pass

        # --- Screen Split (Grid) ---
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)

        # --- State ---
        self.current_view = "summary"
        self.current_quizzes = []
        self.current_q_index = 0
        self.score = 0
        self.answered_set = set()
        self.current_note_id = None

        # ==========================================
        # 1. LEFT SIDEBAR
        # ==========================================
        self.sidebar = ctk.CTkFrame(self, width=240, corner_radius=0, fg_color=SURFACE_COLOR, border_color="#1E1E35", border_width=1)
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_rowconfigure(6, weight=1)

        # Logo
        self.logo_label = ctk.CTkLabel(self.sidebar, text="✦ A.P.E.X.", font=ctk.CTkFont(family="Segoe UI", size=28, weight="bold"), text_color=TEXT_COLOR)
        self.logo_label.grid(row=0, column=0, padx=24, pady=(30, 20), sticky="w")

        # Nav Buttons
        self.nav_summary = ctk.CTkButton(self.sidebar, text="✨ AI Summary", font=ctk.CTkFont(size=14, weight="bold"), fg_color=SURFACE2_COLOR, hover_color="#232942", text_color=GOLD, anchor="w", height=44, command=lambda: self.switch_view("summary"))
        self.nav_summary.grid(row=1, column=0, padx=16, pady=6, sticky="ew")

        self.nav_mcq = ctk.CTkButton(self.sidebar, text="◈ MCQ Quiz", font=ctk.CTkFont(size=14, weight="bold"), fg_color="transparent", hover_color="#232942", text_color=MUTED_COLOR, anchor="w", height=44, command=lambda: self.switch_view("mcq"))
        self.nav_mcq.grid(row=2, column=0, padx=16, pady=6, sticky="ew")

        # Settings Section
        self.settings_label = ctk.CTkLabel(self.sidebar, text="SETTINGS", font=ctk.CTkFont(size=11, weight="bold"), text_color=MUTED_COLOR)
        self.settings_label.grid(row=3, column=0, padx=24, pady=(40, 0), sticky="w")

        self.length_label = ctk.CTkLabel(self.sidebar, text="Summary Length: Normal", font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"), text_color=TEXT_COLOR)
        self.length_label.grid(row=4, column=0, padx=24, pady=(15, 0), sticky="w")

        self.length_slider = ctk.CTkSlider(self.sidebar, from_=10, to=500, button_color=GOLD, progress_color=GOLD, command=self.update_slider_text)
        self.length_slider.set(150)
        self.length_slider.grid(row=5, column=0, padx=20, pady=(10, 20), sticky="ew")

        # ==========================================
        # 2. MAIN CONTAINER
        # ==========================================
        self.main_container = ctk.CTkFrame(self, fg_color="transparent")
        self.main_container.grid(row=0, column=1, sticky="nsew")
        self.main_container.grid_rowconfigure(1, weight=1)
        self.main_container.grid_columnconfigure(0, weight=1)

        # Top Bar
        self.topbar = ctk.CTkFrame(self.main_container, height=64, fg_color=SURFACE_COLOR, corner_radius=0, border_color="#1E1E35", border_width=1)
        self.topbar.grid(row=0, column=0, sticky="ew")
        self.topbar.pack_propagate(False)
        
        self.topbar_title = ctk.CTkLabel(self.topbar, text="Study Notes & Summary", font=ctk.CTkFont(family="Segoe UI", size=22, weight="bold"), text_color=TEXT_COLOR)
        self.topbar_title.pack(side="left", padx=30, pady=18)

        # Output Area (Overlapping Frames)
        self.output_container = ctk.CTkFrame(self.main_container, fg_color="transparent")
        self.output_container.grid(row=1, column=0, sticky="nsew", padx=30, pady=24)
        self.output_container.grid_rowconfigure(0, weight=1)
        self.output_container.grid_columnconfigure(0, weight=1)

        # --- Summary Frame ---
        self.summary_frame = ctk.CTkFrame(self.output_container, fg_color=SURFACE_COLOR, corner_radius=16, border_color="#1E1E35", border_width=1)
        self.summary_frame.grid(row=0, column=0, sticky="nsew")
        self.summary_frame.grid_rowconfigure(0, weight=1)
        self.summary_frame.grid_columnconfigure(0, weight=1)

        self.textbox_summary = ctk.CTkTextbox(self.summary_frame, fg_color="transparent", text_color=TEXT_COLOR, font=ctk.CTkFont(family="Segoe UI", size=17, slant="italic"), wrap="word", spacing1=10, spacing2=5, spacing3=10)
        self.textbox_summary.grid(row=0, column=0, sticky="nsew", padx=24, pady=24)
        self.textbox_summary.insert("1.0", "Welcome to A.P.E.X. ✦\n\n1. Paste your notes or upload a document below.\n2. Click '✨ Summarize' to generate key insights.\n3. Click '◈ Generate MCQ' to build a quiz.\n\nThe AI outputs will appear right here.")

        # --- MCQ Frame ---
        self.mcq_frame = ctk.CTkScrollableFrame(self.output_container, fg_color=SURFACE_COLOR, corner_radius=16, border_color="#1E1E35", border_width=1)
        self.mcq_frame.grid(row=0, column=0, sticky="nsew")
        self.build_mcq_ui()

        # Bring summary to front initially
        self.summary_frame.tkraise()

        # ==========================================
        # 3. BOTTOM INPUT BAR
        # ==========================================
        self.input_bar = ctk.CTkFrame(self.main_container, fg_color=SURFACE_COLOR, corner_radius=16, border_color="#1E1E35", border_width=1)
        self.input_bar.grid(row=2, column=0, sticky="ew", padx=30, pady=(0, 30))
        self.input_bar.grid_columnconfigure(1, weight=1)

        self.upload_btn = ctk.CTkButton(self.input_bar, text="📂", font=ctk.CTkFont(size=20), width=50, height=50, corner_radius=12, fg_color=SURFACE2_COLOR, hover_color="#232942", text_color=TEXT_COLOR, command=self.process_file_upload)
        self.upload_btn.grid(row=0, column=0, padx=(12, 8), pady=12)

        self.textbox_input = ctk.CTkTextbox(self.input_bar, height=80, fg_color=SURFACE2_COLOR, text_color=TEXT_COLOR, font=ctk.CTkFont(family="Segoe UI", size=15, weight="bold"), corner_radius=12, border_color="#1E1E35", border_width=1)
        self.textbox_input.grid(row=0, column=1, padx=4, pady=12, sticky="ew")

        self.action_frame = ctk.CTkFrame(self.input_bar, fg_color="transparent")
        self.action_frame.grid(row=0, column=2, padx=(8, 12), pady=12)

        self.summarize_button = ctk.CTkButton(self.action_frame, text="✨ Summarize", font=ctk.CTkFont(size=13, weight="bold"), fg_color=GOLD, hover_color="#E8A020", text_color="#000000", width=140, height=38, corner_radius=8, command=self.start_summarize)
        self.summarize_button.pack(pady=(0, 8))

        self.quiz_button = ctk.CTkButton(self.action_frame, text="◈ Generate MCQ", font=ctk.CTkFont(size=13, weight="bold"), fg_color=PURPLE, hover_color="#6D28D9", text_color="#FFFFFF", width=140, height=38, corner_radius=8, command=self.start_quiz)
        self.quiz_button.pack()

    def build_mcq_ui(self):
        self.mcq_frame.grid_columnconfigure(0, weight=1)
        
        # Header Row
        self.mcq_header = ctk.CTkFrame(self.mcq_frame, fg_color="transparent")
        self.mcq_header.grid(row=0, column=0, sticky="ew", padx=30, pady=(30, 10))
        
        self.quiz_counter_label = ctk.CTkLabel(self.mcq_header, text="Question  —  / —", font=ctk.CTkFont(size=14, weight="bold"), text_color=MUTED_COLOR)
        self.quiz_counter_label.pack(side="left")
        
        self.score_label = ctk.CTkLabel(self.mcq_header, text="Score: 0 / 0", font=ctk.CTkFont(size=14, weight="bold"), text_color=TEAL)
        self.score_label.pack(side="right")
        
        # Question Label
        self.quiz_question_label = ctk.CTkLabel(self.mcq_frame, text="Generate a quiz below to begin.", font=ctk.CTkFont(family="Segoe UI", size=20, weight="bold"), text_color=TEXT_COLOR, wraplength=700, justify="left")
        self.quiz_question_label.grid(row=1, column=0, sticky="w", padx=30, pady=(10, 30))
        
        # Options Frame
        self.options_frame = ctk.CTkFrame(self.mcq_frame, fg_color="transparent")
        self.options_frame.grid(row=2, column=0, sticky="ew", padx=30)
        self.options_frame.grid_columnconfigure(0, weight=1)
        
        self.option_buttons = []
        for letter in ["A", "B", "C", "D"]:
            btn = ctk.CTkButton(self.options_frame, text=f"{letter}.  ---", anchor="w", font=ctk.CTkFont(family="Segoe UI", size=16, weight="bold"), fg_color=SURFACE2_COLOR, hover_color="#232942", text_color=TEXT_COLOR, corner_radius=12, height=54, state="disabled", border_color="#1E1E35", border_width=1)
            btn.pack(fill="x", pady=6)
            self.option_buttons.append(btn)
            
        # Result Label
        self.quiz_result_label = ctk.CTkLabel(self.mcq_frame, text="", font=ctk.CTkFont(size=15, weight="bold"), text_color=TEAL)
        self.quiz_result_label.grid(row=3, column=0, pady=(20, 0))
        
        # Bottom Nav
        self.mcq_nav = ctk.CTkFrame(self.mcq_frame, fg_color="transparent")
        self.mcq_nav.grid(row=4, column=0, sticky="ew", padx=30, pady=24)
        
        self.prev_q_button = ctk.CTkButton(self.mcq_nav, text="← Prev", font=ctk.CTkFont(size=14, weight="bold"), width=120, height=40, fg_color=SURFACE2_COLOR, hover_color="#232942", text_color=TEXT_COLOR, corner_radius=10, command=self.prev_question, state="disabled")
        self.prev_q_button.pack(side="left")
        
        self.next_q_button = ctk.CTkButton(self.mcq_nav, text="Next →", font=ctk.CTkFont(size=14, weight="bold"), width=120, height=40, fg_color=TEAL, hover_color="#14B8A6", text_color="#000000", corner_radius=10, command=self.next_question, state="disabled")
        self.next_q_button.pack(side="right")
        
        self.export_button = ctk.CTkButton(self.mcq_nav, text="↓ Export Quiz", font=ctk.CTkFont(size=13, weight="bold"), width=120, height=40, fg_color="transparent", hover_color=SURFACE2_COLOR, text_color=MUTED_COLOR, border_color=MUTED_COLOR, border_width=1, corner_radius=10, command=self.export_flashcards)
        self.export_button.pack(side="right", padx=16)

        # Source Label
        self.quiz_source_label = ctk.CTkLabel(self.mcq_frame, text="", font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"), text_color=MUTED_COLOR)
        self.quiz_source_label.grid(row=5, column=0, pady=10)

    # ==========================================
    # UI ANIMATIONS & SWITCHING
    # ==========================================
    def switch_view(self, view):
        if self.current_view == view:
            return
            
        self.current_view = view
        
        if view == "summary":
            self.nav_summary.configure(fg_color=SURFACE2_COLOR, text_color=GOLD)
            self.nav_mcq.configure(fg_color="transparent", text_color=MUTED_COLOR)
            self.topbar_title.configure(text="Study Notes & Summary")
            self.slide_in(self.summary_frame)
        else:
            self.nav_summary.configure(fg_color="transparent", text_color=MUTED_COLOR)
            self.nav_mcq.configure(fg_color=SURFACE2_COLOR, text_color=PURPLE)
            self.topbar_title.configure(text="Interactive MCQ Quiz")
            self.slide_in(self.mcq_frame)
            
    def slide_in(self, frame):
        """Creates a smooth slide-in animation for switching views."""
        frame.tkraise()
        # Animate the padding to slide it down slightly
        def step(current_y):
            if current_y <= 0:
                frame.grid(row=0, column=0, sticky="nsew", padx=0, pady=0)
                return
            frame.grid(row=0, column=0, sticky="nsew", padx=0, pady=(current_y, 0))
            self.after(16, step, current_y - 6)
        
        step(40)

    def update_slider_text(self, value):
        if value < 100:
            self.length_label.configure(text=f"Summary Length: Short ({int(value)}t)")
        elif value < 260:
            self.length_label.configure(text=f"Summary Length: Normal ({int(value)}t)")
        else:
            self.length_label.configure(text=f"Summary Length: Detailed ({int(value)}t)")

    # ==========================================
    # APP LOGIC
    # ==========================================
    def process_file_upload(self):
        filepath = filedialog.askopenfilename(
            title="Select a Study Document",
            filetypes=[("PDF Files", "*.pdf"), ("Word Documents", "*.docx"), ("Text Files", "*.txt"), ("All Files", "*.*")]
        )
        if not filepath: return
            
        ext = os.path.splitext(filepath)[1].lower()
        extracted_text = ""
        
        try:
            self.upload_btn.configure(text="⏳", state="disabled")
            self.update() 
            
            if ext == ".pdf":
                doc = fitz.open(filepath)
                for page in doc:
                    extracted_text += page.get_text()
                doc.close()
            elif ext == ".docx":
                doc = docx.Document(filepath)
                for para in doc.paragraphs:
                    extracted_text += para.text + "\n"
            elif ext == ".txt":
                with open(filepath, "r", encoding="utf-8") as f:
                    extracted_text = f.read()
            else:
                extracted_text = "Error: Unsupported file format. Please upload a PDF, DOCX, or TXT."
                
            self.textbox_input.delete("1.0", "end")
            self.textbox_input.insert("1.0", extracted_text.strip())
            
        except Exception as e:
            self.textbox_input.delete("1.0", "end")
            self.textbox_input.insert("1.0", f"Error reading file: {str(e)}")
        finally:
            self.upload_btn.configure(text="📂", state="normal")

    def start_summarize(self):
        raw_text = self.textbox_input.get("1.0", "end-1c").strip()
        if len(raw_text) < 50:
            self.switch_view("summary")
            self.textbox_summary.delete("1.0", "end")
            self.textbox_summary.insert("1.0", "⚠️ Text is too short. Paste at least a full paragraph into the input bar.")
            return

        # Auto-switch to Summary view
        self.switch_view("summary")
        self.summarize_button.configure(text="⏳ Summarizing...", state="disabled")
        self.textbox_summary.delete("1.0", "end")
        self.textbox_summary.insert("1.0", "Generating summary, please wait...\n\nAnalyzing your document...")
        self.current_note_id = None

        threading.Thread(target=self._run_summarize, args=(raw_text,), daemon=True).start()

    def _run_summarize(self, raw_text):
        try:
            target_length = int(self.length_slider.get())
            note_id, summary = summarize_only(raw_text, target_length)
            self.after(0, self._summarize_success, note_id, summary)
        except Exception as e:
            self.after(0, self._summarize_error, str(e))

    def _summarize_success(self, note_id, summary):
        self.current_note_id = note_id
        self.textbox_summary.delete("1.0", "end")
        self.textbox_summary.insert("1.0", summary)
        self.summarize_button.configure(text="✨ Summarize", state="normal")

    def _summarize_error(self, error_msg):
        self.textbox_summary.delete("1.0", "end")
        self.textbox_summary.insert("1.0", f"Error: {error_msg}")
        self.summarize_button.configure(text="✨ Summarize", state="normal")

    def start_quiz(self):
        summary_text = self.textbox_summary.get("1.0", "end-1c").strip()
        raw_text     = self.textbox_input.get("1.0", "end-1c").strip()

        # Switch to MCQ view so the user can see what's happening
        self.switch_view("mcq")

        if summary_text and not summary_text.startswith("Error") and not summary_text.startswith("Welcome"):
            source_text  = summary_text
            source_label = "💬  Generating MCQ from AI Summary..."
            source_done  = "✅  MCQ generated from: AI Summary"
        elif raw_text:
            source_text  = raw_text
            source_label = "📝  Generating MCQ from Raw Input..."
            source_done  = "✅  MCQ generated from: Raw Input"
        else:
            self.quiz_source_label.configure(text="⚠️  Please paste text or generate a summary first.")
            return

        self.quiz_source_label.configure(text=source_label)
        self.quiz_button.configure(text="⏳ Generating...", state="disabled")
        self._reset_mcq_panel()

        threading.Thread(target=self._run_quiz, args=(source_text, self.current_note_id, source_done), daemon=True).start()

    def _run_quiz(self, text, note_id, source_done_label):
        try:
            quizzes = generate_quiz_only(text, note_id=note_id)
            self.after(0, self._quiz_success, quizzes, source_done_label)
        except Exception as e:
            self.after(0, self._quiz_error, str(e))

    def _quiz_success(self, quizzes, source_done_label):
        self.quiz_button.configure(text="◈ Generate MCQ", state="normal")
        self.quiz_source_label.configure(text=source_done_label)
        if quizzes:
            self.load_quiz(quizzes)
        else:
            self.quiz_question_label.configure(text="⚠️ Could not generate questions. Try more detailed text.")

    def _quiz_error(self, error_msg):
        self.quiz_button.configure(text="◈ Generate MCQ", state="normal")
        self.quiz_source_label.configure(text=f"❌  Error: {error_msg}")
        self.quiz_question_label.configure(text=f"Error: {error_msg}")

    def _reset_mcq_panel(self):
        self.current_quizzes = []
        self.current_q_index = 0
        self.score = 0
        self.answered_set = set()
        self.quiz_counter_label.configure(text="Question  —  / —")
        self.score_label.configure(text="Score: 0 / 0")
        self.quiz_question_label.configure(text="Generating questions, please wait...")
        self.quiz_result_label.configure(text="")
        for btn in self.option_buttons:
            btn.configure(text="  —", state="disabled", fg_color=SURFACE2_COLOR, text_color=MUTED_COLOR, border_color="#1E1E35")
        self.next_q_button.configure(state="disabled")
        self.prev_q_button.configure(state="disabled")

    def load_quiz(self, quizzes):
        self.current_quizzes = quizzes
        self.current_q_index = 0
        self.score = 0
        self.answered_set = set()
        self.display_question(0)

    def display_question(self, index):
        already_answered = index in self.answered_set
        q = self.current_quizzes[index]
        total = len(self.current_quizzes)
        answered_count = len(self.answered_set)

        self.quiz_counter_label.configure(text=f"Question  {index + 1}  /  {total}")
        self.score_label.configure(text=f"Score: {self.score} / {answered_count}")
        self.quiz_question_label.configure(text=f"Q{index + 1}: {q['question']}")
        self.quiz_result_label.configure(text="")

        letters = ["A", "B", "C", "D"]
        for i, btn in enumerate(self.option_buttons):
            opt_text = q['options'][i] if i < len(q['options']) else "---"
            btn.configure(
                text=f"  {letters[i]}.  {opt_text}",
                state="disabled" if already_answered else "normal",
                fg_color=SURFACE2_COLOR,
                text_color=TEXT_COLOR,
                hover_color="#232942",
                border_color="#1E1E35",
                command=lambda idx=i: self.check_answer(idx)
            )

        self.prev_q_button.configure(state="normal" if index > 0 else "disabled")
        self.next_q_button.configure(state="normal" if (already_answered and index < total - 1) else "disabled")

    def check_answer(self, selected_idx):
        if self.current_q_index in self.answered_set:
            return
        self.answered_set.add(self.current_q_index)

        q = self.current_quizzes[self.current_q_index]
        correct_text = q['answer']
        letters = ["A", "B", "C", "D"]

        for i, btn in enumerate(self.option_buttons):
            opt = q['options'][i]
            if opt == correct_text:
                btn.configure(fg_color="#10AC84", text_color="#000000", hover_color="#10AC84", border_color="#10AC84", text=f"  {letters[i]}.  {opt}  ✓")
            elif i == selected_idx:
                btn.configure(fg_color="#4A1A1A", text_color=RED, hover_color="#4A1A1A", border_color=RED, text=f"  {letters[i]}.  {opt}  ✗")
            btn.configure(state="disabled")

        if q['options'][selected_idx] == correct_text:
            self.score += 1
            self.quiz_result_label.configure(text="✅  Correct!", text_color=TEAL)
        else:
            self.quiz_result_label.configure(text=f"❌  Wrong. The answer was: {correct_text}", text_color=RED)

        total = len(self.current_quizzes)
        answered_count = len(self.answered_set)
        self.score_label.configure(text=f"Score: {self.score} / {answered_count}")

        if self.current_q_index < total - 1:
            self.next_q_button.configure(state="normal")
        else:
            pct = int((self.score / total) * 100)
            self.quiz_result_label.configure(text=f"🎉 Quiz complete! Final score: {self.score}/{total} ({pct}%)", text_color=GOLD)

    def next_question(self):
        if self.current_q_index < len(self.current_quizzes) - 1:
            self.current_q_index += 1
            self.display_question(self.current_q_index)

    def prev_question(self):
        if self.current_q_index > 0:
            self.current_q_index -= 1
            self.display_question(self.current_q_index)

    def export_flashcards(self):
        if not self.current_quizzes: return
        filepath = fd.asksaveasfilename(defaultextension=".txt", filetypes=[("Text Files", "*.txt"), ("All Files", "*.*")], title="Export Quiz")
        if filepath:
            letters = ["A", "B", "C", "D"]
            with open(filepath, "w", encoding="utf-8") as f:
                f.write("--- A.P.E.X. Generated MCQ Quiz ---\n\n")
                for i, q in enumerate(self.current_quizzes, 1):
                    f.write(f"Q{i}: {q['question']}\n")
                    for j, opt in enumerate(q['options']):
                        marker = "  ← correct" if opt == q['answer'] else ""
                        f.write(f"   {letters[j]}) {opt}{marker}\n")
                    f.write(f"Answer: {q['answer']}\n\n")

if __name__ == "__main__":
    import SplashScreen
    splash = SplashScreen.SplashWindow()
    splash.mainloop()