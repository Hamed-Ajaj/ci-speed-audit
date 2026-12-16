// test/helpers/db.ts
import { MemDb } from "memdb-wasm";
export async function freshDb() {
  const db = await MemDb.create();
  await db.exec(SCHEMA_SQL);
  return db;
}
