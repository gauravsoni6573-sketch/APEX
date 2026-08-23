"""
SplashScreen.py — A.P.E.X. Loading Screen  (Responsive / Full-Screen Capable)
==============================================================================
Shown while heavy models (transformers, spaCy) are loaded in the background.
Every coordinate and font size is derived from the live canvas dimensions so
the layout looks great at any window size — including maximised.
"""

import tkinter as tk
import threading
import math
import time
import ctypes
from paths import ICON_PATH, DB_PATH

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
BG        = "#0B0B13"
PANEL_L   = "#0F0F1C"
PANEL_R   = "#11111E"
BORDER    = "#1E1E35"
ACCENT    = "#3B82F6"
ACCENT2   = "#6D28D9"
ACCENT3   = "#06B6D4"
TEXT_HI   = "#F0F4FF"
TEXT_MID  = "#7A85A0"
TEXT_DIM  = "#2E3150"
GREEN     = "#10AC84"
BAR_TRACK = "#181828"
GRID_COL  = "#13132A"


# ═══════════════════════════════════════════════════════════════════════════════
#  Canvas helpers
# ═══════════════════════════════════════════════════════════════════════════════

def _rrect(cv, x1, y1, x2, y2, r, **kw):
    """Draw a smooth rounded rectangle."""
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
    """Linear interpolate between two #RRGGBB colours."""
    t = max(0.0, min(1.0, t))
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

    def __init__(self):
        super().__init__()
        try:
            from CrashGuard import CrashGuard
            CrashGuard.setup_crash_guard(self)
        except Exception:
            pass
        self.title("APEX")
        self.configure(bg=BG)
        self.resizable(True, True)          # allow maximize

        try:
            from MacTitleBar import get_windows_work_area
            work_rect = get_windows_work_area()
        except Exception:
            work_rect = None

        if work_rect:
            wx, wy, ww, wh = work_rect
            w0, h0 = min(960, int(ww * 0.7)), min(540, int(wh * 0.7))
            ox, oy = wx + (ww - w0) // 2, wy + (wh - h0) // 2
        else:
            sw = self.winfo_screenwidth()
            sh = self.winfo_screenheight()
            w0, h0 = min(960, sw), min(540, sh)
            ox, oy = (sw - w0) // 2, (sh - h0) // 2
        self.geometry(f"{w0}x{h0}+{ox}+{oy}")

        try:
            import os
            ico_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.ico")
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

        try:
            self.attributes("-alpha", 0.97)
        except Exception:
            pass

        try:
            from MacTitleBar import setup_mac_title_bar
            self.mac_title_bar = setup_mac_title_bar(self, title="A.P.E.X. — Loading", bg=BG)
            self.mac_title_bar.pack(side="top", fill="x")
        except Exception as e:
            print(f"[SplashScreen] TitleBar note: {e}")

        # Full-fill canvas
        self.cv = tk.Canvas(self, bg=BG, highlightthickness=0)
        self.cv.pack(fill="both", expand=True)

        # ── Animation state ────────────────────────────────────────────────
        self._progress      = 0.0
        self._target_prog   = 0.0
        self._angle         = 0        # master rotation counter
        self._pulse         = 0.0      # sin-wave phase
        self._status_text   = "Initialising…"
        self._done          = False
        self._has_error     = False
        self._bar_fill_id   = None
        self._dot_ids       = []       # list of (oval_id, num_label_id)
        self._dot_lbls      = []       # list of (title_id, sub_id)
        self._dot_lines     = []       # connector line ids
        self._orbit_angle   = 0.0     # orbiting particle angle
        self._orbit_id      = None
        self._orbit2_id     = None
        self._scan_y        = 0        # scanline y-position
        self._scan_id       = None
        self._step_pulse    = 0.0
        self._current_step  = 0        # which step is actively loading

        # Layout dimensions (updated on resize)
        self.W   = w0
        self.H   = h0
        self.DIV = int(w0 * 0.40)

        # Animated ring / spinner ids (set in _draw_static_ui)
        self._ring_id    = None
        self._ring2_id   = None
        self._ring3_id   = None
        self._spinner_id = None
        self._spinner2_id= None
        self._cx_hex = self._cy_hex = self._hex_sz = self._r_out = 0
        self._pct_id = self._status_id = None
        self._bar    = (0, 0, 0, 0)

        # Resize debounce
        self._resize_job = None
        self.cv.bind("<Configure>", self._on_resize)

        self.update_idletasks()
        self._do_draw()
        self._animate()
        threading.Thread(target=self._load_everything, daemon=True).start()

    # ──────────────────────────────────────────────────────────────────
    #  Responsive resize
    # ──────────────────────────────────────────────────────────────────
    def _on_resize(self, event):
        if self._resize_job:
            self.after_cancel(self._resize_job)
        self._resize_job = self.after(80, self._do_draw)

    def _do_draw(self):
        self._resize_job = None
        W = self.cv.winfo_width()
        H = self.cv.winfo_height()
        if W < 20 or H < 20:
            return
        self.W   = W
        self.H   = H
        self.DIV = int(W * 0.40)
        self.cv.delete("all")
        self._draw_static_ui()

    # ──────────────────────────────────────────────────────────────────
    #  Static UI  (all coords relative to self.W / self.H)
    # ──────────────────────────────────────────────────────────────────
    def _draw_static_ui(self):
        cv = self.cv
        W, H, DIV = self.W, self.H, self.DIV

        # ── Outer card ────────────────────────────────────────────────
        _rrect(cv, 1, 1, W-1, H-1, 14, fill=PANEL_R, outline=BORDER, width=1)

        # ── Left panel fill ───────────────────────────────────────────
        cv.create_rectangle(1, 1, DIV, H-1, fill=PANEL_L, outline="")

        # ── Dot-grid (left panel only) ────────────────────────────────
        grid_step = max(18, int(W * 0.024))
        for gx in range(grid_step, DIV, grid_step):
            for gy in range(grid_step, H, grid_step):
                cv.create_oval(gx-1, gy-1, gx+1, gy+1, fill=GRID_COL, outline="")

        # ── Divider glow strip ────────────────────────────────────────
        for off, alpha in [(4, 0.02), (3, 0.04), (2, 0.09), (1, 0.18), (0, 0.32)]:
            col = _lerp_colour(PANEL_L, ACCENT, alpha)
            cv.create_line(DIV-off, 20, DIV-off, H-20, fill=col, width=1)
        cv.create_line(DIV, 20, DIV, H-20, fill="#2A3B5A", width=1)

        # ── Top gradient accent bar — left panel ──────────────────────
        bar_h = max(4, int(H * 0.007))
        for i in range(DIV - 4):
            col = _lerp_colour(ACCENT2, ACCENT, i / (DIV - 4))
            cv.create_rectangle(2+i, 2, 3+i, 2+bar_h, fill=col, outline="")

        # ── Top gradient accent bar — right panel ─────────────────────
        rp_w = W - DIV - 4
        for i in range(rp_w):
            col = _lerp_colour(ACCENT, ACCENT3, i / max(1, rp_w))
            cv.create_rectangle(DIV+2+i, 2, DIV+3+i, 2+bar_h, fill=col, outline="")

        # ══════════════════════════════════════════════════════════════
        #  LEFT PANEL — Branding
        # ══════════════════════════════════════════════════════════════
        cx_hex = DIV // 2
        cy_hex = int(H * 0.25)
        hex_sz = int(min(DIV, H) * 0.115)    # scales with window size

        # Concentric static hex rings
        for frac, col, w in [
            (2.00, "#181830", 1),
            (1.55, "#1C1C3A", 1),
            (1.08, "#222244", 1),
        ]:
            pts = _hex_points(cx_hex, cy_hex, int(hex_sz * frac))
            cv.create_polygon(pts, fill="", outline=col, width=w)

        # Inner hex fill
        pts_inner = _hex_points(cx_hex, cy_hex, hex_sz - 1)
        cv.create_polygon(pts_inner, fill="#0F102A", outline=ACCENT2, width=1)

        # Animated ring placeholders
        r_out = int(hex_sz * 1.28)
        r_mid = int(hex_sz * 1.02)
        r_in  = int(hex_sz * 0.78)

        self._ring_id  = cv.create_arc(
            cx_hex-r_out, cy_hex-r_out, cx_hex+r_out, cy_hex+r_out,
            start=0, extent=240, outline=ACCENT, width=max(2,int(H*0.004)), style="arc")
        self._ring2_id = cv.create_arc(
            cx_hex-r_mid, cy_hex-r_mid, cx_hex+r_mid, cy_hex+r_mid,
            start=180, extent=200, outline=ACCENT2, width=max(1,int(H*0.002)), style="arc")
        self._ring3_id = cv.create_arc(
            cx_hex-r_in,  cy_hex-r_in,  cx_hex+r_in,  cy_hex+r_in,
            start=90, extent=160, outline=ACCENT3, width=max(1,int(H*0.002)), style="arc")

        self._cx_hex = cx_hex
        self._cy_hex = cy_hex
        self._hex_sz = hex_sz
        self._r_out  = r_out

        # Orbiting particle placeholders (coords updated every frame)
        self._orbit_id  = cv.create_oval(0,0,1,1, fill=ACCENT3,  outline="", tags="orb1")
        self._orbit2_id = cv.create_oval(0,0,1,1, fill=ACCENT2, outline="", tags="orb2")

        # A.P.E.X. label inside hex (centered cleanly)
        fs_apex = max(11, int(hex_sz * 0.65))
        fs_ver  = max(10, int(hex_sz * 0.38))
        cv.create_text(cx_hex, cy_hex - int(hex_sz * 0.02),
                       text="A.P.E.X.",
                       font=("Segoe UI", fs_apex, "bold"),
                       fill=TEXT_HI)

        # v2.0 badge below the animated rings (where marked by blue line)
        cv.create_text(cx_hex, cy_hex + int(hex_sz * 1.55),
                       text="v2.0",
                       font=("Segoe UI", fs_ver, "bold"),
                       fill="#38BDF8")

        # ── Full name (below hex and v2.0, with comfortable gap) ──────
        fs_name  = max(9, int(H * 0.018))
        name_y1  = cy_hex + int(hex_sz * 2.30) + int(H * 0.030)
        name_y2  = name_y1 + int(H * 0.034)
        cv.create_text(cx_hex, name_y1,
                       text="Artificial Processing",
                       font=("Segoe UI", fs_name, "bold"), fill=TEXT_HI)
        cv.create_text(cx_hex, name_y2,
                       text="Educational eXpert",
                       font=("Segoe UI", fs_name, "bold"), fill=TEXT_HI)

        # ── Separator ─────────────────────────────────────────────────
        sep_y = name_y2 + int(H * 0.046)
        for alpha in [0.06, 0.20]:
            col = _lerp_colour(PANEL_L, ACCENT, alpha)
            cv.create_line(int(DIV * 0.15), sep_y,
                           int(DIV * 0.85), sep_y, fill=col, width=1)

        # ── Tagline ───────────────────────────────────────────────────
        fs_tag = max(10, int(H * 0.024))
        tag_y  = sep_y + int(H * 0.052)
        cv.create_text(cx_hex, tag_y,
                       text="Your Personal AI Tutor",
                       font=("Segoe UI", fs_tag, "bold"), fill=TEXT_HI)

        # Gradient underline beneath tagline
        uw  = int(DIV * 0.40)
        ul_y = tag_y + int(H * 0.028)
        for i in range(uw):
            col = _lerp_colour(ACCENT2, ACCENT3, i / max(1, uw))
            cv.create_rectangle(cx_hex - uw//2 + i, ul_y,
                                 cx_hex - uw//2 + i + 1, ul_y + 2,
                                 fill=col, outline="")

        # ── Subtitle ──────────────────────────────────────────────────
        fs_sub = max(8, int(H * 0.017))
        sub_y  = tag_y + int(H * 0.055)
        cv.create_text(cx_hex, sub_y,
                       text="Summarise  ·  Quiz  ·  Chat  —  all in one place",
                       font=("Segoe UI", fs_sub), fill=TEXT_MID)

        # ── Scanline placeholder ──────────────────────────────────────
        self._scan_y  = 4
        self._scan_id = cv.create_line(2, 4, DIV-1, 4,
                                       fill="#15153A", width=1, tags="scan")

        # ══════════════════════════════════════════════════════════════
        #  RIGHT PANEL — Loading progress
        # ══════════════════════════════════════════════════════════════
        rp_cx   = DIV + (W - DIV) // 2
        rp_pad  = int((W - DIV) * 0.07)

        # Heading
        fs_hd  = max(14, int(H * 0.042))
        fs_hd2 = max(9,  int(H * 0.021))
        hd_y   = int(H * 0.10)
        cv.create_text(rp_cx, hd_y,
                       text="Loading  A.P.E.X.",
                       font=("Segoe UI", fs_hd, "bold"), fill=TEXT_HI)
        cv.create_text(rp_cx, hd_y + int(H * 0.075),
                       text="Preparing AI models and components…",
                       font=("Segoe UI", fs_hd2), fill=TEXT_MID)

        # Separator
        sep2_y = hd_y + int(H * 0.145)
        cv.create_line(DIV + rp_pad, sep2_y,
                       W   - rp_pad, sep2_y, fill=BORDER, width=1)

        # ── Step indicators ───────────────────────────────────────────
        steps_data = [
            ("Database",    "Initialising database schema"),
            ("NLP Engine",  "Loading spaCy language model"),
            ("AI Models",   "Loading Qwen2.5 & Chat Engine"),
            ("Interface",   "Preparing GUI components"),
        ]
        step_x   = DIV + rp_pad + int((W - DIV - 2*rp_pad) * 0.08)
        step_y0  = sep2_y + int(H * 0.065)
        step_gap = int(H * 0.155)
        dot_r    = max(9, int(H * 0.019))

        self._dot_ids   = []
        self._dot_lbls  = []
        self._dot_lines = []
        self._step_x    = step_x
        self._dot_r     = dot_r

        fs_st  = max(9,  int(H * 0.023))
        fs_st2 = max(8,  int(H * 0.018))

        for i, (title, sub) in enumerate(steps_data):
            sy = step_y0 + i * step_gap

            # Connector line to next step
            if i < len(steps_data) - 1:
                lid = cv.create_line(
                    step_x, sy + dot_r + 2,
                    step_x, sy + step_gap - dot_r - 2,
                    fill="#1A1A30", width=2, dash=(4, 4))
                self._dot_lines.append(lid)

            # Step circle
            dot = cv.create_oval(
                step_x - dot_r, sy - dot_r,
                step_x + dot_r, sy + dot_r,
                fill="#161630", outline="#2A2A50", width=1)
            num_lbl = cv.create_text(step_x, sy,
                                     text=str(i+1),
                                     font=("Segoe UI", max(8, int(dot_r * 0.85)), "bold"),
                                     fill="#3A3A60")

            text_x = step_x + dot_r + int(H * 0.020)
            title_id = cv.create_text(text_x, sy - int(H * 0.013),
                                      text=title,
                                      font=("Segoe UI", fs_st, "bold"),
                                      fill="#50507A", anchor="w")
            sub_id = cv.create_text(text_x, sy + int(H * 0.016),
                                    text=sub,
                                    font=("Segoe UI", fs_st2),
                                    fill="#303050", anchor="w")

            self._dot_ids.append((dot, num_lbl))
            self._dot_lbls.append((title_id, sub_id))

        # ── Progress bar ──────────────────────────────────────────────
        bx1, by1 = DIV + rp_pad,  int(H * 0.880)
        bx2, by2 = W   - rp_pad,  int(H * 0.914)
        bar_r = max(6, int((by2 - by1) * 0.45))
        _rrect(cv, bx1, by1, bx2, by2, bar_r,
               fill=BAR_TRACK, outline="#1A1A30", width=1)
        self._bar = (bx1+2, by1+2, bx2-2, by2-2)
        self._bar_fill_id = _rrect(cv,
                                    self._bar[0], self._bar[1],
                                    self._bar[0], self._bar[3],
                                    max(4, bar_r-1), fill=ACCENT, outline="")

        # Labels above progress bar
        fs_pct = max(8, int(H * 0.018))
        lbl_y  = by1 - int(H * 0.024)
        self._pct_id    = cv.create_text(bx1, lbl_y,
                                          text="0%",
                                          font=("Segoe UI", fs_pct, "bold"),
                                          fill=ACCENT, anchor="w")

        # ── Dual spinner (moved next to text) ─────────────────────────
        spin_r   = max(10, int(H * 0.022))
        spin_sx  = bx2 - spin_r
        spin_sy  = lbl_y
        self._spinner_id  = cv.create_arc(
            spin_sx - spin_r, spin_sy - spin_r,
            spin_sx + spin_r, spin_sy + spin_r,
            start=0, extent=280,
            outline=ACCENT, width=max(2, int(H*0.005)), style="arc")
        self._spinner2_id = cv.create_arc(
            spin_sx - int(spin_r*0.60), spin_sy - int(spin_r*0.60),
            spin_sx + int(spin_r*0.60), spin_sy + int(spin_r*0.60),
            start=180, extent=210,
            outline=ACCENT2, width=max(1, int(H*0.003)), style="arc")
        
        self._status_id = cv.create_text(bx2 - spin_r*2 - int(H*0.015), lbl_y,
                                          text="Initialising…",
                                          font=("Segoe UI", fs_pct),
                                          fill=TEXT_MID, anchor="e")

        # Copyright
        cv.create_text(W//2, H - int(H * 0.030),
                       text="© A.P.E.X. Educational Assistant  ·  All rights reserved",
                       font=("Segoe UI", max(7, int(H * 0.015))),
                       fill="#1E1E35")

    # ──────────────────────────────────────────────────────────────────
    #  Animation loop  (~60 fps via 16 ms after())
    # ──────────────────────────────────────────────────────────────────
    def _animate(self):
        if self._done:
            return
        cv = self.cv
        if not cv.winfo_exists():
            return

        try:
            # ── Progress bar ease ──────────────────────────────────────
            self._progress += (self._target_prog - self._progress) * 0.07
            prog = min(self._progress, 1.0)

            x1, y1, x2, y2 = self._bar
            fx2 = x1 + (x2 - x1) * prog
            cv.delete(self._bar_fill_id)
            bar_col = _lerp_colour(ACCENT2, ACCENT3, prog)
            if fx2 > x1 + 14:
                self._bar_fill_id = _rrect(cv, x1, y1, fx2, y2,
                                            max(4, int((y2-y1)*0.45)),
                                            fill=bar_col, outline="")
            else:
                self._bar_fill_id = cv.create_rectangle(
                    x1, y1, max(x1+1, fx2), y2, fill=bar_col, outline="")

            # Subtle shimmer highlight over the filled portion
            if fx2 > x1 + 20:
                sh_x = x1 + int((fx2 - x1) * ((math.sin(self._pulse * 1.2) + 1) / 2))
                cv.delete("shimmer")
                cv.create_rectangle(max(x1, sh_x-6), y1+1,
                                    min(fx2, sh_x+6), y2-1,
                                    fill="#FFFFFF", outline="", tags="shimmer",
                                    stipple="gray25")

            cv.itemconfig(self._pct_id,    text=f"{int(prog*100)}%")
            cv.itemconfig(self._status_id, text=self._status_text)

            # ── Hex rings (each at different speeds / directions) ──────
            self._angle  = (self._angle + 4) % 360
            self._pulse += 0.045
            t  = (math.sin(self._pulse) + 1) / 2
            t2 = (math.sin(self._pulse + 2.1) + 1) / 2
            t3 = (math.sin(self._pulse + 4.2) + 1) / 2

            cv.itemconfig(self._ring_id,
                          start=(self._angle * 1.20) % 360,
                          outline=_lerp_colour(ACCENT,  ACCENT3, t))
            cv.itemconfig(self._ring2_id,
                          start=(300 - self._angle) % 360,
                          outline=_lerp_colour(ACCENT2, ACCENT,  t2))
            cv.itemconfig(self._ring3_id,
                          start=(self._angle * 0.65 + 45) % 360,
                          outline=_lerp_colour(ACCENT3, ACCENT2, t3))

            # ── Orbiting particles (two, diametrically opposite) ───────
            self._orbit_angle = (self._orbit_angle + 3.2) % 360
            oa  = math.radians(self._orbit_angle)
            oa2 = oa + math.pi
            r_orb   = self._r_out + max(5, int(self._hex_sz * 0.08))
            orb_sz  = max(3, int(self._hex_sz * 0.09))
            ox1 = self._cx_hex + r_orb * math.cos(oa)
            oy1 = self._cy_hex + r_orb * math.sin(oa)
            ox2 = self._cx_hex + r_orb * math.cos(oa2)
            oy2 = self._cy_hex + r_orb * math.sin(oa2)
            cv.coords(self._orbit_id,
                      ox1-orb_sz, oy1-orb_sz, ox1+orb_sz, oy1+orb_sz)
            cv.coords(self._orbit2_id,
                      ox2-orb_sz, oy2-orb_sz, ox2+orb_sz, oy2+orb_sz)
            cv.itemconfig(self._orbit_id,  fill=_lerp_colour(ACCENT3, ACCENT,  t))
            cv.itemconfig(self._orbit2_id, fill=_lerp_colour(ACCENT2, ACCENT3, t2))

            # ── Scanline sweep (left panel) ────────────────────────────
            self._scan_y = (self._scan_y + 3) % max(1, self.H - 4)
            alpha_sc = (math.sin(self._scan_y / max(1, self.H) * math.pi) + 1) / 2
            scan_col = _lerp_colour("#0F0F1C", ACCENT2, alpha_sc * 0.28)
            cv.coords(self._scan_id, 2, self._scan_y, self.DIV-1, self._scan_y)
            cv.itemconfig(self._scan_id, fill=scan_col)

            # ── Dual spinner ───────────────────────────────────────────
            fin_col = GREEN if prog >= 0.99 else ACCENT
            cv.itemconfig(self._spinner_id,
                          start=(360 - int(self._angle * 1.6)) % 360,
                          outline=fin_col)
            cv.itemconfig(self._spinner2_id,
                          start=int(self._angle * 0.9) % 360,
                          outline=GREEN if prog >= 0.99 else ACCENT2)

            # ── Active-step pulsing dot ────────────────────────────────
            self._step_pulse += 0.11
            sp_t = (math.sin(self._step_pulse) + 1) / 2
            if 0 <= self._current_step < len(self._dot_ids):
                dot, _ = self._dot_ids[self._current_step]
                try:
                    if cv.itemcget(dot, "fill") != "#0D2B22":   # not already green
                        cv.itemconfig(dot,
                                      fill=_lerp_colour("#161635", "#1A2055", sp_t),
                                      outline=_lerp_colour("#2A2A50", ACCENT, sp_t * 0.55))
                except Exception:
                    pass

        except Exception:
            pass

        self.after(16, self._animate)

    # ──────────────────────────────────────────────────────────────────
    #  Step completion helpers
    # ──────────────────────────────────────────────────────────────────
    def _complete_step(self, index):
        """Light up step *index* in green. Thread-safe."""
        def _do():
            cv = self.cv
            dot, num_lbl       = self._dot_ids[index]
            title_id, sub_id   = self._dot_lbls[index]

            cv.itemconfig(dot,      fill="#0D2B22", outline=GREEN, width=2)
            cv.itemconfig(num_lbl,  text="✓", fill=GREEN,
                          font=("Segoe UI", max(8, int(self._dot_r * 0.85)), "bold"))
            cv.itemconfig(title_id, fill=GREEN)
            cv.itemconfig(sub_id,   fill=TEXT_MID)

            if index > 0:
                cv.itemconfig(self._dot_lines[index - 1], fill=GREEN, dash=())

            self._current_step = index + 1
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
        All artificial sleeps removed — transitions at hardware speed.
        """
        try:
            # ── Step 0: Full DB schema via App.setup_database() ──────────
            # This creates ALL tables + runs migrations in one place,
            # so the schema is always consistent regardless of launch path.
            self._set_status("Setting up database…", 0.05)
            from App import setup_database
            setup_database()
            self._set_status("Database ready.", 0.18)
            self._complete_step(0)
            # No artificial sleep — move immediately to next step

            # ── Step 1: NLP engine (spaCy) ────────────────────────────
            self._set_status("Loading NLP engine (spaCy)…", 0.22)
            import spacy, sys as _sys, os as _os
            try:
                from ModelManager import ModelManager
                ModelManager.analyze_hardware()
            except Exception:
                pass

            _spacy_model_name = "en_core_web_sm"
            try:
                if getattr(_sys, "frozen", False):
                    _base = _sys._MEIPASS
                    _model_dir = _os.path.join(_base, _spacy_model_name)
                    if _os.path.isdir(_model_dir):
                        _sub = [d for d in _os.listdir(_model_dir)
                                if _os.path.isdir(_os.path.join(_model_dir, d))]
                        if _sub:
                            _model_dir = _os.path.join(_model_dir, _sub[0])
                    spacy.load(_model_dir)
                else:
                    spacy.load(_spacy_model_name)
            except Exception as e:
                print(f"[SplashScreen] spaCy load failed ({e}), falling back to blank English pipeline.")
                try:
                    spacy.blank("en")
                except Exception:
                    pass

            self._set_status("NLP engine ready.", 0.42)
            self._complete_step(1)
            # No artificial sleep

            # ── Step 2: AI models (heaviest) ───────────────────────────
            self._set_status("Checking AI summarisation model...", 0.46)

            import sys
            import io

            if sys.stdout is None:
                sys.stdout = io.StringIO()
            if sys.stderr is None:
                sys.stderr = io.StringIO()

            class TqdmCatcher(io.StringIO):
                def __init__(self, splash, base_prog, range_prog, msg, fallback_stream):
                    super().__init__()
                    self.splash = splash
                    self.base_prog = base_prog
                    self.range_prog = range_prog
                    self.msg = msg
                    self.fallback_stream = fallback_stream

                def write(self, s):
                    if '%' in s and '|' in s:
                        try:
                            pct_str = s.split('%')[0].split('\r')[-1].split()[-1]
                            pct = float(pct_str) / 100.0
                            prog = self.base_prog + self.range_prog * pct
                            self.splash._set_status(f"{self.msg} {int(pct*100)}%", prog)
                        except Exception:
                            pass
                    if self.fallback_stream is not None:
                        self.fallback_stream.write(s)
                    super().write(s)

                def flush(self):
                    if self.fallback_stream is not None:
                        self.fallback_stream.flush()

            old_stderr = sys.stderr
            try:
                catcher = TqdmCatcher(self, 0.46, 0.34, "Checking AI model:", old_stderr)
                sys.stderr = catcher

                from transformers import AutoTokenizer, AutoModelForSeq2SeqLM
                from ModelManager import ModelManager
                _mn = "sshleifer/distilbart-cnn-12-6"

                # ── Low-spec guard: ALWAYS skip eager loading/downloading on low-RAM
                # systems. The distilbart model is 1.2 GB — attempting to load it with
                # < 2 GB free RAM guarantees OOM and freezes the splash screen.
                # It will be loaded on-demand when the user first triggers summarise/quiz.
                from ModelManager import get_system_ram_gb
                _, _avail_ram = get_system_ram_gb()
                _skip_load = ModelManager.is_low_spec_mode() or (_avail_ram < 2.0)

                if _skip_load:
                    print(f"[SplashScreen] Low-spec / low-RAM mode (avail={_avail_ram:.1f}GB) -> Skipping distilbart eager load. Will load on-demand.")
                else:
                    tok = AutoTokenizer.from_pretrained(_mn)
                    mod = AutoModelForSeq2SeqLM.from_pretrained(_mn)
                    ModelManager.register_model("seq2seq", mod, tok)
            except Exception as e:
                print(f"[SplashScreen] Note: AI model verification/download skipped ({e}). Will load on-demand.")
            finally:
                sys.stderr = old_stderr

            self._set_status("AI models ready.", 0.80)
            self._complete_step(2)

            # ── Step 3: Pre-import GUI while splash is still visible ──────
            # By importing LearningAssistantApp HERE (in the background thread
            # while the splash is showing), the heavy top-level imports
            # (customtkinter, fitz, docx, VoiceEngine…) all complete BEFORE
            # the splash closes.  open_main_app() then instantiates the already-
            # imported class instantly — eliminating the ~1-minute post-splash hang.
            self._set_status("Preparing interface…", 0.84)
            from GUI import LearningAssistantApp as _AppClass
            self._LearningAssistantApp = _AppClass   # stash for open_main_app()
            self._set_status("All systems go! ✦", 1.0)
            self._complete_step(3)
            # No artificial sleep — launch immediately after fade-out

            self.after(0, self._launch_main_app)

        except Exception as exc:
            import traceback
            err_short = f"Startup error: {type(exc).__name__}: {exc}"
            err_full  = traceback.format_exc()
            print(err_full)
            self.after(0, self._show_error, err_short)

    def _show_error(self, message):
        """Display a fatal error message on the splash and add a Quit button."""
        self._done = True
        self._has_error = True
        cv = self.cv
        W, H = self.W, self.H
        _rrect(cv, 30, H-160, W-30, H-20, 10, fill="#2A0A0A", outline="#FF4444", width=1)
        cv.create_text(W//2, H-130,
                       text="⚠  Failed to start A.P.E.X.",
                       font=("Segoe UI", max(11, int(H*0.025)), "bold"),
                       fill="#FF6B6B")
        cv.create_text(W//2, H-105,
                       text=message,
                       font=("Segoe UI", max(9, int(H*0.018))),
                       fill="#CC4444", width=W-80)
        cv.create_text(W//2, H-72,
                       text="If the problem persists, try reinstalling A.P.E.X. or contact support.",
                       font=("Segoe UI", max(9, int(H*0.018))),
                       fill="#885555", width=W-80)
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
            # ── Bug fix: do NOT call self.destroy() here. ─────────────────
            # SplashWindow is the first (and only) tk.Tk root.  Destroying
            # it tears down the entire Tk interpreter, which makes the
            # subsequent ctk.CTk (LearningAssistantApp) window unreliable
            # or invisible.  Instead, withdraw the splash and let
            # _start_main_app create the new window while Tk is still alive.
            self.withdraw()          # hide splash — keep Tk alive
            self.after(0, self._start_main_app)
            return
        try:
            self.attributes("-alpha", alpha)
        except Exception:
            pass
        self.after(18, self._fade_out, round(alpha - 0.055, 3))

    def _start_main_app(self):
        """
        Instantiate and show the main LearningAssistantApp while the splash's
        Tk root is still alive, then destroy the splash cleanly.
        """
        try:
            if hasattr(self, "_LearningAssistantApp"):
                AppClass = self._LearningAssistantApp
            else:
                from GUI import LearningAssistantApp as AppClass
            
            import tkinter as tk
            # Detach splash from default root so AppClass becomes the new default
            tk._default_root = None
            
            app = AppClass()
            # Destroy the splash root only after the new window is mapped
            # so Tk always has at least one live window.
            try:
                self.destroy()
            except Exception:
                pass
            app.mainloop()
        except Exception:
            import traceback
            traceback.print_exc()
            # If the main app itself failed to start, destroy splash and exit
            try:
                self.destroy()
            except Exception:
                pass


def open_main_app(splash=None):
    """
    Launch the main LearningAssistantApp window.

    If `splash` is provided and has a pre-imported _LearningAssistantApp attribute
    (stashed by _load_everything), we use that cached class directly so no new
    top-level import is needed — giving near-instant startup after the splash fades.

    NOTE: When running via __main__ this function is no longer used — the
    transition is handled entirely inside _start_main_app so the Tk root is
    never destroyed prematurely.  This function is kept for backwards
    compatibility with any external callers.
    """
    if splash is not None and hasattr(splash, "_LearningAssistantApp"):
        AppClass = splash._LearningAssistantApp
    else:
        from GUI import LearningAssistantApp as AppClass
    
    import tkinter as tk
    tk._default_root = None
    
    app = AppClass()
    app.mainloop()


# ═══════════════════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    # The splash's mainloop() now drives the entire lifecycle:
    #   SplashWindow.__init__ → _load_everything (thread) → _launch_main_app
    #   → _fade_out → _start_main_app (creates & runs LearningAssistantApp)
    # open_main_app() is NOT called here any more — it happens inside the splash.
    splash = SplashWindow()
    splash.mainloop()
