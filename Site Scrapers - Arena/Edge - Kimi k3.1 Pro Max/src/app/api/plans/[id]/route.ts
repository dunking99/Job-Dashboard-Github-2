import { NextResponse } from "next/server";
import { eq } from "drizzle-orm";
import { db } from "@/db";
import { runPlans } from "@/db/schema";

export async function DELETE(_request: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!/^[0-9a-f-]{36}$/i.test(id)) return NextResponse.json({ error: "Invalid plan id." }, { status: 400 });
  const deleted = await db.delete(runPlans).where(eq(runPlans.id, id)).returning({ id: runPlans.id });
  if (!deleted.length) return NextResponse.json({ error: "Plan not found." }, { status: 404 });
  return NextResponse.json({ ok: true });
}
