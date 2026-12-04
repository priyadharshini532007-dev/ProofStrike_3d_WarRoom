/*
 * frontend/src/ui/ProfileChip.tsx - who is signed in, and the profile picker (REQ-MP-010, REQ-MP-021).
 * In:  GET /api/session, GET /api/profiles; POST /api/session {profile_id} or {name, player_tag?}.
 * A profile is a local display name and, optionally, a player tag used only as a reference id. Proofstrike never asks
 * for a password, e-mail, one-time code or game login, and never signs in to the game.
 */
import { useCallback, useEffect, useState } from "react";
import { api, type Profile } from "../api";
import { useSession } from "../state/session";
import { useDialog } from "./a11y";

export function ProfileChip() {
  const { profile, loaded, refresh, setDialog, signOut } = useSession();
  useEffect(() => { void refresh(); }, [refresh]);
  return (
    <>
      <div className="pchip" role="group" aria-label="Signed-in profile">
        {profile ? (
          <>
            <span className="pchip-dot" aria-hidden="true" /> <b>{profile.name}</b>{profile.player_tag && <small> {profile.player_tag}</small>}
            <button onClick={() => setDialog(true)} aria-label="Switch profile">switch</button>
            <button onClick={() => void signOut()}>sign out</button>
          </>
        ) : (
          <button className="pchip-in" onClick={() => setDialog(true)} disabled={!loaded}>{loaded ? "Choose a profile" : "…"}</button>
        )}
      </div>
    </>
  );
}

/** Rendered once by App (several chips can be mounted at a time; they share one dialog). */
export function ProfileDialog() {
  const { dialog, setDialog, signIn } = useSession();
  const [list, setList] = useState<Profile[] | null>(null);
  const [name, setName] = useState("");
  const [tag, setTag] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const close = useCallback(() => setDialog(false), [setDialog]);
  const ref = useDialog<HTMLDivElement>(dialog, close);       // Escape closes, focus moves in, Tab stays inside
  useEffect(() => {
    if (!dialog) return;
    setErr(null);
    api.profiles().then(setList).catch((e: Error) => setErr(`Backend not reachable: ${e.message}`));
  }, [dialog]);
  if (!dialog) return null;
  const go = async (b: { name?: string; player_tag?: string; profile_id?: string }) => {
    setBusy(true);
    setErr(null);
    try { await signIn(b); } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };
  return (
    <div className="pdlg-back" role="presentation" onClick={(e) => e.target === e.currentTarget && close()}>
      <div className="pdlg" ref={ref} role="dialog" aria-modal="true" aria-labelledby="pdlg-title">
        <h3 id="pdlg-title">Simulation profile</h3>
        <p className="hint">A local profile keeps your worlds, analyses and decisions apart. It is only a name on this machine:
          no password, no e-mail, no game login. Proofstrike never signs in to the game.</p>
        {list && list.length > 0 && (
          <div className="pdlg-list" role="group" aria-label="Existing profiles">
            {list.map((p) => (
              <button key={p.id} disabled={busy} onClick={() => void go({ profile_id: p.id })}>
                <b>{p.name}</b>{p.player_tag && <small> {p.player_tag}</small>}<span>since {new Date(p.created_at).toLocaleDateString()}</span>
              </button>
            ))}
          </div>
        )}
        <form className="pdlg-new" onSubmit={(e) => { e.preventDefault(); void go({ name, player_tag: tag || undefined }); }}>
          <label>New profile name <input value={name} maxLength={40} onChange={(e) => setName(e.target.value)} required autoComplete="off" /></label>
          <label>Player tag (optional, reference only) <input value={tag} placeholder="#2PP…" maxLength={13} onChange={(e) => setTag(e.target.value)} autoComplete="off" /></label>
          <button className="primary" disabled={busy || !name.trim()}>Create and sign in</button>
        </form>
        {err && <p className="err" role="alert">{err}</p>}
        <button className="ghost pdlg-x" onClick={close} aria-label="Close the profile dialog">×</button>
      </div>
    </div>
  );
}
