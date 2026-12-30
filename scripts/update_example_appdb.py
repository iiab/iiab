#!/usr/bin/env python3
"""Refresh the bundled Calibre-Web app.db with the current schema.

The shipped roles/calibre-web/files/app.db keeps IIAB's default users and
settings. Run this script against a checkout of Calibre-Web to apply its
database migrations and reapply IIAB's fixed paths and defaults.
"""

from __future__ import annotations

import argparse
import importlib
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = REPO_ROOT / "roles/calibre-web/files/app.db"
DEFAULT_SOURCE = Path("/usr/local/calibre-web-py3")

IIAB_SETTINGS: dict[str, int | str | None] = {
    "config_calibre_dir": "/library/calibre-web",
    "config_logfile": "/var/log/calibre-web/calibre-web.log",
    "config_calibre_split": 0,
    "config_calibre_split_dir": None,
    "config_binariesdir": "/usr/bin",
    "config_converterpath": "/usr/bin/ebook-convert",
    "config_square_covers": 1,
}


def migrate_database(source: Path, db: Path) -> None:
    """Run Calibre-Web's own database migrations against db."""
    sys.path.insert(0, str(source))
    from cryptography.fernet import Fernet

    config_sql = importlib.import_module("cps.config_sql")
    ub = importlib.import_module("cps.ub")
    ub.init_db(str(db))
    config_sql.load_configuration(ub.session, Fernet.generate_key())


def apply_iiab_settings(db: Path) -> None:
    """Set IIAB's fixed paths and defaults."""
    assignments = ", ".join(f"{column} = ?" for column in IIAB_SETTINGS)
    connection = sqlite3.connect(db)
    try:
        result = connection.execute(
            f"UPDATE settings SET {assignments}", tuple(IIAB_SETTINGS.values())
        )
        if result.rowcount != 1:
            raise RuntimeError(f"Expected one settings row, updated {result.rowcount}")
        connection.commit()
        integrity = connection.execute("PRAGMA integrity_check").fetchone()
        if integrity != ("ok",):
            raise RuntimeError(f"SQLite integrity check failed: {integrity}")
    finally:
        connection.close()


def can_import_calibre_web(source: Path) -> bool:
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(source), env.get("PYTHONPATH")]))
    result = subprocess.run(
        [sys.executable, "-c", "import cps.config_sql, cps.ub"],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    return result.returncode == 0


def python_runner(source: Path, python: Path | None) -> list[str]:
    if python is not None:
        if not python.is_file():
            raise RuntimeError(f"Python interpreter not found: {python}")
        return [str(python)]
    venv_python = source / ".venv/bin/python"
    if venv_python.is_file():
        return [str(venv_python)]
    if can_import_calibre_web(source):
        return [sys.executable]
    if shutil.which("uv"):
        requirements = source / "requirements.txt"
        if not requirements.is_file():
            raise RuntimeError(f"Requirements file not found: {requirements}")
        return [
            "uv",
            "run",
            "--no-project",
            "--with-requirements",
            str(requirements),
            "python",
        ]
    raise RuntimeError(
        f"{source} has no .venv/bin/python and its modules cannot be imported. "
        "Install its requirements or pass --python."
    )


def update_appdb(target: Path, source: Path, python: Path | None, check: bool) -> int:
    if not target.is_file():
        raise RuntimeError(f"Database not found: {target}")
    if not (source / "cps/ub.py").is_file() or not (source / "cps/config_sql.py").is_file():
        raise RuntimeError(f"Not a Calibre-Web checkout: {source}")

    runner = python_runner(source, python)
    descriptor, work_name = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".tmp", dir=target.parent
    )
    os.close(descriptor)
    work_db = Path(work_name)
    try:
        shutil.copy2(target, work_db)
        subprocess.run(
            [
                *runner,
                str(Path(__file__).resolve()),
                "--_migrate",
                str(source),
                str(work_db),
            ],
            check=True,
        )
        apply_iiab_settings(work_db)

        if work_db.read_bytes() == target.read_bytes():
            print(f"{target} is already up to date")
            return 0
        if check:
            print(f"{target} would be updated")
            return 1
        os.replace(work_db, target)
        print(f"Updated {target}")
        return 0
    finally:
        if work_db.exists():
            work_db.unlink()


def main() -> int:
    if len(sys.argv) == 4 and sys.argv[1] == "--_migrate":
        migrate_database(Path(sys.argv[2]), Path(sys.argv[3]))
        return 0

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--calibre-web-source",
        "--source",
        dest="source",
        type=Path,
        default=DEFAULT_SOURCE,
        help=f"Calibre-Web checkout with database migrations (default: {DEFAULT_SOURCE})",
    )
    parser.add_argument(
        "--python",
        type=Path,
        help="Python interpreter with Calibre-Web requirements installed",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_DB,
        help=f"app.db to update in place (default: {DEFAULT_DB})",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Exit non-zero instead of updating when the database is out of date",
    )
    args = parser.parse_args()
    return update_appdb(args.db, args.source.resolve(), args.python, args.check)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"error: {error}", file=sys.stderr)
        sys.exit(2)
