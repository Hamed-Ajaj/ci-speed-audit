// src/db/ledger.test.ts
import { beforeEach, it } from "vitest";
import { freshDb } from "../../test/helpers/db";
let db;
beforeEach(async () => { db = await freshDb(); });
it("posts an entry", async () => { /* ... */ });
// ... 139 more tests
