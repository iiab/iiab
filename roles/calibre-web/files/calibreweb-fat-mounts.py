#!/usr/bin/env python3
"""Make FAT/exFAT/NTFS folders mounted for Calibre-Web writable by its user.

Reads the paths from $CALIBREWEB_PATHS (a JSON list).  For every mounted
filesystem that contains an unwritable path and uses a FAT-like filesystem:

- adds uid/gid/umask mount options to a matching /etc/fstab entry, or to
  FS_MOUNTOPTIONS in /etc/usbmount/usbmount.conf for usbmount mounts;
- remounts the filesystem so the change applies immediately.

The udev rule installed by the role covers future udisks2 mounts.  Prints a
JSON object with the changes made and any warnings.
"""

import argparse
import json
import os
import re
import stat
import subprocess
import sys
import tempfile

FAT_FS = {"vfat", "msdos", "exfat", "ntfs", "ntfs3", "fuseblk"}
FSTAB_REPLACE_KEYS = {"uid", "gid", "umask", "dmask", "fmask", "permissions"}


def run(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, check=False, text=True)
    except OSError as error:
        return subprocess.CompletedProcess(cmd, 127, "", str(error))


def find_mount(path):
    result = run(["findmnt", "-n", "-J", "-T", path])
    if result.returncode != 0:
        return None
    try:
        data = json.loads(result.stdout)
        fs = data["filesystems"][0]
    except (KeyError, IndexError, TypeError, ValueError):
        return None
    return {
        "target": fs.get("target", ""),
        "source": fs.get("source", ""),
        "fstype": fs.get("fstype", ""),
        "options": fs.get("options", ""),
    }


def is_writable(path, user):
    if os.geteuid() == 0 and user != "root":
        result = run(["runuser", "-u", user, "--", "test", "-w", path])
        return result.returncode == 0
    return os.access(path, os.W_OK)


def desktop_options(options, uid, gid, umask):
    keep = []
    for option in options.split(",") if options else []:
        option = option.strip()
        if not option:
            continue
        if option.split("=", 1)[0] in FSTAB_REPLACE_KEYS:
            continue
        keep.append(option)
    keep.extend([f"uid={uid}", f"gid={gid}", f"umask={umask}"])
    return ",".join(keep)


def replace_file(path, content):
    st = os.stat(path)
    directory = os.path.dirname(path) or "."
    fd, tmp = tempfile.mkstemp(prefix=".calibreweb-", dir=directory)
    try:
        with os.fdopen(fd, "w") as handle:
            handle.write(content)
        os.chmod(tmp, stat.S_IMODE(st.st_mode))
        try:
            os.chown(tmp, st.st_uid, st.st_gid)
        except PermissionError:
            pass
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def fstab_unescape(value):
    return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), value)


FSTAB_LINE = re.compile(
    r"^(\s*)(\S+)(\s+)(\S+)(\s+)(\S+)(\s+)(\S+)(.*)$"
)


def update_fstab(path, target, uid, gid, umask):
    try:
        with open(path) as handle:
            lines = handle.readlines()
    except FileNotFoundError:
        return False

    changed = False
    output = []
    for line in lines:
        newline = "\n" if line.endswith("\n") else ""
        body = line[:-1] if newline else line
        if body.lstrip().startswith("#"):
            output.append(line)
            continue
        match = FSTAB_LINE.match(body)
        if not match:
            output.append(line)
            continue
        fields = list(match.groups())
        mountpoint = fstab_unescape(fields[3])
        if os.path.normpath(mountpoint) != os.path.normpath(target):
            output.append(line)
            continue
        options = desktop_options(fields[7], uid, gid, umask)
        if options != fields[7]:
            fields[7] = options
            changed = True
            output.append("".join(fields) + newline)
        else:
            output.append(line)

    if changed:
        replace_file(path, "".join(output))
    return changed


def usbmount_value(content, key):
    match = re.search(
        r'(?ms)^\s*' + re.escape(key) + r'="([^"]*)"', content
    )
    if match:
        return match.group(1)
    match = re.search(
        r"(?ms)^\s*" + re.escape(key) + r"='([^']*)'", content
    )
    if match:
        return match.group(1)
    return None


USB_MOUNT_TYPES = ("vfat", "exfat", "ntfs")


def umask_for_options(options):
    for option in options.split(","):
        if option.startswith("umask="):
            try:
                return int(option.split("=", 1)[1], 8)
            except ValueError:
                return None
    return None


def replace_usbmount_value(content, new_value):
    pattern = re.compile(r'(?ms)^(\s*FS_MOUNTOPTIONS=)(["\']).*?\2')
    if pattern.search(content):
        return pattern.sub(
            lambda m: f"{m.group(1)}" + '"' + new_value + '"', content, count=1
        )
    if content and not content.endswith("\n"):
        content += "\n"
    return content + f'FS_MOUNTOPTIONS="{new_value}"\n'


def update_usbmount_tokens(old_value, key_types, uid, gid, umask):
    tokens = old_value.split()
    new_tokens = []
    found = set()
    for token in tokens:
        match = re.match(r"^-fstype=([^,]+)(?:,(.*))?$", token)
        if match and match.group(1) in key_types:
            key_type = match.group(1)
            options = match.group(2) or ""
            # Preserve an existing world-writable umask (e.g. USB_LIB).
            current_umask = umask_for_options(options)
            if current_umask is not None and current_umask & 0o002 == 0:
                new_tokens.append(token)
            else:
                options = desktop_options(options, uid, gid, umask)
                new_tokens.append(f"-fstype={key_type},{options}")
            found.add(key_type)
        else:
            new_tokens.append(token)
    for key_type in key_types:
        if key_type not in found:
            new_tokens.append(
                f"-fstype={key_type},uid={uid},gid={gid},umask={umask}"
            )
    return " ".join(new_tokens)


def update_usbmount(path, target, fstype, uid, gid, umask):
    try:
        with open(path) as handle:
            content = handle.read()
    except FileNotFoundError:
        return False

    mountpoints = usbmount_value(content, "MOUNTPOINTS")
    if mountpoints is None or target not in mountpoints.split():
        return False

    key_type = {"fuseblk": "ntfs", "ntfs3": "ntfs"}.get(fstype, fstype)
    if key_type not in USB_MOUNT_TYPES:
        return False

    old_value = usbmount_value(content, "FS_MOUNTOPTIONS") or ""
    new_value = update_usbmount_tokens(old_value, (key_type,), uid, gid, umask)
    if new_value == old_value:
        return False
    replace_file(path, replace_usbmount_value(content, new_value))
    return True


def ensure_usbmount(path, uid, gid, umask):
    """Ensure USB_LIB/usbmount mounts make Calibre-Web's files writable."""
    try:
        with open(path) as handle:
            content = handle.read()
    except FileNotFoundError:
        return False

    old_value = usbmount_value(content, "FS_MOUNTOPTIONS") or ""
    new_value = update_usbmount_tokens(
        old_value, USB_MOUNT_TYPES, uid, gid, umask
    )
    if new_value == old_value:
        return False
    replace_file(path, replace_usbmount_value(content, new_value))
    return True


def remount(target, uid, gid, umask):
    options = (
        f"remount,rw,uid={uid},gid={gid},umask={umask},"
        f"dmask={umask},fmask={umask}"
    )
    result = run(["mount", "-o", options, target])
    if result.returncode == 0:
        return True, ""
    # Some filesystems accept uid/gid/umask but not dmask/fmask.
    result = run(
        [
            "mount",
            "-o",
            f"remount,rw,uid={uid},gid={gid},umask={umask}",
            target,
        ]
    )
    if result.returncode == 0:
        return True, ""
    return False, (result.stderr or result.stdout).strip()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--user", required=True)
    parser.add_argument("--uid", required=True)
    parser.add_argument("--gid", required=True)
    parser.add_argument("--umask", default="0022")
    parser.add_argument("--fstab", default="/etc/fstab")
    parser.add_argument("--usbmount-conf", default="/etc/usbmount/usbmount.conf")
    args = parser.parse_args()

    if not re.match(r"^[0-7]{3,4}$", args.umask):
        print("invalid umask", file=sys.stderr)
        return 2
    umask = f"{int(args.umask, 8):04o}"

    paths = json.loads(os.environ.get("CALIBREWEB_PATHS", "[]"))

    mounts = {}
    for path in paths:
        if not os.path.exists(path):
            continue
        mount = find_mount(path)
        if not mount or mount["fstype"] not in FAT_FS:
            continue
        mounts.setdefault(mount["target"], {"mount": mount, "paths": []})[
            "paths"
        ].append(path)

    changed = []
    warnings = []
    if ensure_usbmount(args.usbmount_conf, args.uid, args.gid, umask):
        changed.append(f"usbmount:{args.usbmount_conf}")

    for target, info in mounts.items():
        mount = info["mount"]
        pending = [p for p in info["paths"] if not is_writable(p, args.user)]
        if not pending:
            continue

        fstype = mount["fstype"]
        if update_fstab(args.fstab, target, args.uid, args.gid, umask):
            changed.append(f"fstab:{target}")
        if update_usbmount(
            args.usbmount_conf, target, fstype, args.uid, args.gid, umask
        ):
            changed.append(f"usbmount:{args.usbmount_conf}")

        ok, error = remount(target, args.uid, args.gid, umask)
        if ok:
            changed.append(f"remount:{target}")
            for path in pending:
                if not is_writable(path, args.user):
                    warnings.append(
                        f"{path} is still not writable by {args.user} after "
                        f"remounting {target}"
                    )
        else:
            warnings.append(
                f"could not remount {target} with uid={args.uid} gid={args.gid} "
                f"umask={umask}: {error}"
            )

    print(json.dumps({"changed": changed, "warnings": warnings}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
