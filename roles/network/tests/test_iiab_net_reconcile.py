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
for missing in ${IP_MISSING:-}; do
    if [[ "$*" == *"$missing"* ]]; then
        exit 1
    fi
done
if [ "$1" = "route" ] && [ "$2" = "show" ] && [ "$3" = "default" ]; then
    [ -n "${IP_ROUTE_IFACE:-}" ] &&
        echo "default via 192.0.2.1 dev $IP_ROUTE_IFACE"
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

    sys_class_net = tmp_path / "sys-class-net"
    sys_class_net.mkdir()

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
            "IIAB_INSTALL_FLAGS_DIR": str(install_flags),
            "IIAB_SYS_CLASS_NET": str(sys_class_net),
        }
    )
    return {
        "env": env,
        "env_file": env_file,
        "install_flags": install_flags,
        "sys_class_net": sys_class_net,
        "ip_log": ip_log,
        "systemctl_log": systemctl_log,
        "gen_log": gen_log,
        "iptables_log": iptables_log,
        "refresh_log": refresh_log,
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


def _env_devices(env_file):
    values = dict(
        line.split("=", 1)
        for line in env_file.read_text().splitlines()
        if "=" in line
    )
    return values["IIAB_LAN_DEVICE"], values["IIAB_WAN_DEVICE"]


def _set_image_devices(reconcile_env, lan, wan, pending):
    reconcile_env["env_file"].write_text(
        f"IIAB_LAN_DEVICE={lan}\n"
        f"IIAB_WAN_DEVICE={wan}\n"
        "IIAB_GATEWAY_ENABLED=False\n"
    )
    flags = reconcile_env["install_flags"]
    (flags / "iiab-network-complete").unlink(missing_ok=True)
    pending_file = flags / "iiab-network-pending"
    pending_file.unlink(missing_ok=True)
    if pending:
        pending_file.touch()


def _mark_bridge(reconcile_env, iface):
    (reconcile_env["sys_class_net"] / iface / "bridge").mkdir(parents=True)


@pytest.mark.parametrize(
    "iface, action, missing, route_iface, pending, bridges, initial, expected, starts",
    [
        # NetworkManager/dhcpcd report link-up before the lease adds a route.
        # Such an event proves nothing and must leave both roles alone.
        pytest.param(
            "eth0", "up", "host0", "", True, (), ("host0", "host0"),
            ("host0", "host0"), True, id="up-before-lease-does-not-claim-lan",
        ),
        pytest.param(
            "eth0", "up", "host0", "eth0", True, (), ("host0", "host0"),
            ("host0", "eth0"), True, id="up-with-route-claims-wan",
        ),
        pytest.param(
            "eth0", "dhcp4-change", "host0", "eth0", True, (), ("br0", "host0"),
            ("br0", "eth0"), True, id="lease-claims-wan-and-keeps-lan",
        ),
        # A bridge identifies the LAN even when it appears before the WAN.
        pytest.param(
            "br0", "up", "host0", "", True, ("br0",), ("host0", "host0"),
            ("br0", "host0"), True, id="bridge-first-claims-lan",
        ),
        # Without a route or a known WAN there is no evidence for the LAN.
        pytest.param(
            "eth1", "dhcp4-change", "host0", "", True, (), ("host0", "host0"),
            ("host0", "host0"), True, id="non-bridge-without-route-waits",
        ),
        pytest.param(
            "br0", "up", "host0", "", True, ("br0",), ("host0", "eth0"),
            ("br0", "eth0"), True, id="bridge-claims-lan-after-wan-known",
        ),
        pytest.param(
            "eth1", "dhcp4-change", "host0", "", True, (), ("host0", "eth0"),
            ("eth1", "eth0"), True, id="physical-lan-claims-after-wan-known",
        ),
        pytest.param(
            "eth1", "dhcp4-change", "host0", "", True, (), ("host0", "none"),
            ("eth1", "none"), True, id="appliance-lan-claims-without-wan",
        ),
        # No marker: a missing device still needs './iiab-network'.
        pytest.param(
            "eth0", "dhcp4-change", "host0", "eth0", False, (), ("host0", "host0"),
            ("host0", "host0"), True, id="no-repair-without-pending-marker",
        ),
        pytest.param(
            "eth0", "dhcp4-change", "host0", "eth0", True, (), ("br0", "eth0"),
            ("br0", "eth0"), True, id="recorded-wan-is-never-rewritten",
        ),
        pytest.param(
            "eth0", "down", "host0", "eth0", True, (), ("host0", "host0"),
            ("host0", "host0"), False, id="unaccepted-action-does-nothing",
        ),
        pytest.param(
            "wlan0", "up", "", "", True, (), ("br0", "eth0"),
            ("br0", "eth0"), False, id="unrelated-event-is-not-reconciled",
        ),
    ],
)
def test_dispatch_assigns_only_the_role_the_event_identifies(
    reconcile_env,
    iface,
    action,
    missing,
    route_iface,
    pending,
    bridges,
    initial,
    expected,
    starts,
):
    _set_image_devices(reconcile_env, *initial, pending=pending)
    for bridge in bridges:
        _mark_bridge(reconcile_env, bridge)

    result = _run_dispatch(
        reconcile_env,
        iface,
        action,
        IP_MISSING=missing,
        IP_ROUTE_IFACE=route_iface,
    )

    assert result.returncode == 0, result.stderr
    assert _env_devices(reconcile_env["env_file"]) == expected
    expected_start = (
        "--no-block start iiab-net-reconcile.service\n" if starts else ""
    )
    assert _read(reconcile_env["systemctl_log"]) == expected_start


def test_dispatch_repairs_both_roles_across_the_first_boot_event_sequence(
    reconcile_env,
):
    """Reproduce the NM/dhcpcd order that used to misassign the LAN."""
    _set_image_devices(reconcile_env, "host0", "host0", pending=True)
    _mark_bridge(reconcile_env, "br0")

    up = _run_dispatch(reconcile_env, "eth0", "up", IP_MISSING="host0")
    assert up.returncode == 0, up.stderr
    assert _env_devices(reconcile_env["env_file"]) == ("host0", "host0")

    lease = _run_dispatch(
        reconcile_env,
        "eth0",
        "dhcp4-change",
        IP_MISSING="host0",
        IP_ROUTE_IFACE="eth0",
    )
    assert lease.returncode == 0, lease.stderr
    assert _env_devices(reconcile_env["env_file"]) == ("host0", "eth0")

    bridge = _run_dispatch(reconcile_env, "br0", "up", IP_MISSING="host0")
    assert bridge.returncode == 0, bridge.stderr
    assert _env_devices(reconcile_env["env_file"]) == ("br0", "eth0")

    result = _run(reconcile_env)
    assert result.returncode == 0, result.stderr
    assert (reconcile_env["install_flags"] / "iiab-network-complete").exists()
    assert not (
        reconcile_env["install_flags"] / "iiab-network-pending"
    ).exists()


def test_dispatch_ignores_unrelated_event_when_recorded_devices_exist(reconcile_env):
    result = _run_dispatch(reconcile_env, "wlan0", "up")

    assert result.returncode == 0, result.stderr
    assert _read(reconcile_env["systemctl_log"]) == ""


def test_first_boot_repair_regenerates_firewall_and_clears_pending_marker(
    reconcile_env,
):
    complete = reconcile_env["install_flags"] / "iiab-network-complete"
    pending = reconcile_env["install_flags"] / "iiab-network-pending"
    complete.unlink()
    pending.touch()

    result = _run(reconcile_env, IPTABLES_PRESENT="1")

    assert result.returncode == 0, result.stderr
    assert _read(reconcile_env["gen_log"]) == "ran\n"
    assert complete.exists()
    assert not pending.exists()


def test_failed_first_boot_repair_leaves_pending_marker(reconcile_env):
    complete = reconcile_env["install_flags"] / "iiab-network-complete"
    pending = reconcile_env["install_flags"] / "iiab-network-pending"
    complete.unlink()
    pending.touch()

    result = _run(reconcile_env, GEN_STATUS="1")

    assert result.returncode != 0
    assert "leaving the pending marker" in result.stderr
    assert _read(reconcile_env["gen_log"]) == "ran\n"
    assert pending.exists()
    assert not complete.exists()
