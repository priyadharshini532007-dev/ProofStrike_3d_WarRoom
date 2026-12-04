/*
 * frontend/src/events/schema.ts - validates every incoming envelope against contracts/events.schema.json
 * (the same file app/events.py validates with). Invalid events are dropped by the bus and counted, never reduced.
 */
import Ajv2020 from "ajv/dist/2020";
import addFormats from "ajv-formats";
import schema from "../../../contracts/events.schema.json";
import type { Envelope } from "./types";

const ajv = new Ajv2020({ allErrors: true, strict: false });
addFormats(ajv);
const validateFn = ajv.compile(schema as object);

export function validateEnvelope(env: unknown): { ok: true; env: Envelope } | { ok: false; errors: string[] } {
  if (validateFn(env)) return { ok: true, env: env as Envelope };
  return { ok: false, errors: (validateFn.errors ?? []).map((e) => `${e.instancePath || "<root>"} ${e.message}`) };
}
