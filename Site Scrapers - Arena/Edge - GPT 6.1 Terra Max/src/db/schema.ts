import { pgTable, serial, text, timestamp, varchar } from "drizzle-orm/pg-core";

// The Python connectors own the jobs in local SQLite. PostgreSQL stores only
// the companion dashboard's offline execution history.
export const connectorRuns = pgTable("connector_runs", {
  id: serial("id").primaryKey(),
  connector: varchar("connector", { length: 40 }).notNull(),
  action: varchar("action", { length: 20 }).notNull(),
  outcome: varchar("outcome", { length: 20 }).notNull(),
  output: text("output").notNull(),
  createdAt: timestamp("created_at", { withTimezone: true }).defaultNow().notNull(),
});
