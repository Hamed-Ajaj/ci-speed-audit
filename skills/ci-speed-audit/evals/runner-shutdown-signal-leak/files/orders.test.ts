// src/db/orders.test.ts
import { beforeEach, afterEach, it } from "vitest";
import { freshDb } from "../../test/helpers/db";
let db;
beforeEach(async () => { db = await freshDb(); });
afterEach(async () => { await db.close(); });
it("creates an order", async () => { /* ... */ });
