"""Fixture-driven tests for the generated IIAB firewall script.

The script normally reads /etc and drives iptables directly.  These
tests point it at temporary files and logging iptables stubs through the
overrides the script exposes, so no live firewall state is touched.

Run with: python3 -m pytest roles/network/tests/test_iiab_gen_iptables.py
"""

import os
import re
import shutil
import stat
import subprocess
from pathlib import Path

import jinja2
import pytest

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "templates"
    / "gateway"
    / "iiab-gen-iptables"
)
BASH = shutil.which("bash")


def test_renders_as_ansible_jinja_template():
    """The roles install this script with Ansible's template module.

    Jinja2 treats '{#' as a comment opener, so shell expansions such as
    ${#array[@]} break the deployment here before the script ever runs.
    """
    jinja2.Template(SCRIPT.read_text()).render()

VARS = {
    "lan_ip": "10.10.10.10",
    "lan_netmask": "255.255.255.0",
    "ports_externally_visible": "3",
    "gw_block_https": "False",
    "sshd_port": "22",
    "gui_port": "80",
    "block_DNS": "False",
    "azuracast_port_range_prefix": "9",
    "azuracast_https_port": "9443",
    "azuracast_http_port": "9080",
    "calibre_port": "8080",
    "calibreweb_port": "8083",
    "cups_port": "631",
    "internetarchive_port": "8084",
    "jupyterhub_port": "8000",
    "kalite_server_port": "8008",
    "kiwix_port": "8081",
    "kolibri_http_port": "8082",
    "luanti_port": "30000",
    "mosquitto_port": "1883",
    "nodered_port": "1880",
    "pbx_enabled": "False",
    "pbx_http_port": "8088",
    "pbx_signaling_ports_chan_sip": "5060",
    "pbx_signaling_ports_chan_pjsip": "5061",
    "pbx_data_ports": "10000:20000",
    "samba_udp_ports": "137:138",
    "samba_tcp_mports": "139,445",
    "sugarizer_port": "8089",
    "transmission_http_port": "9091",
    "transmission_peer_port": "51413",
    "squid_enabled": "False",
    "captiveportal_enabled": "False",
    "captiveportal_log_probes": "False",
}

REQUIRED_COMMANDS = (
    "awk",
    "cat",
    "cmp",
    "cp",
    "grep",
    "head",
    "mktemp",
    "rm",
    "sed",
    "sort",
    "tail",
    "touch",
)


def _write_script(path, body):
    path.write_text(body)
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


@pytest.fixture()
def firewall_env(tmp_path):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    for command in REQUIRED_COMMANDS:
        source = shutil.which(command)
        assert source, f"{command} is required to run the fixture"
        (bindir / command).symlink_to(source)

    _write_script(
        bindir / "iptables",
        """#!/bin/bash
case " $* " in
    *" -C "*) exit 1 ;;
esac
exit 0
""",
    )
    _write_script(
        bindir / "iptables-restore",
        """#!/bin/bash
for arg in "$@"; do
    if [ -f "$arg" ]; then cat "$arg" >> "$IPTABLES_RESTORE_LOG"; fi
done
if [ -n "${IPTABLES_RESTORE_FAIL:-}" ]; then
    echo "iptables-restore: rejected ruleset" >&2
    exit 1
fi
exit 0
""",
    )

    default_vars = tmp_path / "default_vars.yml"
    default_vars.write_text("".join(f"{key}: {value}\n" for key, value in VARS.items()))
    local_vars = tmp_path / "local_vars.yml"
    local_vars.write_text("")
    iiab_env = tmp_path / "iiab.env"
    iiab_env.write_text(
        "IIAB_LAN_DEVICE=br0\n"
        "IIAB_WAN_DEVICE=eth0\n"
        "IIAB_GATEWAY_ENABLED=False\n"
    )

    restore_log = tmp_path / "iptables-restore.log"
    env = os.environ.copy()
    env.update(
        {
            "PATH": str(bindir),
            "IIAB_IPTABLES": str(bindir / "iptables"),
            "IIAB_IPTABLES_RESTORE": str(bindir / "iptables-restore"),
            "IIAB_ENV_FILE": str(iiab_env),
            "IIAB_DEFAULT_VARS": str(default_vars),
            "IIAB_LOCAL_VARS": str(local_vars),
            "IIAB_LEGACY_RULES_CLEARED": str(tmp_path / "legacy-cleared"),
            "CAPTIVEPORTAL_DNSMASQ": str(tmp_path / "captiveportal-dnsmasq"),
            "CAPTURE_DNSMASQ": str(tmp_path / "capture-dnsmasq"),
            "IPTABLES_RESTORE_LOG": str(restore_log),
        }
    )
    return {"env": env, "restore": restore_log, "tmp": tmp_path}


def _run(firewall_env, **env_overrides):
    env = firewall_env["env"] | env_overrides
    return subprocess.run(
        [BASH, str(SCRIPT)],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def _read(path):
    return path.read_text() if path.exists() else ""


@pytest.mark.parametrize("squid_enabled", ["False", "True"])
def test_no_rule_references_the_none_device_when_lan_is_none(
    firewall_env, squid_enabled
):
    _set_local_vars(firewall_env, squid_enabled=squid_enabled)

    result = _run(firewall_env, IIAB_ENV_FILE=_env_file(firewall_env, lan="none"))

    assert result.returncode == 0, result.stderr
    rules = _read(firewall_env["restore"]).splitlines()
    assert not any("-i none" in rule or "-o none" in rule for rule in rules)


@pytest.mark.parametrize(
    ("lan", "expect_forwarded"),
    [("br0", True), ("none", False)],
)
def test_lan_to_lan_forwarding_follows_the_lan_device(
    firewall_env, lan, expect_forwarded
):
    result = _run(firewall_env, IIAB_ENV_FILE=_env_file(firewall_env, lan=lan))

    assert result.returncode == 0, result.stderr
    applied = _read(firewall_env["restore"])
    lan_to_lan = [
        line
        for line in applied.splitlines()
        if line.startswith("-A IIAB-FORWARD ") and "-i br0 -o br0" in line
    ]
    assert bool(lan_to_lan) is expect_forwarded


@pytest.mark.parametrize(
    ("level", "expected", "forbidden"),
    [
        ("3", "--dport 8081", "--dport 445"),
        ("4", "--dport 445", None),
        ("5", None, None),
    ],
)
def test_ports_externally_visible_levels(firewall_env, level, expected, forbidden):
    _set_local_vars(firewall_env, ports_externally_visible=level)

    result = _run(firewall_env)

    assert result.returncode == 0, result.stderr
    applied = _read(firewall_env["restore"])
    if expected:
        assert expected in applied
    if forbidden:
        assert forbidden not in applied
    # Level 5 is "all but databases": only levels below it add the final drop.
    assert bool(_wan_drop(applied)) is (level != "5")
    input_rules = [
        line for line in applied.splitlines() if line.startswith("-A IIAB-INPUT ")
    ]
    if level != "5":
        # First match wins: nothing may follow the WAN drop.
        assert input_rules[-1] == _wan_drop(applied)[0]


@pytest.mark.parametrize(
    ("gateway", "block_dns", "expect_dns_divert"),
    [
        ("False", "False", True),
        ("True", "False", False),
        ("True", "True", True),
    ],
)
def test_client_dns_redirect_conditions(
    firewall_env, gateway, block_dns, expect_dns_divert
):
    _set_local_vars(firewall_env, block_DNS=block_dns)

    result = _run(firewall_env, IIAB_ENV_FILE=_env_file(firewall_env, gateway=gateway))

    assert result.returncode == 0, result.stderr
    applied = _read(firewall_env["restore"])
    assert ("--comment client-dns-tcp" in applied) is expect_dns_divert


def test_portal_redirect_is_inactive_when_gateway_provides_internet(firewall_env):
    _set_local_vars(firewall_env, captiveportal_enabled="True")

    result = _run(firewall_env, IIAB_ENV_FILE=_env_file(firewall_env, gateway="True"))

    assert result.returncode == 0, result.stderr
    assert "--comment portal-http" not in _read(firewall_env["restore"])


def test_portal_redirect_is_active_offline(firewall_env):
    _set_local_vars(firewall_env, captiveportal_enabled="True")

    result = _run(firewall_env)

    assert result.returncode == 0, result.stderr
    assert "--comment portal-http" in _read(firewall_env["restore"])


def test_ruleset_is_applied_in_one_restore(firewall_env):
    result = _run(firewall_env)

    assert result.returncode == 0, result.stderr
    applied = _read(firewall_env["restore"])
    assert applied.count("*filter") == 1
    assert applied.count("*nat") == 1
    assert ":IIAB-INPUT - [0:0]" in applied
    assert ":IIAB-FORWARD - [0:0]" in applied


def test_failed_restore_stops_before_persisting(firewall_env):
    bindir = Path(firewall_env["env"]["PATH"])
    marker = Path(firewall_env["tmp"]) / "persisted"
    _write_script(bindir / "netfilter-persistent", f"#!/bin/bash\ntouch {marker}\n")

    result = _run(firewall_env, IPTABLES_RESTORE_FAIL="1")

    assert result.returncode != 0
    assert "rejected ruleset" in result.stderr
    assert not marker.exists()


def test_persist_failure_does_not_roll_back_completed_firewall(firewall_env):
    bindir = Path(firewall_env["env"]["PATH"])
    _write_script(bindir / "netfilter-persistent", "#!/bin/bash\nexit 1\n")

    result = _run(firewall_env)

    assert result.returncode != 0
    assert _read(firewall_env["restore"]).count("*filter") == 1


def _env_file(firewall_env, lan="br0", wan="eth0", gateway="False"):
    path = Path(firewall_env["tmp"]) / f"iiab-{lan}-{wan}-{gateway}.env"
    path.write_text(
        f"IIAB_LAN_DEVICE={lan}\n"
        f"IIAB_WAN_DEVICE={wan}\n"
        f"IIAB_GATEWAY_ENABLED={gateway}\n"
    )
    return path


def _set_local_vars(firewall_env, **overrides):
    path = Path(firewall_env["env"]["IIAB_LOCAL_VARS"])
    path.write_text("".join(f"{key}: {value}\n" for key, value in overrides.items()))


def _wan_drop(applied):
    """The final WAN drop closes the WAN-side chain below level 5."""
    return [
        line
        for line in applied.splitlines()
        if re.search(r"-A IIAB-INPUT -i \S+ .*-j DROP", line)
    ]
