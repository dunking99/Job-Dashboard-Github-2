import { jsonb, pgTable, text, timestamp, uuid } from "drizzle-orm/pg-core";
import type { RunConfig } from "@/lib/connectors";

export const runPlans = pgTable("run_plans", {
  id: uuid("id").primaryKey().defaultRandom(),
  connectorSlug: text("connector_slug").notNull(),
  label: text("label").notNull(),
  config: jsonb("config").$type<RunConfig>().notNull(),
  command: text("command").notNull(),
  createdAt: timestamp("created_at", { withTimezone: true }).notNull().defaultNow()
});
