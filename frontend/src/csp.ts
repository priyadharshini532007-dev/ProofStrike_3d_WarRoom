// frontend/src/csp.ts - the Content-Security-Policy written into the built index.html (vite.config.ts, build only; the
// dev server needs inline scripts for hot reload). Everything is served from this origin: no CDN, no remote fonts,
// no external models. 'wasm-unsafe-eval' lets three.js compile its bundled WebAssembly helpers; plain eval stays off.
export const CSP_DIRECTIVES: Record<string, string[]> = {
  "default-src": ["'self'"],
  "script-src": ["'self'", "'wasm-unsafe-eval'"],
  "style-src": ["'self'", "'unsafe-inline'"],   // React style={...} attributes; no inline <style> or script is used
  "img-src": ["'self'", "data:", "blob:"],      // previews of the files you pick are blob: URLs
  "media-src": ["'self'", "blob:"],             // uploaded video and the shared screen
  "connect-src": ["'self'"],                    // /api on the same origin (the dev server proxies it)
  "worker-src": ["'self'", "blob:"],            // the plan worker
  "font-src": ["'self'", "data:"],
  "object-src": ["'none'"],
  "base-uri": ["'self'"],
  "form-action": ["'self'"],
};

export const CSP = Object.entries(CSP_DIRECTIVES).map(([k, v]) => `${k} ${v.join(" ")}`).join("; ");
