/**
 * Runs the whole project on this computer, without Docker or an installed PostgreSQL:
 *
 *     cd local && npm install && npm start
 *
 * The database is kept in local/data. Settings, such as GEMINI_API_KEY, go in the .env file in the
 * project folder. Press Ctrl+C to stop everything.
 */
import { spawn, spawnSync } from "node:child_process";
import { existsSync, readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { randomBytes } from "node:crypto";
import net from "node:net";
import path from "node:path";
import { fileURLToPath } from "node:url";
import EmbeddedPostgres from "embedded-postgres";

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.dirname(here);
const windows = process.platform === "win32";
const [DB, API, WEB] = [54329, 8000, 3000];
const children = [];
let database;
let stopping = false;

function say(text) {
  console.log(`\n== ${text}`);
}

/** Wait for a command to finish. */
function run(command, args, options = {}) {
  const result = spawnSync(command, args, {
    stdio: "inherit",
    shell: windows && !path.isAbsolute(command),
    ...options,
  });
  if (result.status !== 0)
    throw new Error(`"${command} ${args.join(" ")}" failed`);
}

function works(command, args) {
  return (
    spawnSync(command, args, { stdio: "ignore", shell: windows }).status === 0
  );
}

/** uv installs Python 3.13 and the packages. If it is missing, keep a copy inside this folder. */
function findUv() {
  if (works("uv", ["--version"])) return "uv";
  const own = path.join(here, "tools", windows ? "Scripts/uv.exe" : "bin/uv");
  if (!existsSync(own)) {
    const python = ["python", "python3", "py"].find((name) =>
      works(name, ["--version"]),
    );
    if (!python)
      throw new Error("Install uv first: https://docs.astral.sh/uv/");
    say("Getting uv, which installs the Python packages");
    run(python, ["-m", "venv", "tools"], { cwd: here });
    const pip = path.join("tools", windows ? "Scripts" : "bin", "python");
    run(pip, ["-m", "pip", "install", "--quiet", "uv"], { cwd: here });
  }
  return own;
}

function free(port) {
  return new Promise((resolve) => {
    const probe = net.connect({ port, host: "127.0.0.1" });
    probe.once("connect", () => (probe.destroy(), resolve(false)));
    probe.once("error", () => resolve(true));
  });
}

/** Start something that keeps running. If it ends by itself, everything stops. */
function keep(name, command, args, options) {
  const child = spawn(command, args, { stdio: "inherit", ...options });
  children.push(child);
  child.on(
    "error",
    (error) => void stop(`${name} could not start: ${error.message}`),
  );
  child.on("exit", () => void stop(`${name} stopped`));
}

async function answers(url, seconds) {
  for (let i = 0; i < seconds * 2 && !stopping; i++) {
    try {
      if ((await fetch(url)).ok) return;
    } catch {
      // not up yet
    }
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
  if (!stopping) throw new Error(`${url} did not answer`);
}

async function stop(reason) {
  if (stopping) return;
  stopping = true;
  say(reason ? `${reason}. Stopping.` : "Stopping");
  for (const child of children) {
    if (child.exitCode !== null || !child.pid) continue;
    if (windows)
      spawnSync("taskkill", ["/pid", String(child.pid), "/T", "/F"], {
        stdio: "ignore",
      });
    else child.kill("SIGTERM");
  }
  await database?.stop().catch(() => {});
  process.exit(reason ? 1 : 0);
}

async function main() {
  for (const [port, name] of [
    [DB, "database"],
    [API, "backend"],
    [WEB, "web app"],
  ]) {
    if (!(await free(port)))
      throw new Error(`Port ${port}, for the ${name}, is already in use`);
  }

  const data = path.join(here, "data");
  const secret = path.join(here, "data-password");
  if (!existsSync(secret)) {
    writeFileSync(secret, randomBytes(24).toString("hex"), { mode: 0o600 });
  }
  const password = readFileSync(secret, "utf8").trim();
  database = new EmbeddedPostgres({
    databaseDir: data,
    user: "postgres",
    password,
    port: DB,
    persistent: true,
    initdbFlags: ["--encoding=UTF8", "--locale=C"],
    postgresFlags: ["-c", "listen_addresses=127.0.0.1"],
    onLog: () => {},
  });
  say("Starting the database");
  const isNew = !existsSync(path.join(data, "PG_VERSION"));
  if (isNew) {
    mkdirSync(data, { recursive: true });
    await database.initialise();
  }
  await database.start();
  const client = database.getPgClient();
  await client.connect();
  const found = await client.query(
    "SELECT 1 FROM pg_database WHERE datname = 'twiggy'",
  );
  await client.end();
  if (!found.rowCount) await database.createDatabase("twiggy");

  const backend = path.join(root, "backend");
  const env = {
    ...process.env,
    DATABASE_URL: `postgresql://postgres:${password}@127.0.0.1:${DB}/twiggy`,
    PORT: String(API),
    PYTHONUTF8: "1",
  };
  const uv = findUv();
  say("Installing the backend");
  run(uv, ["sync", "--frozen", "--no-dev"], { cwd: backend, env });
  const python = path.join(
    backend,
    ".venv",
    windows ? "Scripts/python.exe" : "bin/python",
  );
  say("Preparing the data");
  const once = { cwd: backend, env, shell: false };
  run(python, ["-m", "alembic", "upgrade", "head"], once);
  const ingest = ["-m", "app.ingest", "--data-dir", "../data/raw"];
  run(python, [...ingest, "--report-dir", path.join(here, "reports")], once);

  const frontend = path.join(root, "frontend");
  if (!existsSync(path.join(frontend, "node_modules", "next"))) {
    say("Installing the web app");
    run("npm", ["ci", "--no-audit", "--no-fund"], { cwd: frontend });
  }
  say("Starting the backend and the web app");
  const serve = [
    "-m",
    "uvicorn",
    "app.main:app",
    "--port",
    String(API),
    "--no-access-log",
  ];
  keep("The backend", python, serve, { cwd: backend, env });
  const next = path.join("node_modules", "next", "dist", "bin", "next");
  keep(
    "The web app",
    process.execPath,
    [next, "dev", "-H", "localhost", "-p", String(WEB)],
    {
      cwd: frontend,
      env: {
        ...process.env,
        BACKEND_URL: `http://127.0.0.1:${API}`,
        NEXT_TELEMETRY_DISABLED: "1",
      },
    },
  );
  await answers(`http://127.0.0.1:${API}/readyz`, 60);
  await answers(`http://localhost:${WEB}/welcome`, 90);
  if (!stopping)
    say(`Ready. Open http://localhost:${WEB}\n   Press Ctrl+C to stop.`);
}

process.on("SIGINT", () => void stop());
process.on("SIGTERM", () => void stop());
main().catch((error) => stop(error.message));
