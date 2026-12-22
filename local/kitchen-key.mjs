/**
 * Makes the key that opens a restaurant's order queue at http://localhost:3000/kitchen
 *
 *     npm run kitchen-key R001
 *
 * Twiggy Genie has to be running. The key is shown once, and an earlier one stops working.
 */
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const backend = path.join(path.dirname(here), "backend");
const inside =
  process.platform === "win32" ? "Scripts/python.exe" : "bin/python";
const password = readFileSync(path.join(here, "data-password"), "utf8").trim();
const { status } = spawnSync(
  path.join(backend, ".venv", inside),
  ["-m", "app.kitchen_key", ...process.argv.slice(2)],
  {
    cwd: backend,
    stdio: "inherit",
    env: {
      ...process.env,
      PYTHONUTF8: "1",
      DATABASE_URL: `postgresql://postgres:${password}@127.0.0.1:54329/twiggy`,
    },
  },
);
process.exit(status ?? 1);
