"""Request-level tests for the rendered captive portal WSGI application.

Run with: python3 -m pytest roles/captiveportal/tests/test_capture_wsgi.py
"""

import importlib.util
import sys
import time
import types
from pathlib import Path

import jinja2
import pytest

TEMPLATE = Path(__file__).resolve().parents[1] / "templates" / "capture_wsgi.py.j2"

LINUX_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)
ANDROID_UA = (
    "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
)

MAC_A = "aa:bb:cc:dd:ee:01"
MAC_B = "aa:bb:cc:dd:ee:02"


def _completed_state(mac):
    return {
        "mac": mac,
        "portal_completed": True,
        "splash_until": 0,
        "allow_until": 0,
        "os": "Android",
        "os_version": "13",
        "last_seen": time.monotonic(),
    }


def _render_portal(tmp_path):
    rendered = jinja2.Template(TEMPLATE.read_text()).render(
        iiab_hostname="box",
        lan_ip="10.10.10.10",
        captiveportal_splash_page="/home",
        captiveportal_alt_hostnames="box.local",
        captiveportal_log_probes=False,
    )
    module_path = tmp_path / "capture_wsgi.py"
    module_path.write_text(rendered)
    return module_path


@pytest.fixture(scope="module")
def portal(tmp_path_factory):
    iiab = types.ModuleType("iiab")
    iiab_lib = types.ModuleType("iiab.iiab_lib")
    iiab_lib.get_iiab_env = lambda key: {
        "WWWROOT": "/var/www",
        "FQDN": "box.lan",
    }[key]
    iiab.iiab_lib = iiab_lib

    saved_argv = sys.argv
    saved_modules = {name: sys.modules.get(name) for name in ("iiab", "iiab.iiab_lib")}
    sys.argv = ["capture_wsgi"]
    sys.modules["iiab"] = iiab
    sys.modules["iiab.iiab_lib"] = iiab_lib
    try:
        module_path = _render_portal(tmp_path_factory.mktemp("portal"))
        spec = importlib.util.spec_from_file_location("capture_wsgi_under_test", module_path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
    finally:
        sys.argv = saved_argv
        for name, previous in saved_modules.items():
            if previous is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = previous
    return module


@pytest.fixture()
def clean_portal(portal):
    portal.client_states.clear()
    portal.mac_cache.clear()
    return portal


def _probe(
    portal,
    monkeypatch,
    *,
    ip,
    mac,
    user_agent,
    host="fedoraproject.org",
    path="/static/hotspot.txt",
):
    """Send a connectivity probe and return (status, headers, body)."""
    monkeypatch.setattr(portal, "get_mac", lambda _ip: mac)
    environ = {
        "REMOTE_ADDR": ip,
        "HTTP_HOST": host,
        "PATH_INFO": path,
        "QUERY_STRING": "",
        "HTTP_USER_AGENT": user_agent,
        "SERVER_NAME": host,
    }
    captured = {}

    def start_response(status, headers, exc_info=None):
        captured["status"] = status
        captured["headers"] = headers

    body = b"".join(portal.application(environ, start_response))
    return captured["status"], dict(captured["headers"]), body


def test_changed_mac_resets_completion_for_unrecognized_user_agent(
    clean_portal, monkeypatch
):
    ip = "10.0.0.5"
    clean_portal.client_states[ip] = _completed_state(MAC_A)

    status, headers, _ = _probe(
        clean_portal, monkeypatch, ip=ip, mac=MAC_B, user_agent=LINUX_UA
    )

    assert status == "302 Moved Temporarily"
    assert headers["Location"] == "http://10.10.10.10/captive_splash"


def test_same_mac_keeps_completion_for_unrecognized_user_agent(
    clean_portal, monkeypatch
):
    ip = "10.0.0.6"
    clean_portal.client_states[ip] = _completed_state(MAC_A)

    status, _, body = _probe(
        clean_portal, monkeypatch, ip=ip, mac=MAC_A, user_agent=LINUX_UA
    )

    assert status == "200 OK"
    assert body == b"OK"


def test_unknown_mac_keeps_completion(clean_portal, monkeypatch):
    ip = "10.0.0.7"
    clean_portal.client_states[ip] = _completed_state(MAC_A)

    status, _, body = _probe(
        clean_portal, monkeypatch, ip=ip, mac="", user_agent=LINUX_UA
    )

    assert status == "200 OK"
    assert body == b"OK"


def test_changed_mac_resets_completion_for_android_user_agent(
    clean_portal, monkeypatch
):
    ip = "10.0.0.8"
    clean_portal.client_states[ip] = _completed_state(MAC_A)

    status, headers, _ = _probe(
        clean_portal,
        monkeypatch,
        ip=ip,
        mac=MAC_B,
        user_agent=ANDROID_UA,
        host="clients3.google.com",
        path="/generate_204",
    )

    assert status == "302 Moved Temporarily"
    assert headers["Location"] == "http://10.10.10.10/captive_splash"


def test_pruning_tolerates_client_state_changes_during_scan(clean_portal):
    class MutatingState(dict):
        def __getitem__(self, key):
            if key == "last_seen":
                clean_portal.client_states["new-client"] = _completed_state(MAC_A)
            return super().__getitem__(key)

    clean_portal.client_states["stale-client"] = MutatingState(last_seen=0)

    clean_portal.prune_client_states()

    assert "stale-client" not in clean_portal.client_states
    assert "new-client" in clean_portal.client_states
