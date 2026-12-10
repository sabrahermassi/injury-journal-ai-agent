import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { z } from "zod";
import { AskRequest } from "../src/ask-notes/schemas.js";
import { AssistantRequest, ConfirmRequest } from "../src/assistant/schemas.js";
import { SearchRequest } from "../src/semantic-search/schemas.js";

// The contract between this API and Python: every body Zod accepts must also pass Python's model.
// Otherwise a user's mistake is a 422 from Python, which this API reports as a 502 "not available".
// python-requests.json is written by `uv run python -m app.core.contract` (a Python test keeps it current).

type Schema = { [key: string]: any };

const python: Record<string, Schema> = JSON.parse(
  readFileSync(new URL("./python-requests.json", import.meta.url), "utf-8"),
);

const FORWARDED: Record<string, z.ZodType> = { SearchRequest, AskRequest, AssistantRequest, ConfirmRequest };

/** Follow a $ref into $defs, and from "X or null" keep X. */
function resolve(node: Schema, defs: Schema): Schema {
  if (node.$ref) return resolve(defs[node.$ref.split("/").pop()], defs);
  if (node.anyOf) return resolve(node.anyOf.find((option: Schema) => option.type !== "null") ?? {}, defs);
  return node;
}

const atMost = (zod: number | undefined, py: number | undefined) => py === undefined || (zod !== undefined && zod <= py);
const atLeast = (zod: number | undefined, py: number | undefined) =>
  py === undefined || (zod !== undefined && zod >= py);

/** Where a body Zod accepts could fail Python: unknown fields, missing required fields, looser limits. */
function mismatches(path: string, zodNode: Schema, pyNode: Schema, zodDefs: Schema, pyDefs: Schema): string[] {
  const zod = resolve(zodNode, zodDefs);
  const py = resolve(pyNode, pyDefs);
  const found: string[] = [];
  if (py.properties) {
    const zodProperties: Schema = zod.properties ?? {};
    for (const key of Object.keys(zodProperties)) {
      if (!(key in py.properties)) {
        if (py.additionalProperties === false) found.push(`${path}.${key}: Python rejects this unknown field`);
        continue;
      }
      found.push(...mismatches(`${path}.${key}`, zodProperties[key], py.properties[key], zodDefs, pyDefs));
    }
    for (const key of py.required ?? []) {
      if (!(zod.required ?? []).includes(key)) found.push(`${path}.${key}: required by Python, optional in Zod`);
    }
  }
  if (!atMost(zod.maxLength, py.maxLength)) found.push(`${path}: Zod max length must be <= ${py.maxLength}`);
  if (!atLeast(zod.minLength, py.minLength)) found.push(`${path}: Zod min length must be >= ${py.minLength}`);
  if (!atMost(zod.maxItems, py.maxItems)) found.push(`${path}: Zod max items must be <= ${py.maxItems}`);
  if (!atLeast(zod.minItems, py.minItems)) found.push(`${path}: Zod min items must be >= ${py.minItems}`);
  if (!atMost(zod.maximum, py.maximum)) found.push(`${path}: Zod maximum must be <= ${py.maximum}`);
  if (!atLeast(zod.minimum, py.minimum)) found.push(`${path}: Zod minimum must be >= ${py.minimum}`);
  return found;
}

function check(zodSchema: z.ZodType, pySchema: Schema): string[] {
  const zod = z.toJSONSchema(zodSchema, { io: "input" }) as Schema;
  return mismatches("body", zod, pySchema, zod.$defs ?? {}, pySchema.$defs ?? {});
}

describe("the bodies this API forwards pass Python's request models", () => {
  it("covers every forwarded schema", () => {
    expect(Object.keys(python).sort()).toEqual(Object.keys(FORWARDED).sort());
  });

  for (const [name, schema] of Object.entries(FORWARDED)) {
    it(name, () => {
      expect(check(schema, python[name])).toEqual([]);
    });
  }

  it("catches a field Python doesn't know and a missing limit", () => {
    const loose = z.object({ query: z.string().min(1), debug: z.boolean().optional() });
    expect(check(loose, python.SearchRequest)).toEqual([
      "body.query: Zod max length must be <= 1000",
      "body.debug: Python rejects this unknown field",
    ]);
  });
});
