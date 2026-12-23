import asyncio
import hashlib
import os
import re
import subprocess
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from app.config import BASE_DIR, settings


SEMVER_RE = re.compile(r"(\d+)\.(\d+)(?:\.(\d+))?")
UPDATE_ASSET_NAME = "SignalCopilot-win64.zip"


def _parse_semver(version: str) -> tuple[int, int, int]:
    cleaned = (version or "").strip().lstrip("vV")
    m = SEMVER_RE.search(cleaned)
    if not m:
        return (0, 0, 0)
    major = int(m.group(1))
    minor = int(m.group(2))
    patch = int(m.group(3) or 0)
    return (major, minor, patch)


def is_newer_version(latest: str, current: str) -> bool:
    return _parse_semver(latest) > _parse_semver(current)


def _file_sha256(path: Path) -> str:
    if not path.exists():
        return ""
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


class UpdateManager:
    def __init__(self) -> None:
        self._task: asyncio.Task[None] | None = None
        self._update_dir = Path(tempfile.gettempdir()) / "SignalCopilotUpdate"
        self._status: dict[str, Any] = {
            "current_version": settings.APP_VERSION,
            "latest_version": settings.APP_VERSION,
            "update_available": False,
            "release_name": "",
            "release_notes": "",
            "release_url": f"https://github.com/{settings.GITHUB_REPO}/releases",
            "asset_url": "",
            "asset_name": "",
            "state": "idle",  # idle | checking | downloading | ready | applying | error
            "progress_pct": 0,
            "message": "",
            "checked_at": None,
            "downloaded_zip_path": "",
        }

    def get_status(self) -> dict[str, Any]:
        return dict(self._status)

    async def check_for_updates(self, force: bool = False) -> dict[str, Any]:
        if self._status["state"] in ("downloading", "ready", "applying") and not force:
            return self.get_status()
        if not force and self._status["checked_at"] is not None:
            return self.get_status()

        prev_state = self._status["state"]
        self._status["state"] = "checking"
        self._status["message"] = "Comprobando actualizaciones en GitHub..."
        url = f"https://api.github.com/repos/{settings.GITHUB_REPO}/releases/latest"
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": f"SignalCopilot/{settings.APP_VERSION}",
        }

        try:
            async with httpx.AsyncClient(timeout=4.0, follow_redirects=True) as client:
                resp = await client.get(url, headers=headers)
            now_iso = datetime.now(timezone.utc).isoformat()
            self._status["checked_at"] = now_iso

            if resp.status_code == 404:
                self._status.update(
                    {
                        "latest_version": settings.APP_VERSION,
                        "update_available": False,
                        "state": "idle",
                        "progress_pct": 0,
                        "message": "Aún no hay releases publicadas en GitHub.",
                    }
                )
                return self.get_status()

            resp.raise_for_status()
            data = resp.json()
            tag_name = str(data.get("tag_name") or "").strip()
            latest_ver = tag_name.lstrip("vV") or settings.APP_VERSION
            assets = data.get("assets") or []

            chosen_url = ""
            chosen_name = ""
            for a in assets:
                name = str(a.get("name") or "")
                dl = str(a.get("browser_download_url") or "")
                if name.lower() == UPDATE_ASSET_NAME.lower() and dl:
                    chosen_url = dl
                    chosen_name = name
                    break
            if not chosen_url:
                for a in assets:
                    name = str(a.get("name") or "")
                    dl = str(a.get("browser_download_url") or "")
                    if name.lower().endswith(".zip") and dl:
                        chosen_url = dl
                        chosen_name = name
                        break
            if not chosen_url:
                chosen_url = str(data.get("zipball_url") or "")
                chosen_name = f"SignalCopilot-{tag_name or latest_ver}.zip"

            available = is_newer_version(latest_ver, settings.APP_VERSION)
            self._status.update(
                {
                    "latest_version": latest_ver,
                    "update_available": available,
                    "release_name": str(data.get("name") or tag_name or f"v{latest_ver}"),
                    "release_notes": str(data.get("body") or "")[:4000],
                    "release_url": str(data.get("html_url") or self._status["release_url"]),
                    "asset_url": chosen_url,
                    "asset_name": chosen_name,
                    "state": "idle",
                    "progress_pct": 0,
                    "message": (
                        f"Nueva versión v{latest_ver} disponible."
                        if available
                        else f"Estás usando la última versión (v{settings.APP_VERSION})."
                    ),
                }
            )
        except Exception as exc:
            self._status["checked_at"] = datetime.now(timezone.utc).isoformat()
            self._status["state"] = "idle" if prev_state == "idle" else "error"
            self._status["message"] = f"Sin conexión con GitHub Releases ({type(exc).__name__})."

        return self.get_status()

    async def start_background_download(self) -> dict[str, Any]:
        if self._status["state"] == "downloading":
            return self.get_status()
        if not self._status.get("asset_url"):
            await self.check_for_updates(force=True)
        asset_url = str(self._status.get("asset_url") or "")
        if not asset_url:
            self._status["state"] = "error"
            self._status["message"] = "No se encontró un paquete ZIP descargable en la última release."
            return self.get_status()

        self._status["state"] = "downloading"
        self._status["progress_pct"] = 0
        self._status["message"] = f"Descargando {self._status.get('asset_name') or 'actualización'}..."
        self._task = asyncio.create_task(self._download_worker(asset_url))
        return self.get_status()

    async def _download_worker(self, asset_url: str) -> None:
        self._update_dir.mkdir(parents=True, exist_ok=True)
        dest_zip = self._update_dir / "SignalCopilot-update.zip"
        tmp_zip = self._update_dir / "SignalCopilot-update.zip.part"
        headers = {
            "Accept": "application/octet-stream",
            "User-Agent": f"SignalCopilot/{settings.APP_VERSION}",
        }
        try:
            async with httpx.AsyncClient(timeout=120.0, follow_redirects=True) as client:
                async with client.stream("GET", asset_url, headers=headers) as resp:
                    resp.raise_for_status()
                    total = int(resp.headers.get("content-length") or 0)
                    downloaded = 0
                    with tmp_zip.open("wb") as f:
                        async for chunk in resp.aiter_bytes(chunk_size=65536):
                            if not chunk:
                                continue
                            f.write(chunk)
                            downloaded += len(chunk)
                            if total > 0:
                                pct = min(99, int((downloaded / total) * 100))
                                self._status["progress_pct"] = pct
                            else:
                                self._status["progress_pct"] = min(95, self._status["progress_pct"] + 2)

            # Validate zip integrity
            with zipfile.ZipFile(tmp_zip, "r") as zf:
                bad = zf.testzip()
                if bad is not None:
                    raise zipfile.BadZipFile(f"Archivo corrupto en ZIP: {bad}")

            if dest_zip.exists():
                dest_zip.unlink()
            tmp_zip.rename(dest_zip)

            self._status.update(
                {
                    "state": "ready",
                    "progress_pct": 100,
                    "downloaded_zip_path": str(dest_zip),
                    "message": f"Actualización v{self._status['latest_version']} lista para instalar.",
                }
            )
        except Exception as exc:
            tmp_zip.unlink(missing_ok=True)
            self._status.update(
                {
                    "state": "error",
                    "progress_pct": 0,
                    "message": f"Error descargando actualización: {exc}",
                }
            )

    async def apply_downloaded_update(self) -> dict[str, Any]:
        zip_path_str = str(self._status.get("downloaded_zip_path") or "")
        zip_path = Path(zip_path_str) if zip_path_str else None
        if not zip_path or not zip_path.exists():
            raise FileNotFoundError("No hay ningún paquete de actualización descargado.")

        with zipfile.ZipFile(zip_path, "r") as zf:
            if zf.testzip() is not None:
                raise zipfile.BadZipFile("El paquete descargado está dañado.")

        root_dir = BASE_DIR.parent.resolve()
        req_hash = _file_sha256(root_dir / "backend" / "requirements.txt")
        pid = os.getpid()
        self._update_dir.mkdir(parents=True, exist_ok=True)
        script_path = self._update_dir / "apply_update.ps1"

        ps_script = f"""$ErrorActionPreference = "Continue"
$TargetPid = {pid}
$ZipPath = '{str(zip_path).replace("'", "''")}'
$ExtractDir = '{str(self._update_dir / "extracted").replace("'", "''")}'
$RootDir = '{str(root_dir).replace("'", "''")}'
$OldReqHash = '{req_hash}'

# Wait for running backend process to exit
for ($i = 0; $i -lt 40; $i++) {{
    if (-not (Get-Process -Id $TargetPid -ErrorAction SilentlyContinue)) {{ break }}
    Start-Sleep -Milliseconds 250
}}

if (Test-Path $ExtractDir) {{ Remove-Item -Recurse -Force $ExtractDir }}
Expand-Archive -Path $ZipPath -DestinationPath $ExtractDir -Force

# Handle GitHub zipball root folder if present
$SourceDir = $ExtractDir
if (-not (Test-Path (Join-Path $SourceDir "backend\\app"))) {{
    $Sub = Get-ChildItem -Path $ExtractDir -Directory | Select-Object -First 1
    if ($Sub -and (Test-Path (Join-Path $Sub.FullName "backend\\app"))) {{
        $SourceDir = $Sub.FullName
    }}
}}

# Copy updated app files WITHOUT touching backend\\data or backend\\.venv
$CopyTargets = @(
    @("backend\\app", "backend\\app"),
    @("backend\\samples", "backend\\samples"),
    @("frontend\\dist", "frontend\\dist"),
    @("scripts", "scripts")
)
foreach ($pair in $CopyTargets) {{
    $src = Join-Path $SourceDir $pair[0]
    $dst = Join-Path $RootDir $pair[1]
    if (Test-Path $src) {{
        New-Item -ItemType Directory -Force -Path $dst | Out-Null
        Copy-Item -Path (Join-Path $src "*") -Destination $dst -Recurse -Force
    }}
}}

foreach ($f in @("backend\\requirements.txt", "backend\\pyproject.toml", "SignalCopilot.exe", "README.md")) {{
    $src = Join-Path $SourceDir $f
    $dst = Join-Path $RootDir $f
    if (Test-Path $src) {{
        Copy-Item -Path $src -Destination $dst -Force
    }}
}}

# Update Python deps if requirements.txt changed
$NewReqFile = Join-Path $RootDir "backend\\requirements.txt"
$VenvPython = Join-Path $RootDir "backend\\.venv\\Scripts\\python.exe"
if ((Test-Path $NewReqFile) -and (Test-Path $VenvPython)) {{
    $NewHash = (Get-FileHash -Algorithm SHA256 -Path $NewReqFile).Hash.ToLower()
    if ($NewHash -ne $OldReqHash) {{
        & $VenvPython -m pip install -r $NewReqFile | Out-Null
    }}
}}

# Relaunch SignalCopilot
$ExePath = Join-Path $RootDir "SignalCopilot.exe"
if (Test-Path $ExePath) {{
    Start-Process -FilePath $ExePath -ArgumentList "--no-browser" -WorkingDirectory $RootDir
}} else {{
    $PsScript = Join-Path $RootDir "scripts\\start-signalcopilot.ps1"
    Start-Process -FilePath "powershell.exe" -ArgumentList "-NoProfile","-ExecutionPolicy","Bypass","-File",$PsScript -WorkingDirectory $RootDir
}}
"""
        script_path.write_text(ps_script, encoding="utf-8")

        self._status["state"] = "applying"
        self._status["message"] = "Aplicando actualización y reiniciando SignalCopilot..."

        creation_flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
            subprocess, "CREATE_NEW_PROCESS_GROUP", 0
        )
        subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script_path)],
            creationflags=creation_flags,
            close_fds=True,
        )

        # Schedule graceful process shutdown right after HTTP response is flushed
        async def _exit_soon() -> None:
            await asyncio.sleep(0.8)
            os._exit(0)

        asyncio.create_task(_exit_soon())
        return self.get_status()


update_manager = UpdateManager()
