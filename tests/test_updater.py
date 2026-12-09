"""Testes do sistema de atualização (src/updater.py).

Nenhum teste chama a rede: GET é sempre um fake injetado.
"""
import hashlib
import os
import sys
import threading

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import updater  # noqa: E402

SHA = "a" * 64
GOOD_URL = "https://github.com/mbrunoh/RubinOTWatcher/releases/download/v1.4.0/RubinOTWatcher.exe"


def manifest_data(**over):
    data = {"version": "1.4.0", "url": GOOD_URL, "sha256": SHA,
            "notes": "Notas", "published_at": "2026-12-10T00:00:00Z"}
    data.update(over)
    return data


def manifest(version="1.4.0", **kw):
    return updater.Manifest(version=version, url=GOOD_URL, sha256=SHA, **kw)


# --------------------------------------------------------------- versões
@pytest.mark.parametrize("raw,expected", [
    ("1.4.0", (1, 4, 0)), ("v1.4.0", (1, 4, 0)), ("V2", (2, 0, 0)),
    ("1.4", (1, 4, 0)), ("1.4.0-rc.1", (1, 4, 0)), (" 1.10.0 ", (1, 10, 0)),
])
def test_parse_version_valid(raw, expected):
    assert updater.parse_version(raw) == expected


@pytest.mark.parametrize("raw", ["", "x", "1.x.0", "1.2.3.4", "-1.0.0", None, 140])
def test_parse_version_invalid(raw):
    assert updater.parse_version(raw) is None


def test_version_order_is_numeric_not_lexicographic():
    assert updater.parse_version("1.10.0") > updater.parse_version("1.9.0")


# --------------------------------------------------------------- decisão
def test_decide_matrix():
    assert updater.decide(manifest("1.4.0"), "1.3.0", {}) == "update"
    assert updater.decide(manifest("1.3.0"), "1.3.0", {}) == "up_to_date"
    assert updater.decide(manifest("1.2.0"), "1.3.0", {}) == "older"
    assert updater.decide(manifest("garbage"), "1.3.0", {}) == "older"


def test_decide_skipped_version_normalized():
    settings = {"skipped_version": "v1.4.0"}
    assert updater.decide(manifest("1.4.0"), "1.3.0", settings) == "skipped"


def test_decide_prerelease_channel():
    remote = manifest("1.4.0-rc.1")
    assert updater.decide(remote, "1.3.0", {}) == "prerelease"
    assert updater.decide(remote, "1.3.0",
                          {"update_allow_prerelease": True}) == "update"


def test_is_check_due_throttle():
    now = 1_000_000.0
    assert updater.is_check_due({}, now=now)
    assert not updater.is_check_due({"last_update_check": now - 3600}, now=now)
    assert updater.is_check_due({"last_update_check": "lixo"}, now=now)
    assert updater.is_check_due(
        {"last_update_check": now - updater.CHECK_INTERVAL_SEC - 1}, now=now)


# --------------------------------------------------------------- manifesto
def test_validate_manifest_ok():
    m = updater.validate_manifest(manifest_data(version="v1.4.0", sha256=SHA.upper()))
    assert m.version == "1.4.0"
    assert m.sha256 == SHA
    assert m.url == GOOD_URL


@pytest.mark.parametrize("over", [
    {"version": ""}, {"version": "abc"},
    {"url": "http://github.com/x.exe"},
    {"url": "https://github.com.evil.example/x.exe"},
    {"url": "https://objects.githubusercontent.com/x"},  # download ok, manifesto não
    {"sha256": " curta "}, {"sha256": ""}, {"sha256": "z" * 64},
    {"url": ""},
])
def test_validate_manifest_rejects(over):
    with pytest.raises(updater.UpdateError):
        updater.validate_manifest(manifest_data(**over))


def test_validate_manifest_not_a_dict():
    with pytest.raises(updater.UpdateError):
        updater.validate_manifest(["não", "é", "dict"])


class FakeResp:
    def __init__(self, payload=None, status=200, url="", chunks=(), headers=None):
        self._payload = payload
        self.status_code = status
        self.url = url
        self._chunks = list(chunks)
        self.headers = headers or {}
        self.closed = False

    def json(self):
        return self._payload

    def iter_content(self, chunk_size=1):
        yield from self._chunks

    def close(self):
        self.closed = True


def test_fetch_latest_manifest_via_assets():
    calls = []

    def fake_get(url, **kw):
        calls.append(url)
        if url == updater.API_LATEST_URL:
            return FakeResp({"assets": [
                {"name": "RubinOTWatcher.exe", "browser_download_url": GOOD_URL},
                {"name": "latest.json",
                 "browser_download_url": "https://github.com/m/r/latest.json"},
            ]})
        return FakeResp(manifest_data())

    m = updater.fetch_latest_manifest(get=fake_get)
    assert m.version == "1.4.0"
    assert calls[0] == updater.API_LATEST_URL


def test_fetch_latest_manifest_without_asset_fails():
    def fake_get(url, **kw):
        return FakeResp({"assets": []})

    with pytest.raises(updater.UpdateError):
        updater.fetch_latest_manifest(get=fake_get)


def test_fetch_latest_manifest_http_error():
    def fake_get(url, **kw):
        return FakeResp({}, status=503)

    with pytest.raises(updater.UpdateError):
        updater.fetch_latest_manifest(get=fake_get)


# --------------------------------------------------------------- download
def _manifest_for(payload: bytes):
    return updater.Manifest(version="1.4.0", url=GOOD_URL,
                            sha256=hashlib.sha256(payload).hexdigest())


def test_download_ok_writes_file_and_hashes(tmp_path):
    payload = b"fake-exe" * 100
    dest = str(tmp_path / "RubinOTWatcher.exe.new")
    seen = []

    def fake_get(url, **kw):
        return FakeResp(url="https://objects.githubusercontent.com/x",
                        chunks=[payload[:100], payload[100:]],
                        headers={"Content-Length": str(len(payload))})

    sha = updater.download_exe(_manifest_for(payload), dest, get=fake_get,
                               progress=lambda d, t: seen.append((d, t)))
    assert sha == hashlib.sha256(payload).hexdigest()
    assert (tmp_path / "RubinOTWatcher.exe.new").read_bytes() == payload
    assert seen[-1] == (len(payload), len(payload))


def test_download_hash_mismatch_deletes_and_aborts(tmp_path):
    dest = str(tmp_path / "x.new")
    bad = updater.Manifest(version="1.4.0", url=GOOD_URL, sha256="b" * 64)

    def fake_get(url, **kw):
        return FakeResp(chunks=[b"conteudo"], headers={"Content-Length": "8"})

    with pytest.raises(updater.UpdateError):
        updater.download_exe(bad, dest, get=fake_get)
    assert not os.path.exists(dest)


def test_download_cancel_deletes_partial(tmp_path):
    dest = str(tmp_path / "x.new")
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(updater.UpdateCancelled):
        updater.download_exe(manifest(), dest,
                             get=lambda url, **kw: FakeResp(chunks=[b"x"]),
                             cancel_event=cancel)
    assert not os.path.exists(dest)


def test_download_rejects_untrusted_redirect_host(tmp_path):
    dest = str(tmp_path / "x.new")
    with pytest.raises(updater.UpdateError):
        updater.download_exe(
            _manifest_for(b"x"), dest,
            get=lambda url, **kw: FakeResp(
                url="https://evil.example/RubinOTWatcher.exe", chunks=[b"x"]))
    assert not os.path.exists(dest)


def test_download_incomplete_body_aborts(tmp_path):
    dest = str(tmp_path / "x.new")
    with pytest.raises(updater.UpdateError):
        updater.download_exe(
            _manifest_for(b"abc"), dest,
            get=lambda url, **kw: FakeResp(chunks=[b"abc"],
                                           headers={"Content-Length": "99"}))
    assert not os.path.exists(dest)


# --------------------------------------------------------------- troca do executável
class FakeProc:
    def __init__(self, pid=4242, exit_after_polls=None):
        self.pid = pid
        self._n = 0
        self._exit_after = exit_after_polls

    def poll(self):
        self._n += 1
        if self._exit_after is not None and self._n > self._exit_after:
            return 0
        return None


def _setup_exe(tmp_path):
    exe = tmp_path / "RubinOTWatcher.exe"
    exe.write_bytes(b"OLD")
    new = tmp_path / "RubinOTWatcher.exe.new"
    new.write_bytes(b"NEW")
    return str(exe), str(new)


def test_helper_swap_success(tmp_path):
    exe, new = _setup_exe(tmp_path)
    launched = []

    def launch(path, minimized):
        launched.append((path, minimized))
        return FakeProc()

    code = updater.run_update_helper(
        exe, new, pid=111, minimized=True, startup_grace=0, poll_interval=0,
        pid_running=lambda p: False, launch=launch)
    assert code == 0
    assert open(exe, "rb").read() == b"NEW"
    assert launched == [(exe, True)]
    assert not os.path.exists(new)
    assert not os.path.exists(exe + ".old")


def test_helper_waits_for_pid_then_swaps(tmp_path):
    exe, new = _setup_exe(tmp_path)
    state = {"alive": True}
    polls = {"n": 0}

    def pid_running(pid):
        polls["n"] += 1
        if polls["n"] >= 3:
            state["alive"] = False
        return state["alive"]

    code = updater.run_update_helper(
        exe, new, pid=111, minimized=False, startup_grace=0, poll_interval=0,
        pid_running=pid_running, launch=lambda p, m: FakeProc())
    assert code == 0
    assert open(exe, "rb").read() == b"NEW"


def test_helper_aborts_if_pid_never_exits(tmp_path):
    exe, new = _setup_exe(tmp_path)
    code = updater.run_update_helper(
        exe, new, pid=111, minimized=False, timeout=0.05, startup_grace=0,
        poll_interval=0.01, pid_running=lambda p: True,
        launch=lambda p, m: FakeProc())
    assert code == 1
    assert open(exe, "rb").read() == b"OLD"
    assert os.path.exists(new)


def test_helper_rolls_back_when_new_crash_on_start(tmp_path):
    exe, new = _setup_exe(tmp_path)
    launches = {"n": 0}

    def launch(path, minimized):
        launches["n"] += 1
        if launches["n"] == 1:
            return FakeProc(exit_after_polls=0)  # morre na subida
        return FakeProc()

    code = updater.run_update_helper(
        exe, new, pid=111, minimized=False, startup_grace=1, poll_interval=0.01,
        pid_running=lambda p: False, launch=launch)
    assert code == 0
    assert open(exe, "rb").read() == b"OLD"
    assert launches["n"] == 2
    assert not os.path.exists(exe + ".old")


def test_helper_missing_new_file_aborts(tmp_path):
    exe, _new = _setup_exe(tmp_path)
    code = updater.run_update_helper(
        exe, str(tmp_path / "nao-existe.new"), pid=111, minimized=False,
        startup_grace=0, poll_interval=0, pid_running=lambda p: False,
        launch=lambda p, m: FakeProc())
    assert code == 1
    assert open(exe, "rb").read() == b"OLD"


def test_clean_residues(tmp_path):
    exe, new = _setup_exe(tmp_path)
    with open(exe + ".old", "wb") as fh:
        fh.write(b"OLD2")
    with open(exe + updater.FLAG_SUFFIX, "w") as fh:
        fh.write("1.3.0->x")
    removed = updater.clean_update_residues(exe)
    assert removed
    assert not os.path.exists(new)
    assert not os.path.exists(exe + ".old")
    assert os.path.exists(exe)


def test_parse_helper_args():
    assert updater.parse_helper_args(["C:/a.exe", "C:/a.exe.new", "42", "1"]) == \
        ("C:/a.exe", "C:/a.exe.new", 42, True)
    assert updater.parse_helper_args(["C:/a.exe", "C:/a.exe.new", "42", "0"]) == \
        ("C:/a.exe", "C:/a.exe.new", 42, False)
