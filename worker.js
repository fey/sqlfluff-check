// Проверка SQL в браузере. Правила, диалекты и версия SQLFluff берутся из check_sql.py.
// Версию Pyodide отсюда же берёт install.py.
const CDN = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";
const LOCAL = new URL(".deps/web/", self.location.href).href;

const BRIDGE = `
import json
import check_sql
from sqlfluff.core import FluffConfig, Linter


def run(sql, name, fix):
    config = FluffConfig.from_string(check_sql.make_config(name))
    if not sql.endswith("\\n"):
        sql += "\\n"
    linted = Linter(config=config).lint_string(sql, fix=fix)
    found = linted.get_violations(filter_warning=False)
    # Как и команда sqlfluff fix, не правим то, что не удалось разобрать.
    broken = any(v.rule_code() in ("PRS", "LXR", "TMP") for v in found)
    fixed = linted.fix_string()[0] if fix and not broken else None
    if fixed is not None:
        found = Linter(config=config).lint_string(fixed).get_violations(filter_warning=False)
    return json.dumps({
        "fixed": fixed,
        "broken": broken,
        "violations": [
            {
                "code": v.rule_code(),
                "line": v.line_no,
                "pos": v.line_pos,
                "text": v.desc(),
                "warning": bool(getattr(v, "warning", False)),
            }
            for v in found
        ],
    })


run
`;

const PREPARE = `
import sys, sysconfig
sys.dont_write_bytecode = False  # скомпилированный код попадёт в кеш
sysconfig.get_paths()["purelib"]
`;

// Pygments и diff_cover нужны только командной строке SQLFluff.
const PACK = `
import tarfile, sysconfig
skip = ("./pygments", "./diff_cover")
with tarfile.open("/tmp/packages.tar", "w") as tar:
    tar.add(sysconfig.get_paths()["purelib"], ".",
            filter=lambda item: None if item.name in skip else item)
`;

const CACHE = "sqlfluff-check";

// Кеш хранит распакованные пакеты и только ускоряет запуск.
// Если браузер его не даёт, пакеты ставятся заново.
const readCache = async (key) => {
  try {
    const hit = await (await caches.open(CACHE)).match(key);
    return hit && (await hit.arrayBuffer());
  } catch {
    return undefined;
  }
};
const clearCache = () => caches.delete(CACHE).catch(() => {});

const saveCache = async (key, pyodide, run) => {
  try {
    for (const dialect of ["postgres", "flink", "prostore"]) run("SELECT 1;", dialect, false);
    pyodide.runPython(PACK);
    const packages = pyodide.FS.readFile("/tmp/packages.tar");
    pyodide.FS.unlink("/tmp/packages.tar");
    await clearCache();
    await (await caches.open(CACHE)).put(key, new Response(packages));
  } catch (error) {
    console.warn("Кеш не сохранён", error);
  }
};

// Что скачал install.py и файл правил рядом с программой. На опубликованной странице их нет.
const isLocal = ["127.0.0.1", "localhost"].includes(self.location.hostname);
const readUserConfig = async () => {
  if (!isLocal) return undefined;
  const response = await fetch("sql-check.cfg", { cache: "no-cache" });
  return response.ok ? new Uint8Array(await response.arrayBuffer()) : undefined;
};
const readManifest = async () => {
  if (!isLocal) return undefined;
  const response = await fetch(`${LOCAL}manifest.json`, { cache: "no-cache" });
  return response.ok ? response.json() : undefined;
};

const init = async () => {
  postMessage({ type: "progress", text: "Запускаю Python…" });
  const [response, manifest, userConfig] = await Promise.all([
    fetch("check_sql.py", { cache: "no-cache" }),
    readManifest(),
    readUserConfig(),
  ]);
  if (!response.ok) throw new Error(`check_sql.py: ${response.status}`);
  const script = await response.text();
  const requirement = script.match(/sqlfluff==[\d.]+/)[0];
  if (manifest && (manifest.requirement !== requirement || manifest.cdn !== CDN)) {
    throw new Error("Версии в .deps/ устарели, запустите ещё раз: uv run install.py");
  }
  const { loadPyodide, version } = await import(`${manifest ? LOCAL : CDN}pyodide.mjs`);
  const pyodide = await loadPyodide();
  const key = `packages/${version}/${requirement}.tar`;

  postMessage({ type: "progress", text: "Загружаю SQLFluff…" });
  const extractDir = pyodide.runPython(PREPARE);
  const packages = manifest ? undefined : await readCache(key);
  if (manifest) {
    await pyodide.loadPackage(manifest.wheels.map((name) => LOCAL + name));
  } else if (packages) {
    pyodide.unpackArchive(packages, "tar", { extractDir });
  } else {
    await pyodide.loadPackage("micropip");
    await pyodide.pyimport("micropip").install(requirement);
  }
  pyodide.FS.writeFile("check_sql.py", script);
  if (userConfig?.length) pyodide.FS.writeFile("sql-check.cfg", userConfig);
  const run = await pyodide.runPythonAsync(BRIDGE);
  postMessage({ type: "ready", version: requirement.replace("==", " ") });
  // Небольшая пауза, чтобы не задерживать первую проверку.
  if (!manifest && !packages) setTimeout(() => saveCache(key, pyodide, run), 1500);
  return run;
};

const ready = init();
ready.catch(async (error) => {
  await clearCache();
  postMessage({ type: "failed", text: String(error) });
});

onmessage = async ({ data }) => {
  const run = await ready.catch(() => undefined);
  if (!run) return;
  try {
    postMessage({ type: "result", ...JSON.parse(run(data.sql, data.dialect, data.fix)) });
  } catch (error) {
    postMessage({ type: "error", text: String(error) });
  }
};
