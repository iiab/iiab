#!/usr/bin/env python3
"""Create host-mode IIAB bundles from a prepared Debian 13 root filesystem.

This helper is used by the GitHub Actions host-bundle workflow.  It is not
needed on end-user machines (the installer lives in iiab-factory).

Subcommands:
    snapshot: record a rootfs file/package baseline before IIAB is installed
    build:    diff the final rootfs against that baseline and write a .tar.zst
              bundle containing IIAB payload files + a local APT repository
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import logging
import os
import shutil
import stat
import subprocess
import sys
import tarfile
import time
from collections.abc import Iterator
from typing import Any

LOG = logging.getLogger("iiab-host-bundle")

# Paths that must never be copied from the build rootfs onto an existing host,
# or that are container/runtime artifacts rather than IIAB additions.  Paths
# are relative to the rootfs root, without a leading slash.
EXCLUDED_PREFIXES = (
    "boot",
    "dev",
    "etc/NetworkManager",
    "etc/alternatives",
    "etc/dnsmasq.d",
    "etc/hostapd",
    "etc/netplan",
    "etc/network",
    "etc/ssh",
    "etc/systemd/network",
    "etc/wpa_supplicant",
    "home",
    "lib/modules",
    "media",
    "mnt",
    "proc",
    "root",
    "run",
    "sys",
    "tmp",
    "usr/src",
    "var/backups",
    "var/cache",
    "var/lib/apt",
    "var/lib/cloud",
    "var/lib/dbus",
    "var/lib/dpkg",
    "var/lib/NetworkManager",
    "var/lib/systemd",
    "var/lib/ucf",
    "var/lib/udisks2",
    "var/log",
    "var/mail",
    "var/spool",
    "var/tmp",
)

EXCLUDED_EXACT = {
    "etc/apt/sources.list",
    "etc/default/dnsmasq",
    "etc/dhcpcd.conf",
    "etc/fstab",
    "etc/group",
    "etc/group-",
    "etc/gshadow",
    "etc/gshadow-",
    "etc/hostname",
    "etc/hosts",
    "etc/hosts.dnsmasq",
    "etc/iiab/pr-list-pulled",
    "etc/iiab/pr-queue",
    "etc/iiab/uuid",
    "etc/initramfs-tools/conf.d/nspawn.conf",
    "etc/ld.so.cache",
    "etc/localtime",
    "etc/machine-id",
    "etc/mtab",
    "etc/passwd",
    "etc/passwd-",
    "etc/resolv.conf",
    "etc/resolvconf.conf",
    "etc/shadow",
    "etc/shadow-",
    "etc/subgid",
    "etc/subuid",
    "etc/sudoers",
    "etc/sudoers.d",
    "etc/timezone",
    "swapfile",
    "var/swap",
}

# Packages that are normally present on a standard Debian 13 host, but might
# be missing on a minimal install.  The installer checks/installs these too,
# preferring the local bundle repo and falling back to the host's APT sources.
BASELINE_PACKAGES = (
    "ca-certificates",
    "curl",
    "git",
    "nano",
    "openssh-server",
    "python3",
    "python3-venv",
    "sudo",
    "tar",
    "wget",
)

FILE_SCAN_SKIP_TYPES = {"fifo", "char", "block", "socket", "unknown"}


def is_excluded(rel: str) -> bool:
    if rel in EXCLUDED_EXACT:
        return True
    for prefix in EXCLUDED_PREFIXES:
        if rel == prefix or rel.startswith(prefix + "/"):
            return True
    return rel.endswith((".log", ".pyc"))


def read_os_release(root: str) -> dict[str, str]:
    result: dict[str, str] = {}
    path = os.path.join(root, "etc", "os-release")
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                result[key] = value.strip().strip('"')
    except FileNotFoundError:
        pass
    return result


def read_accounts(
    root: str,
) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    users: dict[str, list[str]] = {}
    groups: dict[str, list[str]] = {}
    for filename, target, minimum_fields in (
        ("passwd", users, 7),
        ("group", groups, 4),
    ):
        path = os.path.join(root, "etc", filename)
        try:
            with open(path, encoding="utf-8") as f:
                for line in f:
                    if not line.strip() or line.startswith("#"):
                        continue
                    fields = line.rstrip("\n").split(":")
                    if len(fields) >= minimum_fields:
                        target.setdefault(fields[0], fields)
        except FileNotFoundError:
            pass
    return users, groups


def read_passwd_maps(root: str) -> tuple[dict[int, str], dict[int, str]]:
    users, groups = read_accounts(root)
    uid_names = {int(fields[2]): name for name, fields in users.items()}
    gid_names = {int(fields[2]): name for name, fields in groups.items()}
    return uid_names, gid_names


def read_iiab_admin_user(root: str) -> str:
    path = os.path.join(root, "etc", "iiab", "local_vars.yml")
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.startswith("iiab_admin_user:"):
                    value = line.split(":", 1)[1].split("#", 1)[0].strip().strip("'\"")
                    if value:
                        return value
    except FileNotFoundError:
        pass
    return "iiab-admin"


def read_dpkg_status(root: str) -> dict[str, str]:
    path = os.path.join(root, "var", "lib", "dpkg", "status")
    packages: dict[str, str] = {}
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except FileNotFoundError:
        return packages
    for paragraph in text.split("\n\n"):
        fields: dict[str, str] = {}
        for line in paragraph.splitlines():
            if not line or line[0] in " \t" or ":" not in line:
                continue
            key, value = line.split(":", 1)
            fields[key.strip()] = value.strip()
        status = fields.get("Status", "")
        if status.split()[-1:] != ["installed"]:
            continue
        name = fields.get("Package")
        version = fields.get("Version")
        if name and version:
            packages[name] = version
    return packages


def entry_kind(st: os.stat_result) -> str:
    if stat.S_ISDIR(st.st_mode):
        return "d"
    if stat.S_ISLNK(st.st_mode):
        return "l"
    if stat.S_ISREG(st.st_mode):
        return "f"
    return "o"


def scan_root(root: str) -> dict[str, list[Any]]:
    """Return rel -> [kind, size, mtime_ns, mode, uid, gid, link_target]."""
    entries: dict[str, list[Any]] = {}
    stack: list[tuple[str, str]] = [("", root)]
    while stack:
        rel_dir, path = stack.pop()
        try:
            with os.scandir(path) as iterator:
                children = list(iterator)
        except OSError as e:
            LOG.warning("Cannot scan %s: %s", path, e)
            continue
        for child in children:
            rel = child.name if not rel_dir else f"{rel_dir}/{child.name}"
            if is_excluded(rel):
                continue
            try:
                st = child.stat(follow_symlinks=False)
            except OSError as e:
                LOG.warning("Cannot stat %s: %s", child.path, e)
                continue
            kind = entry_kind(st)
            if kind == "o":
                continue
            link_target = ""
            if kind == "l":
                try:
                    link_target = os.readlink(child.path)
                except OSError:
                    link_target = ""
            entries[rel] = [
                kind,
                st.st_size if kind == "f" else 0,
                st.st_mtime_ns if kind != "d" else 0,
                stat.S_IMODE(st.st_mode),
                st.st_uid,
                st.st_gid,
                link_target,
            ]
            if kind == "d":
                stack.append((rel, child.path))
    return entries


def file_md5(path: str) -> str:
    digest = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def file_hashes(path: str) -> tuple[int, str, str, str]:
    md5 = hashlib.md5()
    sha1 = hashlib.sha1()
    sha256 = hashlib.sha256()
    size = 0
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            size += len(chunk)
            md5.update(chunk)
            sha1.update(chunk)
            sha256.update(chunk)
    return size, md5.hexdigest(), sha1.hexdigest(), sha256.hexdigest()


def load_dpkg_ownership(root: str) -> tuple[dict[str, str], dict[str, dict[str, str]]]:
    owner: dict[str, str] = {}
    md5_by_pkg: dict[str, dict[str, str]] = {}
    info_dir = os.path.join(root, "var", "lib", "dpkg", "info")
    if not os.path.isdir(info_dir):
        return owner, md5_by_pkg
    for filename in os.listdir(info_dir):
        if filename.endswith(".list"):
            key = filename[:-5]
            listing_path = os.path.join(info_dir, filename)
            try:
                with open(listing_path, encoding="utf-8", errors="replace") as f:
                    for line in f:
                        rel = line.strip().lstrip("./").lstrip("/")
                        if rel:
                            owner.setdefault(rel, key)
            except OSError as e:
                LOG.warning("Cannot read %s: %s", listing_path, e)
        elif filename.endswith(".md5sums"):
            key = filename[:-8]
            sums_path = os.path.join(info_dir, filename)
            sums: dict[str, str] = {}
            try:
                with open(sums_path, encoding="utf-8", errors="replace") as f:
                    for line in f:
                        line = line.rstrip("\n")
                        if not line:
                            continue
                        parts = line.split(None, 1)
                        if len(parts) != 2:
                            continue
                        digest, rel = parts
                        rel = rel.lstrip("./").lstrip("/")
                        sums[rel] = digest
            except OSError as e:
                LOG.warning("Cannot read %s: %s", sums_path, e)
            md5_by_pkg[key] = sums
    return owner, md5_by_pkg


def dpkg_deb_fields(path: str) -> dict[str, str]:
    output = subprocess.check_output(["dpkg-deb", "-f", path], text=True)
    fields: dict[str, str] = {}
    for line in output.splitlines():
        if not line or line[0] in " \t" or ":" not in line:
            continue
        key, value = line.split(":", 1)
        fields[key.strip()] = value.strip()
    return fields


def cmd_snapshot(args: argparse.Namespace) -> int:
    root = os.path.abspath(args.root)
    users, groups = read_accounts(root)
    state = {
        "format": 1,
        "os_release": read_os_release(root),
        "files": scan_root(root),
        "packages": read_dpkg_status(root),
        "user_names": sorted(users),
        "group_names": sorted(groups),
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    with gzip.open(args.output, "wt", encoding="utf-8") as f:
        json.dump(state, f, separators=(",", ":"))
    LOG.info(
        "Snapshot saved to %s (%d files, %d packages)",
        args.output,
        len(state["files"]),
        len(state["packages"]),
    )
    return 0


def changed_paths(
    base_files: dict[str, list[Any]], final_files: dict[str, list[Any]]
) -> Iterator[str]:
    for rel in sorted(final_files):
        final = final_files[rel]
        base = base_files.get(rel)
        if base is None:
            yield rel
            continue
        if final[0] == "d":
            if (
                base[0] != "d"
                or final[3] != base[3]
                or final[4] != base[4]
                or final[5] != base[5]
            ):
                yield rel
            continue
        if final != base:
            yield rel


def build_manifest(
    args: argparse.Namespace,
    root: str,
    os_release: dict[str, str],
    payload_paths: list[str],
    payload_bytes: int,
    changed_packages: dict[str, str],
    deb_entries: list[dict[str, Any]],
    users: list[dict[str, Any]],
    groups: list[dict[str, Any]],
    admin_user: str,
) -> dict[str, Any]:
    return {
        "format": 1,
        "mode": "host",
        "bundle_name": args.bundle_name,
        "edition": args.edition,
        "os": {
            "id": os_release.get("ID", ""),
            "version_id": os_release.get("VERSION_ID", ""),
            "codename": os_release.get("VERSION_CODENAME", ""),
            "architecture": args.architecture,
        },
        "iiab": {
            "base_version": args.iiab_version,
            "revision": args.iiab_revision,
            "commit": args.commit,
            "branch": args.branch,
            "admin_user": admin_user,
        },
        "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "build_url": args.build_url,
        "packages": sorted(changed_packages),
        "package_versions": changed_packages,
        "baseline_packages": list(BASELINE_PACKAGES),
        "apt_debs": sorted(entry["filename"] for entry in deb_entries),
        "payload_files": len(payload_paths),
        "payload_bytes": payload_bytes,
        "users": users,
        "groups": groups,
    }


def make_packages_file(deb_entries: list[dict[str, Any]]) -> str:
    chunks: list[str] = []
    for entry in sorted(deb_entries, key=lambda e: e["filename"]):
        control = entry["control"].strip()
        chunks.append(
            "\n".join(
                [
                    control,
                    f"Filename: pool/{entry['filename']}",
                    f"Size: {entry['size']}",
                    f"MD5sum: {entry['md5']}",
                    f"SHA1: {entry['sha1']}",
                    f"SHA256: {entry['sha256']}",
                    "",
                ]
            )
        )
    return "\n".join(chunks) + ("\n" if chunks else "")


def add_tar_bytes(
    tar: tarfile.TarFile, name: str, data: bytes, mode: int = 0o644
) -> None:
    info = tarfile.TarInfo(name=name)
    info.size = len(data)
    info.mtime = int(time.time())
    info.mode = mode
    info.uid = 0
    info.gid = 0
    info.uname = "root"
    info.gname = "root"
    tar.addfile(info, io.BytesIO(data))


def add_filesystem_path(
    tar: tarfile.TarFile,
    path: str,
    arcname: str,
    uid_names: dict[int, str],
    gid_names: dict[int, str],
    force_root: bool = False,
) -> None:
    st = os.lstat(path)
    info = tarfile.TarInfo(name=arcname)
    info.mtime = int(st.st_mtime)
    if force_root:
        info.mode = 0o644
        info.uid = 0
        info.gid = 0
        info.uname = "root"
        info.gname = "root"
    else:
        info.mode = stat.S_IMODE(st.st_mode)
        info.uid = st.st_uid
        info.gid = st.st_gid
        info.uname = uid_names.get(st.st_uid, "")
        info.gname = gid_names.get(st.st_gid, "")
    if stat.S_ISDIR(st.st_mode):
        info.type = tarfile.DIRTYPE
        info.size = 0
        tar.addfile(info)
    elif stat.S_ISLNK(st.st_mode):
        info.type = tarfile.SYMTYPE
        info.linkname = os.readlink(path)
        info.size = 0
        tar.addfile(info)
    elif stat.S_ISREG(st.st_mode):
        info.type = tarfile.REGTYPE
        info.size = st.st_size
        with open(path, "rb") as f:
            tar.addfile(info, f)
    else:
        LOG.warning("Skipping unsupported file type: %s", path)


def cmd_build(args: argparse.Namespace) -> int:
    root = os.path.abspath(args.root)
    with gzip.open(args.base_state, "rt", encoding="utf-8") as f:
        baseline = json.load(f)
    base_files: dict[str, list[Any]] = baseline["files"]
    base_packages: dict[str, str] = baseline["packages"]
    base_user_names = set(baseline.get("user_names", []))
    base_group_names = set(baseline.get("group_names", []))

    final_files = scan_root(root)
    owner, md5_by_pkg = load_dpkg_ownership(root)
    uid_names, gid_names = read_passwd_maps(root)
    final_users, final_groups = read_accounts(root)

    new_groups: dict[str, dict[str, Any]] = {}
    for name, fields in sorted(final_groups.items()):
        if name in base_group_names:
            continue
        try:
            gid = int(fields[2])
        except ValueError:
            gid = 0
        members = [m for m in fields[3].split(",") if m]
        new_groups[name] = {
            "name": name,
            "system": gid < 1000,
            "members": members,
        }

    new_users: dict[str, dict[str, Any]] = {}
    for name, fields in sorted(final_users.items()):
        if name in base_user_names:
            continue
        try:
            uid = int(fields[2])
            gid = int(fields[3])
        except ValueError:
            continue
        primary_group = gid_names.get(gid, "")
        member_of = sorted(
            group_name
            for group_name, group_fields in final_groups.items()
            if name in group_fields[3].split(",")
        )
        new_users[name] = {
            "name": name,
            "system": uid < 1000,
            "primary_group": primary_group,
            "gecos": fields[4],
            "home": fields[5],
            "shell": fields[6],
            "groups": member_of,
        }

    payload_paths: list[str] = []
    payload_bytes = 0
    for rel in changed_paths(base_files, final_files):
        final = final_files[rel]
        kind = final[0]
        pkg = owner.get(rel)
        if kind == "d":
            if pkg is not None:
                continue
            payload_paths.append(rel)
            continue
        if pkg is not None:
            if kind == "l":
                continue
            expected_md5 = md5_by_pkg.get(pkg, {}).get(rel)
            path = os.path.join(root, rel)
            try:
                if expected_md5 and file_md5(path) == expected_md5:
                    continue
            except OSError as e:
                LOG.warning("Cannot hash %s: %s", path, e)
        payload_paths.append(rel)
        if kind == "f":
            payload_bytes += int(final[1])

    final_packages = read_dpkg_status(root)
    changed_packages = {
        name: version
        for name, version in sorted(final_packages.items())
        if base_packages.get(name) != version
    }

    cache_dir = os.path.join(root, "var", "cache", "apt", "archives")
    cache_debs: dict[tuple[str, str], str] = {}
    if os.path.isdir(cache_dir):
        for filename in sorted(os.listdir(cache_dir)):
            if not filename.endswith(".deb"):
                continue
            path = os.path.join(cache_dir, filename)
            try:
                fields = dpkg_deb_fields(path)
            except (OSError, subprocess.CalledProcessError) as e:
                LOG.warning("Cannot inspect %s: %s", path, e)
                continue
            name = fields.get("Package", "")
            version = fields.get("Version", "")
            if name and version:
                cache_debs[(name, version)] = path

    deb_entries: list[dict[str, Any]] = []
    missing_debs: list[str] = []
    for name, version in changed_packages.items():
        deb_path = cache_debs.get((name, version))
        if not deb_path:
            missing_debs.append(f"{name}={version}")
            continue
        filename = os.path.basename(deb_path)
        size, md5, sha1, sha256 = file_hashes(deb_path)
        deb_entries.append(
            {
                "name": name,
                "version": version,
                "filename": filename,
                "path": deb_path,
                "size": size,
                "md5": md5,
                "sha1": sha1,
                "sha256": sha256,
                "control": subprocess.check_output(
                    ["dpkg-deb", "-f", deb_path], text=True
                ),
            }
        )
    if missing_debs:
        LOG.warning(
            "%d changed package(s) had no matching .deb in the APT cache: %s",
            len(missing_debs),
            ", ".join(missing_debs),
        )

    os_release = read_os_release(root)
    manifest = build_manifest(
        args,
        root,
        os_release,
        payload_paths,
        payload_bytes,
        changed_packages,
        deb_entries,
        list(new_users.values()),
        list(new_groups.values()),
        read_iiab_admin_user(root),
    )
    manifest_bytes = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    packages_bytes = make_packages_file(deb_entries).encode()
    packages_md5 = hashlib.md5(packages_bytes).hexdigest()
    packages_sha256 = hashlib.sha256(packages_bytes).hexdigest()
    release_text = "\n".join(
        [
            "Origin: IIAB",
            "Label: IIAB host bundle",
            "Suite: trixie",
            "Codename: trixie",
            "Architectures: amd64",
            "Components: main",
            f"Date: {time.strftime('%a, %d %b %Y %H:%M:%S UTC', time.gmtime())}",
            "MD5Sum:",
            f" {packages_md5} {len(packages_bytes)} Packages",
            "SHA256:",
            f" {packages_sha256} {len(packages_bytes)} Packages",
            "",
        ]
    )

    out_path = os.path.abspath(args.output)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    tmp_out = out_path + ".tmp"
    if os.path.exists(tmp_out):
        os.unlink(tmp_out)

    zstd = subprocess.Popen(
        ["zstd", "-T0", "-16", "-q", "-f", "-o", tmp_out],
        stdin=subprocess.PIPE,
    )
    assert zstd.stdin is not None
    try:
        with tarfile.open(
            fileobj=zstd.stdin, mode="w|", format=tarfile.PAX_FORMAT
        ) as tar:
            add_tar_bytes(tar, ".iiab-bundle/manifest.json", manifest_bytes)
            add_tar_bytes(tar, ".iiab-bundle/apt/Packages", packages_bytes)
            add_tar_bytes(tar, ".iiab-bundle/apt/Release", release_text.encode())
            for entry in deb_entries:
                add_filesystem_path(
                    tar,
                    entry["path"],
                    f".iiab-bundle/apt/pool/{entry['filename']}",
                    uid_names,
                    gid_names,
                    force_root=True,
                )
            for rel in payload_paths:
                add_filesystem_path(
                    tar,
                    os.path.join(root, rel),
                    f".iiab-bundle/payload/{rel}",
                    uid_names,
                    gid_names,
                )
        zstd.stdin.close()
        rc = zstd.wait()
        if rc != 0:
            raise RuntimeError(f"zstd exited with status {rc}")
    except BaseException:
        zstd.kill()
        zstd.wait()
        if os.path.exists(tmp_out):
            os.unlink(tmp_out)
        raise

    os.replace(tmp_out, out_path)
    sha256 = file_hashes(out_path)[3]
    with open(out_path + ".sha256", "w", encoding="utf-8") as f:
        f.write(f"{sha256}  {os.path.basename(out_path)}\n")

    LOG.info(
        "Wrote %s (%d payload paths, %.1f MiB payload, %d package debs, %.1f MiB bundle)",
        out_path,
        len(payload_paths),
        payload_bytes / (1024 * 1024),
        len(deb_entries),
        os.path.getsize(out_path) / (1024 * 1024),
    )
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verbose", "-v", action="count", default=0)
    sub = parser.add_subparsers(dest="command", required=True)

    snap = sub.add_parser("snapshot", help="snapshot a rootfs before install")
    snap.add_argument("--root", required=True)
    snap.add_argument("--output", required=True)
    snap.set_defaults(func=cmd_snapshot)

    build = sub.add_parser("build", help="create a host bundle from a rootfs")
    build.add_argument("--root", required=True)
    build.add_argument("--base-state", required=True)
    build.add_argument("--output", required=True)
    build.add_argument("--bundle-name", required=True)
    build.add_argument("--edition", required=True)
    build.add_argument("--architecture", default="amd64")
    build.add_argument("--iiab-version", default="")
    build.add_argument("--iiab-revision", default="")
    build.add_argument("--commit", default="")
    build.add_argument("--branch", default="")
    build.add_argument("--build-url", default="")
    build.set_defaults(func=cmd_build)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose > 1 else logging.INFO,
        format="%(levelname)s: %(message)s",
    )
    if shutil.which("dpkg-deb") is None:
        LOG.warning("dpkg-deb not found; package cache inspection may fail")
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
