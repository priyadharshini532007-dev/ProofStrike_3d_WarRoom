/*
 * frontend/src/ui/ProfileChip.tsx - who is signed in, and the profile picker (REQ-MP-010, REQ-MP-021).
 * In:  GET /api/session, GET /api/profiles; POST /api/session {profile_id, passphrase} or {name, passphrase, player_tag?}.
 * A profile is a local display name, a passphrase for this app only and, optionally, a player tag used only as a
 * reference id. Proofstrike never asks for a game password, e-mail, one-time code or game login, and never signs in to
 * the game.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { api, type Profile, type SignIn } from "../api";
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
  const [fresh, setFresh] = useState("");
  const [picked, setPicked] = useState<Profile | null>(null);
  const [pass, setPass] = useState("");
  const passRef = useRef<HTMLInputElement>(null);
  useEffect(() => { passRef.current?.focus(); }, [picked]);       // choosing a profile moves on to its passphrase
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const close = useCallback(() => setDialog(false), [setDialog]);
  const ref = useDialog<HTMLDivElement>(dialog, close);       // Escape closes, focus moves in, Tab stays inside
  useEffect(() => {
    if (!dialog) return;
    setErr(null);
    setPicked(null);
    setPass("");
    setFresh("");
    api.profiles().then(setList).catch((e: Error) => setErr(`Backend not reachable: ${e.message}`));
  }, [dialog]);
  if (!dialog) return null;
  const go = async (b: SignIn) => {
    setBusy(true);
    setErr(null);
    try { await signIn(b); } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };
  return (
    <div className="pdlg-back" role="presentation" onClick={(e) => e.target === e.currentTarget && close()}>
      <div className="pdlg" ref={ref} role="dialog" aria-modal="true" aria-labelledby="pdlg-title">
        <h3 id="pdlg-title">Simulation profile</h3>
        <p className="hint">A local profile keeps your worlds, analyses and decisions private. Its passphrase is for this app on
          this machine only: never use your game password. No e-mail, no game login; Proofstrike never signs in to the game.</p>
        {list && list.length > 0 && (
          <div className="pdlg-list" role="group" aria-label="Existing profiles">
            {list.map((p) => (
              <button key={p.id} disabled={busy} aria-pressed={picked?.id === p.id} onClick={() => { setPicked(p); setPass(""); setErr(null); }}>
                <b>{p.name}</b><span>since {new Date(p.created_at).toLocaleDateString()}</span>
              </button>
            ))}
          </div>
        )}
        {picked && picked.has_passphrase === false && (
          // Made before passphrases existed: the server refuses to let a browser claim it (docs/SECURITY_AUDIT.md, finding 12).
          <p className="hint" role="status">{picked.name} was made before passphrases existed, so it cannot be claimed from a
            browser. On the computer that runs Proofstrike, run <code>python -m tools.set_passphrase {picked.id}</code>, then
            sign in here.</p>
        )}
        {picked && picked.has_passphrase !== false && (
          <form className="pdlg-new" aria-label="Sign in" onSubmit={(e) => { e.preventDefault(); void go({ profile_id: picked.id, passphrase: pass }); }}>
            <label>{`Passphrase for ${picked.name}`}
              <input type="password" value={pass} maxLength={128} minLength={1} onChange={(e) => setPass(e.target.value)} required ref={passRef}
                autoComplete="current-password" /></label>
            <button className="primary" disabled={busy || !pass}>Sign in</button>
          </form>
        )}
        <form className="pdlg-new" aria-label="New profile" onSubmit={(e) => { e.preventDefault(); void go({ name, passphrase: fresh, player_tag: tag || undefined }); }}>
          <label>New profile name <input value={name} maxLength={40} onChange={(e) => setName(e.target.value)} required autoComplete="off" /></label>
          <label>New passphrase (8 characters or more) <input type="password" value={fresh} minLength={8} maxLength={128} onChange={(e) => setFresh(e.target.value)} required autoComplete="new-password" /></label>
          <label>Player tag (optional, reference only) <input value={tag} placeholder="#2PP…" maxLength={13} onChange={(e) => setTag(e.target.value)} autoComplete="off" /></label>
          <button className="primary" disabled={busy || !name.trim() || fresh.length < 8}>Create and sign in</button>
        </form>
        {err && <p className="err" role="alert">{err}</p>}
        <button className="ghost pdlg-x" onClick={close} aria-label="Close the profile dialog">×</button>
      </div>
    </div>
  );
}
