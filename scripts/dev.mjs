/** Start the two local services together. Ctrl+C stops both process trees. */
import { spawn, spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const web = path.join(root, "web");
const python = process.env.PYTHON_EXECUTABLE || path.join(root, ".venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
const next = path.join(web, "node_modules/next/dist/bin/next");
if (!existsSync(python) || !existsSync(next)) {
  console.error("Dependencies are missing. Follow the Node.js dashboard setup in README.md first.");
  process.exit(1);
}
const production = process.argv.includes("--production");
const children = [];
let stopping = false;
function stop(code = 0) {
  if (stopping) return;
  stopping = true;
  for (const child of children) {
    if (!child.pid || child.exitCode !== null) continue;
    if (process.platform === "win32") spawnSync("taskkill", ["/PID", String(child.pid), "/T", "/F"], { windowsHide: true, stdio: "ignore" });
    else child.kill("SIGTERM");
  }
  process.exitCode = code;
}
function launch(command, args, cwd) {
  const child = spawn(command, args, { cwd, stdio: "inherit", windowsHide: true, env: { ...process.env, NEXT_TELEMETRY_DISABLED: "1" } });
  children.push(child);
  child.once("error", error => { console.error(error.message); stop(1); });
  child.once("exit", code => { if (!stopping) stop(code || 0); });
}
process.once("SIGINT", () => stop());
process.once("SIGTERM", () => stop());
launch(python, ["-m", "uvicorn", "api.main:app", "--host", "127.0.0.1", "--port", "8000"], root);
launch(process.execPath, [next, production ? "start" : "dev", "--hostname", "127.0.0.1", "--port", "3000"], web);
console.log("\nSolara dashboard: http://127.0.0.1:3000\nPython API docs: http://127.0.0.1:8000/docs\nCtrl+C stops both services.\n");
