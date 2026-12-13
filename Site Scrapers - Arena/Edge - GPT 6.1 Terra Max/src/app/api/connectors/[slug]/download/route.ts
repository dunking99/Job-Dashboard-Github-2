import { connectorById } from "@/lib/connectors";
import { readFile } from "node:fs/promises";
import path from "node:path";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(_request: Request, context: { params: Promise<{ slug: string }> }) {
  const { slug } = await context.params;
  if (!connectorById(slug)) return new Response("Unknown connector", { status: 404 });
  try {
    const source = await readFile(path.join(/*turbopackIgnore: true*/ process.cwd(), "connectors", `${slug}.py`), "utf8");
    return new Response(source, {
      headers: {
        "Content-Type": "text/x-python; charset=utf-8",
        "Content-Disposition": `attachment; filename="${slug}.py"`,
        "Cache-Control": "no-store",
      },
    });
  } catch {
    return new Response("Connector file not found", { status: 404 });
  }
}
