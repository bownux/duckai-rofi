#!/usr/bin/env python3
"""duckaid — a persistent headed-browser daemon for scripting your *paid* Duck.ai.

Why a daemon and not a plain HTTP client: duck.ai gates every chat request behind
an executable browser-fingerprint challenge (x-vqd-hash-1) and your subscription
session. A real logged-in browser solves both natively. Headless gets flagged
with an image CAPTCHA; headed does not. So we keep one headed Chromium alive
(parked on a special Hyprland workspace), type prompts into it, and read the
reply by tee-ing the page's own fetch stream.

Listens on a Unix socket; protocol is line-oriented JSON:
  -> {"prompt": "..."}            ask (continues the current conversation)
  -> {"cmd": "new"}              start a fresh chat
  -> {"cmd": "ping"}             health check
  <- {"ok": true, "answer": "..."}  or  {"ok": false, "error": "..."}
"""
import os, json, socket, threading, pathlib, time, sys

from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout

PROFILE = pathlib.Path.home() / ".local/share/duckai/profile"
SOCK = pathlib.Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / "duckai.sock"
ARGS = ["--disable-blink-features=AutomationControlled", "--class=duckai"]

# Injected before page scripts: clone the chat SSE stream into window.__duckai
# so we can read the full reply without relying on (obfuscated) DOM classes.
TEE_JS = r"""
(() => {
  if (window.__duckaiPatched) return; window.__duckaiPatched = true;
  window.__duckai = { raw: "", done: true };
  const orig = window.fetch;
  window.fetch = async (...a) => {
    let url = ""; try { url = (a[0] && a[0].url) ? a[0].url : String(a[0]); } catch (e) {}
    const res = await orig(...a);
    if (url.includes("/duckchat/v1/chat")) {
      window.__duckai = { raw: "", done: false };
      try {
        const reader = res.clone().body.getReader();
        const dec = new TextDecoder();
        (async () => {
          for (;;) { const {done, value} = await reader.read();
            if (done) break; window.__duckai.raw += dec.decode(value, {stream:true}); }
          window.__duckai.done = true;
        })();
      } catch (e) { window.__duckai.done = true; }
    }
    return res;
  };
})();
"""


def parse_sse(body: str) -> str:
    out = []
    for line in body.splitlines():
        line = line.strip()
        if not line.startswith("data:"):
            continue
        payload = line[5:].strip()
        if not payload or payload.startswith("[DONE]"):
            continue
        try:
            obj = json.loads(payload)
        except Exception:
            continue
        if isinstance(obj, dict) and obj.get("message"):
            out.append(obj["message"])
    return "".join(out)


class Duck:
    def __init__(self, headed=True):
        self.lock = threading.Lock()
        self.pw = sync_playwright().start()
        self.ctx = self.pw.chromium.launch_persistent_context(
            str(PROFILE), headless=not headed, args=ARGS,
            viewport={"width": 1100, "height": 850})
        self.ctx.add_init_script(TEE_JS)
        self.page = self.ctx.pages[0] if self.ctx.pages else self.ctx.new_page()
        self.page.goto("https://duck.ai/", wait_until="domcontentloaded")
        self._consent()

    def _consent(self):
        try:
            b = self.page.get_by_role("button", name="Agree and Continue")
            b.wait_for(state="visible", timeout=8000); b.click()
        except Exception:
            pass

    def _box(self):
        box = self.page.locator('textarea[name="user-prompt"]')
        box.wait_for(state="visible", timeout=20000)
        self.page.wait_for_function(
            "() => { const t=document.querySelector('textarea[name=\"user-prompt\"]'); return t && !t.disabled; }",
            timeout=20000)
        return box

    def new_chat(self):
        with self.lock:
            try:
                self.page.get_by_role("button", name="New Chat").first.click(timeout=4000)
            except Exception:
                self.page.goto("https://duck.ai/", wait_until="domcontentloaded")
                self._consent()
            return "ok"

    def ask(self, prompt: str, timeout=120) -> str:
        with self.lock:
            box = self._box()
            self.page.evaluate("() => { window.__duckai = { raw:'', done:true }; }")
            box.click(); box.fill(prompt); box.press("Enter")
            # Wait for the tee to start then finish (done flips false->true).
            deadline = time.time() + timeout
            started = False
            while time.time() < deadline:
                st = self.page.evaluate("() => window.__duckai")
                if not st["done"]:
                    started = True
                elif started and st["done"]:
                    break
                # also break if a reply streamed and finished very fast
                if started is False and st["raw"]:
                    started = True
                time.sleep(0.25)
            raw = self.page.evaluate("() => window.__duckai.raw") or ""
            ans = parse_sse(raw).strip()
            if ans:
                return ans
            # Fallback: read rendered text of the last assistant message.
            return self._dom_answer()

    def _dom_answer(self) -> str:
        return self.page.evaluate(r"""() => {
            const fps = document.querySelectorAll('[data-testid="feedback-prompt"]');
            if (!fps.length) return "";
            let n = fps[fps.length-1];
            for (let i=0;i<6 && n;i++){ if (n.previousElementSibling) {
                const t=(n.previousElementSibling.innerText||'').trim(); if(t) return t; }
                n = n.parentElement; }
            return "";
        }""") or ""


def serve(duck: Duck):
    if SOCK.exists():
        SOCK.unlink()
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(str(SOCK)); srv.listen(4)
    print(f"duckaid listening on {SOCK}", flush=True)
    while True:
        conn, _ = srv.accept()
        try:
            data = b""
            while b"\n" not in data:
                chunk = conn.recv(4096)
                if not chunk:
                    break
                data += chunk
            req = json.loads(data.decode().strip() or "{}")
            if req.get("cmd") == "ping":
                resp = {"ok": True, "answer": "pong"}
            elif req.get("cmd") == "new":
                resp = {"ok": True, "answer": duck.new_chat()}
            elif req.get("prompt"):
                resp = {"ok": True, "answer": duck.ask(req["prompt"])}
            else:
                resp = {"ok": False, "error": "no prompt"}
        except Exception as e:
            resp = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        try:
            conn.sendall((json.dumps(resp) + "\n").encode())
        except Exception:
            pass
        conn.close()


if __name__ == "__main__":
    headed = "--headless" not in sys.argv
    duck = Duck(headed=headed)
    serve(duck)
