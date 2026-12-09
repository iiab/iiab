"""Fixture-driven tests for the generated IIAB firewall script.

The script normally reads /etc and drives /sbin/iptables directly.  These
tests point it at temporary files and logging iptables stubs through the
overrides the script exposes, so no live firewall state is touched.

Run with: python3 -m pytest roles/network/tests/test_iiab_gen_iptables.py
"""

import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "templates"
    / "gateway"
    / "iiab-gen-iptables"
)
BASH = shutil.which("bash")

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
printf '%s\\n' "$*" >> "$IPTABLES_LOG"
if [ -n "${IPTABLES_FAIL_ON:-}" ] && [[ "$*" == *"$IPTABLES_FAIL_ON"* ]]; then
    exit 1
fi
case " $* " in
    *" -C "*) exit 1 ;;
esac
exit 0
""",
    )
    _write_script(
        bindir / "iptables-save",
        """#!/bin/bash
printf '*filter\\nCOMMIT\\n'
""",
    )
    _write_script(
        bindir / "iptables-restore",
        """#!/bin/bash
printf 'args: %s\\n' "$*" >> "$IPTABLES_RESTORE_LOG"
if [ -n "${3:-}" ] && [ -f "$3" ]; then
    cat "$3" >> "$IPTABLES_RESTORE_LOG"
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

    iptables_log = tmp_path / "iptables.log"
    restore_log = tmp_path / "iptables-restore.log"
    env = os.environ.copy()
    env.update(
        {
            "PATH": str(bindir),
            "IIAB_IPTABLES": str(bindir / "iptables"),
            "IIAB_IPTABLES_SAVE": str(bindir / "iptables-save"),
            "IIAB_IPTABLES_RESTORE": str(bindir / "iptables-restore"),
            "IIAB_ENV_FILE": str(iiab_env),
            "IIAB_DEFAULT_VARS": str(default_vars),
            "IIAB_LOCAL_VARS": str(local_vars),
            "IIAB_LEGACY_RULES_CLEARED": str(tmp_path / "legacy-cleared"),
            "CAPTIVEPORTAL_DNSMASQ": str(tmp_path / "captiveportal-dnsmasq"),
            "CAPTURE_DNSMASQ": str(tmp_path / "capture-dnsmasq"),
            "IPTABLES_LOG": str(iptables_log),
            "IPTABLES_RESTORE_LOG": str(restore_log),
        }
    )
    return {"env": env, "iptables": iptables_log, "restore": restore_log, "tmp": tmp_path}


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


def test_lan_to_lan_rule_is_skipped_when_lan_is_none(firewall_env):
    result = _run(firewall_env, IIAB_ENV_FILE=_env_file_with_lan(firewall_env, "none"))

    assert result.returncode == 0, result.stderr
    rules = _read(firewall_env["iptables"]).splitlines()
    assert not any("-A IIAB-FORWARD -i none -o none" in rule for rule in rules)


def test_failed_rebuild_restores_the_previous_ruleset(firewall_env):
    result = _run(firewall_env, IPTABLES_FAIL_ON="--dport 3306")

    assert result.returncode != 0
    assert "restoring the previous ruleset" in result.stderr
    restore = _read(firewall_env["restore"])
    assert "-w 5" in restore
    assert "COMMIT" in restore


def test_persist_failure_does_not_roll_back_completed_firewall(firewall_env):
    bindir = Path(firewall_env["env"]["PATH"])
    _write_script(bindir / "netfilter-persistent", "#!/bin/bash\nexit 1\n")

    result = _run(firewall_env)

    assert result.returncode != 0
    assert _read(firewall_env["restore"]) == ""


def _env_file_with_lan(firewall_env, lan):
    path = Path(firewall_env["tmp"]) / f"iiab-{lan}.env"
    path.write_text(
        f"IIAB_LAN_DEVICE={lan}\n"
        "IIAB_WAN_DEVICE=eth0\n"
        "IIAB_GATEWAY_ENABLED=False\n"
    )
    return path
