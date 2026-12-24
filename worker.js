// Проверка SQL в браузере. Правила, диалекты и версия SQLFluff берутся из check_sql.py.
import { loadPyodide } from "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/pyodide.mjs";

const BRIDGE = `
import json
import check_sql
from sqlfluff.core import FluffConfig, Linter


def run(sql, name, fix):
    extra = "warnings = PRS\\n" if name in check_sql.PARSE_ERRORS_AS_WARNINGS else ""
    config = FluffConfig.from_string(
        check_sql.CONFIG.format(extra=f"dialect = {check_sql.DIALECTS[name]}\\n{extra}")
    )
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


run("SELECT 1;", check_sql.DEFAULT, False)
run
`;

const init = async () => {
  const response = await fetch("check_sql.py");
  if (!response.ok) throw new Error(`check_sql.py: ${response.status}`);
  const script = await response.text();
  const requirement = script.match(/sqlfluff==[\d.]+/)[0];
  postMessage({ type: "progress", text: "Загружаю Python…" });
  const pyodide = await loadPyodide();
  postMessage({ type: "progress", text: "Загружаю SQLFluff…" });
  await pyodide.loadPackage("micropip");
  await pyodide.pyimport("micropip").install(requirement);
  pyodide.FS.writeFile("check_sql.py", script);
  const run = await pyodide.runPythonAsync(BRIDGE);
  postMessage({ type: "ready", version: requirement.replace("==", " ") });
  return run;
};

const ready = init();
ready.catch((error) => postMessage({ type: "failed", text: String(error) }));

onmessage = async ({ data }) => {
  try {
    const run = await ready;
    postMessage({ type: "result", ...JSON.parse(run(data.sql, data.dialect, data.fix)) });
  } catch (error) {
    postMessage({ type: "error", text: String(error) });
  }
};
