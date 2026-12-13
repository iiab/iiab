"""Fixture-driven tests for the IIAB network reconcile script.

The script reads /etc/iiab/iiab.env and then runs the firewall generator and
the NGINX address refresh. These tests point it at temporary env files and
executable stubs, so no live interfaces, firewall or services are touched.

Run with: python3 -m pytest roles/network/tests/test_iiab_net_reconcile.py
"""

import os
import shutil
import stat
import subprocess
from pathlib import Path

import jinja2
import pytest
import yaml

ROLE = Path(__file__).resolve().parents[1]
SCRIPT = ROLE / "templates" / "network" / "iiab-net-reconcile.j2"
SERVICE = ROLE / "templates" / "network" / "iiab-net-reconcile.service.j2"
DISPATCH = ROLE / "templates" / "network" / "iiab-net-reconcile-dispatch.j2"
ENABLE_SERVICES = ROLE / "tasks" / "enable_services.yml"
BASH = shutil.which("bash")


def _write_script(path, body):
    path.write_text(body)
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


@pytest.fixture()
def reconcile_env(tmp_path):
    bindir = tmp_path / "bin"
    bindir.mkdir()

    ip_log = tmp_path / "ip.log"
    _write_script(
        bindir / "ip",
        """#!/bin/bash
echo "$*" >> "$IP_LOG"
if [ -n "${IP_MISSING:-}" ] && [[ "$*" == *"$IP_MISSING"* ]]; then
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
""",
    )

    gen_log = tmp_path / "gen.log"
    _write_script(
        bindir / "iiab-gen-iptables",
        """#!/bin/bash
echo ran >> "$GEN_LOG"
exit "${GEN_STATUS:-0}"
""",
    )

    iptables_log = tmp_path / "iptables.log"
    _write_script(
        bindir / "iptables",
        """#!/bin/bash
echo "$*" >> "$IPTABLES_LOG"
[ "${IPTABLES_PRESENT:-0}" = "1" ] || exit 1
exit 0
""",
    )

    refresh_log = tmp_path / "refresh.log"
    _write_script(
        bindir / "iiab-refresh-nginx-addresses",
        """#!/bin/bash
echo ran >> "$REFRESH_LOG"
exit "${REFRESH_STATUS:-0}"
""",
    )

    env_file = tmp_path / "iiab.env"
    env_file.write_text(
        "IIAB_LAN_DEVICE=br0\n"
        "IIAB_WAN_DEVICE=eth0\n"
        "IIAB_GATEWAY_ENABLED=False\n"
    )

    install_flags = tmp_path / "install-flags"
    install_flags.mkdir()
    (install_flags / "iiab-network-complete").touch()
    local_vars_file = tmp_path / "local_vars.yml"
    local_vars_file.write_text("rpi_image: False\n")

    network_log = tmp_path / "network.log"
    _write_script(
        bindir / "iiab-network",
        """#!/bin/bash
echo ran >> "$NETWORK_LOG"
status=${NETWORK_STATUS:-0}
if [ "$status" -eq 0 ]; then
    touch "$NETWORK_COMPLETE"
fi
exit "$status"
""",
    )

    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{bindir}:{env['PATH']}",
            "IIAB_ENV_FILE": str(env_file),
            "IIAB_GEN_IPTABLES": str(bindir / "iiab-gen-iptables"),
            "IIAB_IPTABLES": str(bindir / "iptables"),
            "IIAB_REFRESH_NGINX_ADDRESSES": str(
                bindir / "iiab-refresh-nginx-addresses"
            ),
            "IP_LOG": str(ip_log),
            "SYSTEMCTL_LOG": str(systemctl_log),
            "IIAB_SYSTEMCTL": str(bindir / "systemctl"),
            "GEN_LOG": str(gen_log),
            "IPTABLES_LOG": str(iptables_log),
            "REFRESH_LOG": str(refresh_log),
            "IIAB_NETWORK_SCRIPT": str(bindir / "iiab-network"),
            "IIAB_LOCAL_VARS_FILE": str(local_vars_file),
            "IIAB_INSTALL_FLAGS_DIR": str(install_flags),
            "NETWORK_COMPLETE": str(install_flags / "iiab-network-complete"),
            "NETWORK_LOG": str(network_log),
        }
    )
    return {
        "env": env,
        "env_file": env_file,
        "install_flags": install_flags,
        "local_vars_file": local_vars_file,
        "ip_log": ip_log,
        "systemctl_log": systemctl_log,
        "gen_log": gen_log,
        "iptables_log": iptables_log,
        "refresh_log": refresh_log,
        "network_log": network_log,
        "tmp": tmp_path,
    }


def _run(reconcile_env, **env_overrides):
    env = reconcile_env["env"] | env_overrides
    return subprocess.run(
        [BASH, str(SCRIPT)],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def _read(path):
    return path.read_text() if path.exists() else ""


def test_scripts_render_as_ansible_jinja_templates():
    jinja2.Template(SCRIPT.read_text()).render()
    jinja2.Template(SERVICE.read_text()).render()
    jinja2.Template(DISPATCH.read_text()).render()


def test_reconcile_service_cannot_be_enabled_at_boot():
    sections = [line.strip() for line in SERVICE.read_text().splitlines()]
    assert "[Install]" not in sections

    tasks = yaml.safe_load(ENABLE_SERVICES.read_text())
    enabled_at_boot = [
        task["systemd"]
        for task in tasks
        if isinstance(task, dict)
        and isinstance(task.get("systemd"), dict)
        and "iiab-net-reconcile" in task["systemd"].get("name", "")
        and task["systemd"].get("enabled") is True
    ]

    assert not enabled_at_boot


def test_reconcile_service_is_ordered_after_the_network_managers():
    after = next(
        line
        for line in SERVICE.read_text().splitlines()
        if line.startswith("After=")
    )

    for unit in (
        "NetworkManager.service",
        "systemd-networkd.service",
        "dhcpcd.service",
        "netfilter-persistent.service",
    ):
        assert unit in after


def test_runs_the_firewall_and_nginx_generators(reconcile_env):
    result = _run(reconcile_env)

    assert result.returncode == 0, result.stderr
    assert _read(reconcile_env["gen_log"]) == "ran\n"
    assert _read(reconcile_env["refresh_log"]) == "ran\n"


def test_present_firewall_is_not_regenerated(reconcile_env):
    result = _run(reconcile_env, IPTABLES_PRESENT="1")

    assert result.returncode == 0, result.stderr
    assert _read(reconcile_env["gen_log"]) == ""
    assert _read(reconcile_env["refresh_log"]) == "ran\n"


def test_firewall_generator_failure_is_reported(reconcile_env):
    result = _run(reconcile_env, GEN_STATUS="1")

    assert result.returncode != 0
    assert "iiab-gen-iptables failed" in result.stderr


def test_missing_recorded_lan_device_skips_firewall_but_refreshes_nginx(reconcile_env):
    result = _run(reconcile_env, IP_MISSING="br0")

    assert result.returncode != 0
    assert "LAN device 'br0' is not present" in result.stderr
    assert "iiab-network" in result.stderr
    assert "skipping the firewall" in result.stderr
    assert _read(reconcile_env["gen_log"]) == ""
    assert _read(reconcile_env["refresh_log"]) == "ran\n"


def test_none_devices_are_not_probed(reconcile_env):
    reconcile_env["env_file"].write_text(
        "IIAB_LAN_DEVICE=none\n"
        "IIAB_WAN_DEVICE=none\n"
        "IIAB_GATEWAY_ENABLED=False\n"
    )

    result = _run(reconcile_env)

    assert result.returncode == 0, result.stderr
    assert "none" not in _read(reconcile_env["ip_log"])
    assert _read(reconcile_env["gen_log"]) == "ran\n"


def test_missing_generators_are_skipped(reconcile_env):
    result = _run(
        reconcile_env,
        IIAB_GEN_IPTABLES=str(reconcile_env["tmp"] / "no-gen"),
        IIAB_REFRESH_NGINX_ADDRESSES=str(reconcile_env["tmp"] / "no-refresh"),
    )

    assert result.returncode == 0, result.stderr
    assert "skipping the firewall" in result.stderr
    assert "skipping the NGINX address aliases" in result.stderr


def test_nginx_refresh_failure_is_reported(reconcile_env):
    result = _run(reconcile_env, REFRESH_STATUS="1")

    assert result.returncode != 0
    assert "iiab-refresh-nginx-addresses failed" in result.stderr
    assert _read(reconcile_env["gen_log"]) == "ran\n"


def test_missing_env_file_points_at_iiab_network(reconcile_env):
    result = _run(reconcile_env, IIAB_ENV_FILE=str(reconcile_env["tmp"] / "gone"))

    assert result.returncode != 0
    assert "run './iiab-network'" in result.stderr


def _run_dispatch(reconcile_env, iface, action, **env_overrides):
    dispatch = reconcile_env["tmp"] / "dispatch.sh"
    dispatch.write_text(DISPATCH.read_text())
    dispatch.chmod(dispatch.stat().st_mode | stat.S_IXUSR)
    env = reconcile_env["env"] | env_overrides
    return subprocess.run(
        [str(dispatch), iface, action],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_dispatch_reconciles_when_recorded_device_is_missing(reconcile_env):
    reconcile_env["env_file"].write_text(
        "IIAB_LAN_DEVICE=br0\n"
        "IIAB_WAN_DEVICE=host0\n"
        "IIAB_GATEWAY_ENABLED=False\n"
    )

    result = _run_dispatch(
        reconcile_env,
        "eth0",
        "dhcp4-change",
        IP_MISSING="host0",
    )

    assert result.returncode == 0, result.stderr
    assert _read(reconcile_env["systemctl_log"]) == (
        "--no-block start iiab-net-reconcile.service\n"
    )


def test_dispatch_ignores_unrelated_event_when_recorded_devices_exist(reconcile_env):
    result = _run_dispatch(reconcile_env, "wlan0", "up")

    assert result.returncode == 0, result.stderr
    assert _read(reconcile_env["systemctl_log"]) == ""


def test_first_boot_repair_runs_network_and_clears_pending_marker(reconcile_env):
    complete = reconcile_env["install_flags"] / "iiab-network-complete"
    pending = reconcile_env["install_flags"] / "iiab-network-pending"
    complete.unlink()
    pending.touch()

    result = _run(reconcile_env)

    assert result.returncode == 0, result.stderr
    assert _read(reconcile_env["network_log"]) == "ran\n"
    assert complete.exists()
    assert not pending.exists()


def test_first_boot_repair_waits_until_image_build_is_over(reconcile_env):
    complete = reconcile_env["install_flags"] / "iiab-network-complete"
    pending = reconcile_env["install_flags"] / "iiab-network-pending"
    complete.unlink()
    pending.touch()
    reconcile_env["local_vars_file"].write_text("rpi_image: True\n")

    result = _run(reconcile_env)

    assert result.returncode == 0, result.stderr
    assert _read(reconcile_env["network_log"]) == ""
    assert pending.exists()
    assert not complete.exists()


def test_failed_first_boot_repair_leaves_pending_marker(reconcile_env):
    complete = reconcile_env["install_flags"] / "iiab-network-complete"
    pending = reconcile_env["install_flags"] / "iiab-network-pending"
    complete.unlink()
    pending.touch()

    result = _run(reconcile_env, NETWORK_STATUS="1")

    assert result.returncode != 0
    assert "leaving the pending marker" in result.stderr
    assert _read(reconcile_env["network_log"]) == "ran\n"
    assert pending.exists()
    assert not complete.exists()
