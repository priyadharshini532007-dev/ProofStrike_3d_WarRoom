/*
 * frontend/src/state/ui.ts - interface-only state (Zustand). Never holds agent or run data: that lives in the pure
 * reducer (src/state/warroom.ts), which only backend events change.
 *
 * Workflow phase:  IDLE -> INPUT_SELECTED -> VALIDATING -> RUNNING (the agent on stage = reducer `focus`, in the
 * backend's real order: Scout -> Battle Tactician -> Critic (-> Tactician revision -> Critic) -> Chief Reviewer ->
 * Proof Ledger) -> COMPLETED, or ERROR. `phaseOf` derives RUNNING/COMPLETED/ERROR from the reducer, so the UI can
 * never claim a stage the backend has not reported.
 */
import { create } from "zustand";
import type { AgentKey } from "../events/types";
import type { WarRoomState } from "./warroom";

export type LocalPhase = "IDLE" | "INPUT_SELECTED" | "VALIDATING";
export type Phase = LocalPhase | "RUNNING" | "COMPLETED" | "ERROR";

interface UiState {
  local: LocalPhase;
  dockOpen: boolean;
  /** an agent the user clicked to revisit; overrides the live focus for the camera and the holo panel */
  inspect: AgentKey | null;
  dashboard: boolean;
  setLocal: (p: LocalPhase) => void;
  setDock: (open: boolean) => void;
  setInspect: (a: AgentKey | null) => void;
  setDashboard: (v: boolean) => void;
}

export const useUi = create<UiState>((set) => ({
  local: "IDLE",
  dockOpen: true,
  inspect: null,
  dashboard: false,
  setLocal: (local) => set({ local }),
  setDock: (dockOpen) => set({ dockOpen }),
  setInspect: (inspect) => set({ inspect }),
  setDashboard: (dashboard) => set({ dashboard }),
}));

export function phaseOf(local: LocalPhase, s: WarRoomState): Phase {
  if (s.run.status === "running") return "RUNNING";
  if (s.run.status === "finished") return "COMPLETED";
  if (s.run.status === "error") return "ERROR";
  return local;
}
