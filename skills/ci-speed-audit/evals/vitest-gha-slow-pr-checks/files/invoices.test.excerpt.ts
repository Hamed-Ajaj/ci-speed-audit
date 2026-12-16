// src/db/invoices.test.ts (excerpt)
import { beforeEach, afterEach, it, expect } from "vitest";
import { freshDb } from "../../test/helpers/db";

let db;
beforeEach(async () => { db = await freshDb(); });
afterEach(async () => { await db.close(); });

it("issues an invoice", async () => { /* ... */ });
