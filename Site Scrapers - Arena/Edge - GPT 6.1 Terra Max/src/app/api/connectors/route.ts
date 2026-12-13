import { db } from "@/db";
import { connectorRuns } from "@/db/schema";
import { connectorById } from "@/lib/connectors";
import { desc } from "drizzle-orm";
import { execFile } from "node:child_process";
import { existsSync } from "node:fs";
import path from "node:path";
import { NextResponse } from "next/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const python = process.env.PYTHON_EXECUTABLE || (process.platform === "win32" ? "python" : "python3");
const root = () => /*turbopackIgnore: true*/ process.cwd();

function runPython(args: string[], timeout = 30_000): Promise<{ output: string; ok: boolean }> {
  return new Promise((resolve) => {
    execFile(python, args, { cwd: root(), timeout, maxBuffer: 2 * 1024 * 1024, windowsHide: true }, (error, stdout, stderr) => {
      const output = [stdout.trim(), stderr.trim(), error && !stdout && !stderr ? error.message : ""].filter(Boolean).join("\n");
      resolve({ output: output || (error ? "The Python process did not provide output." : "Completed."), ok: !error });
    });
  });
}

export async function GET() {
  try {
    const [runs, parser] = await Promise.all([
      db.select().from(connectorRuns).orderBy(desc(connectorRuns.createdAt), desc(connectorRuns.id)).limit(30),
      runPython(["-c", "import bs4"], 5000),
    ]);
    return NextResponse.json({
      prerequisites: { common: existsSync(path.join(root(), "common.py")), beautifulSoup: parser.ok },
      runs,
    });
  } catch (error) {
    console.error("Could not read connector history", error);
    return NextResponse.json({ error: "Could not read execution history." }, { status: 500 });
  }
}

export async function POST(request: Request) {
  let body: unknown;
  try { body = await request.json(); }
  catch { return NextResponse.json({ error: "Expected a JSON request." }, { status: 400 }); }
  if (!body || typeof body !== "object") return NextResponse.json({ error: "Invalid request." }, { status: 400 });
  const { id, action } = body as { id?: unknown; action?: unknown };
  if (typeof id !== "string" || !connectorById(id) || (action !== "selftest" && action !== "demo")) {
    return NextResponse.json({ error: "Unknown connector or offline action." }, { status: 400 });
  }
  const file = path.join(root(), "connectors", `${id}.py`);
  if (!existsSync(file)) return NextResponse.json({ error: "Connector file was not found." }, { status: 404 });
  // Both actions use embedded fake fetchers. No live crawl or arbitrary argument is exposed.
  const args = action === "selftest" ? [file, "--selftest"] : [file, "--demo", "--limit", "1"];
  const result = await runPython(args);
  try {
    const [run] = await db.insert(connectorRuns).values({
      connector: id,
      action,
      outcome: result.ok ? "passed" : "failed",
      output: result.output,
    }).returning();
    return NextResponse.json({ run });
  } catch (error) {
    console.error("Could not save connector history", error);
    return NextResponse.json({ error: "The check ran, but its history could not be saved.", output: result.output }, { status: 500 });
  }
}
