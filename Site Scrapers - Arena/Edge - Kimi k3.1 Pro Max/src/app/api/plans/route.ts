import { NextResponse } from "next/server";
import { desc } from "drizzle-orm";
import { db } from "@/db";
import { runPlans } from "@/db/schema";
import { buildCommand, configFor, connectors, type RunConfig } from "@/lib/connectors";

export const dynamic = "force-dynamic";

function cleanConfig(connectorSlug: string, value: unknown): RunConfig {
  const connector = connectors.find((item) => item.slug === connectorSlug);
  if (!connector) throw new Error("Unknown connector.");
  if (!value || typeof value !== "object" || Array.isArray(value)) throw new Error("A configuration object is required.");
  const input = value as Record<string, unknown>;
  const defaults = configFor(connector);
  const result = { ...defaults };
  for (const key of ["identifier", "displayName", "companiesFile", "keyword", "idsFile", "limit", "pages", "delay"] as const) {
    const item = input[key];
    if (item !== undefined && typeof item !== "string") throw new Error(`${key} must be text.`);
    if (typeof item === "string") result[key] = item.trim().slice(0, 500);
  }
  if (input.mode !== undefined && !["full", "list", "details"].includes(String(input.mode))) {
    throw new Error("Unknown run mode.");
  }
  if (input.mode !== undefined) result.mode = input.mode as RunConfig["mode"];
  return result;
}

export async function GET() {
  const plans = await db.select().from(runPlans).orderBy(desc(runPlans.createdAt)).limit(30);
  return NextResponse.json({ plans });
}

export async function POST(request: Request) {
  try {
    const body = await request.json() as { connectorSlug?: unknown; label?: unknown; config?: unknown };
    if (typeof body.connectorSlug !== "string") return NextResponse.json({ error: "Choose a connector." }, { status: 400 });
    const connector = connectors.find((item) => item.slug === body.connectorSlug);
    if (!connector) return NextResponse.json({ error: "Unknown connector." }, { status: 400 });
    const config = cleanConfig(connector.slug, body.config);
    const command = buildCommand(connector, config);
    const label = typeof body.label === "string" && body.label.trim()
      ? body.label.trim().slice(0, 100) : `${connector.name} collection`;
    const [plan] = await db.insert(runPlans).values({
      connectorSlug: connector.slug, label, config, command
    }).returning();
    return NextResponse.json({ plan }, { status: 201 });
  } catch (error) {
    return NextResponse.json({ error: error instanceof Error ? error.message : "Could not save this plan." }, { status: 400 });
  }
}
