import { readFile } from "node:fs/promises";
import path from "node:path";
import { connectors } from "@/lib/connectors";

export async function GET(_request: Request, { params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  const connector = connectors.find((item) => item.slug === slug);
  if (slug !== "common" && !connector) return new Response("Unknown connector", { status: 404 });
  const fileName = slug === "common" ? "common.py" : `${slug}.py`;
  const relative = slug === "common" ? "connectors/common.py" : `connectors/${slug}/${fileName}`;
  const root = path.resolve(process.cwd(), "connectors");
  const target = path.resolve(process.cwd(), relative);
  if (!target.startsWith(root + path.sep)) return new Response("Invalid path", { status: 400 });
  try {
    const source = await readFile(target, "utf8");
    return new Response(source, {
      headers: {
        "Content-Type": "text/x-python; charset=utf-8",
        "Content-Disposition": `attachment; filename="${fileName}"`,
        "Cache-Control": "no-store"
      }
    });
  } catch {
    return new Response("Connector file is not available", { status: 404 });
  }
}
