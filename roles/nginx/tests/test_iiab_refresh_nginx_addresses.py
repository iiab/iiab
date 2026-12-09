"""Fixture-driven tests for the NGINX local-address refresh script.

The script reads the live IPv4 addresses with 'ip' and regenerates the file
that /etc/nginx/server.conf includes when the captive portal is enabled.
These tests point it at a temporary output file and stub 'ip', 'nginx' and
'systemctl' through PATH, so no live addresses or services are touched.

Run with: python3 -m pytest roles/nginx/tests/test_iiab_refresh_nginx_addresses.py
"""

import os
import shutil
import stat
import subprocess
from pathlib import Path

import jinja2
import pytest

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "templates"
    / "iiab-refresh-nginx-addresses.j2"
)
BASH = shutil.which("bash")

REQUIRED_COMMANDS = (
    "awk",
    "basename",
    "cat",
    "chmod",
    "cmp",
    "mktemp",
    "mv",
    "rm",
    "sed",
    "sort",
    "tr",
)

ADDRESSES = """\
2: eth0    inet 192.0.2.11/24 brd 192.0.2.255 scope global eth0
3: wlan0   inet 192.0.2.10/24 brd 192.0.2.255 scope global wlan0
4: br0     inet 10.10.10.10/24 brd 10.10.10.255 scope global br0
"""


def _write_script(path, body):
    path.write_text(body)
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


@pytest.fixture()
def nginx_env(tmp_path):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    for command in REQUIRED_COMMANDS:
        source = shutil.which(command)
        assert source, f"{command} is required to run the fixture"
        (bindir / command).symlink_to(source)

    ip_output = tmp_path / "ip-output"
    ip_output.write_text(ADDRESSES)
    _write_script(
        bindir / "ip",
        """#!/bin/bash
cat "$IP_OUTPUT"
""",
    )

    nginx_log = tmp_path / "nginx.log"
    _write_script(
        bindir / "nginx",
        """#!/bin/bash
echo "$*" >> "$NGINX_LOG"
if [ -n "${NGINX_TEST_FAIL:-}" ] && [ "$1" = "-t" ]; then
    exit 1
fi
exit 0
""",
    )

    systemctl_log = tmp_path / "systemctl.log"
    _write_script(
        bindir / "systemctl",
        """#!/bin/bash
echo "$*" >> "$SYSTEMCTL_LOG"
if [ "$1" = "is-active" ]; then
    [ "${NGINX_ACTIVE:-1}" = "1" ] || exit 3
fi
exit 0
""",
    )

    output = tmp_path / "iiab-local-addresses.conf"
    env_file = tmp_path / "iiab.env"
    env_file.write_text("LAN_IP=10.10.10.10\n")
    env = os.environ.copy()
    env.update(
        {
            "PATH": str(bindir),
            "IP_OUTPUT": str(ip_output),
            "IIAB_NGINX_LOCAL_ADDRESSES_FILE": str(output),
            "IIAB_ENV_FILE": str(env_file),
            "IIAB_NGINX_BIN": str(bindir / "nginx"),
            "IIAB_SYSTEMCTL_BIN": str(bindir / "systemctl"),
            "NGINX_LOG": str(nginx_log),
            "SYSTEMCTL_LOG": str(systemctl_log),
        }
    )
    return {
        "env": env,
        "env_file": env_file,
        "output": output,
        "nginx_log": nginx_log,
        "systemctl_log": systemctl_log,
        "ip_output": ip_output,
    }


def _run(nginx_env, *args, **env_overrides):
    env = nginx_env["env"] | env_overrides
    return subprocess.run(
        [BASH, str(SCRIPT), *args],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def _read(path):
    return path.read_text() if path.exists() else ""


def test_renders_as_ansible_jinja_template():
    """The nginx role installs this script with Ansible's template module."""
    jinja2.Template(SCRIPT.read_text()).render()


def test_writes_current_global_addresses(nginx_env):
    result = _run(nginx_env, "--no-reload")

    assert result.returncode == 0, result.stderr
    assert "server_name 10.10.10.10 192.0.2.10 192.0.2.11;" in _read(
        nginx_env["output"]
    )


def test_no_reload_flag_leaves_nginx_alone(nginx_env):
    result = _run(nginx_env, "--no-reload")

    assert result.returncode == 0, result.stderr
    assert _read(nginx_env["nginx_log"]) == ""
    assert _read(nginx_env["systemctl_log"]) == ""


def test_reload_checks_the_config_then_reloads_nginx(nginx_env):
    result = _run(nginx_env)

    assert result.returncode == 0, result.stderr
    assert _read(nginx_env["nginx_log"]) == "-t\n"
    assert _read(nginx_env["systemctl_log"]) == "is-active --quiet nginx\nreload nginx\n"


def test_inactive_nginx_is_not_reloaded(nginx_env):
    result = _run(nginx_env, NGINX_ACTIVE="0")

    assert result.returncode == 0, result.stderr
    assert _read(nginx_env["systemctl_log"]) == "is-active --quiet nginx\n"
    assert "nginx is not active" in result.stderr


def test_unchanged_addresses_do_not_reload_nginx(nginx_env):
    assert _run(nginx_env).returncode == 0
    nginx_env["nginx_log"].unlink()
    nginx_env["systemctl_log"].unlink()

    result = _run(nginx_env)

    assert result.returncode == 0, result.stderr
    assert _read(nginx_env["nginx_log"]) == ""
    assert _read(nginx_env["systemctl_log"]) == ""


def test_empty_addresses_write_no_server_name(nginx_env):
    nginx_env["ip_output"].write_text("")
    nginx_env["env_file"].write_text("LAN_IP=\n")

    result = _run(nginx_env, "--no-reload")

    assert result.returncode == 0, result.stderr
    assert "server_name" not in _read(nginx_env["output"])


def test_configured_lan_ip_survives_when_not_assigned(nginx_env):
    nginx_env["ip_output"].write_text("")

    result = _run(nginx_env, "--no-reload")

    assert result.returncode == 0, result.stderr
    assert "server_name 10.10.10.10;" in _read(nginx_env["output"])


def test_failed_config_check_does_not_reload_nginx(nginx_env):
    result = _run(nginx_env, NGINX_TEST_FAIL="1")

    assert result.returncode != 0
    assert _read(nginx_env["systemctl_log"]) == ""


def test_rejects_unknown_arguments(nginx_env):
    result = _run(nginx_env, "--reload")

    assert result.returncode == 2
    assert "Usage:" in result.stderr
