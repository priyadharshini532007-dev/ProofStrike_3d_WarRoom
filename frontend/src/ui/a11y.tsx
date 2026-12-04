/*
 * frontend/src/ui/a11y.tsx - shared accessibility helpers.
 *   pressable(fn)   props that make a non-button element work with keyboard and screen readers (Enter / Space).
 *   Notice          a message with a real dismiss button; errors are announced (role="alert"), others politely.
 *   useDialog(open, onClose)  Escape closes, focus moves into the dialog, stays inside (Tab wraps) and returns after.
 */
import { useEffect, useRef, type KeyboardEvent, type ReactNode } from "react";

export function pressable(fn: () => void, label?: string) {
  return {
    role: "button" as const,
    tabIndex: 0,
    "aria-label": label,
    onClick: fn,
    onKeyDown: (e: KeyboardEvent) => {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); fn(); }
    },
  };
}

export function Notice({ tone = "info", onClose, className = "banner", children }: { tone?: "info" | "bad" | "warn"; onClose?: () => void; className?: string; children: ReactNode }) {
  return (
    <div className={`${className} ${tone}`} role={tone === "bad" ? "alert" : "status"} aria-live={tone === "bad" ? "assertive" : "polite"}>
      <span>{children}</span>
      {onClose && <button className="notice-x" onClick={onClose} aria-label="Dismiss message">×</button>}
    </div>
  );
}

const FOCUSABLE = 'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea, [tabindex]:not([tabindex="-1"])';

export function useDialog<T extends HTMLElement>(open: boolean, onClose: () => void) {
  const ref = useRef<T>(null);
  const closeRef = useRef(onClose);                 // latest callback without re-running the effect (focus would jump)
  closeRef.current = onClose;
  useEffect(() => {
    if (!open) return;
    const before = document.activeElement as HTMLElement | null;
    const box = ref.current;
    (box?.querySelector<HTMLElement>("[autofocus], input, " + FOCUSABLE) ?? box)?.focus();
    const onKey = (e: globalThis.KeyboardEvent) => {
      if (e.key === "Escape") { e.preventDefault(); closeRef.current(); return; }
      if (e.key !== "Tab" || !box) return;
      const items = [...box.querySelectorAll<HTMLElement>(FOCUSABLE)];
      if (!items.length) return;
      const first = items[0], last = items[items.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    };
    window.addEventListener("keydown", onKey);
    return () => { window.removeEventListener("keydown", onKey); before?.focus?.(); };
  }, [open]);
  return ref;
}
