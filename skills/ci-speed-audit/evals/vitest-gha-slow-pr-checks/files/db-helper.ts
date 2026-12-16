// test/helpers/db.ts - used by every src/db/*.test.ts
import { EmbeddedPostgres } from "embedded-pg-wasm";
import { applyMigrations } from "../../src/db/migrate";

// Each test gets a brand new database so tests can't see each other's rows.
export async function freshDb() {
  const db = await EmbeddedPostgres.create();   // boots a WASM Postgres
  await applyMigrations(db);                     // ~180 SQL migrations
  return db;
}
