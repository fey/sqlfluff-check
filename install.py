#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Скачивает всё нужное в .deps/ внутри проекта: uv run install.py

После этого проверка и страница работают без интернета.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
WEB = ROOT / ".deps" / "web"
UV = os.environ.get("UV", "uv")
PYODIDE_FILES = ["pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip"]


def download(url, sha256=None):
    with urlopen(url, timeout=60) as response:
        data = response.read()
    if sha256 and hashlib.sha256(data).hexdigest() != sha256:
        raise ValueError(f"Не совпала контрольная сумма: {url}")
    return data


def normalize(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def resolve(requirement, python, packages):
    """Подбирает зависимости. Версии пакетов из поставки Pyodide берутся как есть."""
    constraints = WEB.parent / "constraints.txt"
    constraints.write_text(
        "".join(f"{name}=={item['version']}\n" for name, item in packages.items()), encoding="utf-8"
    )
    try:
        result = subprocess.run(
            [UV, "pip", "compile", "-", "--quiet", "--no-header", "--no-annotate",
             "--constraints", str(constraints), "--python-version", python, "--no-python-downloads"],
            input=requirement, stdout=subprocess.PIPE, text=True, check=True, cwd=ROOT,
        )
    finally:
        constraints.unlink()
    return re.findall(r"^([\w.-]+)==([^\s;]+)", result.stdout, re.M)


def find_wheel(name, version, packages, cdn):
    if name in packages:
        item = packages[name]
        return item["file_name"], cdn + item["file_name"], item["sha256"]
    info = json.loads(download(f"https://pypi.org/pypi/{name}/{version}/json"))
    for item in info["urls"]:
        if item["filename"].endswith("-none-any.whl"):
            return item["filename"], item["url"], item["digests"]["sha256"]
    raise ValueError(f"У {name} {version} нет сборки для браузера")


def install_web(requirement, cdn):
    shutil.rmtree(WEB, ignore_errors=True)
    WEB.mkdir(parents=True)
    lock_data = download(cdn + "pyodide-lock.json")
    (WEB / "pyodide-lock.json").write_bytes(lock_data)
    lock = json.loads(lock_data)
    packages = {
        normalize(name): item for name, item in lock["packages"].items()
        if item["package_type"] == "package" and item["file_name"].endswith(".whl")
    }
    pins = resolve(requirement, lock["info"]["python"], packages)

    def save(name, url, sha256=None):
        (WEB / name).write_bytes(download(url, sha256))
        return name

    def save_wheel(pin):
        return save(*find_wheel(normalize(pin[0]), pin[1], packages, cdn))

    with ThreadPoolExecutor(8) as pool:
        core = pool.map(lambda name: save(name, cdn + name), PYODIDE_FILES)
        wheels = list(pool.map(save_wheel, pins))
        list(core)
    # Манифест пишется последним: без него страница считает установку незаконченной.
    manifest = {"requirement": requirement, "cdn": cdn, "wheels": wheels}
    (WEB / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")  # в Windows вывод в файл или конвейер идёт в другой кодировке
    requirement = re.search(r"sqlfluff==[\d.]+", (ROOT / "check_sql.py").read_text(encoding="utf-8")).group()
    cdn = re.search(r'CDN = "([^"]+)"', (ROOT / "worker.js").read_text(encoding="utf-8")).group(1)
    try:
        print("Ставлю SQLFluff для командной строки…", flush=True)
        subprocess.run([UV, "sync", "--quiet", "--script", "check_sql.py"], check=True, cwd=ROOT)
        print("Скачиваю Python и SQLFluff для страницы…", flush=True)
        install_web(requirement, cdn)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Установка не закончена: {error}", file=sys.stderr)
        return 1
    print("Готово, всё лежит в .deps/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
