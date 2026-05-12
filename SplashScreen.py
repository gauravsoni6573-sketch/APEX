"""
SplashScreen.py — A.P.E.X. Loading Screen  (HD  960 × 540)
============================================================
Shown while heavy models (transformers, spaCy) are loaded in the background.
The CMD/console window is fully suppressed when launched via pythonw.exe.

Resolution: 960 × 540  (16 : 9 — exactly half of 1080 p)
Hardware cost: none — pure tkinter canvas vector drawing, no bitmaps / GPU.
"""

import tkinter as tk
import threading
import math
import time
import ctypes

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

try:
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("APEX.LearningAssistant.v2")
except Exception:
    pass


# ═══════════════════════════════════════════════════════════════════════════════
#  Palette
# ═══════════════════════════════════════════════════════════════════════════════
BG          = "#0B0B13"   # Near-black
PANEL_L     = "#0F0F1C"   # Left-panel surface
PANEL_R     = "#11111E"   # Right-panel surface
BORDER      = "#1E1E35"   # Subtle border
ACCENT      = "#3B82F6"   # Bright blue
ACCENT2     = "#6D28D9"   # Purple
ACCENT3     = "#06B6D4"   # Cyan highlight
TEXT_HI     = "#F0F4FF"   # Bright white
TEXT_MID    = "#7A85A0"   # Muted
TEXT_DIM    = "#2E3150"   # Very dim
GREEN       = "#10AC84"   # Success
BAR_TRACK   = "#181828"
GRID_COL    = "#13132A"   # Background grid lines


# ═══════════════════════════════════════════════════════════════════════════════
#  Canvas helpers
# ═══════════════════════════════════════════════════════════════════════════════

def _rrect(cv, x1, y1, x2, y2, r, **kw):
    """Draw a smooth rounded rectangle on *cv*."""
    pts = [
        x1+r, y1,   x2-r, y1,
        x2,   y1,   x2,   y1+r,
        x2,   y2-r, x2,   y2,
        x2-r, y2,   x1+r, y2,
        x1,   y2,   x1,   y2-r,
        x1,   y1+r, x1,   y1,
    ]
    return cv.create_polygon(pts, smooth=True, **kw)


def _hex_points(cx, cy, size):
    """Return flat-topped regular hexagon vertices as a flat list."""
    pts = []
    for k in range(6):
        ang = math.radians(60 * k - 30)
        pts += [cx + size * math.cos(ang),
                cy + size * math.sin(ang)]
    return pts


def _lerp_colour(c1_hex, c2_hex, t):
    """Linear interpolate between two #RRGGBB colours, return #RRGGBB."""
    r1, g1, b1 = int(c1_hex[1:3],16), int(c1_hex[3:5],16), int(c1_hex[5:7],16)
    r2, g2, b2 = int(c2_hex[1:3],16), int(c2_hex[3:5],16), int(c2_hex[5:7],16)
    r = int(r1 + (r2-r1)*t)
    g = int(g1 + (g2-g1)*t)
    b = int(b1 + (b2-b1)*t)
    return f"#{r:02x}{g:02x}{b:02x}"


# ═══════════════════════════════════════════════════════════════════════════════
#  SplashWindow
# ═══════════════════════════════════════════════════════════════════════════════
class SplashWindow(tk.Tk):

    W,  H  = 960, 540       # HD  16:9
    DIV    = 380            # x-position of left/right divider

    def __init__(self):
        super().__init__()
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.configure(bg=BG)

        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        self.geometry(f"{self.W}x{self.H}+{(sw-self.W)//2}+{(sh-self.H)//2}")

        try:
            self._icon_img = tk.PhotoImage(file="icon.png")
            self.iconphoto(True, self._icon_img)
        except Exception:
            pass

        try:
            self.attributes("-alpha", 0.97)
        except Exception:
            pass

        self.cv = tk.Canvas(self, width=self.W, height=self.H,
                            bg=BG, highlightthickness=0)
        self.cv.pack(fill="both", expand=True)

        # ── animation state ────────────────────────────────────────────
        self._progress    = 0.0
        self._target_prog = 0.0
        self._angle       = 0        # spinner / ring rotation
        self._pulse       = 0.0      # hex-ring pulse (0→2π)
        self._status_text = "Initialising…"
        self._done        = False
        self._bar_fill_id = None
        self._dot_ids     = []
        self._dot_lbls    = []
        self._dot_lines   = []       # connector lines between dots

        self._draw_static_ui()
        self._animate()
        threading.Thread(target=self._load_everything, daemon=True).start()

    # ──────────────────────────────────────────────────────────────────
    #  Static UI  (drawn once at startup)
    # ──────────────────────────────────────────────────────────────────
    def _draw_static_ui(self):
        cv = self.cv
        W, H, DIV = self.W, self.H, self.DIV

        # ── Outer card border ─────────────────────────────────────────
        _rrect(cv, 1, 1, W-1, H-1, 14, fill=PANEL_R, outline=BORDER, width=1)

        # ── Left panel background ──────────────────────────────────────
        cv.create_rectangle(1, 1, DIV, H-1, fill=PANEL_L, outline="")

        # ── Background dot-grid (left panel only) ─────────────────────
        for gx in range(24, DIV, 24):
            for gy in range(24, H, 24):
                cv.create_oval(gx-1, gy-1, gx+1, gy+1,
                               fill=GRID_COL, outline="")

        # ── Vertical divider with glow ─────────────────────────────────
        for off, alpha in [(2, 0.03), (1, 0.09), (0, 0.25)]:
            col = _lerp_colour(PANEL_L, ACCENT, alpha)
            cv.create_line(DIV-off, 20, DIV-off, H-20,
                           fill=col, width=1)
        cv.create_line(DIV, 20, DIV, H-20, fill="#2A3B5A", width=1)

        # ── Gradient accent bar across top of left panel ──────────────
        BAR_H = 4
        steps = DIV - 4
        for i in range(steps):
            col = _lerp_colour(ACCENT2, ACCENT, i / steps)
            cv.create_rectangle(2+i, 2, 3+i, 2+BAR_H, fill=col, outline="")

        # ── Thin accent bar top of right panel ────────────────────────
        steps_r = W - DIV - 4
        for i in range(steps_r):
            col = _lerp_colour(ACCENT, ACCENT3, i / steps_r)
            cv.create_rectangle(DIV+2+i, 2, DIV+3+i, 2+BAR_H,
                                fill=col, outline="")

        # ═══════════════════════════════════════════════════════════════
        #  LEFT PANEL — Branding
        # ═══════════════════════════════════════════════════════════════

        # ── Decorative concentric hex rings (static, drawn once) ───────
        cx_hex, cy_hex = DIV // 2, 195
        for ring, (sz, col, w) in enumerate([
            (72, "#1A1A35", 1),
            (56, "#1E2040", 1),
            (40, "#232548", 1),
        ]):
            pts = _hex_points(cx_hex, cy_hex, sz)
            cv.create_polygon(pts, fill="", outline=col, width=w)

        # Inner hex fill
        pts_inner = _hex_points(cx_hex, cy_hex, 38)
        cv.create_polygon(pts_inner, fill="#0F102A", outline=ACCENT2, width=1)

        # ── Animated ring placeholder (drawn in _animate) ──────────────
        self._ring_id = cv.create_arc(
            cx_hex-46, cy_hex-46, cx_hex+46, cy_hex+46,
            start=0, extent=240,
            outline=ACCENT, width=2, style="arc"
        )
        self._ring2_id = cv.create_arc(
            cx_hex-36, cy_hex-36, cx_hex+36, cy_hex+36,
            start=180, extent=200,
            outline=ACCENT2, width=1, style="arc"
        )
        self._cx_hex = cx_hex
        self._cy_hex = cy_hex

        # ── A.P.E.X. inside hex ────────────────────────────────────────
        cv.create_text(cx_hex, cy_hex - 8,
                       text="A.P.E.X.",
                       font=("Segoe UI", 16, "bold"),
                       fill=TEXT_HI)
        cv.create_text(cx_hex, cy_hex + 12,
                       text="v2.0",
                       font=("Segoe UI", 8),
                       fill=ACCENT)

        # ── Full name below hex ────────────────────────────────────────
        cv.create_text(cx_hex, cy_hex + 62,
                       text="Artificial Processing",
                       font=("Segoe UI", 11, "bold"),
                       fill=TEXT_HI)
        cv.create_text(cx_hex, cy_hex + 82,
                       text="Educational eXpert",
                       font=("Segoe UI", 11, "bold"),
                       fill=TEXT_HI)

        # ── Separator under title ──────────────────────────────────────
        cv.create_line(40, cy_hex+100, DIV-40, cy_hex+100,
                       fill="#222240", width=1)

        # ── Feature pills (bottom of left panel) ──────────────────────
        pills = ["✦  AI Summariser", "◈  MCQ Generator", "📂  Multi-format"]
        for i, pill in enumerate(pills):
            py = cy_hex + 118 + i * 26
            _rrect(cv, 30, py-10, DIV-30, py+12, 8,
                   fill="#141428", outline="#232348", width=1)
            cv.create_text(cx_hex, py + 1,
                           text=pill,
                           font=("Segoe UI", 9),
                           fill=TEXT_MID)

        # ═══════════════════════════════════════════════════════════════
        #  RIGHT PANEL — Loading progress
        # ═══════════════════════════════════════════════════════════════
        rx = DIV + 20        # right-panel left margin content
        RW = W - DIV - 20    # right-panel usable width

        # ── "Loading…" heading ─────────────────────────────────────────
        cv.create_text(DIV + (W-DIV)//2, 50,
                       text="Loading  A.P.E.X.",
                       font=("Segoe UI", 20, "bold"),
                       fill=TEXT_HI)
        cv.create_text(DIV + (W-DIV)//2, 78,
                       text="Preparing AI models and components…",
                       font=("Segoe UI", 10),
                       fill=TEXT_MID)

        # ── Thin separator ─────────────────────────────────────────────
        cv.create_line(DIV+30, 98, W-30, 98, fill=BORDER, width=1)

        # ── Step indicators (vertical list) ───────────────────────────
        steps_data = [
            ("Database",    "Initialising database schema"),
            ("NLP Engine",  "Loading spaCy language model"),
            ("AI Model",    "Loading transformer (DistilBART)"),
            ("Interface",   "Preparing GUI components"),
        ]
        step_x    = DIV + 50
        step_y0   = 130
        step_gap  = 80
        dot_r     = 10

        self._dot_ids   = []   # list of (oval_id, number_label_id)
        self._dot_lbls  = []   # list of (title_text_id, sub_text_id)

        for i, (title, sub) in enumerate(steps_data):
            sy = step_y0 + i * step_gap

            # Connector line to next step
            if i < len(steps_data) - 1:
                lid = cv.create_line(
                    step_x, sy + dot_r + 2,
                    step_x, sy + step_gap - dot_r - 2,
                    fill="#1A1A30", width=2, dash=(4, 4)
                )
                self._dot_lines.append(lid)

            # Step circle
            dot = cv.create_oval(
                step_x - dot_r, sy - dot_r,
                step_x + dot_r, sy + dot_r,
                fill="#161630", outline="#2A2A50", width=1
            )
            # Step number inside circle
            num_lbl = cv.create_text(step_x, sy,
                                     text=str(i+1),
                                     font=("Segoe UI", 9, "bold"),
                                     fill="#3A3A60")

            # Step title — store ID directly
            title_id = cv.create_text(step_x + dot_r + 16, sy - 7,
                                      text=title,
                                      font=("Segoe UI", 11, "bold"),
                                      fill="#50507A",
                                      anchor="w")
            # Step subtitle — store ID directly
            sub_id = cv.create_text(step_x + dot_r + 16, sy + 10,
                                    text=sub,
                                    font=("Segoe UI", 9),
                                    fill="#303050",
                                    anchor="w")

            self._dot_ids.append((dot, num_lbl))
            self._dot_lbls.append((title_id, sub_id))

        # ── Spinner ────────────────────────────────────────────────────
        sx = W - 70
        sy_spin = 455
        r_spin  = 18
        self._spinner_id = cv.create_arc(
            sx-r_spin, sy_spin-r_spin, sx+r_spin, sy_spin+r_spin,
            start=0, extent=270,
            outline=ACCENT, width=3, style="arc"
        )
        self._sx, self._sy_spin = sx, sy_spin

        # ── Progress bar track ─────────────────────────────────────────
        bx1, by1 = DIV+30, H-72
        bx2, by2 = W-30,   H-52
        _rrect(cv, bx1, by1, bx2, by2, 9, fill=BAR_TRACK, outline="#1A1A30", width=1)
        self._bar  = (bx1+2, by1+2, bx2-2, by2-2)
        self._bar_fill_id = _rrect(cv,
                                   self._bar[0], self._bar[1],
                                   self._bar[0], self._bar[3],
                                   7, fill=ACCENT, outline="")

        # ── Percentage label ───────────────────────────────────────────
        self._pct_id = cv.create_text(DIV+30, H-82,
                                      text="0%",
                                      font=("Segoe UI", 9, "bold"),
                                      fill=ACCENT, anchor="w")

        # ── Status label ───────────────────────────────────────────────
        self._status_id = cv.create_text(W-32, H-82,
                                         text="Initialising…",
                                         font=("Segoe UI", 9),
                                         fill=TEXT_MID, anchor="e")

        # ── Bottom copyright ───────────────────────────────────────────
        cv.create_text(W//2, H-18,
                       text="© A.P.E.X. Educational Assistant  ·  All rights reserved",
                       font=("Segoe UI", 8),
                       fill="#1E1E35")

    # ──────────────────────────────────────────────────────────────────
    #  Animation loop  (~60 fps via 16 ms after())
    # ──────────────────────────────────────────────────────────────────
    def _animate(self):
        if self._done:
            return

        cv = self.cv

        # ── Ease progress bar ──────────────────────────────────────────
        diff = self._target_prog - self._progress
        self._progress += diff * 0.10
        prog = min(self._progress, 1.0)

        # Redraw bar fill
        x1, y1, x2, y2 = self._bar
        fx2 = x1 + (x2 - x1) * prog
        cv.delete(self._bar_fill_id)
        if fx2 > x1 + 14:
            self._bar_fill_id = _rrect(cv, x1, y1, fx2, y2,
                                       7, fill=ACCENT, outline="")
        else:
            self._bar_fill_id = cv.create_rectangle(
                x1, y1, max(x1+1, fx2), y2, fill=ACCENT, outline="")

        # ── Labels ────────────────────────────────────────────────────
        cv.itemconfig(self._pct_id,    text=f"{int(prog*100)}%")
        cv.itemconfig(self._status_id, text=self._status_text)

        # ── Spinner ────────────────────────────────────────────────────
        self._angle = (self._angle + 5) % 360
        cv.itemconfig(self._spinner_id,
                      start=(360 - self._angle) % 360,
                      outline=ACCENT if prog < 1.0 else GREEN)

        # ── Hex-ring pulse ─────────────────────────────────────────────
        self._pulse += 0.04
        pulse_col = _lerp_colour(ACCENT, ACCENT3,
                                 (math.sin(self._pulse) + 1) / 2)
        cv.itemconfig(self._ring_id,
                      start=self._angle * 1.3 % 360,
                      outline=pulse_col)
        cv.itemconfig(self._ring2_id,
                      start=(360 - self._angle) % 360,
                      outline=ACCENT2)

        self.after(16, self._animate)

    # ──────────────────────────────────────────────────────────────────
    #  Step completion helpers
    # ──────────────────────────────────────────────────────────────────
    def _complete_step(self, index):
        """Light up step *index* in green. Thread-safe."""
        def _do():
            cv = self.cv
            dot, num_lbl = self._dot_ids[index]
            title_id, sub_id = self._dot_lbls[index]

            # Fill circle green, replace number with ✓
            cv.itemconfig(dot,     fill="#0D2B22", outline=GREEN, width=2)
            cv.itemconfig(num_lbl, text="✓", fill=GREEN,
                          font=("Segoe UI", 10, "bold"))

            # Brighten title and subtitle directly via stored IDs
            cv.itemconfig(title_id, fill=GREEN)
            cv.itemconfig(sub_id,   fill=TEXT_MID)

            # Turn the connector line solid green (links to previous dot)
            if index > 0:
                cv.itemconfig(self._dot_lines[index - 1],
                              fill=GREEN, dash=())
        self.after(0, _do)

    def _set_status(self, text, progress):
        def _do():
            self._status_text = text
            self._target_prog = progress
        self.after(0, _do)

    # ──────────────────────────────────────────────────────────────────
    #  Background loader
    # ──────────────────────────────────────────────────────────────────
    def _load_everything(self):
        """
        Import each heavy dependency individually so the progress steps
        actually reflect real work.  Wrapped in a top-level try/except so
        any crash is shown on the splash instead of freezing silently.
        """
        try:
            # ── Step 0: Database only (sqlite3 — instant) ─────────────
            self._set_status("Setting up database…", 0.05)
            import sqlite3
            with sqlite3.connect("Progress.db") as conn:
                cur = conn.cursor()
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS Notes (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        original_text TEXT, summary_text TEXT
                    )""")
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS Quizzes (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        note_id INTEGER, question TEXT,
                        answer TEXT, options TEXT,
                        FOREIGN KEY (note_id) REFERENCES Notes(id)
                    )""")
                cur.execute("PRAGMA table_info(Quizzes)")
                if "options" not in [r[1] for r in cur.fetchall()]:
                    cur.execute("ALTER TABLE Quizzes ADD COLUMN options TEXT")
                conn.commit()
            self._set_status("Database ready.", 0.18)
            self._complete_step(0)
            time.sleep(0.25)

            # ── Step 1: NLP engine (spaCy) ────────────────────────────
            self._set_status("Loading NLP engine (spaCy)…", 0.22)
            import spacy
            spacy.load("en_core_web_sm")
            self._set_status("NLP engine ready.", 0.42)
            self._complete_step(1)
            time.sleep(0.25)

            # ── Step 2: AI model (heaviest) ───────────────────────────
            self._set_status("Loading AI summarisation model…", 0.46)
            from transformers import AutoTokenizer, AutoModelForSeq2SeqLM
            _mn = "sshleifer/distilbart-cnn-12-6"
            AutoTokenizer.from_pretrained(_mn)
            AutoModelForSeq2SeqLM.from_pretrained(_mn)
            self._set_status("AI model ready.", 0.80)
            self._complete_step(2)
            time.sleep(0.25)

            # ── Step 3: GUI + App (all cache-hits now) ────────────────
            self._set_status("Preparing interface…", 0.84)
            # Importing App here triggers Summarizer + QuizGenerator imports,
            # but transformers and spaCy are already in sys.modules → instant.
            import App  # type: ignore[import-untyped]
            self._set_status("All systems go! ✦", 1.0)
            self._complete_step(3)
            time.sleep(0.9)

            self.after(0, self._launch_main_app)

        except Exception as exc:
            # Show the error on the splash so it never freezes silently.
            import traceback
            err_short = f"Startup error: {type(exc).__name__}: {exc}"
            err_full  = traceback.format_exc()
            print(err_full)          # visible if run from a terminal
            self.after(0, self._show_error, err_short)

    def _show_error(self, message):
        """Display a fatal error message on the splash and add a Quit button."""
        cv = self.cv
        W, H = self.W, self.H
        # Dark red error panel
        _rrect(cv, 30, H-160, W-30, H-20, 10, fill="#2A0A0A", outline="#FF4444", width=1)
        cv.create_text(W//2, H-130,
                       text="⚠  Failed to start A.P.E.X.",
                       font=("Segoe UI", 13, "bold"),
                       fill="#FF6B6B")
        cv.create_text(W//2, H-105,
                       text=message,
                       font=("Segoe UI", 9),
                       fill="#CC4444",
                       wraplength=W-80)
        cv.create_text(W//2, H-72,
                       text="Make sure you launched via  launcher.bat  (the .venv must be active).",
                       font=("Segoe UI", 9),
                       fill="#885555",
                       wraplength=W-80)
        # Quit button
        quit_btn = tk.Button(self, text="Close",
                             bg="#3A0A0A", fg="#FF6B6B",
                             activebackground="#550A0A",
                             font=("Segoe UI", 10, "bold"),
                             relief="flat", cursor="hand2",
                             command=self.destroy)
        cv.create_window(W//2, H-38, window=quit_btn, width=100, height=28)

    # ──────────────────────────────────────────────────────────────────
    #  Fade-out → hand off to main app
    # ──────────────────────────────────────────────────────────────────
    def _launch_main_app(self):
        self._done = True
        self._fade_out(1.0)

    def _fade_out(self, alpha):
        if alpha <= 0:
            self.destroy()
            self._open_main()
            return
        try:
            self.attributes("-alpha", alpha)
        except Exception:
            pass
        self.after(18, self._fade_out, round(alpha - 0.06, 2))

    def _open_main(self):
        from GUI import LearningAssistantApp
        app = LearningAssistantApp()
        app.mainloop()


# ═══════════════════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    splash = SplashWindow()
    splash.mainloop()
