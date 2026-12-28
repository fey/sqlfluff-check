#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Собирает программу для текущей системы в dist/: uv run build.py

Под чужую систему PyInstaller не собирает, остальные сборки делает GitHub Actions.
"""

import json
import platform
import shutil
import subprocess
import sys

import check_sql
import install

PYTHON = "3.13"
PYINSTALLER = "pyinstaller==6.22.3"
NAME = "sql-check"
SYSTEMS = {"Windows": "windows", "Linux": "linux", "Darwin": "macos"}
MACHINES = {"amd64": "x64", "x86_64": "x64", "arm64": "arm64", "aarch64": "arm64"}


def main():
    if code := install.main():
        return code
    root, dist, work = install.ROOT, install.ROOT / "dist", install.ROOT / ".deps" / "build"
    requirement = json.loads((install.WEB / "manifest.json").read_text(encoding="utf-8"))["requirement"]

    page = work / "page"
    shutil.rmtree(page, ignore_errors=True)
    shutil.copytree(install.WEB, page / ".deps" / "web")
    for name in ("index.html", "worker.js", "check_sql.py"):
        shutil.copy(root / name, page)

    print("Собираю программу…", flush=True)
    subprocess.run(
        [install.UV, "run", "--quiet", "--no-project", "--python", PYTHON,
         "--with", PYINSTALLER, "--with", requirement,
         "pyinstaller", "--noconfirm", "--clean", "--log-level", "ERROR", "--name", NAME,
         "--distpath", str(dist), "--workpath", str(work), "--specpath", str(work),
         "--collect-all", "sqlfluff", "--copy-metadata", "sqlfluff",
         "--python-option", "X utf8_mode=1",
         "--add-data", f"{page}:page", str(root / "app.py")],
        check=True, cwd=root,
    )
    example = "# Чтобы включить свои правила, переименуйте файл в sql-check.cfg\n" + check_sql.CONFIG
    (dist / NAME / "sql-check.example.cfg").write_text(example, encoding="utf-8")
    system = platform.system()
    target = f"{NAME}-{SYSTEMS[system]}-{MACHINES[platform.machine().lower()]}"
    archive = shutil.make_archive(
        str(dist / target), "zip" if system == "Windows" else "gztar", root_dir=dist, base_dir=NAME
    )
    print(f"Готово: {archive}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
