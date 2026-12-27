"""Tests for the Calibre-Web FAT/exFAT/NTFS mount-option helper.

Run with: python3 -m pytest roles/calibre-web/tests/test_calibreweb_fat_mounts.py
"""

import importlib.util
import json
from pathlib import Path

SCRIPT = (
    Path(__file__).resolve().parents[1] / "files" / "calibreweb-fat-mounts.py"
)

spec = importlib.util.spec_from_file_location("calibreweb_fat_mounts", SCRIPT)
fat_mounts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fat_mounts)


def test_fstab_entry_gets_owner_and_umask(tmp_path):
    fstab = tmp_path / "fstab"
    fstab.write_text(
        "# comment\n"
        "UUID=example /library vfat defaults,noatime 0 2\n"
        "UUID=other /other exfat defaults 0 2\n"
    )

    changed = fat_mounts.update_fstab(str(fstab), "/library", 123, 456, "0007")

    assert changed is True
    lines = fstab.read_text().splitlines()
    assert lines[0] == "# comment"
    assert lines[1] == (
        "UUID=example /library vfat "
        "defaults,noatime,uid=123,gid=456,umask=0007 0 2"
    )
    assert lines[2] == "UUID=other /other exfat defaults 0 2"


def test_fstab_update_is_idempotent(tmp_path):
    fstab = tmp_path / "fstab"
    fstab.write_text("UUID=example /library auto defaults 0 2\n")

    fat_mounts.update_fstab(str(fstab), "/library", 123, 456, "0007")
    after_first = fstab.read_text()
    changed = fat_mounts.update_fstab(str(fstab), "/library", 123, 456, "0007")

    assert changed is False
    assert fstab.read_text() == after_first


def test_usbmount_options_are_added_without_touching_other_types(tmp_path):
    conf = tmp_path / "usbmount.conf"
    conf.write_text(
        'MOUNTPOINTS="/media/usb0 /media/usb1\n'
        '             /media/usb2"\n'
        'FS_MOUNTOPTIONS="-fstype=ext4,sync"\n'
    )

    changed = fat_mounts.update_usbmount(
        str(conf), "/media/usb1", "vfat", 123, 456, "0007"
    )

    assert changed is True
    text = conf.read_text()
    assert 'MOUNTPOINTS="/media/usb0 /media/usb1\n             /media/usb2"' in text
    assert (
        'FS_MOUNTOPTIONS="-fstype=ext4,sync '
        '-fstype=vfat,uid=123,gid=456,umask=0007"'
    ) in text


def test_usbmount_existing_fat_options_are_replaced(tmp_path):
    conf = tmp_path / "usbmount.conf"
    conf.write_text(
        'MOUNTPOINTS="/media/usb0"\n'
        'FS_MOUNTOPTIONS="-fstype=vfat,uid=1000 -fstype=exfat,uid=1000"\n'
    )

    changed = fat_mounts.update_usbmount(
        str(conf), "/media/usb0", "vfat", 123, 456, "0007"
    )

    assert changed is True
    assert (
        'FS_MOUNTOPTIONS="-fstype=vfat,uid=123,gid=456,umask=0007 '
        '-fstype=exfat,uid=1000"'
    ) in conf.read_text()


def test_usbmount_future_mounts_cover_all_fat_types(tmp_path):
    conf = tmp_path / "usbmount.conf"
    conf.write_text(
        'MOUNTPOINTS="/media/usb0"\n'
        'FS_MOUNTOPTIONS="-fstype=vfat,umask=0000"\n'
    )

    changed = fat_mounts.ensure_usbmount(str(conf), 123, 456, "0007")

    assert changed is True
    text = conf.read_text()
    assert "-fstype=vfat,umask=0000" in text
    assert "-fstype=exfat,uid=123,gid=456,umask=0007" in text
    assert "-fstype=ntfs,uid=123,gid=456,umask=0007" in text
    assert fat_mounts.ensure_usbmount(str(conf), 123, 456, "0007") is False


def test_main_updates_matching_mount_only(tmp_path, monkeypatch, capsys):
    fstab = tmp_path / "fstab"
    fstab.write_text("UUID=example /media/usb0 vfat defaults 0 2\n")
    conf = tmp_path / "usbmount.conf"
    conf.write_text('MOUNTPOINTS="/media/usb0"\nFS_MOUNTOPTIONS=""\n')
    path = tmp_path / "books"
    path.mkdir()

    monkeypatch.setenv("CALIBREWEB_PATHS", json.dumps([str(path)]))
    monkeypatch.setattr(
        fat_mounts,
        "find_mount",
        lambda _path: {
            "target": "/media/usb0",
            "source": "/dev/example",
            "fstype": "vfat",
            "options": "rw",
        },
    )
    writable = False
    monkeypatch.setattr(fat_mounts, "is_writable", lambda _path, _user: writable)
    remounts = []

    def fake_remount(target, uid, gid, umask):
        nonlocal writable
        remounts.append((target, uid, gid, umask))
        writable = True
        return True, ""

    monkeypatch.setattr(fat_mounts, "remount", fake_remount)
    monkeypatch.setattr(
        "sys.argv",
        [
            str(SCRIPT),
            "--user",
            "calibreweb",
            "--uid",
            "123",
            "--gid",
            "456",
            "--umask",
            "0007",
            "--fstab",
            str(fstab),
            "--usbmount-conf",
            str(conf),
        ],
    )

    assert fat_mounts.main() == 0

    output = json.loads(capsys.readouterr().out)
    assert "fstab:/media/usb0" in output["changed"]
    assert f"usbmount:{conf}" in output["changed"]
    assert "remount:/media/usb0" in output["changed"]
    assert output["warnings"] == []
    assert remounts == [("/media/usb0", "123", "456", "0007")]
    assert "uid=123,gid=456,umask=0007" in fstab.read_text()
    assert "-fstype=vfat,uid=123,gid=456,umask=0007" in conf.read_text()
