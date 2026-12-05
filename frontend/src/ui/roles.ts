/*
 * frontend/src/ui/roles.ts - what each of the seven agents does, shown when you click its station on the cover page
 * and on the agent cards of the run page. Seven display names chosen by the
 * project owner 2026-12-05; the internal keys (scout, tactician, critic, reviewer, ledger) are unchanged. Describes the real backend code (agents/*.py, core/ledger.py).
 */
import type { AgentKey } from "../events/types";

export interface Role { name: string; short: string; does: string[]; input: string; output: string; guard: string }

export const ROLES: Record<AgentKey, Role> = {
  scout: {
    name: "ARCHER",
    short: "Reads the screenshot and maps the base",
    does: [
      "Blurs names, chat and resources before anything else",
      "Runs the building detector on your screenshot (or the sharpest video frame)",
      "Fits the 44×44 grid and places every building on its tile",
      "Draws each defence's range ring from the Rules Pack",
    ],
    input: "Your screenshot or video, Town Hall level, optional corner taps",
    output: "Facts: building, tile, confidence (low-confidence ones hidden, unsure ones flagged)",
    guard: "Only detections become facts; nothing is guessed",
  },
  trapper: {
    name: "MINER",
    short: "Estimates where hidden traps could be",
    does: [
      "Looks for enclosed empty pockets in the base ARCHER mapped",
      "Scores each by enclosure, closeness to the core and to a defence",
      "Names the facts behind every zone",
    ],
    input: "ARCHER's placed buildings",
    output: "Inferred trap zones: high, medium or low, with evidence",
    guard: "Inferred, never observed; the score is a ranking, not a probability",
  },
  timing: {
    name: "CLOCKTOWER",
    short: "Puts the attack in order and on the clock",
    does: [
      "Groups deployments into phases",
      "Records what each step depends on",
      "Replans the rest when the battle runs late or early",
    ],
    input: "GRAND WARDEN's attack",
    output: "A deployment timeline",
    guard: "Times come from the Proofstrike game model; they are a plan, not a promise",
  },
  tactician: {
    name: "GRAND WARDEN",
    short: "Proposes the attack plan as typed claims",
    does: [
      "Reads the recorded facts only",
      "Writes each idea as one of 7 typed claim templates (count, exposure, path crosses, …)",
      "Cites the exact facts each claim depends on",
      "Revises a claim once if HEADHUNTER brings evidence against it",
    ],
    input: "ARCHER's facts and the Rules Pack",
    output: "Typed, cited claims",
    guard: "An answer that breaks the schema is dropped, not repaired",
  },
  critic: {
    name: "HEADHUNTER",
    short: "Attacks every claim before it can be accepted",
    does: [
      "Checks each claim against the Rules Pack",
      "Traces attack paths with an approximate A* path model",
      "Raises objections with the rule or trace as evidence",
    ],
    input: "GRAND WARDEN's claims and the facts they cite",
    output: "Objections (rule checks, path traces)",
    guard: "Path traces are labelled approximate: our model, not the game's troop AI",
  },
  reviewer: {
    name: "GUARDIAN",
    short: "Recomputes every claim and gives the verdict",
    does: [
      "Recomputes each claim in code from the cited facts",
      "Asks a second model from another provider to check it independently",
      "Rules each claim accepted, struck or disputed",
    ],
    input: "Claims, objections and facts",
    output: "One verdict per claim, with the reason",
    guard: "Accepted only if the code agrees AND the second model agrees",
  },
  ledger: {
    name: "SCRIBE",
    short: "Keeps the Proof Ledger: seals everything into a tamper-evident record",
    does: [
      "Writes every fact, claim, objection and verdict as a hash-chained line",
      "Seals the run with a receipt hash",
      "Verifies the whole chain; your final decision is written here too",
    ],
    input: "Every record the other agents produce",
    output: "Receipt hash and chain verification",
    guard: "Proves the record was not changed later; it does not prove the facts were right",
  },
};
