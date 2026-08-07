"""
UpdateEngine.py — A.P.E.X. Self-Update System
──────────────────────────────────────────────
Supports two update backends (tried in order):

  1. GitHub Releases  (primary — fully automatic, zero maintenance)
     GET https://api.github.com/repos/{OWNER}/{REPO}/releases/latest
     → finds the first .exe asset → downloads it

  2. Google Drive manifest  (alternative — upload one JSON file to Drive)
     GET https://drive.google.com/uc?export=download&id=<FILE_ID>
     → reads version.json:
         {
           "version": "2.2",
           "notes": "What's new in this release",
           "url":  "https://drive.google.com/uc?export=download&id=<INSTALLER_ID>",
           "size_mb": 280.5
         }
     → downloads the installer from the 'url' field

HOW TO SET UP THE GOOGLE DRIVE BACKEND
───────────────────────────────────────
1. Create version.json on Google Drive (share it as "Anyone with the link can view").
2. Copy the file ID from its share URL:
      https://drive.google.com/file/d/<FILE_ID>/view
3. Paste it into GDRIVE_VERSION_FILE_ID below.
4. When you build a new APEX_Setup.exe, upload it to Drive (share the same way),
   copy its file ID, then update version.json with the new version + new file ID URL.
   That's it — no code changes needed for future releases.
"""

from __future__ import annotations

import json
import os
import ssl
import subprocess
import sys
import tempfile
import urllib.request
from typing import Callable, Optional

# ── Repo / version config ──────────────────────────────────────────────────────
GITHUB_OWNER    = "gauravsoni6573-sketch"
GITHUB_REPO     = "APEX"
CURRENT_VERSION = "2.1"          # <-- bump this with every release

# ── Google Drive config ────────────────────────────────────────────────────────
# File ID of your version.json file on Google Drive.
# Set this once; update version.json on Drive whenever you release a new build.
# Leave as "" to skip Drive backend entirely.
GDRIVE_VERSION_FILE_ID = ""      # <-- paste your Drive file ID here

# ── Internal constants ─────────────────────────────────────────────────────────
RELEASES_API  = f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/releases/latest"
HEADERS       = {"User-Agent": f"APEX-Updater/{CURRENT_VERSION}"}
GDRIVE_DL_URL = "https://drive.google.com/uc?export=download&id={file_id}"


# ── Public data class ──────────────────────────────────────────────────────────

class UpdateInfo:
    """Holds metadata about the latest release from any backend."""
    def __init__(
        self,
        latest_version: str,
        release_notes: str,
        download_url: str,
        file_size_mb: float,
        is_newer: bool,
        source: str = "github",   # "github" | "gdrive"
    ):
        self.latest_version = latest_version
        self.release_notes  = release_notes
        self.download_url   = download_url
        self.file_size_mb   = file_size_mb
        self.is_newer       = is_newer
        self.source         = source

    def __repr__(self) -> str:
        return (
            f"<UpdateInfo latest={self.latest_version!r} "
            f"current={CURRENT_VERSION!r} is_newer={self.is_newer} "
            f"source={self.source!r}>"
        )


# ── Core API ───────────────────────────────────────────────────────────────────

def check_for_update() -> UpdateInfo:
    """
    Try GitHub Releases first. If that fails (no releases published yet,
    or network error) AND GDRIVE_VERSION_FILE_ID is set, fall back to
    the Google Drive manifest.

    Raises:
        RuntimeError  — if both backends fail
    """
    last_error: Optional[Exception] = None

    # ── 1. GitHub Releases ─────────────────────────────────────────────────────
    try:
        return _check_github()
    except Exception as exc:
        last_error = exc
        print(f"[UpdateEngine] GitHub backend failed: {exc}")

    # ── 2. Google Drive fallback ───────────────────────────────────────────────
    if GDRIVE_VERSION_FILE_ID:
        try:
            return _check_gdrive()
        except Exception as exc:
            last_error = exc
            print(f"[UpdateEngine] Google Drive backend failed: {exc}")

    raise RuntimeError(
        f"Update check failed (both backends unavailable). Last error: {last_error}"
    )


def download_update(
    url: str,
    progress_callback: Optional[Callable[[int, int], None]] = None,
) -> str:
    """
    Stream-download the installer to a temp file.

    Handles both regular HTTPS URLs and Google Drive direct-download URLs
    (which require following a confirmation redirect for large files).

    Args:
        url:               Direct download URL for the .exe installer.
        progress_callback: Called with (bytes_downloaded, total_bytes).
                           total_bytes is 0 if Content-Length is unknown.

    Returns:
        Absolute path to the downloaded installer file.

    Raises:
        RuntimeError on network or I/O errors.
    """
    dest_path = os.path.join(tempfile.gettempdir(), "APEX_Update_Setup.exe")

    # Google Drive large-file confirmation token handling
    effective_url = _resolve_gdrive_url(url) if "drive.google.com" in url else url

    ctx = ssl.create_default_context()
    req = urllib.request.Request(effective_url, headers=HEADERS)

    try:
        with urllib.request.urlopen(req, timeout=120, context=ctx) as resp:
            total_bytes = int(resp.headers.get("Content-Length", 0))
            downloaded  = 0
            chunk_size  = 64 * 1024  # 64 KB

            with open(dest_path, "wb") as f:
                while True:
                    chunk = resp.read(chunk_size)
                    if not chunk:
                        break
                    f.write(chunk)
                    downloaded += len(chunk)
                    if progress_callback:
                        try:
                            progress_callback(downloaded, total_bytes)
                        except Exception:
                            pass
    except Exception as exc:
        raise RuntimeError(f"Download failed: {exc}") from exc

    return dest_path


def install_and_relaunch(installer_path: str) -> None:
    """
    Run the Inno Setup installer silently (/SILENT /CLOSEAPPLICATIONS),
    then close this process so the installer can overwrite files.
    The installer will relaunch the app automatically when done.
    """
    if not os.path.isfile(installer_path):
        raise FileNotFoundError(f"Installer not found: {installer_path}")

    subprocess.Popen(
        [
            installer_path,
            "/SILENT",
            "/CLOSEAPPLICATIONS",
            "/RESTARTAPPLICATIONS",
            "/NORESTART",
        ],
        creationflags=subprocess.DETACHED_PROCESS
        | subprocess.CREATE_NEW_PROCESS_GROUP,
    )
    sys.exit(0)


# ── Private backend helpers ────────────────────────────────────────────────────

def _check_github() -> UpdateInfo:
    """Query the GitHub Releases API."""
    ctx = ssl.create_default_context()
    req = urllib.request.Request(RELEASES_API, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
            data: dict = json.loads(resp.read().decode())
    except Exception as exc:
        raise RuntimeError(f"Could not reach GitHub: {exc}") from exc

    latest_version: str = data.get("tag_name", "").lstrip("v").strip()
    if not latest_version:
        raise RuntimeError("GitHub response missing 'tag_name'.")

    release_notes: str = data.get("body", "No release notes provided.").strip()

    assets: list[dict] = data.get("assets", [])
    exe_asset = next(
        (a for a in assets if a.get("name", "").lower().endswith(".exe")),
        None,
    )
    if exe_asset is None:
        download_url = data.get("zipball_url", "")
        file_size_mb = 0.0
    else:
        download_url  = exe_asset["browser_download_url"]
        file_size_bytes: int = exe_asset.get("size", 0)
        file_size_mb  = round(file_size_bytes / (1024 * 1024), 1)

    return UpdateInfo(
        latest_version=latest_version,
        release_notes=release_notes,
        download_url=download_url,
        file_size_mb=file_size_mb,
        is_newer=_version_is_newer(latest_version, CURRENT_VERSION),
        source="github",
    )


def _check_gdrive() -> UpdateInfo:
    """
    Download and parse the version.json manifest stored on Google Drive.

    Expected JSON format:
      {
        "version": "2.2",
        "notes":   "Bug fixes and performance improvements",
        "url":     "https://drive.google.com/uc?export=download&id=<INSTALLER_FILE_ID>",
        "size_mb": 285.0
      }
    """
    if not GDRIVE_VERSION_FILE_ID:
        raise RuntimeError("GDRIVE_VERSION_FILE_ID is not configured.")

    manifest_url = GDRIVE_DL_URL.format(file_id=GDRIVE_VERSION_FILE_ID)
    ctx = ssl.create_default_context()
    req = urllib.request.Request(manifest_url, headers=HEADERS)

    try:
        with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
            raw = resp.read().decode("utf-8")
    except Exception as exc:
        raise RuntimeError(f"Could not fetch Drive manifest: {exc}") from exc

    try:
        data: dict = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"Drive manifest is not valid JSON (got: {raw[:120]!r}): {exc}"
        ) from exc

    latest_version: str = str(data.get("version", "")).strip()
    if not latest_version:
        raise RuntimeError("Drive manifest missing 'version' field.")

    release_notes: str = str(data.get("notes", "No release notes provided.")).strip()
    download_url: str  = str(data.get("url", "")).strip()
    file_size_mb: float = float(data.get("size_mb", 0.0))

    if not download_url:
        raise RuntimeError("Drive manifest missing 'url' field.")

    return UpdateInfo(
        latest_version=latest_version,
        release_notes=release_notes,
        download_url=download_url,
        file_size_mb=file_size_mb,
        is_newer=_version_is_newer(latest_version, CURRENT_VERSION),
        source="gdrive",
    )


def _resolve_gdrive_url(url: str) -> str:
    """
    Google Drive redirects large files to a virus-scan warning page.
    We follow that redirect and extract the real download URL so the
    installer downloads correctly without manual confirmation.
    """
    import re
    import urllib.parse

    ctx = ssl.create_default_context()
    req = urllib.request.Request(url, headers=HEADERS)

    # Don't auto-follow — we need to inspect headers / HTML for the confirm token
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor())
    try:
        with opener.open(req) as resp:
            content_type = resp.headers.get("Content-Type", "")
            if "text/html" in content_type:
                # Drive virus-scan confirmation page — extract the confirm param
                html = resp.read().decode("utf-8", errors="ignore")
                match = re.search(r'name="confirm"\s+value="([^"]+)"', html)
                if match:
                    confirm = match.group(1)
                    parsed = urllib.parse.urlparse(url)
                    qs = urllib.parse.parse_qs(parsed.query)
                    qs["confirm"] = [confirm]
                    new_qs = urllib.parse.urlencode(
                        {k: v[0] for k, v in qs.items()}
                    )
                    return urllib.parse.urlunparse(parsed._replace(query=new_qs))
    except Exception:
        pass  # If anything fails, return the original URL and let the caller try

    return url


# ── Helpers ────────────────────────────────────────────────────────────────────

def _version_is_newer(remote: str, local: str) -> bool:
    """Return True if remote version is strictly greater than local."""
    def _parts(v: str):
        try:
            return tuple(int(x) for x in v.split("."))
        except ValueError:
            return (0,)
    return _parts(remote) > _parts(local)
