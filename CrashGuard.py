"""
CrashGuard.py — Global Self-Healing & Crash Protection for A.P.E.X.
==============================================================================
Intercepts all unhandled exceptions on main thread, background threads, and
Tkinter callback events. Logs diagnostics cleanly to local storage and presents
an elegant, dark-themed recovery dialog offering one-click restart or cache reset.
"""

import sys
import os
import threading
import traceback
import subprocess
from datetime import datetime
import tkinter as tk
from tkinter import messagebox

try:
    import customtkinter as ctk
    CTK_AVAILABLE = True
except ImportError:
    CTK_AVAILABLE = False


class CrashGuard:
    _installed = False
    _root_app = None
    _dialog_open = False   # debounce: only one error dialog at a time

    @classmethod
    def setup_crash_guard(cls, root_app=None):
        """Install global exception hooks to catch any fatal or unexpected error."""
        if cls._installed:
            # Always update _root_app to the newest window so we never hold
            # a stale reference to a destroyed Tk root (e.g. the splash).
            if root_app is not None:
                cls._root_app = root_app
                # Re-register the Tk callback error handler on the new window
                if hasattr(root_app, "report_callback_exception"):
                    root_app.report_callback_exception = cls._handle_tk_callback_error
            return

        cls._root_app = root_app
        cls._installed = True

        # 1. Main thread sys.excepthook
        sys.excepthook = cls._handle_excepthook

        # 2. Background thread threading.excepthook
        if hasattr(threading, "excepthook"):
            threading.excepthook = cls._handle_thread_excepthook

        # 3. Tkinter callback exception reporter
        if root_app and hasattr(root_app, "report_callback_exception"):
            root_app.report_callback_exception = cls._handle_tk_callback_error

    @classmethod
    def _handle_excepthook(cls, exc_type, exc_value, exc_traceback):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_traceback)
            return
        cls._trigger_recovery(exc_type, exc_value, exc_traceback, source="MainThread")

    @classmethod
    def _handle_thread_excepthook(cls, args):
        if issubclass(args.exc_type, SystemExit):
            return
        # Don't pop up fatal dialogs for minor background errors unless critical
        err_str = str(args.exc_value).lower()
        if any(w in err_str for w in ["database is locked", "timeout", "connection reset", "broken pipe"]):
            cls._log_to_file(args.exc_type, args.exc_value, args.exc_traceback, source=f"Thread-{args.thread.name}")
            return
        cls._trigger_recovery(args.exc_type, args.exc_value, args.exc_traceback, source=f"Thread-{args.thread.name}")

    @classmethod
    def _handle_tk_callback_error(cls, exc_type, exc_value, exc_traceback):
        cls._trigger_recovery(exc_type, exc_value, exc_traceback, source="GUI_Callback")

    @classmethod
    def _log_to_file(cls, exc_type, exc_value, exc_tb, source="Unknown"):
        try:
            log_dir = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "APEX", "logs")
            os.makedirs(log_dir, exist_ok=True)
            log_path = os.path.join(log_dir, "apex_crash.log")

            with open(log_path, "a", encoding="utf-8") as f:
                f.write("\n" + "="*70 + "\n")
                f.write(f"Timestamp : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                f.write(f"Source    : {source}\n")
                f.write(f"Error     : {exc_type.__name__}: {exc_value}\n")
                f.write("-" * 70 + "\n")
                f.write("".join(traceback.format_exception(exc_type, exc_value, exc_tb)))
                f.write("="*70 + "\n")
            return log_path
        except Exception:
            return None

    @classmethod
    def _trigger_recovery(cls, exc_type, exc_value, exc_tb, source="MainThread"):
        log_path = cls._log_to_file(exc_type, exc_value, exc_tb, source=source)
        err_msg = f"{exc_type.__name__}: {exc_value}"
        tb_str = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))

        # Print to console if available
        print(f"\n[CrashGuard Intercepted Error -> {source}]\n{tb_str}")

        # If we have a Tkinter root, run the dialog safely on the main thread
        def _show_dialog():
            # Debounce: don't stack multiple error dialogs
            if cls._dialog_open:
                return
            cls._dialog_open = True
            try:
                if CTK_AVAILABLE:
                    cls._show_ctk_recovery_dialog(err_msg, tb_str, log_path)
                else:
                    cls._show_basic_recovery_dialog(err_msg, tb_str, log_path)
            except Exception:
                # Absolute fallback if dialog fails
                cls._dialog_open = False
                try:
                    messagebox.showerror("A.P.E.X. Error Intercepted", f"Error: {err_msg}\nLog saved at: {log_path}")
                except Exception:
                    pass

        if cls._root_app and hasattr(cls._root_app, "after"):
            try:
                cls._root_app.after(0, _show_dialog)
            except Exception:
                _show_dialog()
        else:
            _show_dialog()

    @classmethod
    def _show_ctk_recovery_dialog(cls, err_msg, tb_str, log_path):
        # Bug 7 fix: always pass a valid parent to CTkToplevel.
        # Without a parent, CTkToplevel can crash if CTk internals aren't fully initialised,
        # or if the main window has already been destroyed at crash time.
        try:
            parent = cls._root_app if (cls._root_app and cls._root_app.winfo_exists()) else None
            dlg = ctk.CTkToplevel(parent) if parent else tk.Toplevel()
        except Exception:
            dlg = tk.Toplevel()
        dlg.title("A.P.E.X. System Diagnostic & Recovery")
        dlg.geometry("540x420")
        dlg.attributes("-topmost", True)
        dlg.resizable(False, False)
        try:
            dlg.configure(fg_color="#0F111A")
        except Exception:
            pass  # tk.Toplevel doesn't have fg_color

        # Center dialog
        sw = dlg.winfo_screenwidth()
        sh = dlg.winfo_screenheight()
        dlg.geometry(f"+{(sw-540)//2}+{(sh-420)//2}")

        # NOTE: Use plain font tuples here — never ctk.CTkFont() — because
        # CrashGuard runs when the Tk root may be in a broken state, and
        # ctk.CTkFont() requires a valid default root.  Plain tuples always work.
        header = ctk.CTkLabel(
            dlg, text="⚠  A.P.E.X. Intercepted a System Exception",
            font=("Segoe UI", 16, "bold"),
            text_color="#F87171"
        )
        header.pack(pady=(18, 6), padx=20, anchor="w")

        sub = ctk.CTkLabel(
            dlg, text="CrashGuard prevented sudden termination. You can safely restart without losing data.",
            font=("Segoe UI", 12),
            text_color="#94A3B8", wrap=500, justify="left"
        )
        sub.pack(pady=(0, 12), padx=20, anchor="w")

        tb_box = ctk.CTkTextbox(dlg, height=180, fg_color="#181B2A", text_color="#E2E8F0", font=("Consolas", 11))
        tb_box.pack(fill="x", padx=20, pady=(0, 16))
        tb_box.insert("1.0", f"Error: {err_msg}\nLog: {log_path}\n\n{tb_str}")
        tb_box.configure(state="disabled")

        btn_row = ctk.CTkFrame(dlg, fg_color="transparent")
        btn_row.pack(fill="x", padx=20, pady=(0, 16))

        def on_restart():
            cls._dialog_open = False
            dlg.destroy()
            cls._restart_application()

        def on_copy():
            dlg.clipboard_clear()
            dlg.clipboard_append(f"Error: {err_msg}\n{tb_str}")
            messagebox.showinfo("Copied", "Diagnostic log copied to clipboard!")

        def on_close():
            cls._dialog_open = False
            dlg.destroy()

        dlg.protocol("WM_DELETE_WINDOW", on_close)

        ctk.CTkButton(
            btn_row, text="🔄 Restart A.P.E.X.", font=("Segoe UI", 13, "bold"),
            fg_color="#3B82F6", hover_color="#2563EB", height=38, width=150,
            command=on_restart
        ).pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            btn_row, text="📋 Copy Log", font=("Segoe UI", 13, "bold"),
            fg_color="#1E293B", hover_color="#334155", height=38, width=130,
            command=on_copy
        ).pack(side="left", padx=10)

        ctk.CTkButton(
            btn_row, text="Close", font=("Segoe UI", 13),
            fg_color="transparent", border_color="#334155", border_width=1, hover_color="#1E293B", height=38, width=100,
            command=on_close
        ).pack(side="right")

    @classmethod
    def _show_basic_recovery_dialog(cls, err_msg, tb_str, log_path):
        ans = messagebox.askyesno(
            "A.P.E.X. Exception Intercepted",
            f"An unexpected error occurred:\n{err_msg}\n\nLog saved at: {log_path}\n\nWould you like to restart A.P.E.X. now?"
        )
        if ans:
            cls._restart_application()

    @classmethod
    def _restart_application(cls):
        """Cleanly relaunch the executable or python script and close current instance."""
        try:
            if getattr(sys, "frozen", False):
                subprocess.Popen([sys.executable] + sys.argv[1:])
            else:
                subprocess.Popen([sys.executable, sys.argv[0]] + sys.argv[1:])
        except Exception:
            pass
        finally:
            os._exit(0)
