/*
 * frontend/src/state/session.ts - the signed-in local profile (app/profiles.py). The session itself is an HttpOnly
 * cookie the browser sends automatically; this store only mirrors who is signed in and whether the dialog is open.
 */
import { create } from "zustand";
import { api, type Profile } from "../api";

interface SessionState {
  profile: Profile | null;
  loaded: boolean;
  dialog: boolean;
  setDialog: (v: boolean) => void;
  refresh: () => Promise<void>;
  signIn: (b: { name?: string; player_tag?: string; profile_id?: string }) => Promise<void>;
  signOut: () => Promise<void>;
}

export const useSession = create<SessionState>((set) => ({
  profile: null,
  loaded: false,
  dialog: false,
  setDialog: (dialog) => set({ dialog }),
  refresh: async () => {
    try { set({ profile: await api.session(), loaded: true }); } catch { set({ profile: null, loaded: true }); }
  },
  signIn: async (b) => { const profile = await api.signIn(b); set({ profile, dialog: false }); },
  signOut: async () => { await api.signOut(); set({ profile: null }); },
}));
