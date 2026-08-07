"""
MacTitleBar.py — Sleek, Professional macOS-Style Custom Title Bar for A.P.E.X.
==============================================================================
Provides a frameless, dark glass aesthetic with macOS traffic-light controls
(Red, Yellow, Green) located on the TOP RIGHT corner as requested.
Supports dragging, double-click maximize/restore, minimize, and clean taskbar integration.
"""

import tkinter as tk
import ctypes
from ctypes import windll, byref, Structure, c_long


class _RECT(Structure):
    _fields_ = [("left", c_long), ("top", c_long), ("right", c_long), ("bottom", c_long)]


def get_windows_work_area():
    """Return (left, top, width, height) physical pixels of desktop excluding taskbar."""
    try:
        rect = _RECT()
        if windll.user32.SystemParametersInfoW(0x0030, 0, byref(rect), 0):
            w = rect.right - rect.left
            h = rect.bottom - rect.top
            if w > 100 and h > 100:
                return rect.left, rect.top, w, h
    except Exception:
        pass
    return None


def make_window_frameless_and_taskbar(window):
    """
    Remove standard bluish Windows system border while keeping the window
    accessible and clickable on the Windows taskbar.
    """
    window.overrideredirect(True)
    window._is_frameless = True

    def _apply_taskbar_style():
        try:
            hwnd = windll.user32.GetParent(window.winfo_id())
            if hwnd == 0:
                hwnd = window.winfo_id()
            GWL_STYLE = -16
            GWL_EXSTYLE = -20
            WS_CAPTION = 0x00C00000
            WS_THICKFRAME = 0x00040000
            WS_EX_APPWINDOW = 0x00040000

            # Strip standard system caption / borders if present
            style = windll.user32.GetWindowLongW(hwnd, GWL_STYLE)
            windll.user32.SetWindowLongW(hwnd, GWL_STYLE, style & ~WS_CAPTION & ~WS_THICKFRAME)

            # Ensure taskbar presence
            ex_style = windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            if not (ex_style & WS_EX_APPWINDOW):
                windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex_style | WS_EX_APPWINDOW)

            # Flush frame modifications cleanly without calling ShowWindow(1)
            # 0x0027 = SWP_FRAMECHANGED (0x20) | SWP_NOZORDER (0x4) | SWP_NOMOVE (0x2) | SWP_NOSIZE (0x1)
            windll.user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0027)
        except Exception as e:
            print(f"[MacTitleBar] Taskbar style note: {e}")

    # Apply right away and once more slightly after window mapping
    window.after(10, _apply_taskbar_style)
    window.after(150, _apply_taskbar_style)

    def _on_map(event):
        if event.widget is window and getattr(window, "_is_frameless", False):
            if not getattr(window, "_taskbar_applied", False):
                window._taskbar_applied = True
                try:
                    window.overrideredirect(True)
                    _apply_taskbar_style()
                except Exception:
                    pass

    window.bind("<Map>", _on_map, add="+")


class CustomMacTitleBar(tk.Canvas):
    """
    A 38px custom title bar canvas with macOS circle buttons on the top right.
    """
    def __init__(self, parent_window, title="A.P.E.X.", bg="#0D101E", fg="#E4E6F2", height=44):
        super().__init__(
            parent_window,
            height=height,
            bg=bg,
            highlightthickness=0
        )
        self.parent_window = parent_window
        self.bg = bg
        self.fg = fg
        self.title_text = title
        self._height = height

        self._is_maximized = False
        self._normal_geometry = None
        self._drag_x = 0
        self._drag_y = 0

        self.buttons = {}
        self._drawn_w = 0

        # Bind events
        self.bind("<Configure>", self._on_resize)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<Double-Button-1>", self._on_double_click)
        self.bind("<Motion>", self._on_mouse_move)
        self.bind("<Leave>", self._on_mouse_leave)

    def set_title(self, new_title):
        self.title_text = new_title
        self._redraw()

    def _on_resize(self, event=None):
        w = self.winfo_width()
        if abs(w - self._drawn_w) > 1:
            self._drawn_w = w
            self._redraw()

    def _redraw(self):
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height()
        if w <= 1 or h <= 1:
            return

        # Background & subtle bottom divider
        self.create_rectangle(0, 0, w, h, fill=self.bg, outline="")
        self.create_line(0, h - 1, w, h - 1, fill="#1D2238", width=1)

        # Left side: Title Typography
        self.create_text(
            18, h // 2,
            text=f"✦   {self.title_text}",
            anchor="w",
            fill=self.fg,
            font=("Segoe UI", 11, "bold")
        )

        # Right side: macOS traffic-light circles arranged in Windows order:
        # Minimize (Yellow) -> Maximize/Restore (Green) -> Close (Red)
        r = 9.5
        y = h // 2
        # Positions from right to left: Close at w-22, Maximize at w-56, Minimize at w-90
        rx = w - 22
        gx = w - 56
        yx = w - 90

        self.buttons = {
            "yellow": {
                "x": yx, "y": y, "r": r,
                "color": "#FEBC2E", "hover": "#FFD050",
                "symbol": "−", "action": self._action_minimize
            },
            "green": {
                "x": gx, "y": y, "r": r,
                "color": "#28C840", "hover": "#35D94D",
                "symbol": "⤢" if self._is_maximized else "+", "action": self._action_maximize
            },
            "red": {
                "x": rx, "y": y, "r": r,
                "color": "#FF5F56", "hover": "#FF766C",
                "symbol": "×", "action": self._action_close
            }
        }

        for key, btn in self.buttons.items():
            btn["oval_id"] = self.create_oval(
                btn["x"] - btn["r"], btn["y"] - btn["r"],
                btn["x"] + btn["r"], btn["y"] + btn["r"],
                fill=btn["color"], outline=""
            )
            # Symbol text inside circle (shown on hover)
            btn["text_id"] = self.create_text(
                btn["x"], btn["y"],
                text=btn["symbol"],
                fill="#3A0A0A" if key == "red" else ("#3A2A00" if key == "yellow" else "#0A3A1A"),
                font=("Segoe UI", 11, "bold"),
                state="hidden"
            )

    def _on_mouse_move(self, event):
        w = self.winfo_width()
        # If mouse is in the right-side buttons cluster
        if event.x >= w - 110 and event.y <= self._height:
            for key, btn in self.buttons.items():
                self.itemconfig(btn["oval_id"], fill=btn["hover"])
                self.itemconfig(btn["text_id"], state="normal")
        else:
            self._on_mouse_leave(event)

    def _on_mouse_leave(self, event=None):
        for key, btn in self.buttons.items():
            if "oval_id" in btn:
                self.itemconfig(btn["oval_id"], fill=btn["color"])
                self.itemconfig(btn["text_id"], state="hidden")

    def _on_press(self, event):
        # Check if clicked on one of the macOS circle buttons
        for key, btn in self.buttons.items():
            if abs(event.x - btn["x"]) <= btn["r"] + 3 and abs(event.y - btn["y"]) <= btn["r"] + 3:
                btn["action"]()
                return

        # Otherwise start dragging window
        if self._is_maximized:
            # If maximized and dragging starts, restore window first
            self._action_maximize()
        self._drag_x = event.x_root - self.parent_window.winfo_x()
        self._drag_y = event.y_root - self.parent_window.winfo_y()

    def _on_drag(self, event):
        # Check if dragging over buttons — don't move if on buttons
        w = self.winfo_width()
        if event.x >= w - 110 and abs(event.y - self._height // 2) <= 14:
            return

        if not self._is_maximized and hasattr(self, "_drag_x"):
            new_x = event.x_root - self._drag_x
            new_y = event.y_root - self._drag_y
            self.parent_window.geometry(f"+{new_x}+{new_y}")

    def _on_double_click(self, event):
        w = self.winfo_width()
        if event.x >= w - 110:
            return
        self._action_maximize()

    def _action_close(self):
        # If parent window has custom close handler, call it
        if hasattr(self.parent_window, "_on_close") and callable(self.parent_window._on_close):
            self.parent_window._on_close()
        elif hasattr(self.parent_window, "on_closing") and callable(self.parent_window.on_closing):
            self.parent_window.on_closing()
        else:
            try:
                self.parent_window.destroy()
            except Exception:
                pass

    def _action_minimize(self):
        try:
            self.parent_window.iconify()
        except Exception as e:
            print(f"[MacTitleBar] Minimize note: {e}")

    def _action_maximize(self):
        if self._is_maximized:
            # Restore to previous geometry
            if self._normal_geometry:
                self.parent_window.geometry(self._normal_geometry)
            self._is_maximized = False
            self._redraw()
            self.after(50, self._redraw)
            self.after(150, self._redraw)
        else:
            # Save normal geometry before maximizing
            self._normal_geometry = self.parent_window.geometry()
            
            # Account for CustomTkinter window scaling factor so geometry matches physical screen/work area
            scaling = getattr(self.parent_window, "_get_window_scaling", lambda: 1.0)()
            if callable(scaling):
                scaling = scaling()
            if not scaling or scaling <= 0:
                scaling = 1.0
                
            work_rect = get_windows_work_area()
            if work_rect:
                wx, wy, ww, wh = work_rect
                target_w = int(round(ww / scaling))
                target_h = int(round(wh / scaling))
                target_x = int(round(wx / scaling))
                target_y = int(round(wy / scaling))
                self.parent_window.geometry(f"{target_w}x{target_h}+{target_x}+{target_y}")
            else:
                sw = self.parent_window.winfo_screenwidth()
                sh = self.parent_window.winfo_screenheight()
                target_w = int(round(sw / scaling))
                target_h = int(round((sh - 56) / scaling))
                self.parent_window.geometry(f"{target_w}x{target_h}+0+0")
            self._is_maximized = True
            self._redraw()
            self.after(50, self._redraw)
            self.after(150, self._redraw)


def setup_mac_title_bar(window, title="A.P.E.X.", bg="#0D101E", fg="#E4E6F2"):
    """
    Apply frameless macOS-style title bar to any Tkinter or CustomTkinter window.
    Returns the CustomMacTitleBar instance.
    """
    make_window_frameless_and_taskbar(window)
    bar = CustomMacTitleBar(window, title=title, bg=bg, fg=fg)
    return bar
