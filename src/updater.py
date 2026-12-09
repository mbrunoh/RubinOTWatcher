"""Atualizações automáticas do RubinOTWatcher (cliente).

Especificação completa: docs/ATUALIZACOES.md (§7 e §8).

Resumo do fluxo:
1. Na abertura, uma thread consulta a última GitHub Release (máx. 1×/dia) e
   baixa o manifesto ``latest.json`` (versão, URL do .exe, SHA-256, notas).
2. Se a versão remota é maior que a instalada — e não é a versão que o
   usuário mandou não avisar sobre — a UI mostra toast + selo e um diálogo
   de confirmação. Nada é baixado sem clique explícito.
3. Confirmando, o .exe novo é baixado para ``RubinOTWatcher.exe.new`` (ao
   lado do executável atual), o SHA-256 é conferido e um processo-helper
   destacado (``--update-helper``) troca os arquivos e religa o app,
   restaurando a versão antiga se algo falhar no meio do caminho.

Este módulo não conhece Tkinter: toda comunicação com a UI acontece via
``App.cmd`` em main.py. Rede e subprocessos são injetáveis nos testes.
"""
from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from urllib.parse import urlparse

import requests

REPO = "mbrunoh/RubinOTWatcher"
API_LATEST_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
MANIFEST_ASSET = "latest.json"
USER_AGENT = "RubinOTWatcher-Updater/1"
ALLOWED_DOWNLOAD_HOSTS = ("github.com", "objects.githubusercontent.com")
CHECK_INTERVAL_SEC = 24 * 60 * 60
NEW_SUFFIX = ".new"
OLD_SUFFIX = ".old"
FLAG_SUFFIX = ".update_pending"
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class UpdateError(Exception):
    """Erro tratado pelo fluxo de atualização (mensagem pronta para a UI)."""


class UpdateCancelled(UpdateError):
    """O usuário cancelou o download."""


@dataclass(frozen=True)
class Manifest:
    version: str
    url: str
    sha256: str
    notes: str = ""
    published_at: str = ""


# ----------------------------------------------------------------------------- versões
def parse_version(version: str) -> tuple[int, int, int] | None:
    """'v1.4.0' / '1.4' / '1.4.0-rc.1' -> (1, 4, 0). Inválido -> None."""
    if not isinstance(version, str):
        return None
    core = version.strip().lstrip("vV").split("-")[0].strip()
    parts = core.split(".")
    if not (1 <= len(parts) <= 3) or any(not p.isdigit() for p in parts):
        return None
    nums = [int(p) for p in parts] + [0] * (3 - len(parts))
    return tuple(nums)  # type: ignore[return-value]


def is_prerelease(version: str) -> bool:
    return "-" in (version or "")


def normalize_version(version: str) -> str:
    return (version or "").strip().lstrip("vV").lower()


def is_check_due(settings: dict, now: float | None = None,
                 interval: float = CHECK_INTERVAL_SEC) -> bool:
    now = time.time() if now is None else now
    try:
        last = float(settings.get("last_update_check") or 0)
    except (TypeError, ValueError):
        last = 0.0
    return (now - last) >= interval


def decide(manifest: Manifest, installed_version: str,
           settings: dict | None = None) -> str:
    """Retorna 'update', 'up_to_date', 'older', 'skipped' ou 'prerelease'.

    Nunca oferece downgrade. O canal padrão ignora pré-releases.
    """
    settings = settings or {}
    if is_prerelease(manifest.version) and not settings.get("update_allow_prerelease"):
        return "prerelease"
    skipped = normalize_version(str(settings.get("skipped_version") or ""))
    if skipped and skipped == normalize_version(manifest.version):
        return "skipped"
    remote = parse_version(manifest.version)
    installed = parse_version(installed_version)
    if remote is None or installed is None:
        return "older"
    if remote > installed:
        return "update"
    if remote == installed:
        return "up_to_date"
    return "older"


# ----------------------------------------------------------------------------- manifesto
def validate_manifest(data) -> Manifest:
    if not isinstance(data, dict):
        raise UpdateError("Manifesto de atualização inválido.")
    version = str(data.get("version") or "").strip()
    if parse_version(version) is None:
        raise UpdateError("Versão inválida no manifesto de atualização.")
    url = str(data.get("url") or "").strip()
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != "github.com":
        raise UpdateError("URL de atualização não confiável (esperado github.com via HTTPS).")
    sha256 = str(data.get("sha256") or "").strip().lower()
    if not _SHA256_RE.match(sha256):
        raise UpdateError("SHA-256 inválido no manifesto de atualização.")
    return Manifest(
        version=normalize_version(version),
        url=url,
        sha256=sha256,
        notes=str(data.get("notes") or "")[:4000],
        published_at=str(data.get("published_at") or ""),
    )


def _headers() -> dict:
    return {"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"}


def _get_json(get, url: str, timeout: float):
    resp = get(url, headers=_headers(), timeout=timeout)
    status = getattr(resp, "status_code", None)
    if status is not None and status >= 400:
        raise UpdateError(f"GitHub respondeu HTTP {status} ao buscar atualizações.")
    return resp.json()


def fetch_latest_manifest(get=requests.get, timeout: float = 8) -> Manifest:
    """Consulta /releases/latest, localiza o asset latest.json e o valida."""
    release = _get_json(get, API_LATEST_URL, timeout)
    if not isinstance(release, dict):
        raise UpdateError("Resposta inválida do GitHub ao buscar atualizações.")
    asset_url = None
    for asset in release.get("assets") or []:
        if isinstance(asset, dict) and asset.get("name") == MANIFEST_ASSET:
            asset_url = asset.get("browser_download_url")
            break
    if not asset_url:
        raise UpdateError("A release mais recente não tem o manifesto latest.json.")
    return validate_manifest(_get_json(get, asset_url, timeout))


# ----------------------------------------------------------------------------- download
def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _remove_quiet(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass


def download_exe(manifest: Manifest, dest_path: str, *, get=requests.get,
                 cancel_event: threading.Event | None = None,
                 progress=None, timeout: float = 30) -> str:
    """Baixa o .exe da release para dest_path e confere o SHA-256.

    Retorna o SHA-256 calculado. Em qualquer falha (rede, cancelamento,
    tamanho ou hash divergente) o arquivo parcial é apagado e UpdateError
    é levantado com a versão atual do app intacta.
    """
    resp = None
    try:
        resp = get(manifest.url, headers=_headers(), timeout=timeout, stream=True)
        status = getattr(resp, "status_code", None)
        if status is not None and status >= 400:
            raise UpdateError(f"Download da atualização falhou (HTTP {status}).")
        final_url = getattr(resp, "url", "") or manifest.url
        host = urlparse(final_url).hostname or ""
        if host not in ALLOWED_DOWNLOAD_HOSTS:
            raise UpdateError("O download foi redirecionado para um endereço não confiável.")
        headers = getattr(resp, "headers", {}) or {}
        try:
            total = int(headers.get("Content-Length") or 0) or None
        except (TypeError, ValueError):
            total = None
        h = hashlib.sha256()
        downloaded = 0
        with open(dest_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=128 * 1024):
                if cancel_event is not None and cancel_event.is_set():
                    raise UpdateCancelled("Download cancelado.")
                if not chunk:
                    continue
                f.write(chunk)
                h.update(chunk)
                downloaded += len(chunk)
                if total is not None and downloaded > total:
                    raise UpdateError("O download excedeu o tamanho esperado. Tente de novo.")
                if progress is not None:
                    progress(downloaded, total)
    except UpdateError:
        _remove_quiet(dest_path)
        raise
    except Exception as exc:
        _remove_quiet(dest_path)
        raise UpdateError(f"Não consegui baixar a atualização: {exc}") from exc
    finally:
        if resp is not None:
            try:
                resp.close()
            except Exception:
                pass
    actual = h.hexdigest()
    if total is not None and downloaded != total:
        _remove_quiet(dest_path)
        raise UpdateError("O download terminou incompleto. Tente de novo.")
    if actual != manifest.sha256:
        _remove_quiet(dest_path)
        raise UpdateError("A verificação do download falhou (arquivo corrompido). "
                          "A versão atual foi mantida; tente atualizar de novo.")
    return actual


# ----------------------------------------------------------------------------- troca do executável
def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def current_exe_path() -> str | None:
    """Caminho do .exe em execução (modo empacotado); None em modo dev."""
    return sys.executable if is_frozen() else None


def update_paths(exe_path: str) -> tuple[str, str, str]:
    return exe_path + NEW_SUFFIX, exe_path + OLD_SUFFIX, exe_path + FLAG_SUFFIX


def clean_update_residues(exe_path: str) -> list[str]:
    """Remove .new/.old/.update_pending órfãos de uma tentativa anterior."""
    removed = []
    for suffix in (NEW_SUFFIX, OLD_SUFFIX, FLAG_SUFFIX):
        path = exe_path + suffix
        if os.path.exists(path):
            try:
                os.remove(path)
                removed.append(path)
            except OSError:
                pass
    return removed


def _pid_running(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            code = ctypes.c_ulong(0)
            if kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return code.value == 259  # STILL_ACTIVE
            return True
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _default_wait_gone(pid: int, timeout: float, poll_interval: float,
                       pid_running) -> bool:
    deadline = time.monotonic() + timeout
    while pid_running(pid):
        if time.monotonic() >= deadline:
            return False
        time.sleep(poll_interval)
    return True


def _default_launch(exe_path: str, minimized: bool):
    args = [exe_path] + (["--minimized"] if minimized else [])
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
        subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    return subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, close_fds=True,
                            creationflags=flags)


def _launch_and_watch(exe_path: str, minimized: bool, launch, grace: float,
                      poll_interval: float, log) -> bool:
    """Lança o executável e observa a janela inicial de subida.

    Retorna False se o processo morreu quase de imediato (crash na subida).
    """
    proc = launch(exe_path, minimized)
    log(f"processo iniciado (pid={getattr(proc, 'pid', '?')})")
    if proc is None or not hasattr(proc, "poll") or grace <= 0:
        return True
    deadline = time.monotonic() + grace
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            log(f"processo encerrou durante a subida (código {proc.poll()})")
            return False
        time.sleep(poll_interval)
    return True


def run_update_helper(exe_path: str, new_path: str, pid: int, minimized: bool, *,
                      timeout: float = 60, startup_grace: float = 4.0,
                      poll_interval: float = 0.25, pid_running=None,
                      wait_gone=None, launch=None, rename=None, log_fn=None) -> int:
    """Troca o executável em execução pelo novo e religa o app.

    Executado pelo processo-helper destacado (``--update-helper``), sem rede
    e sem UI. Retorna 0 se um executável (novo ou o antigo restaurado) foi
    relançado; 1 se nada pôde ser garantido.
    """
    pid_running = pid_running or _pid_running
    launch = launch or _default_launch
    rename = rename or os.replace
    log = log_fn or (lambda _msg: None)
    old_path, flag_path = exe_path + OLD_SUFFIX, exe_path + FLAG_SUFFIX

    log(f"iniciando troca: exe={exe_path} novo={new_path} pid={pid} minimizado={minimized}")
    if not os.path.exists(new_path) or not os.path.exists(exe_path):
        log("abortando: executável atual ou arquivo novo não encontrado")
        return 1
    if wait_gone is None:
        wait_gone = lambda p, t: _default_wait_gone(p, t, poll_interval, pid_running)  # noqa: E731
    if not wait_gone(pid, timeout):
        log("abortando: o processo atual não encerrou a tempo")
        return 1

    try:
        rename(exe_path, old_path)
    except OSError as exc:
        log(f"falha ao guardar a versão atual em .old: {exc}")
        return 1

    try:
        rename(new_path, exe_path)
    except OSError as exc:
        log(f"falha ao instalar a versão nova: {exc}; restaurando a anterior")
        try:
            rename(old_path, exe_path)
            _launch_and_watch(exe_path, minimized, launch, startup_grace,
                              poll_interval, log)
            return 0
        except OSError as exc2:
            log(f"falha ao restaurar a versão anterior: {exc2}")
            return 1

    if not _launch_and_watch(exe_path, minimized, launch, startup_grace,
                             poll_interval, log):
        log("a versão nova não subiu; restaurando a anterior")
        try:
            os.remove(exe_path)
            rename(old_path, exe_path)
            _launch_and_watch(exe_path, minimized, launch, startup_grace,
                              poll_interval, log)
        except OSError as exc:
            log(f"falha ao restaurar a versão anterior: {exc}")
            return 1

    _remove_quiet(old_path)
    _remove_quiet(flag_path)
    log("atualização concluída")
    return 0


def parse_helper_args(args: list[str]) -> tuple[str, str, int, bool]:
    exe_path, new_path, pid, minimized = args[:4]
    return exe_path, new_path, int(pid), minimized in ("1", "true", "True")


def launch_update_helper(exe_path: str, new_path: str, pid: int, minimized: bool, *,
                         popen=subprocess.Popen):
    """Lança o helper destacado. O app atual só sai depois desta chamada."""
    rest = [exe_path, new_path, str(pid), "1" if minimized else "0"]
    if is_frozen():
        argv = [exe_path, "--update-helper", *rest]
    else:
        main_py = os.path.join(os.path.dirname(os.path.abspath(__file__)), "main.py")
        argv = [sys.executable, main_py, "--update-helper", *rest]
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
        subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    return popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                 stderr=subprocess.DEVNULL, close_fds=True, creationflags=flags)
