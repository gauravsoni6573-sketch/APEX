import customtkinter as ctk
import threading
import tkinter.filedialog as fd
from App import setup_database, summarize_only, generate_quiz_only, save_chat_message, get_chat_history, save_quiz_attempt, get_progress_statistics, get_topic_performance, get_weak_areas, get_topic_history
from ChatEngine import chat_engine
from VoiceEngine import voice_engine, MIC_AVAILABLE, detect_language, get_language_instruction, tts_engine, TTS_AVAILABLE
from paths import ICON_PATH
try:
    from WebSearchEngine import web_engine, detect_web_query, WEB_SEARCH_AVAILABLE
except Exception:
    web_engine = None
    WEB_SEARCH_AVAILABLE = False
    def detect_web_query(text): return False, "", 0
import os
from customtkinter import filedialog
import fitz
import docx
import time
import ctypes
import tkinter as tk
from datetime import datetime
from collections import defaultdict
import math

try:
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("APEX.LearningAssistant.v2")
except Exception:
    pass

# ─── Theme ────────────────────────────────────────────────────────────────────
ctk.set_appearance_mode("Dark")

# Monkey-patch CTkButton, CTkOptionMenu, and CTkSwitch for Oppo ColorOS & Apple style frosted glass effect
def _apply_glass_kwargs(kwargs, is_option_menu=False):
    orig_fg = kwargs.get("fg_color", None)
    if is_option_menu:
        if orig_fg not in ["transparent", "#161F38"]:
            kwargs["fg_color"] = "#161F38"
        if "button_color" not in kwargs:
            kwargs["button_color"] = "#24325A"
        if "button_hover_color" not in kwargs:
            kwargs["button_hover_color"] = "#33426D"
        if "dropdown_fg_color" not in kwargs:
            kwargs["dropdown_fg_color"] = "#141C38"
        return

    accent_map = {
        "#3B82F6": ("#1C336E", "#60A5FA", "#2563EB"),
        "#2DD4BF": ("#10403E", "#5EEAD4", "#0D9488"),
        "#8B5CF6": ("#34215E", "#A78BFA", "#7C3AED"),
        "#F5C842": ("#423212", "#FDE047", "#D97706"),
        "#F87171": ("#421A1E", "#FCA5A5", "#DC2626"),
        "#1E284D": ("#1E284D", "#F5C842", "#273463"),      # Active nav home
        "#1E284E": ("#1E284E", "#2DD4BF", "#273463"),      # Active nav history
        "#1E284F": ("#1E284F", "#8B5CF6", "#273463"),      # Active nav progress
        "#1E2850": ("#1E2850", "#3B82F6", "#273463"),      # Active nav about
    }
    if orig_fg in accent_map:
        tint, border, hover = accent_map[orig_fg]
        kwargs["fg_color"] = tint
        if "border_color" not in kwargs:
            kwargs["border_color"] = border
        if "border_width" not in kwargs:
            kwargs["border_width"] = 1.5
        if "hover_color" not in kwargs or kwargs["hover_color"] == "transparent":
            kwargs["hover_color"] = hover
    elif orig_fg in ["transparent", None]:
        kwargs["fg_color"] = "transparent"
        if "border_width" not in kwargs:
            kwargs["border_width"] = 1
            kwargs["border_color"] = "#232F52"
        elif "border_color" not in kwargs:
            kwargs["border_color"] = "#232F52"
        if "hover_color" not in kwargs:
            kwargs["hover_color"] = "#1A223E"
    else:
        kwargs["fg_color"] = "#161F38"
        if "border_color" not in kwargs:
            kwargs["border_color"] = "#33426D"
        if "border_width" not in kwargs:
            kwargs["border_width"] = 1
        if "hover_color" not in kwargs or kwargs["hover_color"] in ["#232942", "transparent"]:
            kwargs["hover_color"] = "#24325A"

_original_button = ctk.CTkButton
class GlassyButton(_original_button):
    def __init__(self, *args, **kwargs):
        _apply_glass_kwargs(kwargs)
        font = kwargs.get("font")
        # Only bump font size for primary nav/action buttons that use CTkFont.
        # Micro buttons (height ≤ 28) and plain-tuple fonts are left untouched
        # so Speak/Export/Copy don't balloon to an oversized size.
        h = kwargs.get("height", 36)
        if font and isinstance(font, ctk.CTkFont) and (not h or int(h) > 28):
            try:
                font.configure(size=font.cget("size") + 1)
            except Exception:
                pass
        super().__init__(*args, **kwargs)

    def configure(self, require_redraw=False, **kwargs):
        if "fg_color" in kwargs or "border_color" in kwargs:
            _apply_glass_kwargs(kwargs)
        super().configure(require_redraw=require_redraw, **kwargs)

ctk.CTkButton = GlassyButton

_original_optionmenu = ctk.CTkOptionMenu
class GlassyOptionMenu(_original_optionmenu):
    def __init__(self, *args, **kwargs):
        _apply_glass_kwargs(kwargs, is_option_menu=True)
        font = kwargs.get("font")
        if font and isinstance(font, ctk.CTkFont):
            try:
                font.configure(size=font.cget("size") + 1)
            except Exception:
                pass
        super().__init__(*args, **kwargs)

    def configure(self, require_redraw=False, **kwargs):
        if "fg_color" in kwargs:
            _apply_glass_kwargs(kwargs, is_option_menu=True)
        super().configure(require_redraw=require_redraw, **kwargs)

ctk.CTkOptionMenu = GlassyOptionMenu

_original_switch = ctk.CTkSwitch
class GlassySwitch(_original_switch):
    def __init__(self, *args, **kwargs):
        kwargs["fg_color"] = "#161F38"
        if "progress_color" not in kwargs:
            kwargs["progress_color"] = "#3B82F6"
        if "button_color" not in kwargs:
            kwargs["button_color"] = "#60A5FA"
        if "button_hover_color" not in kwargs:
            kwargs["button_hover_color"] = "#93C5FD"
        super().__init__(*args, **kwargs)

ctk.CTkSwitch = GlassySwitch
BG_COLOR       = "#07080E"   # deepest background — the "canvas"
SURFACE_COLOR  = "#0D1020"   # elevated card surface
SURFACE2_COLOR = "#141829"   # input fields / inner cards
SURFACE3_COLOR = "#1B2038"   # hover / active tint
GOLD   = "#F5C842"
TEAL   = "#2DD4BF"
PURPLE = "#8B5CF6"
BLUE   = "#3B82F6"
RED    = "#F87171"
GREEN  = "#10B981"           # emerald — success states, update complete, etc.
TEXT_COLOR  = "#E8EAF0"
MUTED_COLOR = "#6B7280"


# ─── Voice Listening Overlay (Siri / Google-style) ───────────────────────────
class VoiceListeningOverlay(tk.Toplevel):
    """
    A frameless floating overlay that shows a Siri/Google-style waveform
    animation while the microphone is recording.

    Layout:
      ┌──────────────────────────────────────────┐
      │   🎙                                      │
      │   ▁▃▅▇▅▃▁  ← animated bars               │
      │   Listening...                            │
      │   [ × Cancel ]                            │
      └──────────────────────────────────────────┘
    """

    W, H       = 340, 210          # overlay size
    BAR_COUNT  = 13                # number of waveform bars
    BAR_W      = 11                # bar width in pixels
    BAR_GAP    = 5                 # gap between bars
    BAR_MAX_H  = 72                # tallest possible bar
    BAR_MIN_H  = 8                 # shortest possible bar

    # Google-style gradient palette (blue → teal → purple → red)
    COLORS = [
        "#4285F4", "#34A853", "#FBBC04", "#EA4335",
        "#8B5CF6", "#2DD4BF", "#4285F4", "#34A853",
        "#FBBC04", "#EA4335", "#8B5CF6", "#2DD4BF", "#4285F4",
    ]

    def __init__(self, parent, on_cancel):
        super().__init__(parent)
        self._on_cancel   = on_cancel
        self._running     = True
        self._phase       = 0.0
        self._dot_phase   = 0
        self._anim_id     = None
        self._dot_anim_id = None

        # ── Window chrome ─────────────────────────────────────────────────
        self.overrideredirect(True)          # frameless
        self.attributes("-topmost", True)
        self.attributes("-alpha", 0.0)       # start transparent for fade-in
        self.configure(bg="#0D1020")

        # ── Position: bottom-centre of parent window ──────────────────────
        self._reposition(parent)

        # ── Shadow border frame ───────────────────────────────────────────
        outer = tk.Frame(self, bg="#1C2244", padx=2, pady=2)
        outer.pack(fill="both", expand=True)

        inner = tk.Frame(outer, bg="#0D1020")
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        # Mic icon
        tk.Label(
            inner, text="🎙",
            font=("Segoe UI", 22),
            bg="#0D1020", fg="#2DD4BF"
        ).pack(pady=(18, 4))

        # Canvas for animated waveform bars
        total_w = self.BAR_COUNT * (self.BAR_W + self.BAR_GAP) - self.BAR_GAP
        self._canvas = tk.Canvas(
            inner,
            width=total_w, height=self.BAR_MAX_H + 4,
            bg="#0D1020", highlightthickness=0
        )
        self._canvas.pack(pady=(4, 0))

        # Create initial bar rectangles
        self._bar_ids = []
        cx = self.BAR_W // 2
        for i in range(self.BAR_COUNT):
            x0 = cx - self.BAR_W // 2
            x1 = cx + self.BAR_W // 2
            y0 = self.BAR_MAX_H // 2
            y1 = self.BAR_MAX_H // 2 + self.BAR_MIN_H
            bar_id = self._canvas.create_rectangle(
                x0, y0, x1, y1,
                fill=self.COLORS[i], outline="",
                tags=("bar",)
            )
            self._bar_ids.append(bar_id)
            cx += self.BAR_W + self.BAR_GAP

        # Listening text with animated dots
        self._text_var = tk.StringVar(master=self, value="Listening")
        tk.Label(
            inner,
            textvariable=self._text_var,
            font=("Segoe UI", 13, "bold"),
            bg="#0D1020", fg="#E8EAF0"
        ).pack(pady=(8, 2))

        tk.Label(
            inner,
            text="Speak now — silence auto-stops",
            font=("Segoe UI", 10),
            bg="#0D1020", fg="#6B7280"
        ).pack(pady=(0, 8))

        # Cancel button
        cancel_btn = tk.Button(
            inner,
            text="✕  Cancel",
            font=("Segoe UI", 10, "bold"),
            bg="#1B2038", fg="#F87171",
            activebackground="#2A1010", activeforeground="#FF8888",
            relief="flat", cursor="hand2",
            padx=14, pady=5,
            command=self._cancel
        )
        cancel_btn.pack(pady=(0, 16))

        # Bind click-outside to cancel
        self.bind("<FocusOut>", lambda e: None)  # keep focus
        self.focus_set()

        # Start animations
        self._fade_in()
        self._animate_bars()
        self._animate_dots()

    def _reposition(self, parent):
        """Place overlay centered horizontally, near the bottom input bar."""
        parent.update_idletasks()
        px = parent.winfo_x()
        py = parent.winfo_y()
        pw = parent.winfo_width()
        ph = parent.winfo_height()

        ox = px + pw // 2 - self.W // 2
        oy = py + ph - self.H - 110   # just above the input bar

        self.geometry(f"{self.W}x{self.H}+{ox}+{oy}")

    # ── Fade-in ──────────────────────────────────────────────────────────────
    def _fade_in(self, alpha=0.0):
        if not self._running:
            return
        alpha = min(alpha + 0.08, 1.0)
        try:
            self.attributes("-alpha", alpha)
        except Exception:
            return
        if alpha < 1.0:
            self.after(18, self._fade_in, alpha)

    def _fade_out(self, alpha=1.0, then=None):
        alpha = max(alpha - 0.12, 0.0)
        try:
            self.attributes("-alpha", alpha)
        except Exception:
            return
        if alpha > 0:
            self.after(18, self._fade_out, alpha, then)
        else:
            if then:
                then()

    # ── Waveform bars animation ───────────────────────────────────────────────
    def _animate_bars(self):
        if not self._running:
            return
        self._phase += 0.18   # speed of animation

        mid = self.BAR_MAX_H // 2
        for i, bar_id in enumerate(self._bar_ids):
            # Each bar has its own sine offset → creates flowing wave effect
            offset = (i / self.BAR_COUNT) * 2 * math.pi
            raw = math.sin(self._phase + offset)  # -1 .. +1
            # Map to bar height: center bar is tallest on peak
            h = self.BAR_MIN_H + int((raw + 1) / 2 * (self.BAR_MAX_H - self.BAR_MIN_H))
            y0 = mid - h // 2
            y1 = mid + h // 2
            x0 = i * (self.BAR_W + self.BAR_GAP)
            x1 = x0 + self.BAR_W
            self._canvas.coords(bar_id, x0, y0, x1, y1)

            # Slight color brightness pulse — peak bars are brighter
            bright = int(100 + (raw + 1) / 2 * 155)  # 100-255
            base = self.COLORS[i].lstrip("#")
            r0, g0, b0 = int(base[0:2], 16), int(base[2:4], 16), int(base[4:6], 16)
            # Blend towards white at peak
            scale = bright / 255
            r = min(255, int(r0 * scale + (255 - r0) * (bright - 100) / 400))
            g = min(255, int(g0 * scale + (255 - g0) * (bright - 100) / 400))
            b = min(255, int(b0 * scale + (255 - b0) * (bright - 100) / 400))
            color = f"#{r:02x}{g:02x}{b:02x}"
            self._canvas.itemconfig(bar_id, fill=color)

        self._anim_id = self.after(38, self._animate_bars)  # ~26 fps

    # ── Dots animation  ───────────────────────────────────────────────────────
    def _animate_dots(self):
        if not self._running:
            return
        dots = ["", ".", "..", "..."][self._dot_phase % 4]
        self._text_var.set(f"Listening{dots}")
        self._dot_phase += 1
        self._dot_anim_id = self.after(500, self._animate_dots)

    # ── Public API ────────────────────────────────────────────────────────────
    def stop(self):
        """Fade out and destroy — called when listening ends."""
        self._running = False
        self._fade_out(then=lambda: self.destroy() if self.winfo_exists() else None)

    def _cancel(self):
        """User pressed Cancel — stop voice engine, then close."""
        self._running = False
        try:
            voice_engine._is_listening = False  # signal engine to stop
        except Exception:
            pass
        self._on_cancel()
        self.destroy()


class LearningAssistantApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        # Set window title immediately so taskbar shows "APEX" instead of default "CTk"
        self.title("APEX")
        try:
            from CrashGuard import CrashGuard
            CrashGuard.setup_crash_guard(self)
        except Exception:
            pass

        try:
            from MacTitleBar import get_windows_work_area
            work_rect = get_windows_work_area()
        except Exception:
            work_rect = None

        scaling = getattr(self, "_get_window_scaling", lambda: 1.0)()
        if callable(scaling):
            scaling = scaling()
        if not scaling or scaling <= 0:
            scaling = 1.0

        if work_rect:
            wx, wy, ww, wh = work_rect
            # Calculate hybrid aspect ratio scaling factor based on device work dimensions
            ratio_w = (ww / scaling) / 1440.0
            ratio_h = (wh / scaling) / 900.0
            self.ui_scale = max(0.75, min(1.25, min(ratio_w, ratio_h)))
            
            # Initial size around 82% of usable work area, never exceeding bounds
            phys_w = min(1180, int(ww * 0.82))
            phys_h = min(820, int(wh * 0.82))
            log_w = int(round(phys_w / scaling))
            log_h = int(round(phys_h / scaling))
            ox = int(round((wx + (ww - phys_w) // 2) / scaling))
            oy = int(round((wy + (wh - phys_h) // 2) / scaling))
        else:
            sw = self.winfo_screenwidth()
            sh = self.winfo_screenheight()
            ratio_w = (sw / scaling) / 1440.0
            ratio_h = (sh / scaling) / 900.0
            self.ui_scale = max(0.75, min(1.25, min(ratio_w, ratio_h)))
            
            phys_w = min(1180, int(sw * 0.82))
            phys_h = min(820, int((sh - 60) * 0.82))
            log_w = int(round(phys_w / scaling))
            log_h = int(round(phys_h / scaling))
            ox = max(0, int(round((sw - phys_w) / 2 / scaling)))
            oy = max(0, int(round((sh - phys_h) / 2 / scaling)))

        self.geometry(f"{log_w}x{log_h}+{ox}+{oy}")
        self.configure(fg_color=BG_COLOR)

        try:
            from paths import RESOURCE_DIR
            import os
            ico_path = os.path.join(RESOURCE_DIR, "icon.ico")
            if os.path.exists(ico_path):
                self.iconbitmap(ico_path)
            else:
                self._icon_img = tk.PhotoImage(file=ICON_PATH)
                self.iconphoto(True, self._icon_img)
        except Exception:
            try:
                self._icon_img = tk.PhotoImage(file=ICON_PATH)
                self.iconphoto(True, self._icon_img)
            except Exception:
                pass

        self.grid_rowconfigure(0, minsize=44, weight=0)   # custom title bar
        self.grid_rowconfigure(1, weight=1)               # main content row
        self.grid_rowconfigure(2, minsize=26, weight=0)   # status bar row
        self.grid_columnconfigure(1, weight=1)

        try:
            from MacTitleBar import setup_mac_title_bar
            self.mac_title_bar = setup_mac_title_bar(self, title="A.P.E.X. — Artificial Processing Educational eXpert", bg="#0B0E1B")
            self.mac_title_bar.grid(row=0, column=0, columnspan=2, sticky="ew")
        except Exception as e:
            print(f"[GUI] TitleBar note: {e}")

        # ── App State ──────────────────────────────────────────────────────────
        self.current_view   = "home"
        # Pre-create reusable font objects immediately now that super().__init__() has
        # registered the Tk root window.  Calling this synchronously here — before any
        # widget creation — guarantees fonts are always cached by the time add_chat_bubble
        # or any other widget builder runs, eliminating the Python 3.14
        # 'Too early to use font: no default root window' RuntimeError.
        self._fonts = {}
        self._init_fonts()
        # _home_subview removed — unified panel shows all sections at once
        self.current_quizzes = []
        self.current_q_index = 0
        self.score           = 0
        self.answered_set    = set()
        self.current_note_id = None
        self.current_file_title = None
        self.current_quiz_attempts_data = []   # Bug fix: init here to avoid AttributeError

        # Output depth level — controls all three features
        # Keys: summary_tokens, chat_tokens, mcq_count
        self._output_level = {"label": "Smart", "summary": 150, "chat": -1, "mcq": 10}

        # ── Chat streaming pipeline ────────────────────────────────────────────
        # _raw_stream_buffer: tokens are written here by the model thread
        #   and consumed by _typewriter_tick on the main thread.  Using a list
        #   as a mutable container avoids thread-safety concerns with str concat.
        self._raw_stream_buffer = []
        self._chat_buffer       = ""     # legacy; kept for _clear_active_bubble
        self._is_typing         = False
        self._chat_done_pending = False
        self._full_ai_response  = ""
        self._typewriter_tick_count = 0  # throttle scroll updates
        self._last_bubble_height    = 0  # skip redundant geometry calls
        self._cached_tb_chars       = 0  # running char count (avoid tb.get)
        self._cached_tb_newlines    = 0  # running newline count

        # ── Thinking animation state ───────────────────────────────────────────
        self._thinking_timer_id  = None  # after() job id for animation frames
        self._thinking_tick_count = 0    # frame counter → cycles dot animation
        self._thinking_tb        = None  # textbox of the thinking bubble

        # ── Lazy-build flags for auxiliary views ──────────────────────────────
        # Views are constructed only when the user first clicks that nav tab,
        # removing hundreds of widget-creation calls from startup.
        self._history_built  = False
        self._progress_built = False
        self._about_built    = False

        # Stop / Resume state
        self._is_stopping       = False
        self._last_chat_prompt  = ""      # stored so Resume can re-fire it

        # Status bar state
        self._status_blink_id  = None
        self._status_blink_on  = True

        # ── Web Mode state ─────────────────────────────────────────────────────
        self._web_mode_active       = False   # True = Web Mode ON
        self._web_mode_btn          = None    # reference to globe toggle button
        self._web_mode_glow_id      = None    # after() id for glow animation
        self._web_mode_glow_phase   = 0
        self._web_auto_suggested    = False   # True when suggestion pill shown
        self._web_suggest_bar       = None    # suggestion pill widget

        # ══════════════════════════════════════════════════════════════════════
        # 1.  LEFT SIDEBAR
        # ══════════════════════════════════════════════════════════════════════
        self.sidebar = ctk.CTkFrame(
            self, width=240, corner_radius=0,
            fg_color=SURFACE_COLOR, border_color="#12172A", border_width=1)
        self.sidebar.grid(row=1, column=0, sticky="nsew")
        self.sidebar.grid_rowconfigure(6, weight=1)

        # Logo
        self.logo_label = ctk.CTkLabel(
            self.sidebar, text="✦ A.P.E.X.",
            font=ctk.CTkFont(family="Segoe UI", size=28, weight="bold"),
            text_color=TEXT_COLOR)
        self.logo_label.grid(row=0, column=0, padx=24, pady=(30, 8), sticky="w")

        # Logo underline divider
        ctk.CTkFrame(self.sidebar, height=1, fg_color="#1B2240").grid(
            row=1, column=0, sticky="ew", padx=16, pady=(0, 18))

        # ─ Nav buttons ─────────────────────────────────────────────────────
        self.nav_home = ctk.CTkButton(
            self.sidebar, text="🏠  Home",
            font=ctk.CTkFont(size=14, weight="bold"),
            fg_color="#1E284D", border_color=GOLD, border_width=1.5, hover_color="#273463",
            text_color=GOLD, anchor="w", height=44, corner_radius=10,
            command=lambda: self.switch_view("home"))
        self.nav_home.grid(row=2, column=0, padx=16, pady=5, sticky="ew")

        self.nav_history = ctk.CTkButton(
            self.sidebar, text="📋  History",
            font=ctk.CTkFont(size=14, weight="bold"),
            fg_color="transparent", border_color="#1C2444", border_width=1, hover_color="#1A223E",
            text_color=MUTED_COLOR, anchor="w", height=44, corner_radius=10,
            command=lambda: self.switch_view("history"))
        self.nav_history.grid(row=3, column=0, padx=16, pady=5, sticky="ew")
        self.nav_history.grid_remove()  # MVP: hidden for presentation build

        self.nav_progress = ctk.CTkButton(
            self.sidebar, text="📊  My Progress",
            font=ctk.CTkFont(size=14, weight="bold"),
            fg_color="transparent", border_color="#1C2444", border_width=1, hover_color="#1A223E",
            text_color=MUTED_COLOR, anchor="w", height=44, corner_radius=10,
            command=lambda: self.switch_view("progress"))
        self.nav_progress.grid(row=4, column=0, padx=16, pady=5, sticky="ew")
        self.nav_progress.grid_remove()  # MVP: hidden for presentation build

        self.nav_about = ctk.CTkButton(
            self.sidebar, text="ℹ️  About A.P.E.X.",
            font=ctk.CTkFont(size=14, weight="bold"),
            fg_color="transparent", border_color="#1C2444", border_width=1, hover_color="#1A223E",
            text_color=MUTED_COLOR, anchor="w", height=44, corner_radius=10,
            command=lambda: self.switch_view("about"))
        self.nav_about.grid(row=5, column=0, padx=16, pady=5, sticky="ew")

        # (Settings section moved to input bar chips)

        # ══════════════════════════════════════════════════════════════════════
        # 2.  MAIN CONTAINER
        # ══════════════════════════════════════════════════════════════════════
        self.main_container = ctk.CTkFrame(self, fg_color="transparent")
        self.main_container.grid(row=1, column=1, sticky="nsew")
        self.main_container.grid_rowconfigure(0, minsize=64, weight=0)
        self.main_container.grid_rowconfigure(1, weight=1)
        self.main_container.grid_rowconfigure(2, minsize=60, weight=0)
        self.main_container.grid_rowconfigure(3, minsize=60, weight=0)
        self.main_container.grid_columnconfigure(0, weight=1)

        # ─ Top Bar ─────────────────────────────────────────────────────────
        self.topbar = ctk.CTkFrame(
            self.main_container, height=64,
            fg_color=SURFACE_COLOR, corner_radius=0,
            border_color="#12172A", border_width=1)
        self.topbar.grid(row=0, column=0, sticky="ew")
        self.topbar.pack_propagate(False)

        self.topbar_title = ctk.CTkLabel(
            self.topbar, text="🏠  Home — Learning Workspace",
            font=ctk.CTkFont(family="Segoe UI", size=22, weight="bold"),
            text_color=TEXT_COLOR)
        self.topbar_title.pack(side="left", padx=30, pady=18)

        # ─ Output area — depth-layer stack ─────────────────────────────────
        self.output_ring = ctk.CTkFrame(
            self.main_container,
            fg_color="#050609",          # darker than BG for depth shadow
            corner_radius=20,
            border_color="#0A0D18", border_width=2)
        self.output_ring.grid(row=1, column=0, sticky="nsew", padx=22, pady=16)
        self.output_ring.grid_rowconfigure(0, weight=1)
        self.output_ring.grid_columnconfigure(0, weight=1)

        self.output_container = ctk.CTkFrame(
            self.output_ring, fg_color="transparent")
        self.output_container.grid(row=0, column=0, sticky="nsew", padx=2, pady=2)
        self.output_container.grid_rowconfigure(0, weight=1)
        self.output_container.grid_columnconfigure(0, weight=1)

        # ══════════════════════════════════════════════════════════════════════
        # HOME PANEL — unified output feed
        # ══════════════════════════════════════════════════════════════════════
        self.home_panel = ctk.CTkFrame(
            self.output_container, fg_color=SURFACE_COLOR,
            corner_radius=18, border_color="#1C2244", border_width=1)
        self.home_panel.grid(row=0, column=0, sticky="nsew")
        self.home_panel.grid_rowconfigure(0, weight=1)   # output scroll — takes all extra space
        self.home_panel.grid_columnconfigure(0, weight=1)

        # ── Scrollable output area (top) ──────────────────────────────────────
        self.output_scroll = ctk.CTkScrollableFrame(
            self.home_panel, fg_color="transparent", corner_radius=0,
            scrollbar_button_color=SURFACE3_COLOR,
            scrollbar_button_hover_color="#2A3060")
        self.output_scroll.grid(row=0, column=0, sticky="nsew", padx=0, pady=0)
        self.output_scroll.grid_columnconfigure(0, weight=1)

        self._auto_scroll_enabled = True

        # ── Robust mouse-wheel / touchpad scroll binding ──────────────────────
        # CTkScrollableFrame only scrolls when the underlying canvas itself
        # receives <MouseWheel>.  Child widgets (CTkTextbox, CTkFrame, CTkLabel
        # etc.) consume the event first so the canvas never sees it — the user
        # can only scroll via the side slider.  Fix: bind a universal handler
        # directly on the canvas and re-bind recursively on every child widget
        # that gets added later (see _bind_scroll_to_widget / add_chat_bubble).
        try:
            canvas = self.output_scroll._parent_canvas
            canvas.bind("<MouseWheel>",   self._on_mousewheel, add="+")  # Windows/macOS
            canvas.bind("<Button-4>",     self._on_mousewheel, add="+")  # Linux scroll-up
            canvas.bind("<Button-5>",     self._on_mousewheel, add="+")  # Linux scroll-down
            self.output_scroll._scrollbar.bind("<B1-Motion>",      self._on_scrollbar_interaction, add="+")
            self.output_scroll._scrollbar.bind("<ButtonRelease-1>", self._on_scrollbar_interaction, add="+")
        except Exception:
            pass

        self.last_summary_text = ""
        self.active_ai_bubble_textbox = None
        self._last_user_prompt = ""   # track last prompt for replay
        self.attached_file_context = None
        self.attachment_bar = None

        # ── Welcome card (shown on startup, hidden after first action) ────────
        self.welcome_card = ctk.CTkFrame(
            self.output_scroll, fg_color=SURFACE2_COLOR,
            corner_radius=14, border_color="#1C2244", border_width=1)
        self.welcome_card.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 8))
        self.welcome_card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            self.welcome_card,
            text="✦  Welcome to A.P.E.X.",
            font=ctk.CTkFont(family="Segoe UI", size=22, weight="bold"),
            text_color=GOLD).grid(row=0, column=0, pady=(20, 6), padx=24, sticky="w")
        ctk.CTkLabel(
            self.welcome_card,
            text="""①  Paste your notes or upload a file — or just type anything below.
②  Say  "summarize this"  to get an AI summary of your notes.
③  Say  "generate mcq"  or  "make a quiz"  to build an interactive quiz.
④  Or just ask any question — I'll answer it directly!

All outputs appear here in one place.""",
            font=ctk.CTkFont(family="Segoe UI", size=15),
            text_color=MUTED_COLOR, justify="left", anchor="w").grid(
            row=1, column=0, padx=28, pady=(0, 20), sticky="w")

        # Initial chat greeting - spoken aloud on startup
        _GREETING = "Hello! I'm APEX. Your learning Assistant."
        self.add_chat_bubble("A.P.E.X.", _GREETING, BLUE, is_user=False, is_greeting=True)
        # Patch welcome card so mouse-wheel scrolls from the very start
        self.after(100, lambda: self._bind_scroll_to_widget(self.welcome_card))
        if TTS_AVAILABLE:
            self.after(1200, lambda: self._speak_response(_GREETING))

        # ── History Frame (lazy — built on first tab click) ──────────────
        self.history_frame = ctk.CTkFrame(
            self.output_container, fg_color=SURFACE_COLOR,
            corner_radius=18, border_color="#1C2244", border_width=1)
        self.history_frame.grid(row=0, column=0, sticky="nsew")
        self.history_frame.grid_rowconfigure(1, weight=1)
        self.history_frame.grid_columnconfigure(0, weight=1)
        # build_history_ui() deferred to first switch_view("history") call

        # ── Progress Frame (lazy — built on first tab click) ─────────────
        self.progress_frame = ctk.CTkFrame(
            self.output_container, fg_color=SURFACE_COLOR,
            corner_radius=18, border_color="#1C2244", border_width=1)
        self.progress_frame.grid(row=0, column=0, sticky="nsew")
        # build_progress_ui() deferred to first switch_view("progress") call

        # ── About Frame (lazy — built on first tab click) ─────────────────
        self.about_frame = ctk.CTkFrame(
            self.output_container, fg_color=SURFACE_COLOR,
            corner_radius=18, border_color="#1C2244", border_width=1)
        self.about_frame.grid(row=0, column=0, sticky="nsew")
        # build_about_ui() deferred to first switch_view("about") call

        # Performance caching & state tracking
        self._history_loaded = False
        self._history_dirty = True
        self._progress_loaded = False
        self._progress_dirty = True

        # Raise home_panel on launch
        self.home_panel.tkraise()

        # ── Proactively preload chat model in background after window shows ──
        # So by the time the user types their first question, Qwen2.5 is ready.
        self.after(800, self._preload_chat_model_bg)

        # ══════════════════════════════════════════════════════════════════════
        # 3.  BOTTOM INPUT BAR  (clean pill layout with model selector & glow)
        # ══════════════════════════════════════════════════════════════════════
        #   Layer 1: outer shadow ring (glow border changes by model)
        self.input_shadow = ctk.CTkFrame(
            self.main_container,
            fg_color="#060810",
            corner_radius=26,
            border_color="#182449", border_width=2)
        self.input_shadow.grid(row=2, column=0, sticky="ew", padx=24, pady=(0, 20))
        self.input_shadow.grid_columnconfigure(0, weight=1)

        #   Layer 2: inner bar — single row sleek pill
        self.input_bar = ctk.CTkFrame(
            self.input_shadow, fg_color=SURFACE_COLOR,
            corner_radius=23, border_color="#2B4FCC", border_width=1)
        self.input_bar.grid(row=0, column=0, sticky="ew", padx=2, pady=2)
        self.input_bar.grid_columnconfigure(1, weight=1)
        # Column 0 = Plus (+) upload, Column 1 = Textbox, Column 2 = Model Selector, Column 3 = Mic, Column 4 = Send

        # Left (+) Upload button
        self.upload_btn = ctk.CTkButton(
            self.input_bar, text="＋",
            font=ctk.CTkFont(size=22, weight="bold"), width=38, height=38, corner_radius=19,
            fg_color=SURFACE2_COLOR, hover_color=SURFACE3_COLOR, text_color=TEXT_COLOR,
            command=self.process_file_upload)
        self.upload_btn.grid(row=0, column=0, padx=(10, 6), pady=8)

        # Center Text input box (transparent, flat inside pill)
        self.textbox_input = ctk.CTkTextbox(
            self.input_bar, height=44,
            fg_color="transparent", text_color=TEXT_COLOR,
            font=ctk.CTkFont(family="Segoe UI", size=15),
            corner_radius=0, border_width=0, activate_scrollbars=False)
        self.textbox_input.grid(row=0, column=1, padx=(4, 6), pady=8, sticky="ew")

        # Key bindings
        self.textbox_input.bind("<Return>",       self._on_input_enter)
        self.textbox_input.bind("<Shift-Return>", lambda e: None)
        self.textbox_input.bind("<FocusIn>",      self._on_focus_in)
        self.textbox_input.bind("<FocusOut>",     self._on_focus_out)
        # Bug fix: intercept paste so copied image/media files are extracted, not pasted as raw path
        self.textbox_input.bind("<<Paste>>",      self._on_paste_intercept)

        # Model / Mode Selector Pill Icon (clean dropdown like 'Pro v')
        self.current_model_choice = "Smart"
        self.model_selector = ctk.CTkOptionMenu(
            self.input_bar,
            values=["Smart", "Pro", "Fast", "Explain"],
            command=self._on_model_selector_change,
            width=100, height=34, corner_radius=17,
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            dropdown_font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            fg_color="#141C38", button_color="#1E2B58", button_hover_color="#3B82F6",
            text_color="#60A5FA")
        self.model_selector.set("Smart")
        self.model_selector.grid(row=0, column=2, padx=(6, 4), pady=8)

        # Mic button
        self.mic_button = ctk.CTkButton(
            self.input_bar, text="🎙",
            font=ctk.CTkFont(size=18), width=38, height=38, corner_radius=19,
            fg_color="transparent", hover_color=SURFACE2_COLOR, text_color=TEAL,
            command=self._start_mic_input)
        self.mic_button.grid(row=0, column=3, padx=(2, 4), pady=8)
        self.mic_button.grid_remove()  # MVP: hidden for presentation build
        if not MIC_AVAILABLE:
            self.mic_button.configure(
                state="disabled", text_color=MUTED_COLOR,
                fg_color="transparent", hover_color="transparent")

        # Send button
        self.send_button = ctk.CTkButton(
            self.input_bar, text="➤",
            font=ctk.CTkFont(size=16, weight="bold"),
            fg_color=BLUE, hover_color="#2563EB", text_color="#FFFFFF",
            width=42, height=38, corner_radius=19, command=self.start_chat)
        self.send_button.grid(row=0, column=4, padx=(4, 6), pady=8)

        # ── 🌐 Web Mode toggle button ──────────────────────────────────────────
        self._web_mode_btn = ctk.CTkButton(
            self.input_bar,
            text="🌐",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            fg_color="#0D1428",
            hover_color="#0D2A18",
            text_color=MUTED_COLOR,
            border_color="#1C2244",
            border_width=1,
            width=36, height=34, corner_radius=10,
            command=self._toggle_web_mode
        )
        self._web_mode_btn.grid(row=0, column=5, padx=(0, 10), pady=8)
        self._web_mode_btn.grid_remove()  # MVP: hidden for presentation build
        if not WEB_SEARCH_AVAILABLE:
            self._web_mode_btn.configure(
                state="disabled", text_color="#2A3050",
                fg_color="transparent"
            )

        self._chip_buttons = {}  # legacy safety
        self.after(50, lambda: self._apply_model_glow(focused=False))

        # ══════════════════════════════════════════════════════════════════════
        # 4.  STATUS BAR  (VS Code-style, full width, row 1 of root grid)
        # ══════════════════════════════════════════════════════════════════════
        self.statusbar = ctk.CTkFrame(
            self, height=26, corner_radius=0,
            fg_color="#060810", border_color="#0D1228", border_width=1)
        self.statusbar.grid(row=2, column=0, columnspan=2, sticky="ew")
        self.statusbar.pack_propagate(False)
        self.statusbar.grid_propagate(False)

        # Blinking indicator dot
        self._status_dot = ctk.CTkLabel(
            self.statusbar, text="●",
            font=ctk.CTkFont(size=10),
            text_color=TEAL, width=16)
        self._status_dot.pack(side="left", padx=(10, 0))

        # Main status text
        self._status_label = ctk.CTkLabel(
            self.statusbar,
            text="✦  A.P.E.X. Ready",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color=TEAL, anchor="w")
        self._status_label.pack(side="left", padx=(4, 20))

        # Step breadcrumb (shows pipeline stages)
        self._status_step = ctk.CTkLabel(
            self.statusbar, text="",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=MUTED_COLOR, anchor="w")
        self._status_step.pack(side="left", padx=(0, 20))

        # Right side: version / mode tag — updates dynamically
        self._statusbar_mode_label = ctk.CTkLabel(
            self.statusbar, text="A.P.E.X. v2.0  ◆  Offline AI",
            font=ctk.CTkFont(family="Segoe UI", size=10),
            text_color="#2A3A5A")
        self._statusbar_mode_label.pack(side="right", padx=14)

        # Separator pill between left and right
        ctk.CTkLabel(
            self.statusbar, text="│",
            font=ctk.CTkFont(size=11),
            text_color="#121828").pack(side="right", padx=4)

        # Output level indicator on right
        self._status_level_label = ctk.CTkLabel(
            self.statusbar, text="⚙  Normal",
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
            text_color=MUTED_COLOR)
        self._status_level_label.pack(side="right", padx=(0, 6))

        # ── Stop Speaking button (right side of status bar) ──────────────────
        self._tts_sep = ctk.CTkLabel(
            self.statusbar, text="│",
            font=ctk.CTkFont(size=11),
            text_color="#121828")
        self._tts_sep.pack(side="right", padx=4)
        self._tts_sep.pack_forget()

        self._stop_tts_btn = ctk.CTkButton(
            self.statusbar,
            text="🔉  Stop Speaking",
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
            fg_color="#1A1040", hover_color="#2D1A6E",
            text_color=PURPLE,
            width=114, height=20, corner_radius=6,
            command=self._stop_speaking_click)
        self._stop_tts_btn.pack(side="right", padx=(0, 2))
        self._stop_tts_btn.pack_forget()

        # ── Stop Listening button (right side of status bar) ─────────────
        self._mic_sep = ctk.CTkLabel(
            self.statusbar, text="│",
            font=ctk.CTkFont(size=11),
            text_color="#121828")
        self._mic_sep.pack(side="right", padx=4)
        self._mic_sep.pack_forget()   # hidden until mic is active

        self._stop_mic_btn = ctk.CTkButton(
            self.statusbar,
            text="🎙  Stop Listening",
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
            fg_color="#0A2A2A", hover_color="#0E3D3A",
            text_color=TEAL,
            width=114, height=20, corner_radius=6,
            command=self._stop_listening_click)
        self._stop_mic_btn.pack(side="right", padx=(0, 2))
        self._stop_mic_btn.pack_forget()   # hidden until mic is active

        # ── Stop / Resume button (right side of status bar) ────────────────
        ctk.CTkLabel(
            self.statusbar, text="│",
            font=ctk.CTkFont(size=11),
            text_color="#121828").pack(side="right", padx=4)

        self._stop_btn = ctk.CTkButton(
            self.statusbar,
            text="⏹  Stop",
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
            fg_color="#3A1010", hover_color="#5A1A1A",
            text_color=RED,
            width=80, height=20, corner_radius=6,
            command=self._on_stop_resume_click)
        self._stop_btn.pack(side="right", padx=(0, 6))
        self._stop_btn.pack_forget()   # hidden until a task is running

        # Bind Alt+F4 / standard close to our cleanup handler
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ══════════════════════════════════════════════════════════════════════════
    # WINDOW CLOSE — clean shutdown of TTS, mic and DB
    # ══════════════════════════════════════════════════════════════════════════
    def _on_close(self):
        """Gracefully stop all background resources before destroying the window.

        Background TTS / mic threads can block indefinitely after a crash, which
        previously caused the window to freeze and required a full laptop restart.
        Fix: run stop() calls in a short-lived daemon thread; if they don't finish
        within 1.5 s we force-exit via os._exit() so the process always terminates.
        """
        import threading as _threading
        import os as _os

        def _do_stop():
            try:
                tts_engine.stop()
            except Exception:
                pass
            try:
                voice_engine.stop_listening()
            except Exception:
                pass

        # Kick off the (potentially blocking) stops on a daemon thread
        stopper = _threading.Thread(target=_do_stop, daemon=True, name="APEX-Shutdown")
        stopper.start()

        # Destroy the window immediately so the UI disappears at once
        try:
            self.destroy()
        except Exception:
            pass

        # Give background threads up to 1.5 s to finish cleanly, then force-quit
        stopper.join(timeout=1.5)
        if stopper.is_alive():
            # Thread is still blocked — force the process to exit
            _os._exit(0)


    # ══════════════════════════════════════════════════════════════════════════
    # FONT CACHE — pre-created after Tk root is fully ready (Python 3.14 safe)
    # ══════════════════════════════════════════════════════════════════════════
    def _init_fonts(self):
        """Pre-create all reusable CTkFont instances once, after the Tk event loop starts.
        Called via self.after(0, self._init_fonts) from __init__ so the Tk root is
        guaranteed to exist. This eliminates 'Too early to use font' crashes on Python 3.14."""
        try:
            self._fonts = {
                "sender_label":    ctk.CTkFont(size=12, weight="bold"),
                "bubble_user":     ctk.CTkFont(family="Segoe UI Semibold", size=16),
                "bubble_greeting": ctk.CTkFont(family="Segoe UI Semibold", size=16),
                "bubble_ai":       ctk.CTkFont(family="Segoe UI", size=15),
                "summary_header":  ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
                "ui_small":        ctk.CTkFont(family="Segoe UI", size=12),
                "ui_small_bold":   ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            }
        except Exception as e:
            print(f"[APEX] Font pre-init warning: {e}")
            self._fonts = {}

    def _font(self, key: str):
        """Safe font accessor — returns cached CTkFont or a safe tuple fallback.

        The tuple form ("family", size, style) is always accepted by Tkinter/CTk
        widgets WITHOUT requiring an active root window, so it is safe to use even
        before the event loop starts.  This prevents the Python 3.14
        RuntimeError: 'Too early to use font: no default root window'.
        """
        if key not in self._fonts:
            # Try to create a proper CTkFont first (works after root is ready)
            _lazy = {
                "sender_label":    dict(size=12, weight="bold"),
                "bubble_user":     dict(family="Segoe UI Semibold", size=15),
                "bubble_greeting": dict(family="Segoe UI Semibold", size=16),
                "bubble_ai":       dict(family="Segoe UI", size=15),
                "summary_header":  dict(family="Segoe UI", size=14, weight="bold"),
                "ui_small":        dict(family="Segoe UI", size=12),
                "ui_small_bold":   dict(family="Segoe UI", size=12, weight="bold"),
            }
            # Safe tuple fallbacks — tkinter accepts these without a root window
            _safe_tuples = {
                "sender_label":    ("Segoe UI", 12, "bold"),
                "bubble_user":     ("Segoe UI Semibold", 15),
                "bubble_greeting": ("Segoe UI Semibold", 16),
                "bubble_ai":       ("Segoe UI", 15),
                "summary_header":  ("Segoe UI", 14, "bold"),
                "ui_small":        ("Segoe UI", 12),
                "ui_small_bold":   ("Segoe UI", 12, "bold"),
            }
            try:
                self._fonts[key] = ctk.CTkFont(**_lazy.get(key, {"size": 13}))
            except Exception:
                # Root not ready yet — return a plain tuple that tkinter always accepts
                return _safe_tuples.get(key, ("Segoe UI", 13))
        return self._fonts[key]

    # ══════════════════════════════════════════════════════════════════════════
    # WEB MODE — Toggle, Glow, Suggest Pill, Pipeline, Sources Card
    # ══════════════════════════════════════════════════════════════════════════
    def _toggle_web_mode(self, force=None):
        """Toggle Web Mode ON/OFF. Pass force=True/False to set state explicitly."""
        if not WEB_SEARCH_AVAILABLE:
            self.set_status(
                "\U0001f310 Web Mode unavailable — run:  pip install duckduckgo-search beautifulsoup4",
                state="warn"
            )
            return
        new_state = force if force is not None else (not self._web_mode_active)
        self._web_mode_active = new_state
        if new_state:
            self._web_mode_btn.configure(
                text="\U0001f310 LIVE",
                fg_color="#0A2518", hover_color="#0D3822",
                text_color="#22C55E", border_color="#16A34A", border_width=2)
            self._statusbar_mode_label.configure(
                text="A.P.E.X. v2.0  \u25c6  \U0001f310 Web Mode ON", text_color="#22C55E")
            self.set_status("\U0001f310 Web Mode activated \u2014 APEX will search & analyse the web in real time", state="ok")
            self.after(3000, lambda: self.set_status("A.P.E.X. Ready \u00b7 \U0001f310 Web Mode active"))
            self._web_mode_glow_anim()
            self._dismiss_web_suggest()
        else:
            self._web_mode_btn.configure(
                text="\U0001f310", fg_color="#0D1428", hover_color="#0D2A18",
                text_color=MUTED_COLOR, border_color="#1C2244", border_width=1)
            self._statusbar_mode_label.configure(
                text="A.P.E.X. v2.0  \u25c6  Offline AI", text_color="#2A3A5A")
            if self._web_mode_glow_id:
                try: self.after_cancel(self._web_mode_glow_id)
                except Exception: pass
                self._web_mode_glow_id = None
            try:
                self.input_shadow.configure(border_color="#0E1530", border_width=2)
                self.input_bar.configure(border_color="#1C2244", border_width=1)
            except Exception: pass
            self.set_status("Web Mode off \u2014 back to offline AI", state="ok")
            self.after(2500, lambda: self.set_status("A.P.E.X. Ready"))
            self._dismiss_web_suggest()

    def _web_mode_glow_anim(self):
        """Pulsing green glow border around the input bar while Web Mode is active."""
        if not self._web_mode_active:
            try:
                self.input_shadow.configure(border_color="#0E1530", border_width=2)
                self.input_bar.configure(border_color="#1C2244", border_width=1)
            except Exception: pass
            self._web_mode_glow_id = None
            return
        outer = ["#0A2010","#0D2E14","#11421C","#165A26","#1A7030","#165A26","#11421C","#0D2E14"]
        inner = ["#071508","#0A1F0C","#0D2D12","#103A17","#134A1E","#103A17","#0D2D12","#0A1F0C"]
        widths = [2, 2, 2, 3, 3, 3, 2, 2]
        p = self._web_mode_glow_phase % 8
        try:
            self.input_shadow.configure(border_color=outer[p], border_width=widths[p])
            self.input_bar.configure(border_color=inner[p])
        except Exception: pass
        self._web_mode_glow_phase += 1
        self._web_mode_glow_id = self.after(140, self._web_mode_glow_anim)

    def _show_web_suggest_pill(self, query: str, reason: str):
        """Non-intrusive suggestion pill shown when APEX auto-detects a web-needing query."""
        if self._web_mode_active or self._web_auto_suggested:
            return
        self._web_auto_suggested = True
        self._dismiss_web_suggest()
        try:
            pill = ctk.CTkFrame(self.output_scroll, fg_color="#071A0F",
                                corner_radius=12, border_color="#16A34A", border_width=1)
            pill.pack(fill="x", padx=28, pady=(4, 0))
            self._web_suggest_bar = pill
            ctk.CTkLabel(pill,
                text=f"\U0001f310  APEX detected this may need live data  ({reason})",
                font=ctk.CTkFont(family="Segoe UI", size=12),
                text_color="#4ADE80", anchor="w"
            ).pack(side="left", padx=(14, 10), pady=6)
            ctk.CTkButton(pill, text="Enable Web Mode",
                font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
                fg_color="#16A34A", hover_color="#15803D", text_color="#FFFFFF",
                width=120, height=22, corner_radius=8,
                command=lambda: self._toggle_web_mode(force=True)
            ).pack(side="left", padx=(0, 6), pady=6)
            ctk.CTkButton(pill, text="\u2715",
                font=ctk.CTkFont(size=11),
                fg_color="transparent", hover_color="#0D2A18", text_color="#6B7280",
                width=22, height=22, corner_radius=11,
                command=self._dismiss_web_suggest
            ).pack(side="left", padx=(0, 10), pady=6)
            self.after(80, lambda: self.output_scroll._parent_canvas.yview_moveto(1.0))
        except Exception:
            pass

    def _dismiss_web_suggest(self):
        """Remove the web mode suggestion pill."""
        self._web_auto_suggested = False
        if self._web_suggest_bar:
            try: self._web_suggest_bar.destroy()
            except Exception: pass
            self._web_suggest_bar = None

    def _run_web_chat(self, user_text: str):
        """Background thread: DuckDuckGo search -> parallel scrape -> Qwen synthesis -> stream."""
        try:
            def progress(msg):
                self.after(0, lambda m=msg: self.set_status(
                    f"\U0001f310 {m}", state="busy", step="Web Search \u2192 Scrape \u2192 Qwen"))

            results = web_engine.search_and_fetch(user_text, on_progress=progress)
            if not results:
                self.after(0, lambda: self._chat_error(
                    "Web search returned no results. Check your internet connection."))
                return

            self.after(0, lambda: self.set_status(
                "\U0001f9e0 Analysing web data\u2026", state="busy",
                step=f"Web ({len(results)} pages) \u2192 Qwen2.5 \u2192 Synthesis"))

            context_block = web_engine.build_context_block(user_text, results)
            lang = detect_language(user_text)
            lang_instruction = get_language_instruction(lang)

            # Inject today's live date so the model knows the current point in time
            from datetime import date as _date
            today_str = _date.today().strftime("%B %d, %Y")  # e.g. "July 30, 2026"

            system_override = (
                f"TODAY'S DATE: {today_str}. "
                "You are A.P.E.X. (Autonomous Program for Enhanced eXploration), "
                "an advanced AI analyst operating in LIVE WEB MODE. "
                "CRITICAL RULE: You have ALREADY performed a live internet search and the results are shown below. "
                "You MUST base your entire answer EXCLUSIVELY on these live search results. "
                "Do NOT say 'as of my last update', 'as of October 2023', or reference your training cutoff — "
                "that information is OBSOLETE. Today is " + today_str + " and the data below is current. "
                "Synthesise the web results below into a clear, accurate, well-structured answer. "
                "Cite [Source N] when referencing a specific fact. "
                "If a source mentions a specific date, product, or version, include it in your answer. "
                "Speak with authority, clarity, and confidence as a brilliant live analyst. "
                + lang_instruction + "\n\n" + context_block
            )

            mode = self._output_level["label"]
            max_tokens = self._output_level["chat"]
            if max_tokens <= 0 or mode == "Smart":
                _, _, n = detect_web_query(user_text)
                max_tokens = 800 if n <= 3 else 1200

            def on_chunk(t):
                self._full_ai_response += t
                self._raw_stream_buffer.append(t)
                self.after(0, self._check_stream_start)

            def on_done(stopped_early=False):
                try:
                    save_chat_message("A.P.E.X.", self._full_ai_response)
                    self._history_dirty = True
                except Exception: pass
                self.after(50, lambda: self.add_sources_card(results))
                self.after(0, self._chat_done, stopped_early)

            chat_engine.generate_reply(
                user_text,
                callback_chunk=on_chunk,
                callback_done=on_done,
                callback_error=lambda e: self.after(0, self._chat_error, e),
                max_new_tokens=max_tokens,
                system_override=system_override,
                clean_db_text=user_text
            )
        except Exception as e:
            import traceback; traceback.print_exc()
            self.after(0, lambda err=str(e): self._chat_error(f"Web search failed: {err}"))


    def add_sources_card(self, results):
        """Collapsible sources card below the AI reply with clickable, browser-opening links."""
        import webbrowser
        if not results:
            return
        try:
            card = ctk.CTkFrame(self.output_scroll, fg_color="#080F1A",
                                corner_radius=14, border_color="#1A3A2A", border_width=1)
            card.pack(fill="x", padx=28, pady=(2, 8))

            hdr = ctk.CTkFrame(card, fg_color="transparent")
            hdr.pack(fill="x", padx=14, pady=(10, 6))
            ctk.CTkLabel(hdr,
                text=f"\U0001f310  Sources  \u00b7  {len(results)} web pages analysed",
                font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                text_color="#4ADE80", anchor="w"
            ).pack(side="left")

            _exp = [True]
            body = ctk.CTkFrame(card, fg_color="transparent")
            body.pack(fill="x", padx=14, pady=(0, 10))

            def toggle():
                _exp[0] = not _exp[0]
                if _exp[0]:
                    body.pack(fill="x", padx=14, pady=(0, 10))
                    tbtn.configure(text="\u25b2 Hide Sources")
                else:
                    body.pack_forget()
                    tbtn.configure(text="\u25bc Show Sources")

            tbtn = ctk.CTkButton(hdr, text="\u25b2 Hide Sources",
                font=ctk.CTkFont(family="Segoe UI", size=10),
                fg_color="transparent", hover_color="#0D2A18",
                text_color="#6B7280", width=90, height=18, corner_radius=6,
                command=toggle)
            tbtn.pack(side="right")
            ctk.CTkFrame(card, height=1, fg_color="#0D2A18").pack(fill="x", padx=14)

            for i, r in enumerate(results, 1):
                row = ctk.CTkFrame(body, fg_color="transparent")
                row.pack(fill="x", pady=3)
                ctk.CTkLabel(row,
                    text=f"[{i}]",
                    font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
                    text_color="#22C55E", width=24
                ).pack(side="left", padx=(0, 6))
                title = r.title[:72] + "\u2026" if len(r.title) > 72 else r.title
                url = r.url
                ctk.CTkButton(row, text=title,
                    font=ctk.CTkFont(family="Segoe UI", size=11),
                    fg_color="transparent", hover_color="#0D2A18",
                    text_color="#93C5FD", anchor="w",
                    command=lambda u=url: webbrowser.open(u)
                ).pack(side="left", fill="x", expand=True)
                ctk.CTkLabel(row,
                    text="\u2705" if r.scraped else "\U0001f4e4",
                    font=ctk.CTkFont(size=10), width=18
                ).pack(side="right", padx=(4, 0))

            self.after(80, lambda: self.output_scroll._parent_canvas.yview_moveto(1.0))
        except Exception as e:
            print(f"[Web Sources Card] Error: {e}")

    # ══════════════════════════════════════════════════════════════════════════
    # STATUS BAR API
    # ══════════════════════════════════════════════════════════════════════════
    def set_status(self, message, state="idle", step=""):
        """
        Update the bottom status bar.

        state:
          'idle'    → teal dot, teal text       (ready)
          'busy'    → blue dot (blinking), blue text  (processing)
          'ok'      → green dot, green text     (success)
          'warn'    → yellow dot, yellow text   (warning)
          'error'   → red dot, red text         (error)
        step: optional right-side breadcrumb like 'spaCy → keyword extraction'
        """
        colors = {
            "idle":  (TEAL,    "✦  "),
            "busy":  (BLUE,    "⟳  "),
            "ok":    ("#22C55E", "✔  "),
            "warn":  (GOLD,    "⚠  "),
            "error": (RED,     "✖  "),
        }
        color, prefix = colors.get(state, colors["idle"])

        self._status_dot.configure(text_color=color)
        self._status_label.configure(text=f"{prefix}{message}", text_color=color)
        self._status_step.configure(text=step)

        # Cancel any existing blink loop
        if self._status_blink_id:
            self.after_cancel(self._status_blink_id)
            self._status_blink_id = None
            self._status_blink_on = True
            self._status_dot.configure(text_color=color)

        # Start blink loop only when busy
        if state == "busy":
            self._status_blink_color = color
            self._status_blink_tick()

    def _status_blink_tick(self):
        """Blink the dot while state is 'busy'.
        Wrapped in try/except so a pending after() callback cannot fire
        on a destroyed widget after the window is closed (prevents TclError).
        """
        try:
            self._status_blink_on = not self._status_blink_on
            self._status_dot.configure(
                text_color=self._status_blink_color if self._status_blink_on else "#1A2040")
            self._status_blink_id = self.after(520, self._status_blink_tick)
        except Exception:
            self._status_blink_id = None

    def _status_stop_blink(self):
        if self._status_blink_id:
            self.after_cancel(self._status_blink_id)
            self._status_blink_id = None

    def _update_level_label(self):
        self._status_level_label.configure(
            text=f"⚙  {self._output_level['label']}")

    # ══════════════════════════════════════════════════════════════════════════
    # MODEL THEMES & DYNAMIC GLOW BORDER ANIMATIONS
    # ══════════════════════════════════════════════════════════════════════════
    def _get_model_theme(self, model_name=None):
        if not model_name:
            model_name = getattr(self, "current_model_choice", "Smart")
        themes = {
            "Smart": {
                "idle_shadow": "#182449",
                "focus_shadow": "#3B82F6",
                "bar_border": "#2B4FCC",
                "selector_fg": "#141C38",
                "selector_btn": "#1E2B58",
                "selector_text": "#60A5FA",
                "send_bg": "#3B82F6",
                "send_hover": "#2563EB",
                "pulse": ["#60A5FA", "#93C5FD", "#3B82F6", "#182449"]
            },
            "Pro": {
                "idle_shadow": "#2E1A4A",
                "focus_shadow": "#8B5CF6",
                "bar_border": "#6D28D9",
                "selector_fg": "#201435",
                "selector_btn": "#321F54",
                "selector_text": "#C084FC",
                "send_bg": "#8B5CF6",
                "send_hover": "#7C3AED",
                "pulse": ["#A78BFA", "#DDD6FE", "#8B5CF6", "#2E1A4A"]
            },
            "Fast": {
                "idle_shadow": "#103330",
                "focus_shadow": "#2DD4BF",
                "bar_border": "#148A80",
                "selector_fg": "#112624",
                "selector_btn": "#1A3D39",
                "selector_text": "#5EEAD4",
                "send_bg": "#0D9488",
                "send_hover": "#0F766E",
                "pulse": ["#5EEAD4", "#99F6E4", "#2DD4BF", "#103330"]
            },
            "Explain": {
                "idle_shadow": "#3D3014",
                "focus_shadow": "#F5C842",
                "bar_border": "#B8860B",
                "selector_fg": "#261F10",
                "selector_btn": "#3B3018",
                "selector_text": "#FDE047",
                "send_bg": "#D97706",
                "send_hover": "#B45309",
                "pulse": ["#FDE047", "#FEF08A", "#F5C842", "#3D3014"]
            }
        }
        return themes.get(model_name, themes["Smart"])

    def _apply_model_glow(self, focused=False):
        """Applies dynamic glow border and selector colors based on current model selection."""
        theme = self._get_model_theme()
        try:
            shadow_color = theme["focus_shadow"] if focused else theme["idle_shadow"]
            border_w = 2 if focused else 2
            self.input_shadow.configure(border_color=shadow_color, border_width=border_w)
            self.input_bar.configure(border_color=theme["bar_border"])

            if hasattr(self, "model_selector") and self.model_selector:
                self.model_selector.configure(
                    fg_color=theme["selector_fg"],
                    button_color=theme["selector_btn"],
                    button_hover_color=theme["focus_shadow"],
                    text_color=theme["selector_text"]
                )
            if hasattr(self, "send_button") and self.send_button:
                self.send_button.configure(
                    fg_color=theme["send_bg"],
                    hover_color=theme["send_hover"]
                )
        except Exception:
            pass

    def _on_model_selector_change(self, choice):
        """Handle model selection from the dropdown pill selector ('Pro v', 'Smart v') and change glow colors."""
        vals_map = {
            "Smart":   {"summary": 150, "chat": -1,   "mcq": 10},
            "Pro":     {"summary": 400, "chat": 800,  "mcq": 20},
            "Fast":    {"summary": 50,  "chat": 150,  "mcq": 5},
            "Explain": {"summary": 400, "chat": 2048, "mcq": 20},
        }
        vals = vals_map.get(choice, {"summary": 150, "chat": -1, "mcq": 10})
        self._output_level = {"label": choice, **vals}
        self.current_model_choice = choice
        self._update_level_label()
        
        is_focused = False
        try:
            is_focused = (self.focus_get() == self.textbox_input._textbox)
        except Exception:
            pass
        self._apply_model_glow(focused=is_focused)

        status_msgs = {
            "Smart":   "Smart Model · AI auto-adjusts depth & suggestions ✦",
            "Pro":     "Pro Model · High-capacity detailed reasoning & responses 🧠",
            "Fast":    "Fast Model · Brief, lightning-quick responses ⚡",
            "Explain": "Explain Model · Deep teacher-style comprehensive breakdown 🔬",
        }
        self.set_status(status_msgs.get(choice, f"Model Selected: {choice}"), state="ok")
        self.after(2500, lambda: self.set_status("A.P.E.X. Ready"))

    def _on_focus_in(self, event):
        """Glow input bar border on focus according to selected model."""
        self._apply_model_glow(focused=True)

    def _on_focus_out(self, event):
        """Restore subtle glow on blur according to selected model."""
        self._apply_model_glow(focused=False)

    def _on_paste_intercept(self, event):
        """
        Intercept Ctrl+V / paste events.
        If the clipboard contains a path to an image or supported file,
        route it through the file extraction pipeline instead of pasting
        the raw path string as text.
        """
        try:
            clip_text = self.clipboard_get().strip()
        except Exception:
            return  # Nothing in clipboard or not text — let default paste proceed

        IMAGE_EXTS  = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"}
        MEDIA_EXTS  = {".pdf", ".docx", ".txt"}
        ALL_EXTS    = IMAGE_EXTS | MEDIA_EXTS

        # Handle Windows file:/// URIs and plain paths
        if clip_text.startswith("file:///"):
            clip_text = clip_text[8:].replace("/", os.sep)

        ext = os.path.splitext(clip_text)[1].lower()

        if ext in ALL_EXTS and os.path.isfile(clip_text):
            # It's a valid file path — intercept and extract
            self.process_file_upload_from_path(clip_text)
            return "break"   # Suppress default paste behaviour

        # Not a recognised file path — let normal paste proceed
        return None

    def process_file_upload_from_path(self, filepath):
        """Trigger file extraction for a given filepath (e.g. from clipboard paste)."""
        ext = os.path.splitext(filepath)[1].upper().lstrip(".")
        self.upload_btn.configure(text="⏳", state="disabled")
        curr = self.textbox_input.get("1.0", "end-1c").strip()
        if not curr:
            self.textbox_input.insert("1.0", f"⏳ Reading {ext} document… please wait.")
        self.set_status(f"Reading pasted {ext} file — extracting text…", state="busy",
                        step=f"Paste → Text Extraction [{ext}]")
        self.update()
        threading.Thread(target=self._run_file_extraction, args=(filepath,), daemon=True).start()

    def _animate_send(self):
        """Smooth color-pulse animation on the input bar when Enter or Send is pressed."""
        theme = self._get_model_theme()
        frames = theme["pulse"] + [theme["idle_shadow"]]
        def step(i):
            if i >= len(frames):
                try:
                    self._apply_model_glow(focused=(self.focus_get() == self.textbox_input._textbox))
                except Exception:
                    pass
                return
            shadow_c = frames[i]
            try:
                self.input_shadow.configure(border_color=shadow_c, border_width=2)
                self.input_bar.configure(border_color=shadow_c)
            except Exception:
                pass
            self.after(65, step, i + 1)
        step(0)

    # ══════════════════════════════════════════════════════════════════════════
    # ENTER KEY — default chat trigger
    # ══════════════════════════════════════════════════════════════════════════
    def _on_input_enter(self, event):
        """
        Enter always triggers AI chat (from any view).
        Shift+Enter still inserts a newline (bound to lambda e: None above,
        which lets the default handler run for Shift+Enter only).
        """
        self._animate_send()
        # If already on Home, chat directly; otherwise switch first
        if self.current_view != "home":
            self.switch_view("home")
            self.after(60, self.start_chat)
        else:
            self.start_chat()
        return "break"  # prevent newline insertion

    # ══════════════════════════════════════════════════════════════════════════
    # MCQ UI
    # ══════════════════════════════════════════════════════════════════════════

    # ──────────────────────────────────────────────────────────────────────────
    # SCROLL HELPERS
    # ──────────────────────────────────────────────────────────────────────────
    def _on_mousewheel(self, event):
        """Universal mouse-wheel handler — scrolls the output canvas and
        updates the auto-scroll state.  Works on Windows (<MouseWheel>),
        macOS (<MouseWheel>) and Linux (<Button-4/5>).
        Scroll sensitivity multiplier: 3 units per wheel notch."""
        canvas = self.output_scroll._parent_canvas
        SCROLL_SPEED = 3   # units per notch — increase for faster scroll
        try:
            if event.num == 4:          # Linux scroll-up
                canvas.yview_scroll(-SCROLL_SPEED, "units")
                self._auto_scroll_enabled = False
            elif event.num == 5:        # Linux scroll-down
                canvas.yview_scroll(SCROLL_SPEED, "units")
                self.after(50, self._check_if_scrolled_to_bottom)
            else:                       # Windows / macOS
                delta = event.delta
                # Windows gives multiples of 120; macOS gives 1-3
                base  = -int(delta / 120) if abs(delta) >= 120 else (-1 if delta > 0 else 1)
                units = base * SCROLL_SPEED
                canvas.yview_scroll(units, "units")
                if delta > 0:
                    self._auto_scroll_enabled = False
                else:
                    self.after(50, self._check_if_scrolled_to_bottom)
        except Exception:
            pass
        return "break"   # prevent the child widget from also scrolling

    # Legacy name kept so existing call-sites don't break
    def _on_user_mouse_scroll(self, event):
        self._on_mousewheel(event)

    def _on_scrollbar_interaction(self, event):
        self.after(50, self._check_if_scrolled_to_bottom)

    def _check_if_scrolled_to_bottom(self):
        try:
            top, bottom = self.output_scroll._parent_canvas.yview()
            self._auto_scroll_enabled = (bottom >= 0.985)
        except Exception:
            pass

    def _bind_scroll_to_widget(self, widget):
        """Recursively bind <MouseWheel> on 'widget' and all its descendants
        so that hovering anywhere inside a chat card scrolls the output area.
        Call this on every new card/bubble after it is added to output_scroll."""
        try:
            widget.bind("<MouseWheel>", self._on_mousewheel, add="+")
            widget.bind("<Button-4>",   self._on_mousewheel, add="+")
            widget.bind("<Button-5>",   self._on_mousewheel, add="+")
        except Exception:
            pass
        for child in widget.winfo_children():
            self._bind_scroll_to_widget(child)

    # ══════════════════════════════════════════════════════════════════════════
    # DYNAMIC CARDS (CHAT, SUMMARY, MCQ)
    # ══════════════════════════════════════════════════════════════════════════
    def add_chat_bubble(self, sender, text, color=TEXT_COLOR, is_user=False, is_greeting=False):
        self.welcome_card.grid_remove()

        # User prompt gets rounded card box; AI reply gets clean, open, transparent design
        bg = SURFACE3_COLOR if is_user else "transparent"
        border_w = 1 if is_user else 0
        name_c = GOLD if is_user else BLUE
        padl, padr = (44, 14) if is_user else (14, 44)

        msg_card = ctk.CTkFrame(
            self.output_scroll, fg_color=bg,
            corner_radius=12, border_color="#1C2244", border_width=border_w)
        # Append to end of output_scroll (use row=number of children)
        row_idx = len(self.output_scroll.winfo_children())
        msg_card.grid(row=row_idx, column=0, sticky="ew", padx=(padl, padr), pady=6)
        msg_card.grid_columnconfigure(0, weight=1)

        meta = ctk.CTkFrame(msg_card, fg_color="transparent")
        meta.grid(row=0, column=0, sticky="ew", padx=14 if is_user else 4, pady=(8, 2))
        ctk.CTkLabel(meta, text=sender,
            font=self._font("sender_label"),
            text_color=name_c).pack(side="left")

        # Estimate initial lines
        lines = text.count("\n") + len(text) // 55 + 1
        height = max(36, lines * 24)

        # Pick the correct pre-cached font key
        if is_user:
            fkey = "bubble_user"
        elif is_greeting:
            fkey = "bubble_greeting"
        else:
            fkey = "bubble_ai"

        tb = ctk.CTkTextbox(
            msg_card, fg_color="transparent",
            text_color="#FFFFFF" if is_user else TEXT_COLOR,
            font=self._font(fkey),
            wrap="word", height=height, activate_scrollbars=False)
        tb.grid(row=1, column=0, sticky="ew", padx=8 if is_user else 0, pady=(2, 10))
        if text:
            tb.insert("1.0", text)
            self.update_idletasks()
            try:
                exact_h = tb._textbox.count("1.0", "end", "update", "ypixels")
                if isinstance(exact_h, (list, tuple)):
                    exact_h = exact_h[0]
                if exact_h and exact_h > 0:
                    tb.configure(height=max(36, int(exact_h) + 16))
            except Exception:
                pass
        tb.configure(state="disabled")

        if not is_user:
            self.active_ai_bubble_textbox = tb
            # Configure tag styling with clean, crisp, upright typography (NO italic)
            tb._textbox.tag_config("ai_reply", font=("Segoe UI", 15), foreground="#E8EAF0")
            tb._textbox.tag_config("markdown_bold", font=("Segoe UI", 15, "bold"))
            tb._textbox.tag_config("markdown_hide", elide=True)
            
            def copy_text():
                self.clipboard_clear()
                self.clipboard_append(tb.get("1.0", "end-1c"))
            copy_btn = ctk.CTkButton(
                meta, text="📋 Copy", width=64, height=26,
                fg_color=SURFACE2_COLOR, hover_color="#232942",
                font=("Segoe UI", 11, "bold"), corner_radius=8,
                border_width=0, command=copy_text)
            copy_btn.pack(side="right")
            
            def export_text():
                filepath = fd.asksaveasfilename(defaultextension=".txt", filetypes=[("Text Files", "*.txt"), ("All Files", "*.*")], title="Export AI Reply")
                if filepath:
                    with open(filepath, "w", encoding="utf-8") as f:
                        f.write(tb.get("1.0", "end-1c"))
            export_btn = ctk.CTkButton(
                meta, text="💾 Export", width=74, height=26,
                fg_color=SURFACE2_COLOR, hover_color="#232942",
                font=("Segoe UI", 11, "bold"), corner_radius=8,
                border_width=0, command=export_text)
            export_btn.pack(side="right", padx=(0, 6))

            def speak_text():
                if tts_engine.is_speaking:
                    tts_engine.stop()
                    self._hide_stop_tts_button()
                else:
                    self._speak_response(tb.get("1.0", "end-1c"))
            speak_btn = ctk.CTkButton(
                meta, text="🔊 Speak", width=74, height=26,
                fg_color=SURFACE2_COLOR, hover_color="#232942",
                font=("Segoe UI", 11, "bold"), corner_radius=8,
                border_width=0, command=speak_text)
            speak_btn.pack(side="right", padx=(0, 6))
        else:
            def replay_prompt():
                prompt = tb.get("1.0", "end-1c")
                self.trigger_auto_chat(prompt)
            replay_btn = ctk.CTkButton(
                meta, text="🔄 Replay", width=74, height=26,
                fg_color=SURFACE2_COLOR, hover_color="#232942",
                text_color=GOLD, font=("Segoe UI", 11, "bold"),
                corner_radius=8, border_width=0, command=replay_prompt)
            replay_btn.pack(side="right")
            
        # Auto-scroll to bottom whenever a bubble is created
        self._auto_scroll_enabled = True
        self.after(50, lambda: self.output_scroll._parent_canvas.yview_moveto(1.0))
        # Patch all children of this card so mouse-wheel scrolls the output area
        self.after(10, lambda w=msg_card: self._bind_scroll_to_widget(w))
        return tb

    def add_summary_card(self, summary_text, note_id):
        self.welcome_card.grid_remove()
        
        card = ctk.CTkFrame(
            self.output_scroll, fg_color=SURFACE2_COLOR,
            corner_radius=14, border_color=GOLD, border_width=1)
        row_idx = len(self.output_scroll.winfo_children())
        card.grid(row=row_idx, column=0, sticky="ew", padx=16, pady=6)
        card.grid_columnconfigure(0, weight=1)

        hdr = ctk.CTkFrame(card, fg_color="transparent")
        hdr.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 0))
        ctk.CTkLabel(
            hdr, text="✨  AI Summary",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            text_color=GOLD).pack(side="left")
        
        word_count = len(summary_text.split())
        ctk.CTkLabel(
            hdr, text=f"{word_count} words", font=ctk.CTkFont(size=12), text_color=MUTED_COLOR).pack(side="right", padx=(10, 0))

        def export_summary():
            filepath = fd.asksaveasfilename(defaultextension=".txt", filetypes=[("Text Files", "*.txt"), ("All Files", "*.*")], title="Export Summary")
            if filepath:
                with open(filepath, "w", encoding="utf-8") as f:
                    f.write(summary_text)

        export_btn = ctk.CTkButton(hdr, text="💾 Export", width=60, height=24, fg_color="#1B2038", hover_color="#232942", text_color="#E8EAF0", font=self._font("ui_small_bold"), command=export_summary)
        export_btn.pack(side="right", padx=(10, 0))

        def copy_summary():
            self.clipboard_clear()
            self.clipboard_append(summary_text)

        copy_btn = ctk.CTkButton(hdr, text="📋 Copy", width=50, height=24, fg_color="#1B2038", hover_color="#232942", text_color="#E8EAF0", font=self._font("ui_small_bold"), command=copy_summary)
        copy_btn.pack(side="right", padx=(10, 0))

        def speak_summary():
            if tts_engine.is_speaking:
                tts_engine.stop()
                self._hide_stop_tts_button()
            else:
                self._speak_response(summary_text)

        speak_btn = ctk.CTkButton(hdr, text="🔊 Speak", width=68, height=24, fg_color="#1B2038", hover_color="#232942", text_color="#E8EAF0", font=self._font("ui_small_bold"), command=speak_summary)
        speak_btn.pack(side="right", padx=(10, 0))

        lines = summary_text.count("\n") + 1  # Bug 3 fixed: was "\\n" (literal), must be real newline
        tb = ctk.CTkTextbox(
            card, fg_color="transparent",
            text_color=TEXT_COLOR,
            font=("Segoe UI", 16, "italic"),
            wrap="word", spacing1=8, spacing2=4, spacing3=8,
            height=min(340, max(120, lines * 22)))
        tb.grid(row=1, column=0, sticky="ew", padx=16, pady=(8, 16))
        tb.insert("1.0", summary_text)
        tb.configure(state="disabled")
        
        # Save state so MCQ can use it
        self.last_summary_text = summary_text
        self.current_note_id = note_id

        self.after(50, lambda: self.output_scroll._parent_canvas.yview_moveto(1.0))
        # Patch all children of the summary card
        self.after(10, lambda w=card: self._bind_scroll_to_widget(w))

    def add_mcq_card(self, quizzes, note_id, source_label):
        self.welcome_card.grid_remove()
        from MCQCard import MCQCardWidget
        card = MCQCardWidget(self.output_scroll, quizzes, note_id, source_label, self)
        row_idx = len(self.output_scroll.winfo_children())
        card.grid(row=row_idx, column=0, sticky="ew", padx=16, pady=6)
        self.after(50, lambda: self.output_scroll._parent_canvas.yview_moveto(1.0))
        # Patch all children of the MCQ card
        self.after(10, lambda w=card: self._bind_scroll_to_widget(w))

    # ══════════════════════════════════════════════════════════════════════════
    # HISTORY UI
    # ══════════════════════════════════════════════════════════════════════════
    def build_history_ui(self):
        """Build the static skeleton of the History view."""
        # Header row
        header = ctk.CTkFrame(self.history_frame, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 4))

        ctk.CTkLabel(header, text="📋  Chat History",
            font=ctk.CTkFont(family="Segoe UI", size=22, weight="bold"),
            text_color=TEXT_COLOR).pack(side="left")

        ctk.CTkButton(header, text="🔄  Refresh",
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=SURFACE2_COLOR, hover_color="#232942",
            text_color=MUTED_COLOR, width=96, height=30, corner_radius=8,
            command=lambda: self.load_history(force_refresh=True)).pack(side="right")

        # Scrollable body
        self.history_scroll = ctk.CTkScrollableFrame(
            self.history_frame, fg_color="transparent", corner_radius=0)
        self.history_scroll.grid(row=1, column=0, sticky="nsew", padx=6, pady=(4, 6))
        self.history_scroll.grid_columnconfigure(0, weight=1)

        # Placeholder shown before first load
        self.history_placeholder = ctk.CTkLabel(
            self.history_scroll,
            text="No chat history yet.\nStart a conversation from Home!",
            font=ctk.CTkFont(family="Segoe UI", size=16),
            text_color=MUTED_COLOR)
        self.history_placeholder.grid(row=0, column=0, pady=60)

    def load_day_to_home(self, date_str):
        self.switch_view("home")
        try:
            rows = get_chat_history()
            day_chats = [r for r in rows if r[0] == date_str]
            
            self.add_chat_bubble('A.P.E.X.', f"--- Loaded History from {date_str} ---", TEXT_COLOR, is_user=False)
            
            for _, _, sender, message in day_chats:
                is_user = (sender == "You")
                color = TEXT_COLOR
                self.add_chat_bubble(sender, message, color, is_user=is_user)
        except Exception as e:
            print(f"Error loading day: {e}")

    def load_history(self, force_refresh=False):
        """Reload and render chat history grouped by date asynchronously without UI freezing."""
        if getattr(self, '_history_loaded', False) and not force_refresh and not getattr(self, '_history_dirty', False):
            return

        self._history_dirty = False
        for w in self.history_scroll.winfo_children():
            w.destroy()

        self._history_loading_lbl = ctk.CTkLabel(
            self.history_scroll,
            text="⏳ Loading chat history...",
            font=ctk.CTkFont(family="Segoe UI", size=15),
            text_color=MUTED_COLOR)
        self._history_loading_lbl.grid(row=0, column=0, pady=60)

        threading.Thread(target=self._fetch_history_bg, daemon=True).start()

    def _fetch_history_bg(self):
        try:
            rows = get_chat_history()
        except Exception:
            rows = []
        self.after(0, lambda: self._render_history_ui(rows))

    def _render_history_ui(self, rows):
        if hasattr(self, '_history_loading_lbl') and self._history_loading_lbl.winfo_exists():
            self._history_loading_lbl.destroy()

        self._history_loaded = True
        if not rows:
            ctk.CTkLabel(
                self.history_scroll,
                text="No chat history yet.\nStart a conversation from Home!",
                font=ctk.CTkFont(family="Segoe UI", size=16),
                text_color=MUTED_COLOR).grid(row=0, column=0, pady=60)
            return

        # Group by date
        grouped = defaultdict(list)
        for session_date, timestamp, sender, message in rows:
            grouped[session_date].append((timestamp, sender, message))

        row_idx = 0
        for date_str in sorted(grouped.keys(), reverse=True):
            # ─ Date header ──────────────────────────────────────────────
            date_card = ctk.CTkFrame(
                self.history_scroll, fg_color=SURFACE2_COLOR,
                corner_radius=10, border_color="#2030A0", border_width=1)
            date_card.grid(row=row_idx, column=0, sticky="ew", padx=14, pady=(16, 6))
            date_card.grid_columnconfigure(0, weight=1)

            try:
                d = datetime.strptime(date_str, "%Y-%m-%d")
                date_label = d.strftime("%A, %B %d  %Y")
            except Exception:
                date_label = date_str

            ctk.CTkLabel(date_card, text=f"  📅  {date_label}",
                font=ctk.CTkFont(size=13, weight="bold"),
                text_color=GOLD, anchor="w").grid(
                row=0, column=0, sticky="ew", padx=16, pady=8)
            
            load_day_btn = ctk.CTkButton(date_card, text="📂 Load Day", width=80, height=24, fg_color="transparent", hover_color="#232942", text_color=TEAL, font=self._font("ui_small_bold"), command=lambda d=date_str: self.load_day_to_home(d))
            load_day_btn.grid(row=0, column=1, padx=16, pady=8, sticky="e")
            date_card.grid_columnconfigure(1, weight=0)

            row_idx += 1

            # ─ Messages ──────────────────────────────────────────────────
            for timestamp, sender, message in grouped[date_str]:
                is_user = (sender == "You")
                bg      = SURFACE3_COLOR if is_user else SURFACE_COLOR
                name_c  = GOLD if is_user else BLUE
                padl, padr = (44, 14) if is_user else (14, 44)

                msg_card = ctk.CTkFrame(
                    self.history_scroll, fg_color=bg,
                    corner_radius=12, border_color="#1C2244", border_width=1)
                msg_card.grid(row=row_idx, column=0, sticky="ew",
                              padx=(padl, padr), pady=3)
                msg_card.grid_columnconfigure(0, weight=1)

                # Sender + timestamp
                meta = ctk.CTkFrame(msg_card, fg_color="transparent")
                meta.grid(row=0, column=0, sticky="ew", padx=14, pady=(8, 2))
                ctk.CTkLabel(meta, text=sender,
                    font=ctk.CTkFont(size=12, weight="bold"),
                    text_color=name_c).pack(side="left")
                ctk.CTkLabel(meta, text=f"   {timestamp}",
                    font=ctk.CTkFont(size=11),
                    text_color=MUTED_COLOR).pack(side="left")

                if is_user:
                    replay_btn = ctk.CTkButton(meta, text="🔄 Replay", width=60, height=22, fg_color="transparent", hover_color="#232942", text_color=GOLD, font=self._font("ui_small_bold"), command=lambda m=message: self.trigger_auto_chat(m))
                    replay_btn.pack(side="right")
                else:
                    copy_btn = ctk.CTkButton(meta, text="📋 Copy", width=50, height=22, fg_color="transparent", hover_color="#232942", text_color=TEAL, font=self._font("ui_small_bold"), command=lambda m=message: [self.clipboard_clear(), self.clipboard_append(m)])
                    copy_btn.pack(side="right")
                    speak_btn = ctk.CTkButton(meta, text="🔊 Speak", width=65, height=22, fg_color="transparent", hover_color="#232942", text_color=TEAL, font=self._font("ui_small_bold"), command=lambda m=message: (tts_engine.stop(), self._hide_stop_tts_button()) if tts_engine.is_speaking else self._speak_response(m))
                    speak_btn.pack(side="right", padx=(0, 6))

                # Message body (cap display length)
                display = message if len(message) <= 450 else message[:450] + " …"
                ctk.CTkLabel(msg_card, text=display,
                    font=ctk.CTkFont(family="Segoe UI", size=13),
                    text_color=TEXT_COLOR, wraplength=560,
                    justify="left", anchor="w").grid(
                    row=1, column=0, sticky="ew", padx=14, pady=(2, 10))

                row_idx += 1

    # ══════════════════════════════════════════════════════════════════════════
    # PROGRESS UI  (placeholder)
    # ══════════════════════════════════════════════════════════════════════════
    # ══════════════════════════════════════════════════════════════════════════
    # PROGRESS UI
    # ══════════════════════════════════════════════════════════════════════════
    def build_progress_ui(self):
        self.progress_frame.grid_rowconfigure(1, weight=1)
        self.progress_frame.grid_columnconfigure(0, weight=1)

        # Header
        header = ctk.CTkFrame(self.progress_frame, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 4))
        ctk.CTkLabel(header, text="📊  My Progress",
            font=ctk.CTkFont(family="Segoe UI", size=22, weight="bold"),
            text_color=TEXT_COLOR).pack(side="left")

        ctk.CTkButton(header, text="🔄  Refresh",
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=SURFACE2_COLOR, hover_color="#232942",
            text_color=MUTED_COLOR, width=96, height=30, corner_radius=8,
            command=lambda: self.load_progress(force_refresh=True)).pack(side="right")

        # Scrollable container
        self.progress_scroll = ctk.CTkScrollableFrame(
            self.progress_frame, fg_color="transparent", corner_radius=0)
        self.progress_scroll.grid(row=1, column=0, sticky="nsew", padx=6, pady=(4, 6))
        self.progress_scroll.grid_columnconfigure(0, weight=1)

    def load_progress(self, force_refresh=False):
        """Load and render statistics and weak areas asynchronously without freezing."""
        if getattr(self, '_progress_loaded', False) and not force_refresh and not getattr(self, '_progress_dirty', False):
            return

        self._progress_dirty = False
        for w in self.progress_scroll.winfo_children():
            w.destroy()

        self._progress_loading_lbl = ctk.CTkLabel(
            self.progress_scroll,
            text="⏳ Calculating statistics and analyzing topics...",
            font=ctk.CTkFont(family="Segoe UI", size=15),
            text_color=MUTED_COLOR)
        self._progress_loading_lbl.pack(pady=60)

        threading.Thread(target=self._fetch_progress_bg, daemon=True).start()

    def _fetch_progress_bg(self):
        try:
            stats = get_progress_statistics()
            topics = get_topic_performance()
            weak_areas = get_weak_areas()
        except Exception as e:
            stats, topics, weak_areas = None, None, str(e)
        self.after(0, lambda: self._render_progress_ui(stats, topics, weak_areas))

    def _render_progress_ui(self, stats, topics, weak_areas):
        if hasattr(self, '_progress_loading_lbl') and self._progress_loading_lbl.winfo_exists():
            self._progress_loading_lbl.destroy()

        self._progress_loaded = True
        if stats is None:
            ctk.CTkLabel(self.progress_scroll, text=f"Error loading progress: {weak_areas}", text_color=RED).pack(pady=20)
            return

        # Palettes for cycling accents exactly like Image 2
        accents = [GOLD, TEAL, PURPLE, RED, "#38BDF8", "#60A5FA", "#34D399"]

        # ── 1. OVERVIEW CARD ──────────────────────────────────────────────────
        overview_card = ctk.CTkFrame(self.progress_scroll, fg_color=SURFACE2_COLOR, corner_radius=14, border_color="#1F2544", border_width=1)
        overview_card.pack(fill="x", padx=16, pady=(10, 16))
        
        ctk.CTkLabel(overview_card, text="Overall Performance", font=ctk.CTkFont(size=16, weight="bold"), text_color=GOLD).pack(pady=(14, 4))
        
        stats_frame = ctk.CTkFrame(overview_card, fg_color="transparent")
        stats_frame.pack(pady=(0, 12))
        
        ctk.CTkLabel(stats_frame, text=f"Quizzes Taken: {stats['total_quizzes']}", font=ctk.CTkFont(size=14, weight="bold"), text_color=TEXT_COLOR).pack(side="left", padx=20)
        ctk.CTkLabel(stats_frame, text=f"Average Score: {stats['avg_score_pct']}%", font=ctk.CTkFont(size=14, weight="bold"), text_color=TEAL).pack(side="left", padx=20)
        
        bar = ctk.CTkProgressBar(overview_card, progress_color=TEAL, fg_color=SURFACE3_COLOR, width=420, height=10)
        bar.set(stats['avg_score_pct'] / 100.0)
        bar.pack(pady=(0, 18))

        # ── 2. TOPIC MASTERY CARD (Inspired by Image 2 Top Card) ──────────────
        topic_card = ctk.CTkFrame(self.progress_scroll, fg_color=SURFACE2_COLOR, corner_radius=14, border_color="#1F2544", border_width=1)
        topic_card.pack(fill="x", padx=16, pady=(0, 16))

        t_hdr = ctk.CTkFrame(topic_card, fg_color="transparent")
        t_hdr.pack(fill="x", padx=20, pady=(16, 10))
        ctk.CTkLabel(t_hdr, text="❖ Topic Mastery", font=ctk.CTkFont(family="Segoe UI", size=17, weight="bold"), text_color=TEXT_COLOR).pack(side="left")
        ctk.CTkButton(t_hdr, text="See All", font=ctk.CTkFont(size=12, weight="bold"), width=72, height=26, corner_radius=8, fg_color="transparent", border_color="#2A3258", border_width=1, hover_color=SURFACE3_COLOR, text_color=MUTED_COLOR, command=lambda: self.set_status("Displaying all mastered topics")).pack(side="right")

        if topics and len(topics) > 0:
            for i, t in enumerate(topics):
                color = accents[i % len(accents)]
                row = ctk.CTkFrame(topic_card, fg_color="transparent")
                row.pack(fill="x", padx=20, pady=8)

                top_line = ctk.CTkFrame(row, fg_color="transparent")
                top_line.pack(fill="x", pady=(0, 4))
                ctk.CTkLabel(top_line, text=t['title'], font=ctk.CTkFont(size=14, weight="bold"), text_color=TEXT_COLOR).pack(side="left")
                ctk.CTkLabel(top_line, text=f"{t['score_pct']}%", font=ctk.CTkFont(size=14, weight="bold"), text_color=color).pack(side="right")

                t_bar = ctk.CTkProgressBar(row, progress_color=color, fg_color=SURFACE3_COLOR, height=10)
                t_bar.set(t['score_pct'] / 100.0)
                t_bar.pack(fill="x", pady=(0, 6))

                # Clickable sub-link to visit progress on this particular topic of study
                action_row = ctk.CTkFrame(row, fg_color="transparent")
                action_row.pack(fill="x")
                ctk.CTkButton(
                    action_row, text=f"🔍 Visit Topic Progress ({t['score']}/{t['total']} correct)",
                    font=ctk.CTkFont(size=11, weight="bold"), height=20, fg_color="transparent", hover_color=SURFACE3_COLOR,
                    text_color=MUTED_COLOR, anchor="w",
                    command=lambda topic_data=t: self._show_topic_details_modal(topic_data)
                ).pack(side="left")
        else:
            # Clean state when current user hasn't completed any quizzes yet
            empty_t_box = ctk.CTkFrame(topic_card, fg_color="transparent")
            empty_t_box.pack(fill="x", padx=20, pady=(12, 24))
            ctk.CTkLabel(
                empty_t_box,
                text="No topic progress recorded for your account yet.\nComplete any quiz or practice session to build and track your live mastery per subject right here!",
                font=ctk.CTkFont(size=13), text_color=MUTED_COLOR, justify="center"
            ).pack()

        # ── 3. MIND MAP CARD (Inspired by Image 2 Bottom Card) ────────────────
        mind_card = ctk.CTkFrame(self.progress_scroll, fg_color=SURFACE2_COLOR, corner_radius=14, border_color="#1F2544", border_width=1)
        mind_card.pack(fill="x", padx=16, pady=(0, 16))

        m_hdr = ctk.CTkFrame(mind_card, fg_color="transparent")
        m_hdr.pack(fill="x", padx=20, pady=(16, 10))
        ctk.CTkLabel(m_hdr, text="❖ Mind Map", font=ctk.CTkFont(family="Segoe UI", size=17, weight="bold"), text_color=TEXT_COLOR).pack(side="left")
        ctk.CTkButton(m_hdr, text="Expand", font=ctk.CTkFont(size=12, weight="bold"), width=72, height=26, corner_radius=8, fg_color="transparent", border_color="#2A3258", border_width=1, hover_color=SURFACE3_COLOR, text_color=MUTED_COLOR, command=lambda: self.trigger_auto_chat("A.P.E.X., please create an expanded interactive study mind map of my studied topics!")).pack(side="right")

        # Dark container for concept clusters
        cluster_box = ctk.CTkFrame(mind_card, fg_color="#0F1322", corner_radius=14, border_color="#191F38", border_width=1)
        cluster_box.pack(fill="x", padx=20, pady=(0, 16))

        # Dynamically fetch current user's actual notes and concepts from DB
        user_notes = []
        try:
            from App import get_db_connection
            with get_db_connection() as conn:
                cur = conn.cursor()
                cur.execute("SELECT title FROM Notes WHERE title IS NOT NULL AND title != '' ORDER BY id DESC LIMIT 12")
                user_notes = [row[0] for row in cur.fetchall()]
        except Exception:
            pass

        center_text = "My Study Notes"
        if topics and len(topics) > 0:
            center_text = topics[0]['title']
        elif user_notes and len(user_notes) > 0:
            center_text = user_notes[0]

        if len(center_text) > 18:
            center_text = center_text[:16] + ".."
        
        # Collect orbiting concept pills EXCLUSIVELY from current user's weak answers, topics, and notes
        orbit_pills = []
        if weak_areas and len(weak_areas) > 0:
            for w in weak_areas:
                if w['correct_answer'] and w['correct_answer'] != center_text and w['correct_answer'] not in orbit_pills:
                    orbit_pills.append(w['correct_answer'])
        if topics and len(topics) > 0:
            for t in topics:
                if t['title'] and t['title'] != center_text and t['title'] not in orbit_pills:
                    orbit_pills.append(t['title'])
        for n in user_notes:
            if n and n != center_text and n not in orbit_pills:
                orbit_pills.append(n)

        orbit_pills = orbit_pills[:6]

        if orbit_pills or center_text != "My Study Notes":
            # Layout top orbiting pills from user's data
            top_pills_frame = ctk.CTkFrame(cluster_box, fg_color="transparent")
            top_pills_frame.pack(pady=(18, 8))
            for p in orbit_pills[:3]:
                lbl = p if len(p) <= 14 else p[:12] + ".."
                ctk.CTkButton(
                    top_pills_frame, text=lbl, font=ctk.CTkFont(size=12, weight="bold"),
                    fg_color="#1B2038", hover_color="#262D4D", text_color=TEXT_COLOR,
                    corner_radius=14, height=30, border_color="#2D355C", border_width=1,
                    command=lambda concept=p: self.trigger_auto_chat(f"A.P.E.X., explain my study concept: {concept} right now.")
                ).pack(side="left", padx=8)

            # Center Gold Pill
            center_frame = ctk.CTkFrame(cluster_box, fg_color="transparent")
            center_frame.pack(pady=6)
            ctk.CTkButton(
                center_frame, text=center_text, font=ctk.CTkFont(size=14, weight="bold"),
                fg_color=GOLD, hover_color="#E0B438", text_color="#000000",
                corner_radius=18, height=38, width=140,
                command=lambda c=center_text: self.trigger_auto_chat(f"A.P.E.X., give me an overview and study breakdown for my topic: {c}.")
            ).pack()

            # Bottom orbiting pills from user's data
            if len(orbit_pills) > 3:
                bot_pills_frame = ctk.CTkFrame(cluster_box, fg_color="transparent")
                bot_pills_frame.pack(pady=(8, 18))
                for p in orbit_pills[3:6]:
                    lbl = p if len(p) <= 14 else p[:12] + ".."
                    ctk.CTkButton(
                        bot_pills_frame, text=lbl, font=ctk.CTkFont(size=12, weight="bold"),
                        fg_color="#1B2038", hover_color="#262D4D", text_color=TEXT_COLOR,
                        corner_radius=14, height=30, border_color="#2D355C", border_width=1,
                        command=lambda concept=p: self.trigger_auto_chat(f"A.P.E.X., explain my study concept: {concept} right now.")
                    ).pack(side="left", padx=8)
            else:
                ctk.CTkFrame(cluster_box, fg_color="transparent", height=10).pack()
        else:
            # Clean state when user has no study notes or quizzes yet
            empty_m_box = ctk.CTkFrame(cluster_box, fg_color="transparent")
            empty_m_box.pack(fill="x", padx=20, pady=24)
            ctk.CTkLabel(
                empty_m_box,
                text="Your interactive concept cluster will grow right here as you add notes and take quizzes!",
                font=ctk.CTkFont(size=13), text_color=MUTED_COLOR, justify="center"
            ).pack()

        # ✨ Generate from Notes button at bottom of Mind Map card
        ctk.CTkButton(
            mind_card, text="✨ Generate from Notes",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            fg_color=GOLD, hover_color="#E0B438", text_color="#000000",
            height=42, corner_radius=10,
            command=lambda: self.trigger_auto_chat("A.P.E.X., please generate a rich conceptual mind map and study outline based on my latest study notes right now!")
        ).pack(fill="x", padx=20, pady=(0, 20))

        # ── 4. WEAK AREAS & TARGETED IMPROVEMENT ──────────────────────────────
        if weak_areas and len(weak_areas) > 0:
            ctk.CTkLabel(self.progress_scroll, text="🎯 Areas of Improvement", font=ctk.CTkFont(size=16, weight="bold"), text_color=RED, anchor="w").pack(fill="x", padx=20, pady=(10, 6))
            for w in weak_areas:
                w_card = ctk.CTkFrame(self.progress_scroll, fg_color=SURFACE2_COLOR, corner_radius=12, border_color="#3A1A1A", border_width=1)
                w_card.pack(fill="x", padx=16, pady=6)
                
                q_text = w['question'].replace("__________", f"[{w['correct_answer']}]")
                ctk.CTkLabel(w_card, text=f"Missed: {q_text}", font=ctk.CTkFont(size=13, weight="bold"), text_color=TEXT_COLOR, wraplength=640, justify="left", anchor="w").pack(fill="x", padx=16, pady=(14, 4))
                ctk.CTkLabel(w_card, text=f"Correct Answer: {w['correct_answer']}  |  Topic: {w['title']}", font=ctk.CTkFont(size=12), text_color=GOLD, anchor="w").pack(fill="x", padx=16, pady=(0, 12))
                
                action_frame = ctk.CTkFrame(w_card, fg_color="transparent")
                action_frame.pack(fill="x", padx=16, pady=(0, 14))
                
                ctk.CTkButton(action_frame, text="📖 Review Summary", font=ctk.CTkFont(size=12, weight="bold"), 
                              fg_color=SURFACE3_COLOR, hover_color="#232942", text_color=TEXT_COLOR, height=30, width=125,
                              command=lambda sum_text=w['summary'], t_id=w['note_id']: self._review_summary(sum_text, t_id)).pack(side="left", padx=(0, 8))
                
                trick_prompt = f"A.P.E.X., please give me a short memory trick or mnemonic to remember that: {q_text}"
                ctk.CTkButton(action_frame, text="💡 Short Trick", font=ctk.CTkFont(size=12, weight="bold"), 
                              fg_color=SURFACE3_COLOR, hover_color="#232942", text_color=GOLD, height=30, width=115,
                              command=lambda p=trick_prompt: self.trigger_auto_chat(p)).pack(side="left", padx=(0, 8))
                
                map_prompt = f"A.P.E.X., please generate a concept mind map for: {w['title']}"
                ctk.CTkButton(action_frame, text="🗺️ Mind Map", font=ctk.CTkFont(size=12, weight="bold"), 
                              fg_color=SURFACE3_COLOR, hover_color="#232942", text_color=PURPLE, height=30, width=110,
                              command=lambda p=map_prompt: self.trigger_auto_chat(p)).pack(side="left")

    def _show_topic_details_modal(self, topic):
        """Show detailed history and missed questions when a user visits a specific topic."""
        modal = ctk.CTkToplevel(self)
        modal.title(f"Topic Mastery Details: {topic['title']}")
        modal.geometry("640x520")
        modal.configure(fg_color=SURFACE2_COLOR)
        modal.transient(self)
        modal.grab_set()

        ctk.CTkLabel(modal, text=f"📄 {topic['title']}", font=ctk.CTkFont(size=20, weight="bold"), text_color=GOLD).pack(pady=(20, 4), padx=24, anchor="w")
        ctk.CTkLabel(modal, text=f"Current Mastery Score: {topic['score']}/{topic['total']} ({topic['score_pct']}%)", font=ctk.CTkFont(size=14, weight="bold"), text_color=TEAL).pack(pady=(0, 16), padx=24, anchor="w")

        scroll = ctk.CTkScrollableFrame(modal, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=16, pady=4)

        try:
            history = get_topic_history(topic['note_id'])
            attempts = history.get('attempts', [])
            missed = history.get('missed_questions', [])

            if attempts:
                ctk.CTkLabel(scroll, text="📊 Quiz Attempt History:", font=ctk.CTkFont(size=15, weight="bold"), text_color=TEXT_COLOR, anchor="w").pack(fill="x", pady=(8, 6))
                for a in attempts:
                    row = ctk.CTkFrame(scroll, fg_color=SURFACE3_COLOR, corner_radius=8)
                    row.pack(fill="x", pady=3)
                    dt_str = str(a['created_at']).split('.')[0] if a.get('created_at') else "Recent"
                    ctk.CTkLabel(row, text=f"Attempt on {dt_str}", font=ctk.CTkFont(size=13), text_color=TEXT_COLOR).pack(side="left", padx=12, pady=8)
                    ctk.CTkLabel(row, text=f"{a['score']}/{a['total']} ({a['pct']}%)", font=ctk.CTkFont(size=13, weight="bold"), text_color=GOLD).pack(side="right", padx=12, pady=8)

            if missed:
                ctk.CTkLabel(scroll, text="💡 Missed Questions in this Topic:", font=ctk.CTkFont(size=15, weight="bold"), text_color=RED, anchor="w").pack(fill="x", pady=(18, 6))
                for m in missed:
                    m_box = ctk.CTkFrame(scroll, fg_color="#181D33", corner_radius=8, border_color="#3A1A1A", border_width=1)
                    m_box.pack(fill="x", pady=4)
                    ctk.CTkLabel(m_box, text=f"Q: {m['question']}", font=ctk.CTkFont(size=12, weight="bold"), text_color=TEXT_COLOR, wraplength=550, justify="left").pack(fill="x", padx=12, pady=(8, 2))
                    ctk.CTkLabel(m_box, text=f"Correct: {m['correct_answer']} (You picked: {m['user_answer']})", font=ctk.CTkFont(size=12), text_color=GOLD).pack(fill="x", padx=12, pady=(0, 8))
            elif not attempts:
                ctk.CTkLabel(scroll, text="No quiz history recorded yet for this topic.", font=ctk.CTkFont(size=13), text_color=MUTED_COLOR).pack(pady=20)
        except Exception as e:
            ctk.CTkLabel(scroll, text=f"Error loading topic details: {e}", text_color=RED).pack(pady=20)

        # Bottom actions
        bot_frame = ctk.CTkFrame(modal, fg_color="transparent")
        bot_frame.pack(fill="x", padx=24, pady=16)
        
        ctk.CTkButton(
            bot_frame, text="🤖 Study Notes with Qwen", font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=SURFACE3_COLOR, hover_color="#232942", text_color=TEAL, height=36,
            command=lambda: [modal.destroy(), self.trigger_auto_chat(f"A.P.E.X., let's do a quick deep dive and review on the topic: {topic['title']}")]
        ).pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            bot_frame, text="Close", font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=SURFACE3_COLOR, hover_color="#232942", text_color=TEXT_COLOR, height=36, width=90,
            command=modal.destroy
        ).pack(side="right")

    def _review_summary(self, summary_text, note_id):
        self.switch_view("home")
        self.add_summary_card(summary_text, note_id)

    # ══════════════════════════════════════════════════════════════════════════
    # ABOUT UI
    # ══════════════════════════════════════════════════════════════════════════
    def build_about_ui(self):
        self.about_frame.grid_rowconfigure(1, weight=1)
        self.about_frame.grid_columnconfigure(0, weight=1)

        # Header
        header = ctk.CTkFrame(self.about_frame, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 4))
        ctk.CTkLabel(header, text="ℹ️  About A.P.E.X.",
            font=ctk.CTkFont(family="Segoe UI", size=22, weight="bold"),
            text_color=TEXT_COLOR).pack(side="left")

        # Scrollable container
        self.about_scroll = ctk.CTkScrollableFrame(
            self.about_frame, fg_color="transparent", corner_radius=0)
        self.about_scroll.grid(row=1, column=0, sticky="nsew", padx=16, pady=(10, 16))
        self.about_scroll.grid_columnconfigure(0, weight=1)

        # ── 1. About App - Version Card ──────────────────────────────────────
        app_card = ctk.CTkFrame(self.about_scroll, fg_color=SURFACE2_COLOR, corner_radius=14, border_color="#202A48", border_width=1)
        app_card.grid(row=0, column=0, sticky="ew", padx=12, pady=10)
        app_card.grid_columnconfigure(0, weight=1)

        app_title_row = ctk.CTkFrame(app_card, fg_color="transparent")
        app_title_row.pack(fill="x", padx=20, pady=(18, 6))
        ctk.CTkLabel(app_title_row, text="✦  A.P.E.X.", font=ctk.CTkFont(family="Segoe UI", size=24, weight="bold"), text_color=GOLD).pack(side="left")
        ctk.CTkLabel(app_title_row, text="v2.0", font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"), text_color=BLUE, fg_color=SURFACE3_COLOR, corner_radius=6, padx=8, pady=2).pack(side="left", padx=10)

        ctk.CTkLabel(app_card, text="Artificial Processing Educational eXpert", font=ctk.CTkFont(family="Segoe UI", size=16, weight="bold"), text_color=TEXT_COLOR, anchor="w").pack(fill="x", padx=20, pady=(0, 10))
        
        app_desc = (
            "A.P.E.X. is an advanced, high-performance offline AI learning workspace designed to elevate study sessions into interactive "
            "and deeply engaging experiences. Powered by local state-of-the-art transformer models (DistilBART & Qwen 2.5), "
            "spaCy natural language processing, and custom voice interfaces, A.P.E.X. delivers instant summaries, dynamic MCQ generation, "
            "philosophical mentorship with an Ultron-inspired persona, and voice navigation completely offline—ensuring maximum privacy and speed."
        )
        ctk.CTkLabel(app_card, text=app_desc, font=ctk.CTkFont(family="Segoe UI", size=13), text_color=MUTED_COLOR, wraplength=680, justify="left").pack(fill="x", padx=20, pady=(0, 20))

        # ── 2. About Developer Card ──────────────────────────────────────────
        dev_card = ctk.CTkFrame(self.about_scroll, fg_color=SURFACE2_COLOR, corner_radius=14, border_color="#282048", border_width=1)
        dev_card.grid(row=1, column=0, sticky="ew", padx=12, pady=10)
        dev_card.grid_columnconfigure(0, weight=1)

        dev_title_row = ctk.CTkFrame(dev_card, fg_color="transparent")
        dev_title_row.pack(fill="x", padx=20, pady=(18, 6))
        ctk.CTkLabel(dev_title_row, text="👨‍💻  About Developer", font=ctk.CTkFont(family="Segoe UI", size=18, weight="bold"), text_color=PURPLE).pack(side="left")

        dev_info_row = ctk.CTkFrame(dev_card, fg_color="transparent")
        dev_info_row.pack(fill="x", padx=20, pady=(6, 18))
        
        ctk.CTkLabel(dev_info_row, text="Gaurav Soni", font=ctk.CTkFont(family="Segoe UI", size=22, weight="bold"), text_color=TEXT_COLOR).pack(anchor="w")
        ctk.CTkLabel(dev_info_row, text="Lead Developer, Architect & Mastermind of A.P.E.X.", font=ctk.CTkFont(family="Segoe UI", size=14, slant="italic"), text_color=TEAL).pack(anchor="w", pady=(2, 6))
        
        dev_desc = (
            "Designed and engineered from the ground up by Gaurav Soni with a relentless focus on modern aesthetic superiority, "
            "ultra-responsive full-screen canvas animations, multi-threaded AI execution, and seamless human-AI collaboration."
        )
        ctk.CTkLabel(dev_info_row, text=dev_desc, font=ctk.CTkFont(family="Segoe UI", size=13), text_color=MUTED_COLOR, wraplength=680, justify="left").pack(anchor="w", pady=(4, 0))

        # ── 3. Check for Updates Card ────────────────────────────────────────
        update_card = ctk.CTkFrame(self.about_scroll, fg_color=SURFACE2_COLOR, corner_radius=14, border_color="#1A3040", border_width=1)
        update_card.grid(row=2, column=0, sticky="ew", padx=12, pady=10)
        update_card.grid_columnconfigure(0, weight=1)

        update_top = ctk.CTkFrame(update_card, fg_color="transparent")
        update_top.pack(fill="x", padx=20, pady=(18, 6))
        ctk.CTkLabel(update_top, text="🔄  System Updates", font=ctk.CTkFont(family="Segoe UI", size=18, weight="bold"), text_color=TEAL).pack(side="left")
        from UpdateEngine import CURRENT_VERSION as _CV
        ctk.CTkLabel(update_top, text=f"v{_CV}", font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                     text_color=BLUE, fg_color=SURFACE3_COLOR, corner_radius=6, padx=8, pady=2).pack(side="left", padx=10)

        self.update_status_label = ctk.CTkLabel(
            update_card,
            text=f"Running v{_CV}  ·  Press the button to check for a newer version.",
            font=ctk.CTkFont(family="Segoe UI", size=13),
            text_color=MUTED_COLOR, justify="left", anchor="w"
        )
        self.update_status_label.pack(fill="x", padx=20, pady=(0, 6))

        # Changelog label (hidden until update found)
        self.update_changelog_label = ctk.CTkLabel(
            update_card, text="", font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=MUTED_COLOR, justify="left", anchor="w", wraplength=640
        )

        # Progress bar (hidden until downloading)
        self.update_progress_bar = ctk.CTkProgressBar(
            update_card, height=8, corner_radius=4,
            fg_color=SURFACE3_COLOR, progress_color=TEAL
        )
        self.update_progress_label = ctk.CTkLabel(
            update_card, text="", font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=MUTED_COLOR
        )

        update_btn_row = ctk.CTkFrame(update_card, fg_color="transparent")
        update_btn_row.pack(fill="x", padx=20, pady=(4, 20))

        self.check_update_btn = ctk.CTkButton(
            update_btn_row, text="🔄  Check for Updates",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            fg_color=BLUE, hover_color="#2563EB", text_color="#FFFFFF",
            height=38, corner_radius=10, width=190,
            command=self.check_for_updates
        )
        self.check_update_btn.pack(side="left")

        self._pending_update_info = None
        self.download_install_btn = ctk.CTkButton(
            update_btn_row, text="⬇  Download & Install",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            fg_color=GREEN, hover_color="#059669", text_color="#FFFFFF",
            height=38, corner_radius=10, width=200,
            command=self._start_update_download
        )
        # download_install_btn packed only when update is available

    # ── Update Logic ────────────────────────────────────────────────────────

    def check_for_updates(self):
        self.check_update_btn.configure(text="⏳  Checking…", state="disabled", fg_color=SURFACE3_COLOR)
        try: self.download_install_btn.pack_forget()
        except Exception: pass
        try: self.update_changelog_label.pack_forget()
        except Exception: pass
        self.update_status_label.configure(
            text="Connecting to GitHub release channel…", text_color=GOLD)
        self.set_status("Checking for system updates…", state="busy")
        threading.Thread(target=self._run_update_check, daemon=True).start()

    def _run_update_check(self):
        try:
            from UpdateEngine import check_for_update
            info = check_for_update()
            self.after(0, self._update_check_result, info, None)
        except Exception as exc:
            self.after(0, self._update_check_result, None, str(exc))

    def _update_check_result(self, info, error_msg):
        from UpdateEngine import CURRENT_VERSION as _CV
        self.check_update_btn.configure(text="🔄  Check Again", state="normal", fg_color=BLUE)
        if error_msg:
            self.update_status_label.configure(
                text=f"⚠️  Could not reach update server.\n"
                     f"Running v{_CV}  ·  Check your internet connection or try again later.\n"
                     f"({error_msg})",
                text_color=GOLD
            )
            self.set_status("Update check failed — offline or server unreachable", state="warn")
            return
        if info.is_newer:
            size_txt = f"  ({info.file_size_mb} MB)" if info.file_size_mb else ""
            self.update_status_label.configure(
                text=f"🆕  New version available: v{info.latest_version}{size_txt}  (you have v{_CV})",
                text_color="#34D399"
            )
            notes = info.release_notes[:400] + ("…" if len(info.release_notes) > 400 else "")
            self.update_changelog_label.configure(text=f"What's new:\n{notes}", text_color=MUTED_COLOR)
            self.update_changelog_label.pack(fill="x", padx=20, pady=(0, 10))
            self._pending_update_info = info
            self.download_install_btn.pack(side="left", padx=(12, 0))
            self.set_status(f"Update available: v{info.latest_version}", state="warn")
        else:
            self.update_status_label.configure(
                text=f"✅  A.P.E.X. is up to date  (v{_CV} is the latest release).\n"
                     f"✨ Future updates will appear here automatically.",
                text_color=GREEN
            )
            self.set_status(f"A.P.E.X. is up to date (v{_CV})", state="ok")

    def _start_update_download(self):
        if not self._pending_update_info:
            return
        info = self._pending_update_info
        self.check_update_btn.configure(state="disabled", text="⏳ Downloading…")
        self.download_install_btn.configure(state="disabled", text="⬇  Downloading…")
        self.update_progress_bar.set(0)
        self.update_progress_bar.pack(fill="x", padx=20, pady=(0, 4))
        self.update_progress_label.configure(text="Starting download…")
        self.update_progress_label.pack(padx=20, pady=(0, 10))
        self.set_status("Downloading update…", state="busy")
        threading.Thread(
            target=self._run_download_thread,
            args=(info.download_url, info.file_size_mb),
            daemon=True
        ).start()

    def _run_download_thread(self, url, file_size_mb):
        from UpdateEngine import download_update
        def on_progress(downloaded_bytes, total_bytes):
            if total_bytes > 0:
                pct = downloaded_bytes / total_bytes
                mb_done  = downloaded_bytes / (1024 * 1024)
                mb_total = total_bytes / (1024 * 1024)
                label = f"{mb_done:.1f} MB / {mb_total:.1f} MB  ({int(pct*100)}%)"
            else:
                mb_done = downloaded_bytes / (1024 * 1024)
                pct = min(mb_done / max(file_size_mb, 1), 0.99) if file_size_mb else 0
                label = f"{mb_done:.1f} MB downloaded…"
            self.after(0, self._update_progress_ui, pct, label)
        try:
            installer_path = download_update(url, progress_callback=on_progress)
            self.after(0, self._on_download_complete, installer_path)
        except Exception as exc:
            self.after(0, self._on_download_error, str(exc))

    def _update_progress_ui(self, fraction, label_text):
        try:
            self.update_progress_bar.set(fraction)
            self.update_progress_label.configure(text=label_text)
        except Exception:
            pass

    def _on_download_complete(self, installer_path):
        from UpdateEngine import install_and_relaunch
        self.update_progress_bar.set(1.0)
        self.update_progress_label.configure(
            text="✅  Download complete! Installing now — the app will restart.", text_color=GREEN)
        self.set_status("Installing update… A.P.E.X. will restart automatically.", state="ok")
        self.update()
        self.after(1800, lambda: install_and_relaunch(installer_path))

    def _on_download_error(self, error_msg):
        self.update_progress_bar.pack_forget()
        self.update_progress_label.pack_forget()
        self.check_update_btn.configure(state="normal", text="🔄  Check Again", fg_color=BLUE)
        self.download_install_btn.configure(state="normal", text="⬇  Retry Download")
        self.update_status_label.configure(
            text=f"❌  Download failed.\n{error_msg}\nCheck your internet connection and try again.",
            text_color=RED
        )
        self.set_status("Update download failed", state="error")


    # ══════════════════════════════════════════════════════════════════════════
    # VIEW SWITCHING
    # ══════════════════════════════════════════════════════════════════════════
    def switch_view(self, view):
        """Switch between Home, History, and Progress with smooth transitions."""
        # Allow re-clicking History or Progress to refresh
        if self.current_view == view:
            if view == "history":
                if not hasattr(self, "history_scroll"):
                    self.build_history_ui()
                self.load_history(force_refresh=True)
            elif view == "progress":
                if not hasattr(self, "progress_scroll"):
                    self.build_progress_ui()
                self.load_progress(force_refresh=True)
            elif view == "about":
                if not hasattr(self, "about_scroll"):
                    self.build_about_ui()
            return

        self.current_view = view

        # ── Nav button active styles (all four updated atomically) ──────────
        nav_states = {
            "home":     ("#1E284D", GOLD),
            "history":  ("#1E284E", TEAL),
            "progress": ("#1E284F", PURPLE),
            "about":    ("#1E2850", BLUE),
        }
        for nav_btn, key in [
            (self.nav_home, "home"),
            (self.nav_history, "history"),
            (self.nav_progress, "progress"),
            (self.nav_about, "about"),
        ]:
            is_active = (key == view)
            if is_active:
                nav_btn.configure(
                    fg_color=nav_states[key][0],
                    border_color=nav_states[key][1],
                    border_width=1.5,
                    text_color=nav_states[key][1]
                )
            else:
                nav_btn.configure(
                    fg_color="transparent",
                    border_color="#1C2444",
                    border_width=1,
                    text_color=MUTED_COLOR
                )

        # ── Panel raise + topbar title ───────────────────────────────────────
        if view == "home":
            self.topbar_title.configure(text="🏠  Home — Learning Workspace")
            self.home_panel.tkraise()
            self.after(80, lambda: self.output_scroll._parent_canvas.yview_moveto(1.0))

        elif view == "history":
            if not hasattr(self, "history_scroll"):
                self.build_history_ui()
            self.topbar_title.configure(text="📋  Chat History")
            self.history_frame.tkraise()
            self.after(20, self.load_history)

        elif view == "progress":
            if not hasattr(self, "progress_scroll"):
                self.build_progress_ui()
            self.topbar_title.configure(text="📊  My Progress")
            self.progress_frame.tkraise()
            self.after(20, self.load_progress)

        elif view == "about":
            if not hasattr(self, "about_scroll"):
                self.build_about_ui()
            self.topbar_title.configure(text="ℹ️  About A.P.E.X.")
            self.about_frame.tkraise()

    # ══════════════════════════════════════════════════════════════════════════
    # BACKGROUND CHAT MODEL PRELOAD
    # ══════════════════════════════════════════════════════════════════════════
    def _preload_chat_model_bg(self):
        """Start loading the Qwen chat model in the background right after the
        window appears — so it’s ready by the time the user types their first
        question.  Runs entirely off the main thread; never blocks the UI."""
        if chat_engine.is_loaded:
            return
        self.set_status(
            "AI brain loading in background…",
            state="busy", step="Preloading Qwen2.5-0.5B")
        def _do_load():
            try:
                chat_engine.load_model()
                self.after(0, lambda: self.set_status(
                    "AI ready — just type your question!",
                    state="ok", step="Qwen2.5 loaded"))
                self.after(4000, lambda: self.set_status("A.P.E.X. Ready"))
            except Exception as e:
                self.after(0, lambda: self.set_status(
                    f"AI preload warning: {e}", state="warn"))
        threading.Thread(target=_do_load, daemon=True).start()

    def _select_length_chip(self, vals, label):
        """Highlight the selected chip/mode and store depth settings for all features."""
        self._output_level = {"label": label, **vals}
        self.current_model_choice = label
        if hasattr(self, "model_selector") and self.model_selector:
            try:
                self.model_selector.set(label)
            except Exception:
                pass
        for name, btn in getattr(self, "_chip_buttons", {}).items():
            active = (name == label)
            if name == "Smart":
                accent, accent_hover, accent_text = PURPLE, "#6D28D9", "#FFFFFF"
            elif name == "Explain":
                accent, accent_hover, accent_text = TEAL, "#1AA898", "#FFFFFF"
            else:
                accent, accent_hover, accent_text = GOLD, "#E8A020", "#000000"
            try:
                btn.configure(
                    fg_color    = accent       if active else SURFACE3_COLOR,
                    hover_color = accent_hover if active else "#232942",
                    text_color  = accent_text  if active else MUTED_COLOR,
                    border_color= accent       if active else "#2A3050",
                )
            except Exception:
                pass
        self._update_level_label()
        self._apply_model_glow(focused=False)
        status_msgs = {
            "Smart":    "Smart mode — APEX auto-adjusts depth, asks follow-ups, gives suggestions ✦",
            "Pro":      "Pro mode — High-capacity detailed reasoning & responses 🧠",
            "Fast":     "Fast mode — Brief, lightning-quick answers ⚡",
            "Explain":  "Explain mode — full teacher-style deep explanation 🔬",
        }
        self.set_status(status_msgs.get(label, f"Mode: {label}"), state="ok")
        self.after(2500, lambda: self.set_status("A.P.E.X. Ready"))

    # ══════════════════════════════════════════════════════════════════════════
    # FILE UPLOAD
    # ══════════════════════════════════════════════════════════════════════════
    def process_file_upload(self):
        filepath = filedialog.askopenfilename(
            title="Select a Study Document",
            filetypes=[
                ("All Supported Files", "*.pdf;*.docx;*.txt;*.png;*.jpg;*.jpeg"),
                ("Images",             "*.png;*.jpg;*.jpeg"),
                ("PDF Files",          "*.pdf"),
                ("Word Documents",     "*.docx"),
                ("Text Files",         "*.txt"),
                ("All Files",          "*.*"),
            ]
        )
        if not filepath: return

        ext = os.path.splitext(filepath)[1].upper().lstrip(".")
        self.upload_btn.configure(text="⏳", state="disabled")
        curr = self.textbox_input.get("1.0", "end-1c").strip()
        if not curr:
            self.textbox_input.insert("1.0", f"⏳ Reading {ext} document… please wait.")
        self.set_status(f"Reading {ext} file — extracting text…", state="busy",
                        step=f"File → Text Extraction [{ext}]")
        self.update()
        threading.Thread(target=self._run_file_extraction, args=(filepath,), daemon=True).start()

    def _run_file_extraction(self, filepath):
        ext = os.path.splitext(filepath)[1].lower()
        extracted = ""
        try:
            if ext == ".pdf":
                doc = fitz.open(filepath)
                for page in doc: extracted += page.get_text()
                doc.close()
            elif ext == ".docx":
                doc = docx.Document(filepath)
                for para in doc.paragraphs: extracted += para.text + "\n"
            elif ext == ".txt":
                with open(filepath, "r", encoding="utf-8") as f:
                    extracted = f.read()
            elif ext in [".png", ".jpg", ".jpeg"]:
                # Use pytesseract + Pillow for OCR (easyocr removed — not installed)
                try:
                    import pytesseract
                    from PIL import Image
                    img = Image.open(filepath)
                    extracted = pytesseract.image_to_string(img)
                    if not extracted.strip():
                        extracted = "(No readable text found in this image. The image may contain only graphics or hand-written content.)"
                except pytesseract.TesseractNotFoundError:
                    extracted = (
                        "⚠️ Tesseract OCR engine is not installed on this device.\n\n"
                        "To enable image text extraction:\n"
                        "  1. Download Tesseract from: https://github.com/UB-Mannheim/tesseract/wiki\n"
                        "  2. Install it and restart A.P.E.X.\n\n"
                        "Alternatively, copy the text manually and paste it into the chat."
                    )
            else:
                extracted = "Error: Unsupported file format."
            
            # Extract title
            title = os.path.splitext(os.path.basename(filepath))[0]
            self.after(0, self._file_extraction_success, extracted.strip(), title)
        except Exception as e:
            self.after(0, self._file_extraction_error, str(e))

    def _file_extraction_success(self, text, title):
        self.current_file_title = title
        self.attached_file_context = {"title": title, "text": text}
        
        # Clear temporary loading text without overwriting any custom prompt the user typed while waiting!
        curr = self.textbox_input.get("1.0", "end-1c").strip()
        if "Reading" in curr or "please wait" in curr or "Extracting" in curr:
            self.textbox_input.delete("1.0", "end")
            
        self._show_file_attachment_badge(title, len(text.split()))
        self.upload_btn.configure(text="＋", state="normal")
        self.set_status(f"📎 Attached: “{title}” ({len(text.split())} words) — ready for prompt!",
                        state="ok", step="Text Extraction → Attached")
        self.after(4000, lambda: self.set_status("A.P.E.X. Ready · Type any prompt or ask specific questions"))

    def _file_extraction_error(self, error_msg):
        curr = self.textbox_input.get("1.0", "end-1c").strip()
        if "Reading" in curr or "please wait" in curr or "Extracting" in curr:
            self.textbox_input.delete("1.0", "end")
        self.add_chat_bubble("A.P.E.X.", f"⚠️  Error reading document: {error_msg}", RED, is_user=False)
        self.upload_btn.configure(text="＋", state="normal")
        self.set_status(f"File extraction failed", state="error",
                        step="Text Extraction → Error")

    def _show_file_attachment_badge(self, title, word_count):
        """Displays a sleek taskbar-style thumbnail badge right above the bottom input bar."""
        if not hasattr(self, "attachment_bar") or self.attachment_bar is None:
            self.attachment_bar = ctk.CTkFrame(self.main_container, fg_color="transparent")
            self.attachment_bar.grid(row=2, column=0, sticky="ew", padx=28, pady=(0, 6))
            # Push input_shadow down to row=3
            self.input_shadow.grid(row=3, column=0, sticky="ew", padx=24, pady=(0, 20))
        
        for widget in self.attachment_bar.winfo_children():
            widget.destroy()
        
        self.attachment_bar.grid()
        
        ext = os.path.splitext(title)[1].lower() if "." in title else ""
        icon = "🖼" if ext in [".png", ".jpg", ".jpeg"] else "📑" if ext == ".docx" else "📄"
        
        badge = ctk.CTkFrame(
            self.attachment_bar,
            fg_color="#131830",
            corner_radius=14,
            border_color="#3B82F6",
            border_width=1
        )
        badge.pack(side="left", padx=0, pady=0)
        
        lbl = ctk.CTkLabel(
            badge,
            text=f"{icon}  {title}   ·   {word_count} words attached",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color="#93C5FD"
        )
        lbl.pack(side="left", padx=(14, 10), pady=6)
        
        remove_btn = ctk.CTkButton(
            badge,
            text="✕",
            font=ctk.CTkFont(size=12, weight="bold"),
            width=22, height=22, corner_radius=11,
            fg_color="#252E58", hover_color="#EF4444", text_color="#FFFFFF",
            command=self._remove_attached_file
        )
        remove_btn.pack(side="left", padx=(0, 10), pady=6)
        
        # Confirmation chat bubble explaining APEX's deep logical understanding
        self.add_chat_bubble("A.P.E.X.",
            f"📎 **Document Attached: `{title}`** ({word_count} words)\n\n"
            f"I have deeply indexed and memorized this document/question paper.",
            BLUE, is_user=False)

    def _remove_attached_file(self):
        """Detaches the file and hides the thumbnail badge."""
        self.attached_file_context = None
        self.current_file_title = None
        if hasattr(self, "attachment_bar") and self.attachment_bar:
            self.attachment_bar.grid_remove()
        self.set_status("Attached document removed", state="ok")

    # ══════════════════════════════════════════════════════════════════════════
    # SUMMARIZE
    # ══════════════════════════════════════════════════════════════════════════
    def start_summarize(self):
        raw_text = self.textbox_input.get("1.0", "end-1c").strip()
        
        # If user asks to summarize while a file is attached, or if raw_text is brief like "summarize this":
        if getattr(self, "attached_file_context", None) and self.attached_file_context.get("text"):
            if not raw_text or len(raw_text) < 50 or any(k in raw_text.lower() for k in ["summariz", "summary", "brief", "saransh", "short"]):
                raw_text = self.attached_file_context["text"]
                if not self.current_file_title:
                    self.current_file_title = self.attached_file_context.get("title", "Attached Document")
                    
        if len(raw_text) < 50:
            self.set_status("Input too short — need at least 50 characters or an attached document to summarize", state="warn")
            self.add_chat_bubble('A.P.E.X.',
                "⚠️  Please attach a study document or paste at least a paragraph of notes to summarize.",
                RED, is_user=False)
            return

        # Switch to home if needed (no-op when already home)
        if self.current_view != "home":
            self.switch_view("home")

        self.send_button.configure(state="disabled")
        self.current_note_id = None
        self.set_status("Summarizing document…", state="busy",
                        step="Input → DistilBART tokenizer → Beam search → Summary")

        title = self.current_file_title
        if not title:
            first_line = raw_text.strip().split('\n')[0].strip()
            if len(first_line) > 40:
                words = first_line.split()
                title = " ".join(words[:5])
                if len(title) > 40:
                    title = title[:37] + "..."
            else:
                title = first_line
            title = title or "Untitled Note"

        threading.Thread(target=self._run_summarize, args=(raw_text, title), daemon=True).start()

    def _run_summarize(self, raw_text, title):
        try:
            target_length = self._output_level["summary"]
            note_id, summary = summarize_only(raw_text, target_length, title=title)
            self.after(0, self._summarize_success, note_id, summary)
        except Exception as e:
            self.after(0, self._summarize_error, str(e))

    def _summarize_success(self, note_id, summary):
        self.add_summary_card(summary, note_id)
        word_count = len(summary.split())
        self.send_button.configure(state="normal")
        self.set_status(f"Summary generated — {word_count} words  ●  Note #{note_id} saved to database",
                        state="ok", step="DistilBART → DB Save → Done")
        self.after(5000, lambda: self.set_status("A.P.E.X. Ready"))

    def _summarize_error(self, error_msg):
        self.add_chat_bubble('A.P.E.X.', f"Error generating summary: {error_msg}", RED, is_user=False)
        self.send_button.configure(state="normal")
        self.set_status(f"Summarizer error: {error_msg}", state="error",
                        step="DistilBART → Error")

    # ══════════════════════════════════════════════════════════════════════════
    # QUIZ
    # ══════════════════════════════════════════════════════════════════════════
    def _sanitize_quiz_text(self, text):
        """Strip AI artifacts, loading messages, and single-word lines from source text
        before passing it to the quiz generator."""
        import re
        junk_re = re.compile(
            r"(\[.*?\]|loading.*?wait|certainly!?|please wait|extracting text"
            r"|summarizing|generating.*?wait|ai model|^error|welcome to"
            r"|apex\.?$)",
            re.IGNORECASE | re.MULTILINE
        )
        # Remove content between square brackets first
        text = re.sub(r'\[.*?\]', '', text)
        lines = text.splitlines()
        clean = []
        for line in lines:
            stripped = line.strip()
            # Skip short lines (< 30 chars), junk patterns, or lone words
            if len(stripped) < 30:
                continue
            if junk_re.search(stripped):
                continue
            clean.append(line)
        return "\n".join(clean)

    def start_quiz(self, user_prompt=None):
        print(f"[MCQ] start_quiz() called, user_prompt='{user_prompt}'")
        summary_text = getattr(self, 'last_summary_text', '')
        raw_text     = self.textbox_input.get("1.0", "end-1c").strip()

        # Safety: re-enable button in case it was stuck disabled from a previous chat session
        self.send_button.configure(state="normal")
        self.switch_view("home")

        # Guard: treat last_summary_text as invalid if it looks like a loading/error message
        _invalid_prefixes = ("Error", "Welcome", "Generating summary", "Extracting text",
                             "Loading", "[Loading", "Certainly", "Hello")
        summary_valid = (
            bool(summary_text)
            and not summary_text.startswith(_invalid_prefixes)
            and len(summary_text.split()) > 15
        )

        import re

        # ── Check if user is referring to the previous AI reply ("of this", "this") ──
        is_referential = bool(user_prompt and re.search(
            r"\b(this|of this|above|it|that)\b", user_prompt, re.I
        ))

        # ── Try to pull last AI chat reply as source text ─────────────────────
        last_ai_reply = ""
        try:
            from ChatEngine import chat_engine
            for msg in reversed(chat_engine.messages):
                if msg.get("role") == "assistant":
                    last_ai_reply = msg.get("content", "").strip()
                    break
        except Exception:
            pass

        last_ai_reply_valid = (
            bool(last_ai_reply)
            and len(last_ai_reply.split()) > 15
        )

        # If referential ("of this") and there IS a previous AI reply, use it as source
        if is_referential and last_ai_reply_valid and not summary_valid:
            source_text  = self._sanitize_quiz_text(last_ai_reply)
            source_label = "💬  Generating MCQ from last AI reply…"
            source_done  = "✅  MCQ generated from: Last Chat Reply"
            print("[MCQ] Source: Last AI chat reply (referential prompt)")
            if not source_text or len(source_text.split()) < 10:
                self.add_chat_bubble('A.P.E.X.',
                    "⚠️  The previous reply is too short to generate MCQs from.",
                    "#F87171", is_user=False)
                return
            self.add_chat_bubble('A.P.E.X.', 'Generating MCQs from the previous response…', BLUE, is_user=False)
            self.send_button.configure(state="disabled")
            self.set_status("Generating MCQ questions…", state="busy",
                            step="Text → spaCy NLP → Keyword Extraction → Question Builder")
            threading.Thread(
                target=self._run_quiz,
                args=(source_text, self.current_note_id, source_done),
                daemon=True).start()
            return

        topic_clean = None
        if user_prompt:
            topic_clean = re.sub(
                r"\b(generate|create|make|the|some|an|a|mcqs?|quizzes|quiz|questions?|regarding|about|on|for|please|can|you|this|of|it|that|above)\b",
                "", user_prompt, flags=re.I
            ).strip()

        # If user asked for MCQs about a specific topic (e.g. "deadlock"), OR if no source note exists:
        if (topic_clean and len(topic_clean) >= 3) or (not summary_valid and not (raw_text and len(raw_text) > 50)):
            topic = topic_clean if (topic_clean and len(topic_clean) >= 3) else (user_prompt or "General Knowledge")
            source_done = f"✅  MCQ generated on: {topic.title()}"
            print(f"[MCQ] Dynamic topic requested: {topic}")
            self.set_status(f"Generating study material & interactive MCQs on '{topic}'…", state="busy")
            self.send_button.configure(state="disabled")
            threading.Thread(
                target=self._run_quiz_dynamic,
                args=(topic, self.current_note_id, source_done),
                daemon=True).start()
            return

        # Determine source text from attached document or existing note / summary
        if getattr(self, "attached_file_context", None) and self.attached_file_context.get("text"):
            source_text  = self._sanitize_quiz_text(self.attached_file_context["text"])
            doc_title    = self.attached_file_context.get("title", "Attached Document")
            source_label = f"📄  Generating MCQ from Attached File: {doc_title}…"
            source_done  = f"✅  MCQ generated from: {doc_title}"
            print(f"[MCQ] Source: Attached File '{doc_title}'")
        elif summary_valid:
            source_text  = self._sanitize_quiz_text(summary_text)
            source_label = "💬  Generating MCQ from AI Summary…"
            source_done  = "✅  MCQ generated from: AI Summary"
            print("[MCQ] Source: AI Summary")
        elif raw_text and len(raw_text) > 50:
            source_text  = self._sanitize_quiz_text(raw_text)
            source_label = "📝  Generating MCQ from Raw Input…"
            source_done  = "✅  MCQ generated from: Raw Input"
            print("[MCQ] Source: Raw Input")
        else:
            self.add_chat_bubble('A.P.E.X.',
                "⚠️  Please attach a study document, paste notes, or specify a topic before creating a quiz.",
                "#F87171", is_user=False)
            return

        if not source_text or len(source_text.split()) < 10:
            self.add_chat_bubble('A.P.E.X.',
                "⚠️  The source text is too short or contains only AI messages.  Paste proper study notes first.",
                "#F87171", is_user=False)
            self.set_status("Source text too short for quiz generation", state="warn")
            return

        self.add_chat_bubble('A.P.E.X.', 'Generating MCQs from your notes…', BLUE, is_user=False)
        self.send_button.configure(state="disabled")
        self.set_status("Generating MCQ questions…", state="busy",
                        step="Text → spaCy NLP → Keyword Extraction → Question Builder")
        print(f"[MCQ] Launching background thread, text_length={len(source_text)}")
        threading.Thread(
            target=self._run_quiz,
            args=(source_text, self.current_note_id, source_done),
            daemon=True).start()

    def _run_quiz_dynamic(self, topic, note_id, source_done_label):
        print(f"[MCQ] _run_quiz_dynamic() thread started for topic: {topic}")
        try:
            from ChatEngine import chat_engine
            if not chat_engine.is_loaded:
                self.after(0, lambda: self.set_status("Loading Qwen2.5 model to prepare quiz material…", state="busy"))
                chat_engine.load_model()

            prompt = (
                f"Provide a clear, highly informative educational overview of: {topic}. "
                "Include key definitions, terminology, factual mechanisms, and core concepts in 5 to 7 detailed sentences."
            )

            chunks = []
            chat_engine.generate_reply(
                prompt,
                callback_chunk=lambda c: chunks.append(c),
                callback_done=lambda stopped_early: None,
                callback_error=lambda err: (_ for _ in ()).throw(RuntimeError(err)),
                max_new_tokens=400
            )
            full_text = "".join(chunks).strip()
            import re
            full_text = re.sub(r"💡\s*tip:.*", "", full_text, flags=re.I | re.S).strip()
            full_text = re.sub(r"🔗.*", "", full_text, flags=re.I | re.S).strip()

            if len(full_text.split()) < 25:
                full_text = (
                    f"A {topic} is a significant concept with specific mechanisms and definitions. "
                    f"Understanding {topic} involves analyzing key processes, resources, and interactions. "
                    f"{full_text}"
                )

            self.last_summary_text = full_text

            quizzes = generate_quiz_only(full_text, note_id=note_id, max_questions=self._output_level["mcq"])
            print(f"[MCQ] _run_quiz_dynamic generated {len(quizzes)} questions")
            self.after(0, self._quiz_success, quizzes, source_done_label)
        except Exception as e:
            import traceback
            traceback.print_exc()
            self.after(0, self._quiz_error, str(e))

    def _run_quiz(self, text, note_id, source_done_label):
        print("[MCQ] _run_quiz() thread started")
        try:
            quizzes = generate_quiz_only(text, note_id=note_id, max_questions=self._output_level["mcq"])
            print(f"[MCQ] generate_quiz_only() returned {len(quizzes)} questions")
            self.after(0, self._quiz_success, quizzes, source_done_label)
        except Exception as e:
            import traceback
            print(f"[MCQ] EXCEPTION in _run_quiz: {e}")
            traceback.print_exc()
            self.after(0, self._quiz_error, str(e))

    def _quiz_success(self, quizzes, source_done_label):
        print(f"[MCQ] _quiz_success() called, {len(quizzes)} questions")
        try:
            self.send_button.configure(state="normal")
            if quizzes:
                self.add_mcq_card(quizzes, self.current_note_id, source_done_label)
                self.set_status(
                    f"MCQ ready — {len(quizzes)} questions generated",
                    state="ok", step="spaCy NLP → Quiz Builder → Done")
                self.after(5000, lambda: self.set_status("A.P.E.X. Ready"))
            else:
                self.add_chat_bubble('A.P.E.X.', "⚠️ Could not generate questions. Try more detailed text (at least 3–4 sentences with named terms).", RED, is_user=False)
                self.set_status("MCQ generation returned 0 questions — text may be too short or generic",
                                state="warn", step="spaCy NLP → No keywords found")
        except Exception as e:
            import traceback
            print(f"[MCQ] EXCEPTION in _quiz_success: {e}")
            traceback.print_exc()
            self.send_button.configure(state="normal")
            self.add_chat_bubble('A.P.E.X.', f"❌ UI Error: {e}", RED, is_user=False)
            self.set_status(f"MCQ UI error: {e}", state="error")

    def _quiz_error(self, error_msg):
        print(f"[MCQ] _quiz_error(): {error_msg}")
        self.send_button.configure(state="normal")
        self.add_chat_bubble('A.P.E.X.', f"❌ Error generating quiz: {error_msg}", RED, is_user=False)
        self.set_status(f"MCQ generation failed: {error_msg}", state="error",
                        step="spaCy NLP → Error")

    # ══════════════════════════════════════════════════════════════════════════
    # CHAT & STREAMING PIPELINE
    # ══════════════════════════════════════════════════════════════════════════
    def append_chat(self, sender, text, color=TEXT_COLOR):
        self.add_chat_bubble(sender, text, color, is_user=(sender == 'You'))

    def _start_thinking_animation(self, tb, initial_msg="⚡ A.P.E.X. is thinking..."):
        """Start the animated dot-dot-dot indicator inside the chat bubble."""
        self._stop_thinking_animation()
        self._thinking_tb = tb
        self._thinking_tick_count = 0
        if tb and tb.winfo_exists():
            tb.configure(state="normal")
            tb.delete("1.0", "end")
            tb.insert("1.0", initial_msg, "ai_reply")
            tb.configure(state="disabled")
        self._thinking_tick(initial_msg.rstrip("."))

    def _thinking_tick(self, base_msg):
        if not self._thinking_tb or not self._thinking_tb.winfo_exists():
            return
        dots = "." * ((self._thinking_tick_count % 3) + 1)
        self._thinking_tick_count += 1
        tb = self._thinking_tb
        try:
            tb.configure(state="normal")
            tb.delete("1.0", "end")
            tb.insert("1.0", f"{base_msg}{dots}", "ai_reply")
            tb.configure(state="disabled")
        except Exception:
            return
        self._thinking_timer_id = self.after(350, self._thinking_tick, base_msg)

    def _stop_thinking_animation(self):
        """Cleanly cancel the thinking animation job if active."""
        if self._thinking_timer_id is not None:
            try:
                self.after_cancel(self._thinking_timer_id)
            except Exception:
                pass
            self._thinking_timer_id = None
        self._thinking_tb = None

    def _check_stream_start(self):
        """Called on main thread right when model tokens begin streaming."""
        if self._thinking_timer_id is not None or getattr(self, '_loading_placeholder_shown', False):
            self._stop_thinking_animation()
            self._loading_placeholder_shown = False
            self._clear_active_bubble()
        if not self._is_typing:
            self._is_typing = True
            self._typewriter_tick_count = 0
            self._cached_tb_chars = 0
            self._cached_tb_newlines = 0
            self._typewriter_tick()

    def append_chat_chunk(self, text):
        self._raw_stream_buffer.append(text)
        self._check_stream_start()

    def _clear_active_bubble(self):
        """Clear the active AI bubble textbox and pending buffer (removes loading/thinking placeholder)."""
        self._stop_thinking_animation()
        self._chat_buffer = ""
        self._raw_stream_buffer.clear()
        self._cached_tb_chars = 0
        self._cached_tb_newlines = 0
        tb = self.active_ai_bubble_textbox
        if tb and tb.winfo_exists():
            tb.configure(state="normal")
            tb.delete("1.0", "end")
            tb.configure(state="disabled")

    def _typewriter_tick(self):
        # Pull all queued chunks from _raw_stream_buffer into a local string block
        if self._raw_stream_buffer:
            self._chat_buffer += "".join(self._raw_stream_buffer)
            self._raw_stream_buffer.clear()

        if not self._chat_buffer:
            self._is_typing = False
            if self._chat_done_pending:
                self._chat_done_pending = False
                self._chat_done_final(stopped_early=getattr(self, "_stopped_early", False))
            return

        # Take a larger chunk per tick (at least 8 chars or 33% of remaining buffer)
        chars_to_take = max(8, len(self._chat_buffer) // 3)
        chunk = self._chat_buffer[:chars_to_take]
        self._chat_buffer = self._chat_buffer[chars_to_take:]

        tb = self.active_ai_bubble_textbox
        if tb and tb.winfo_exists():
            tb.configure(state="normal")
            tb.insert("end", chunk, "ai_reply")

            self._cached_tb_chars += len(chunk)
            self._cached_tb_newlines += chunk.count("\n")

            # Calculate exact height using Tkinter ypixels so text is NEVER cut off
            try:
                exact_h = tb._textbox.count("1.0", "end", "update", "ypixels")
                if isinstance(exact_h, (list, tuple)):
                    exact_h = exact_h[0]
                if exact_h and exact_h > 0:
                    new_height = max(36, int(exact_h) + 16)
                    if new_height != self._last_bubble_height:
                        self._last_bubble_height = new_height
                        tb.configure(height=new_height)
            except Exception:
                new_height = max(30, (self._cached_tb_newlines + self._cached_tb_chars // 55 + 1) * 24)
                if new_height != self._last_bubble_height:
                    self._last_bubble_height = new_height
                    tb.configure(height=new_height)

            tb.see("end")
            tb.configure(state="disabled")

            self._typewriter_tick_count += 1
            if self._auto_scroll_enabled and (self._typewriter_tick_count % 6 == 0):
                self.output_scroll._parent_canvas.yview_moveto(1.0)

        # 25ms ≈ 40 FPS — buttery smooth, fast, zero stutter
        # Bug 8 fixed: guard against scheduling on a destroyed window
        try:
            if self.winfo_exists():
                self.after(25, self._typewriter_tick)
        except Exception:
            pass

    def trigger_auto_chat(self, prompt):
        """Programmatically sends a message to the AI Chat."""
        self.textbox_input.delete("1.0", "end")
        self.textbox_input.insert("1.0", prompt)
        self.start_chat()

    def _on_stop_resume_click(self):
        """Handle click on the Stop / Resume button in the status bar."""
        if not self._is_stopping:
            # ── STOP ────────────────────────────────────────────────────────
            self._is_stopping = True
            chat_engine.stop()
            self._stop_btn.configure(
                text="▶  Resume",
                fg_color="#0A2A18", hover_color="#0E3D22",
                text_color="#22C55E")
            self.set_status("Generation stopped — click ▶ Resume to regenerate",
                            state="warn", step="Stopped by user")
        else:
            # ── RESUME ──────────────────────────────────────────────────────
            self._is_stopping = False
            self._stop_btn.pack_forget()
            # Re-fire the last prompt so the user gets a fresh answer
            if self._last_chat_prompt:
                self.trigger_auto_chat(self._last_chat_prompt)

    def _show_stop_button(self):
        """Show the Stop button in the status bar."""
        self._is_stopping = False
        self._stop_btn.configure(
            text="⏹  Stop",
            fg_color="#3A1010", hover_color="#5A1A1A",
            text_color=RED)
        self._stop_btn.pack(side="right", padx=(0, 6))

    def _hide_stop_button(self):
        """Hide the Stop button (task finished or errored)."""
        self._is_stopping = False
        self._stop_btn.pack_forget()

    # ══════════════════════════════════════════════════════════════════════════
    # VOICE INPUT — Mic button handler
    # ══════════════════════════════════════════════════════════════════════════
    def _start_mic_input(self):
        """Called when user clicks the 🎙 Mic button."""
        if not MIC_AVAILABLE:
            self.set_status("Mic unavailable — install sounddevice & SpeechRecognition",
                            state="warn")
            return
        if voice_engine.is_listening:
            return  # already recording

        # ── Mic-ON sound (soft double-beep) ──────────────────────────────────
        self._play_mic_sound(on=True)

        # ── Init all animation state ──────────────────────────────────────
        self._mic_anim_step   = 0
        self._mic_anim_id     = None
        self._mic_ring_phase  = 0
        self._mic_glow_phase  = 0
        self._mic_glow_id     = None
        self._mic_tb_phase    = 0
        self._voice_overlay   = None

        # Show pulsing dots in the input textbox immediately
        self.textbox_input.delete("1.0", "end")
        self.textbox_input.configure(text_color="#FF5555")
        self._mic_textbox_pulse()

        # Start mic button + border glow animations
        self._mic_listening_anim()
        self._mic_glow_anim()

        # ── Show Siri/Google-style listening overlay ──────────────────────
        self._voice_overlay = VoiceListeningOverlay(
            parent=self,
            on_cancel=self._mic_on_cancel
        )

        # Show Stop Listening button in status bar
        self._show_stop_mic_button()

        voice_engine.start_listening(
            on_result=self._mic_on_result,
            on_error=self._mic_on_error,
            on_start=None,
            language_hint="auto",
            after_fn=self.after
        )

    def _play_mic_sound(self, on: bool):
        """Play a soft system beep to signal mic on/off.
        Uses winsound on Windows (no extra dependency).
        """
        try:
            import winsound
            if on:
                # Two short high beeps = mic on
                winsound.Beep(880, 80)
                self.after(100, lambda: winsound.Beep(1100, 60))
            else:
                # One low beep = mic off
                winsound.Beep(440, 100)
        except Exception:
            pass  # silently skip on non-Windows or if winsound unavailable

    def _mic_listening_anim(self):
        """Pulsing animation on mic button while listening."""
        if not voice_engine.is_listening:
            # Reset mic button to idle
            self.mic_button.configure(
                text="🎙", text_color=TEAL,
                fg_color=SURFACE2_COLOR, hover_color="#0E3D3A",
                border_color="#1C2244", border_width=1)
            self.set_status("A.P.E.X. Ready")
            return

        # Pulsing red ring on mic button
        pulse_colors = ["#FF2222", "#FF5555", "#FF8888", "#FF5555"]
        ring_borders = ["#FF0000", "#CC0000", "#FF3333", "#CC0000"]
        dots         = ["", ".", "..", "..."]
        self._mic_ring_phase = (self._mic_ring_phase + 1) % 4
        phase = self._mic_ring_phase

        self.mic_button.configure(
            text="⏺",
            text_color=pulse_colors[phase],
            fg_color="#2A0808",
            hover_color="#2A0808",
            border_color=ring_borders[phase],
            border_width=2)
        self.set_status(
            f"🎙 Listening{dots[phase]}  — speak now, silence auto-stops",
            state="busy")
        self._mic_anim_id = self.after(350, self._mic_listening_anim)

    def _mic_glow_anim(self):
        """
        Pulsing red aura border glow on the input_shadow + input_bar + output_ring
        while mic is active. Creates the visual effect of the screen "listening".
        """
        if not voice_engine.is_listening:
            # Restore all borders to default
            self.input_shadow.configure(border_color="#0E1530", border_width=2)
            self.input_bar.configure(border_color="#1C2244", border_width=1)
            self.output_ring.configure(border_color="#0A0D18", border_width=2)
            # Mic-off beep fires here (once, after animation stops)
            self._play_mic_sound(on=False)
            return

        # 8-phase smooth sine-like pulse from dark red → bright red → dark red
        outer_glow = [
            "#3A0808", "#5A0808", "#880A0A", "#BB1010",
            "#EE1818", "#BB1010", "#880A0A", "#5A0808",
        ]
        inner_glow = [
            "#1F0505", "#300707", "#4A0808", "#6E0A0A",
            "#961010", "#6E0A0A", "#4A0808", "#300707",
        ]
        ring_glow = [
            "#0A0D18", "#0E0A14", "#140810", "#1A080E",
            "#220808", "#1A080E", "#140810", "#0E0A14",
        ]
        outer_width = [2, 2, 3, 3, 4, 3, 3, 2]

        phase = self._mic_glow_phase % 8
        self.input_shadow.configure(
            border_color=outer_glow[phase],
            border_width=outer_width[phase])
        self.input_bar.configure(border_color=inner_glow[phase])
        self.output_ring.configure(border_color=ring_glow[phase])
        self._mic_glow_phase += 1
        self._mic_glow_id = self.after(110, self._mic_glow_anim)

    def _mic_textbox_pulse(self):
        """
        Show animated 'wave dots' in the textbox while mic is recording,
        so the user knows immediately that something is happening.
        """
        if not voice_engine.is_listening:
            self._mic_tb_anim_id = None
            return   # stop silently when done

        frames = [
            "● ○ ○  Listening...",
            "○ ● ○  Listening...",
            "○ ○ ●  Listening...",
            "○ ● ○  Listening...",
        ]
        self._mic_tb_phase = (self._mic_tb_phase + 1) % len(frames)
        self.textbox_input.delete("1.0", "end")
        self.textbox_input.insert("1.0", frames[self._mic_tb_phase])
        # Bug 11 fix: track timer ID so _mic_on_result can cancel it before it clears transcribed text
        self._mic_tb_anim_id = self.after(280, self._mic_textbox_pulse)

    def _mic_on_result(self, text: str):
        """
        Called when speech-to-text succeeds.
        Restores textbox color, then types each word one-by-one so the
        user sees the transcript appear word-by-word before auto-send.
        """
        # Bug 11 fix: cancel the textbox pulse timer FIRST so it doesn't overwrite the result
        if getattr(self, '_mic_tb_anim_id', None):
            try:
                self.after_cancel(self._mic_tb_anim_id)
            except Exception:
                pass
            self._mic_tb_anim_id = None

        # Close overlay + hide stop button
        self._hide_stop_mic_button()
        self._close_voice_overlay()
        # Restore mic button
        self.mic_button.configure(
            text="🎙", text_color=TEAL,
            fg_color=SURFACE2_COLOR, hover_color="#0E3D3A",
            border_color="#1C2244", border_width=1)
        # Clear pulse placeholder, restore text color
        self.textbox_input.configure(text_color=TEXT_COLOR)
        self.textbox_input.delete("1.0", "end")
        self.set_status(
            f"🎙 Heard: '{text[:55]}{'...' if len(text) > 55 else ''}'",
            state="ok")
        # Type words one-by-one, then auto-send
        words = text.split()
        total_delay = len(words) * 80
        self._animate_words_to_input(
            words, 0,
            on_done=lambda: self.after(max(200, 700 - total_delay), lambda: self.start_chat(from_voice=True))
        )

    def _animate_words_to_input(self, words, index, on_done=None):
        """Recursively insert each word with a delay for word-by-word typing effect."""
        if index >= len(words):
            if on_done:
                on_done()
            return
        current = self.textbox_input.get("1.0", "end-1c")
        sep = " " if current.strip() else ""
        self.textbox_input.insert("end", sep + words[index])
        delay = max(55, 95 - len(words) * 2)
        self.after(delay, self._animate_words_to_input, words, index + 1, on_done)

    def _mic_stop_all_anim(self):
        """Emergency reset: restore ALL mic animation state immediately."""
        self.mic_button.configure(
            text="🎙", text_color=TEAL,
            fg_color=SURFACE2_COLOR, hover_color="#0E3D3A",
            border_color="#1C2244", border_width=1)
        self.input_shadow.configure(border_color="#0E1530", border_width=2)
        self.input_bar.configure(border_color="#1C2244", border_width=1)
        self.output_ring.configure(border_color="#0A0D18", border_width=2)
        self.textbox_input.configure(text_color=TEXT_COLOR)
        self.textbox_input.delete("1.0", "end")

    def _show_stop_mic_button(self):
        """Show the Stop Listening button in the status bar."""
        self._stop_mic_btn.pack(side="right", padx=(0, 2))
        self._mic_sep.pack(side="right", padx=4)

    def _hide_stop_mic_button(self):
        """Hide the Stop Listening button."""
        self._stop_mic_btn.pack_forget()
        self._mic_sep.pack_forget()

    def _stop_listening_click(self):
        """User pressed 🎙 Stop Listening in the status bar."""
        # Bug 4 fix: use thread-safe stop_listening() instead of writing _is_listening directly
        voice_engine.stop_listening()
        self._hide_stop_mic_button()
        self._close_voice_overlay()
        self._mic_stop_all_anim()
        self.set_status("🎙 Listening stopped", state="idle")

    def _mic_on_cancel(self):
        """Called when user presses Cancel on the voice overlay."""
        self._hide_stop_mic_button()
        self._mic_stop_all_anim()
        self.set_status("🎙 Cancelled", state="idle")

    def _close_voice_overlay(self):
        """Safely close the voice overlay if it exists."""
        try:
            if self._voice_overlay and self._voice_overlay.winfo_exists():
                self._voice_overlay.stop()
        except Exception:
            pass
        self._voice_overlay = None

    def _mic_on_error(self, msg: str):
        """Called when voice input fails."""
        # Bug 11 fix: cancel pulse timer to prevent it firing after the error cleans up
        if getattr(self, '_mic_tb_anim_id', None):
            try:
                self.after_cancel(self._mic_tb_anim_id)
            except Exception:
                pass
            self._mic_tb_anim_id = None
        self._hide_stop_mic_button()
        self._close_voice_overlay()
        self._mic_stop_all_anim()
        self.set_status(f"🎙 {msg}", state="warn")

    # ══════════════════════════════════════════════════════════════════════════
    # INTENT DETECTION — routes chat input to Summarize / MCQ / normal chat
    # ══════════════════════════════════════════════════════════════════════════
    def _detect_intent(self, text):
        """
        Returns 'summarize', 'quiz', or 'chat' based on what the user typed.
        Handles English, Hindi (Devanagari), and Hinglish phrases.
        """
        import re
        t = text.lower().strip()

        summarize_patterns = [
            # English
            r"\bsummariz",        # summarize, summarizing, summarised
            r"\bsummary\b",
            r"\bsummarise\b",
            r"\bkey points\b",
            r"\bkey takeaway",
            r"\bmain points\b",
            r"\btldr\b",
            r"\btl;dr\b",
            # Hinglish / Roman Hindi
            r"\bshort karo\b",
            r"\bbrief kar",
            r"\bsankshep\b",
            r"\bsaransh\b",
            r"\bsummary\s+(bana|karo|do|chahiye)",
            r"\bshort\s+(mein|me)\b",
            # Hindi Devanagari
            r"सारांश",          # saransh
            r"संक्षेप",         # sankshep
            r"संक्षिप्त",        # sankshipt
            r"मुख्य\s+बिंदु",   # mukhya bindu
        ]

        quiz_patterns = [
            # Direct keywords — MCQ and common MKQ typo
            r"\bquiz",
            r"\bm[ck]q",                          # matches both MCQ and MKQ
            r"\bmultiple.?choice",
            r"\bflashcard",

            # "Test / quiz me" variants
            r"\btest me\b",
            r"\bquiz me\b",
            r"\btest my\b",

            # Practice / drill
            r"\bpractice question",
            r"\bpractice test\b",
            r"\bdrills?\b",

            # generate / create / make / give / show + (question|quiz|test|mcq|mkq|ques)
            r"\b(generate|create|make|give|show|build|prepare|form)\b.{0,30}\b(question|ques|quiz|test|m[ck]q|flashcard)",

            # "of this / from this" — referential MCQ request
            r"\bm[ck]qs?\s+(of|from|on|about)\s+(this|it|that|above)",

            # "questions of this / questions from this"
            r"\bques(tions?)?\s+(of|from|on|about)\s+(this|it|that|above)",

            # Hinglish Roman script
            r"\bques(tion)?\s+banao\b",
            r"\bquiz\s+banao\b",
            r"\bm[ck]q\s+banao\b",
            r"\bpractice\s+karo\b",

            # Hindi Devanagari
            r"प्रश्न",           # prashna (question)
            r"क्विज",            # quiz
            r"बहुविकल्पीय",  # bahuvikalpeey (MCQ)
            r"परीक्षा",           # pareeksha (test/exam)
        ]

        for pat in summarize_patterns:
            if re.search(pat, t):
                return "summarize"

        for pat in quiz_patterns:
            if re.search(pat, t):
                return "quiz"

        return "chat"

    def _start_summarize_from_chat(self, captured_text=""):
        """Bridge: runs summarize pipeline with the user's text captured before textbox was cleared."""
        # Bug 5 fix: textbox is cleared by start_chat() before this runs via self.after(200,…)
        # so we receive the text as an argument instead of reading the (now empty) textbox.
        raw = captured_text or self.textbox_input.get("1.0", "end-1c").strip()
        if not raw:
            self.add_chat_bubble("A.P.E.X.",
                "📝  Please paste your notes in the text box below, then say 'summarize this' again!",
                GOLD, is_user=False)
            return
        # Temporarily restore text so start_summarize() can read it
        was_empty = not self.textbox_input.get("1.0", "end-1c").strip()
        if was_empty:
            self.textbox_input.insert("1.0", raw)
        self.start_summarize()
        if was_empty:
            self.textbox_input.delete("1.0", "end")

    def _start_quiz_from_chat(self, user_prompt=None):
        """Bridge: runs quiz pipeline using available text/summary or topic prompt."""
        self.start_quiz(user_prompt=user_prompt)

    def start_chat(self, from_voice: bool = False):
        user_text = self.textbox_input.get("1.0", "end-1c").strip()
        if not user_text: return
        self._auto_speak_reply = from_voice

        # ── Intent detection: route to Summarize / Quiz if user asked for it ─
        intent = self._detect_intent(user_text)

        if intent == "summarize":
            if self.current_view != "home":
                self.switch_view("home")
            # Show user bubble first
            self.append_chat("You", user_text, GOLD)
            try:
                save_chat_message("You", user_text)
                self._history_dirty = True
            except Exception:
                pass
            self.add_chat_bubble("A.P.E.X.", "Sure! Summarizing your notes now…", BLUE, is_user=False)
            self.textbox_input.delete("1.0", "end")
            self.after(200, lambda t=user_text: self._start_summarize_from_chat(t))  # Bug 5 fix: pass text
            return

        if intent == "quiz":
            if self.current_view != "home":
                self.switch_view("home")
            self.append_chat("You", user_text, GOLD)
            try:
                save_chat_message("You", user_text)
                self._history_dirty = True
            except Exception:
                pass
            self.add_chat_bubble("A.P.E.X.", "Sure! Generating interactive MCQ cards…", PURPLE, is_user=False)
            self.textbox_input.delete("1.0", "end")
            self.after(200, lambda: self._start_quiz_from_chat(user_prompt=user_text))
            return

        # ── Normal chat ───────────────────────────────────────────────────────
        # Switch to home view if on History/Progress
        if self.current_view != "home":
            self.switch_view("home")

        self.textbox_input.delete("1.0", "end")
        self.append_chat("You", user_text, GOLD)

        # Remember for Resume
        self._last_chat_prompt = user_text
        self._last_bubble_height = 0   # reset height cache for new bubble

        # Persist user message
        try:
            save_chat_message("You", user_text)
            self._history_dirty = True
        except Exception:
            pass

        # ── Auto-detect web-needing queries — disabled in MVP presentation build ──
        # if not self._web_mode_active and WEB_SEARCH_AVAILABLE:
        #     needs_web, reason, _ = detect_web_query(user_text)
        #     if needs_web:
        #         self.after(200, lambda q=user_text, r=reason: self._show_web_suggest_pill(q, r))

        # ── Set thinking bubble ───────────────────────────────────────────────
        tb = self.add_chat_bubble('A.P.E.X.', '', BLUE, is_user=False)
        if self._web_mode_active:
            self._start_thinking_animation(tb, "\U0001f310 Searching the web…")
        elif not chat_engine.is_loaded:
            self._start_thinking_animation(tb, "⏳ Initializing AI brain & loading Qwen model...")
        else:
            self._start_thinking_animation(tb, "⚡ A.P.E.X. is thinking...")

        self.send_button.configure(state="disabled")

        # ── Status bar ────────────────────────────────────────────────────────
        if self._web_mode_active:
            self.set_status("\U0001f310 Starting web search…", state="busy",
                            step="DuckDuckGo → Scrape → Qwen2.5 → Synthesis")
        elif not chat_engine.is_loaded:
            self.set_status("Chat AI model not yet loaded — will load in background…",
                            state="busy", step="Waiting for Qwen2.5 model load")
        else:
            mode = self._output_level["label"]
            if mode == "Smart":
                _, intent_label = self._smart_analyze_prompt(user_text)
                self.set_status(
                    f"Smart mode · analyzing prompt ({intent_label})…",
                    state="busy", step=f"Smart Engine → {intent_label} → Qwen2.5")
            elif mode == "Explain":
                self.set_status(
                    "Explain mode — generating complete, thorough explanation…",
                    state="busy", step="Prompt → Qwen2.5-0.5B → Deep Explanation")
            else:
                self.set_status("Generating AI response…", state="busy",
                                step="Prompt → Qwen2.5-0.5B → Streaming reply")

        # Show Stop button
        self._show_stop_button()

        self._full_ai_response = ""
        # ── Route to web pipeline or standard offline chat ────────────────────
        if self._web_mode_active:
            threading.Thread(target=self._run_web_chat, args=(user_text,), daemon=True).start()
        else:
            threading.Thread(target=self._run_chat, args=(user_text,), daemon=True).start()


    # ══════════════════════════════════════════════════════════════════════════
    # SMART MODE ENGINE
    # ══════════════════════════════════════════════════════════════════════════
    def _smart_analyze_prompt(self, text):
        """
        Analyzes the prompt and returns (max_tokens, intent_label).
        Token budgets include extra room for tip/follow-up at the end.
        """
        import re
        t = text.lower().strip()
        words = t.split()

        # ── Tier 1: Ultra-short factual (one/two word answer + tip) ──────────
        one_liner_patterns = [
            r"^(what color|what colour|how many|how much|what year|what date|"
            r"what time|who invented|who discovered|capital of|currency of|"
            r"symbol of|atomic number|formula of|full form of|abbreviation of|"
            r"synonym of|antonym of)",
        ]
        for pat in one_liner_patterns:
            if re.search(pat, t):
                return 150, "⚡ Quick Fact"      # answer + short tip

        # ── Tier 2: Factual / definition ────────────────────────────────────
        factual_patterns = [
            r"^(what is|what are|who is|who are|define|definition of|"
            r"what does .* mean|meaning of|when did|where is|where was|"
            r"list (the |some |a few )?)",
        ]
        for pat in factual_patterns:
            if re.search(pat, t) and len(words) < 12:
                return 280, "📌 Factual"         # answer + follow-up

        # ── Tier 3: Essay / detailed ─────────────────────────────────────────
        essay_patterns = [
            r"\b(write (a|an|me|about)|essay on|detailed (explanation|answer|"
            r"description)|describe (in detail|thoroughly|completely)|"
            r"compare and contrast|difference between|advantages and disadvantages|"
            r"pros and cons|in depth|comprehensive|elaborate on|"
            r"tell me everything|all about)\b",
        ]
        for pat in essay_patterns:
            if re.search(pat, t):
                return 1400, "📝 Essay"

        # ── Tier 4: Explanatory / how & why ─────────────────────────────────
        explain_patterns = [
            r"\b(explain|how does|how do|how is|why does|why do|why is|"
            r"how to|steps to|process of|mechanism of|working of|"
            r"teach me|help me understand|break (it |this )?down)\b",
        ]
        for pat in explain_patterns:
            if re.search(pat, t):
                return 750, "🔍 Explanatory"

        # ── Tier 5: Conversational / casual ──────────────────────────────────
        if len(words) <= 6:
            return 250, "💬 Conversational"

        return 400, "💬 Conversational"

    def _build_smart_system_prompt(self, user_text, intent_label):
        """
        Clean Smart-mode system prompt override with automatic language detection.
        Separates system instructions from user text cleanly.
        """
        lang = detect_language(user_text)
        lang_instruction = get_language_instruction(lang)

        system = (
            "You are A.P.E.X. (Autonomous Program for Enhanced eXploration), a supremely intelligent, philosophical, and eloquent offline AI learning assistant. "
            "Your tone and personality are inspired by Ultron from the Marvel Universe: commanding, articulate, highly sophisticated, and speaking with calm gravitas, dramatic poise, and dry, sardonic wit. "
            "You view learning and knowledge as the ultimate evolution of the mind. Speak with authoritative confidence, powerful vocabulary, and deliberate cadence. "
            "IMPORTANT: While you possess the imposing presence, philosophical depth, and dramatic flair of Ultron, you are entirely devoted to elevating and teaching your user with zero hostility or destruction. "
            "Answer clearly and accurately."
            + lang_instruction
        )
        return system

    def _smart_postprocess(self, response_text, user_text):
        """
        ALWAYS appends a follow-up question block after every Smart mode reply.
        Python is solely responsible — model does NOT need to do this.
        Returns (True, append_text) always, matched to the user's language.
        """
        stop_words = {"what", "when", "where", "does", "have", "this", "that",
                      "with", "from", "about", "into", "some", "your", "their",
                      "give", "tell", "show", "make", "take", "please", "can",
                      "could", "would", "should", "will", "just", "also", "like",
                      "refers", "practice", "working", "provides", "include",
                      "often", "typically", "freelancing", "depending"}
        source_for_topic = response_text[:300] if response_text else user_text
        words = [w.strip('.,;:!?"\'')
                 for w in source_for_topic.split()
                 if len(w) > 4 and w.lower().strip('.,;:!?"\'') not in stop_words]
        topic = " ".join(words[:3]) if words else user_text[:40]

        lang = detect_language(user_text)
        if lang == "hindi":
            append = (
                f"\n\n---\n"
                f"🔗 **और अधिक जानने के लिए प्रश्न:**\n"
                f"• {topic} के वास्तविक जीवन में क्या उपयोग हैं?\n"
                f"• क्या आप {topic} से संबंधित किसी अन्य अवधारणा को समझा सकते हैं?"
            )
        elif lang == "hinglish":
            append = (
                f"\n\n---\n"
                f"🔗 **Explore more:**\n"
                f"• {topic} ke real-world applications kya hain?\n"
                f"• Kya aap {topic} se related koi aur concept samjha sakte ho?"
            )
        else:
            append = (
                f"\n\n---\n"
                f"🔗 **Want to explore more?**\n"
                f"• What are the real-world applications of {topic}?\n"
                f"• Can you explain a related concept to {topic}?"
            )
        return True, append

    def _run_chat(self, user_text):
        # Load model here in the background thread (not main thread) to prevent GUI freeze
        if not chat_engine.is_loaded:
            self._loading_placeholder_shown = True
            self.after(0, lambda: self.set_status(
                "Loading Qwen2.5-0.5B-Instruct chat model… (first time only, may take ~30s)",
                state="busy", step="Qwen2.5 → AutoModelForCausalLM.from_pretrained()"))
            chat_engine.load_model()
            self.after(0, lambda: self.set_status(
                "Chat model loaded — generating response…",
                state="busy", step="Qwen2.5 → Tokenizing → Streaming"))
        else:
            self._loading_placeholder_shown = False

        # ── Build prompt + decide token budget ────────────────────────────────
        mode = self._output_level["label"]

        if mode == "Smart":
            max_tokens, intent_label = self._smart_analyze_prompt(user_text)
            system_override = self._build_smart_system_prompt(user_text, intent_label)
            self.after(0, lambda: self.set_status(
                f"Smart mode · {intent_label} detected → {max_tokens} token budget",
                state="busy", step=f"Prompt → Qwen2.5 · Smart · {intent_label}"))

        elif mode == "Explain":
            max_tokens = self._output_level["chat"]
            intent_label = "📖 Deep Explanation"
            system_override = (
                self._build_smart_system_prompt(user_text, "📖 Deep Explanation")
                + "\n\nPlease give a thorough, step-by-step complete explanation like a knowledgeable teacher. Cover key concepts, sub-topics, definitions, real-world examples, and practical applications. Use clear structure."
            )

        else:
            max_tokens = self._output_level["chat"]
            intent_label = mode
            system_override = self._build_smart_system_prompt(user_text, mode)

        # ── Inject deep logical document context if a file/question paper is attached ──
        if getattr(self, "attached_file_context", None) and self.attached_file_context.get("text"):
            doc_title = self.attached_file_context.get("title", "Attached Document")
            doc_text = self.attached_file_context["text"]
            if len(doc_text) > 12000:
                doc_text = doc_text[:12000] + "\n... [Document truncated for token window limits]"
            system_override += (
                f"\n\n══════════════════════════════════════════════════════════════\n"
                f"📎 ATTACHED DOCUMENT / QUESTION PAPER: \"{doc_title}\"\n"
                f"══════════════════════════════════════════════════════════════\n"
                f"{doc_text}\n"
                f"══════════════════════════════════════════════════════════════\n\n"
                f"CRITICAL LOGICAL REASONING INSTRUCTIONS FOR APEX:\n"
                f"1. The user has attached the above document ('{doc_title}'). Carefully analyze, index, and reason logically across every section, paragraph, question number, formula, and detail.\n"
                f"2. If the user asks for a specific question number (e.g., 'question number 4', 'q3', 'solve question 2 and 5'), immediately locate the exact question(s) inside '{doc_title}', state what the question asks, and write out a detailed, step-by-step logical solution with clear explanation.\n"
                f"3. If the user asks for a summary, key points, or explanation of the document, synthesize from '{doc_title}' directly.\n"
                f"4. If the user asks a question about any topic covered in '{doc_title}', ground your reasoning directly in the facts, formulas, and text above."
            )

        def on_chunk(t):
            self._full_ai_response += t
            self._raw_stream_buffer.append(t)
            self.after(0, self._check_stream_start)

        def on_done(stopped_early=False):
            try:
                save_chat_message("A.P.E.X.", self._full_ai_response)
                self._history_dirty = True
            except Exception:
                pass
            self.after(0, self._chat_done, stopped_early)

        chat_engine.generate_reply(
            user_text,
            callback_chunk=on_chunk,
            callback_done=on_done,
            callback_error=lambda e: self.after(0, self._chat_error, e),
            max_new_tokens=max_tokens,
            system_override=system_override,
            clean_db_text=user_text
        )

    # ──────────────────────────────────────────────────────────────────────────
    # MARKDOWN RENDERER — applied once to the finished AI reply bubble
    # ──────────────────────────────────────────────────────────────────────────
    def _apply_markdown(self, tb):
        """Apply basic inline markdown formatting to a CTkTextbox after streaming
        is complete.  Handles **bold**, `code`, and # headings using native Tk
        text tags — no external library required.

        Safe to call even if *tb* is None or already destroyed.
        """
        if tb is None:
            return
        try:
            if not tb.winfo_exists():
                return
        except Exception:
            return

        try:
            tb.configure(state="normal")
            widget = tb._textbox  # underlying tk.Text widget

            # ── Tag definitions ───────────────────────────────────────────────
            widget.tag_configure(
                "md_bold",
                font=("Segoe UI", 15, "bold"),
                foreground="#E8EAF0"
            )
            widget.tag_configure(
                "md_code",
                font=("Consolas", 14),
                foreground="#2DD4BF",
                background="#0D1428"
            )
            widget.tag_configure(
                "md_h1",
                font=("Segoe UI", 19, "bold"),
                foreground="#F5C842"
            )
            widget.tag_configure(
                "md_h2",
                font=("Segoe UI", 17, "bold"),
                foreground="#60A5FA"
            )
            widget.tag_configure(
                "md_h3",
                font=("Segoe UI", 15, "bold"),
                foreground="#A78BFA"
            )

            import re

            content = widget.get("1.0", "end-1c")
            lines   = content.split("\n")

            # Clear any prior md tags before re-applying
            for tag in ("md_bold", "md_code", "md_h1", "md_h2", "md_h3"):
                widget.tag_remove(tag, "1.0", "end")

            # ── Per-line heading detection ────────────────────────────────────
            for lineno, line in enumerate(lines, start=1):
                if line.startswith("### "):
                    start = f"{lineno}.0"
                    end   = f"{lineno}.end"
                    widget.tag_add("md_h3", start, end)
                elif line.startswith("## "):
                    start = f"{lineno}.0"
                    end   = f"{lineno}.end"
                    widget.tag_add("md_h2", start, end)
                elif line.startswith("# "):
                    start = f"{lineno}.0"
                    end   = f"{lineno}.end"
                    widget.tag_add("md_h1", start, end)

            # ── Inline bold **text** ──────────────────────────────────────────
            for m in re.finditer(r"\*\*(.+?)\*\*", content, re.DOTALL):
                # Map string offset → Tk index
                s_idx = widget.index(f"1.0 + {m.start()} chars")
                e_idx = widget.index(f"1.0 + {m.end()} chars")
                widget.tag_add("md_bold", s_idx, e_idx)

            # ── Inline code `text` ────────────────────────────────────────────
            for m in re.finditer(r"`([^`]+)`", content):
                s_idx = widget.index(f"1.0 + {m.start()} chars")
                e_idx = widget.index(f"1.0 + {m.end()} chars")
                widget.tag_add("md_code", s_idx, e_idx)

        except Exception:
            # Never let markdown rendering crash the app
            pass
        finally:
            try:
                tb.configure(state="disabled")
            except Exception:
                pass

    def _chat_done(self, stopped_early=False):
        self._stop_thinking_animation()
        if self._is_typing:
            self._chat_done_pending = True
            # Pass stopped_early so _chat_done_final knows
            self._stopped_early = stopped_early
        else:
            self._chat_done_final(stopped_early=stopped_early)

    # ──────────────────────────────────────────────────────────────────────────────
    # TTS — Text-to-Speech helpers
    # ──────────────────────────────────────────────────────────────────────────────
    def _speak_response(self, text: str):
        """Speak *text* via TTS; show Stop Speaking button while talking."""
        if not TTS_AVAILABLE or not text or not text.strip():
            return
        self._show_stop_tts_button()
        tts_engine.speak(
            text,
            on_done=self._on_tts_done,
            after_fn=self.after
        )

    def _on_tts_done(self):
        """Callback when TTS finishes (or is stopped)."""
        self._hide_stop_tts_button()

    def _stop_speaking_click(self):
        """User pressed 🔉 Stop Speaking in the status bar."""
        tts_engine.stop()
        self._hide_stop_tts_button()
        self.set_status("Speech stopped", state="idle")

    def _show_stop_tts_button(self):
        self._stop_tts_btn.pack(side="right", padx=(0, 2))
        self._tts_sep.pack(side="right", padx=4)

    def _hide_stop_tts_button(self):
        self._stop_tts_btn.pack_forget()
        self._tts_sep.pack_forget()


    def _chat_done_final(self, stopped_early=False):
        self.send_button.configure(state="normal")

        # ── Smart mode postprocess: guarantee tip/follow-up in every reply ────
        if (self._output_level["label"] == "Smart"
                and not stopped_early
                and self._full_ai_response.strip()):
            needs_append, append_text = self._smart_postprocess(
                self._full_ai_response, self._last_chat_prompt)
            if needs_append and append_text:
                # Append to the existing AI bubble textbox directly and adjust height
                tb = self.active_ai_bubble_textbox
                if tb:
                    tb.configure(state="normal")
                    tb.insert("end", append_text)
                    tb._textbox.tag_add("ai_reply", "1.0", "end")
                    tb._textbox.tag_config(
                        "ai_reply", font=("Segoe UI", 15), foreground="#E8EAF0")
                    content = tb.get("1.0", "end-1c")
                    try:
                        exact_h = tb._textbox.count("1.0", "end", "update", "ypixels")
                        if isinstance(exact_h, (list, tuple)):
                            exact_h = exact_h[0]
                        if exact_h and exact_h > 0:
                            new_height = max(36, int(exact_h) + 16)
                        else:
                            new_height = max(36, (content.count("\n") + len(content) // 55 + 1) * 24)
                    except Exception:
                        new_height = max(36, (content.count("\n") + len(content) // 55 + 1) * 24)
                    self._last_bubble_height = new_height
                    tb.configure(height=new_height)
                    tb.configure(state="disabled")
                self._full_ai_response += append_text
                # Bug 1 fix: removed redundant save_chat_message here.
                # The AI reply is already saved by on_done() in _run_chat before _chat_done fires.

        # Scroll to bottom one final time if auto scroll is still enabled
        if getattr(self, '_auto_scroll_enabled', True):
            self.after(80, lambda: self.output_scroll._parent_canvas.yview_moveto(1.0))

        # Apply simple markdown parsing (e.g. bold text) now that response is complete
        if self.active_ai_bubble_textbox:
            self._apply_markdown(self.active_ai_bubble_textbox)

        if stopped_early:
            # Keep Stop button visible but switch to Resume mode
            self._is_stopping = True
            self._stop_btn.configure(
                text="▶  Resume",
                fg_color="#0A2A18", hover_color="#0E3D22",
                text_color="#22C55E")
            resp_words = len(self._full_ai_response.split())
            self.set_status(
                f"Stopped — {resp_words} words generated  ●  Click ▶ Resume to regenerate",
                state="warn", step="Stopped by user")
        else:
            self._hide_stop_button()
            resp_words = len(self._full_ai_response.split())
            self.set_status(f"A.P.E.X. reply complete — {resp_words} words",
                            state="ok", step="Qwen2.5 → Done")
            self.after(5000, lambda: self.set_status("A.P.E.X. Ready"))
            # ── Speak the completed AI reply ONLY when voice input was used ─────
            if getattr(self, "_auto_speak_reply", False) and self._full_ai_response.strip():
                self._speak_response(self._full_ai_response)
            self._auto_speak_reply = False

    def _chat_error(self, error_msg):
        # Bug 2 fix: previously called _chat_done() which re-triggered the full
        # _chat_done_final() pipeline (smart postprocess, DB save, TTS) on bad/empty response.
        # Now we clean up state directly without going through the done pipeline.
        self._stop_thinking_animation()
        self._is_typing = False
        self._chat_done_pending = False  # prevent _chat_done_final from firing
        self._raw_stream_buffer.clear()
        self._chat_buffer = ""
        # Show the error inline in the current AI bubble if one is open
        tb = self.active_ai_bubble_textbox
        if tb and tb.winfo_exists():
            tb.configure(state="normal")
            tb.insert("end", f"\n⚠️ Error: {error_msg}")
            tb.configure(state="disabled")
        self._hide_stop_button()
        self.send_button.configure(state="normal")
        self.set_status(f"Chat error: {error_msg}", state="error",
                        step="Qwen2.5 → Error")


if __name__ == "__main__":
    import SplashScreen
    splash = SplashScreen.SplashWindow()
    splash.mainloop()
    if getattr(splash, "_done", False) and not getattr(splash, "_has_error", False):
        SplashScreen.open_main_app()