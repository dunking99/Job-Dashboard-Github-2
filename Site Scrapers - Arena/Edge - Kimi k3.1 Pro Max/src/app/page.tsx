import { desc } from "drizzle-orm";
import { db } from "@/db";
import { runPlans } from "@/db/schema";
import ControlRoom, { type SavedPlan } from "@/components/control-room";

export const dynamic = "force-dynamic";

export default async function HomePage() {
  const rows = await db.select().from(runPlans).orderBy(desc(runPlans.createdAt)).limit(30);
  const plans: SavedPlan[] = rows.map((plan) => ({
    ...plan,
    createdAt: plan.createdAt.toISOString()
  }));
  return <ControlRoom initialPlans={plans} />;
}
