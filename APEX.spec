# -*- mode: python ; coding: utf-8 -*-
# A.P.E.X. PyInstaller Spec File
# ─────────────────────────────────────────────────────────────────
# Entry point : SplashScreen.py
# Extras      : spaCy en_core_web_sm data, icon.png
# ─────────────────────────────────────────────────────────────────

import sys
import os
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

# ── Collect spaCy model data ──────────────────────────────────────
spacy_datas = collect_data_files("en_core_web_sm")

# ── Collect transformers and tokenizers data ──────────────────────
transformers_datas = collect_data_files("transformers")
tokenizers_datas   = collect_data_files("tokenizers")

# ── Collect tqdm data ─────────────────────────────────────────────
tqdm_datas = collect_data_files("tqdm")

all_datas = (
    spacy_datas
    + transformers_datas
    + tokenizers_datas
    + tqdm_datas
    + [("icon.png", "."), ("icon.ico", "."), ("file_version_info.txt", ".")]
)

# ── Hidden imports ────────────────────────────────────────────────
hidden_imports = (
    collect_submodules("spacy")
    + collect_submodules("en_core_web_sm")
    + collect_submodules("thinc")
    + collect_submodules("cymem")
    + collect_submodules("preshed")
    + collect_submodules("murmurhash")
    + collect_submodules("blis")
    + collect_submodules("srsly")
    + collect_submodules("catalogue")
    + collect_submodules("wasabi")
    + collect_submodules("transformers")
    + collect_submodules("tokenizers")
    + collect_submodules("huggingface_hub")
    + collect_submodules("filelock")
    + collect_submodules("safetensors")
    + [
        "tkinter",
        "tkinter.ttk",
        "tkinter.messagebox",
        "tkinter.filedialog",
        "tkinter.font",
        "sqlite3",
        "json",
        "threading",
        "math",
        "time",
        "ctypes",
        "datetime",
        "io",
        "sys",
        "traceback",
        "packaging",
        "packaging.version",
        "packaging.specifiers",
        "packaging.requirements",
        "pkg_resources",
        "PIL",
        "PIL.Image",
        "pytesseract",
        # project modules
        "App",
        "ChatEngine",
        "VoiceEngine",
        "Summarizer",
        "QuizGenerator",
        "MCQCard",
        "GUI",
        "UpdateEngine",
        "paths",
        # voice & audio dependencies
        "pyttsx3",
        "pyttsx3.drivers",
        "pyttsx3.drivers.sapi5",
        "sounddevice",
        "speech_recognition",
        "win32com.client",
        "pythoncom",
        "wave",
    ]
)

# ── Analysis ──────────────────────────────────────────────────────
a = Analysis(
    ["SplashScreen.py"],
    pathex=["."],
    binaries=[],
    datas=all_datas,
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "matplotlib",
        "scipy",
        "numpy.distutils",
        "IPython",
        "jupyter",
        "notebook",
        "pytest",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,          # use COLLECT (one-dir mode = faster startup)
    name="APEX",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,                  # no black console window
    uac_admin=False,                # NEVER request admin — no UAC popup on launch
    uac_uiaccess=False,
    icon="icon.ico",
    version="file_version_info.txt",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="APEX",
)
