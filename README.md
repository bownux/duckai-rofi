# duckai-rofi

Script your **paid Duck.ai** (DuckDuckGo AI Chat) from rofi / the terminal on
Linux + Wayland (Hyprland), with answers themed to match your desktop.

## Why this is weird (and why it's a browser, not an API)

Duck.ai has no public API, and it can't be hit with plain HTTP. Every chat
request is gated behind:

1. **`x-vqd-hash-1`** — a base64-encoded JavaScript *program* DDG returns from
   `/duckchat/v1/status`. It must run in a real DOM: it reads `navigator`,
   checks `navigator.webdriver`, builds an iframe, inspects the page CSP, and
   hashes the result. curl/Python can't produce it.
2. **Your subscription session** — the paid models (Claude Opus/Sonnet, GPT-5.2)
   need the auth your browser holds after the passphrase login.

So the only robust approach is to drive a **real, logged-in browser**:

- A persistent **headed** Chromium (Playwright) stays alive, logged into your
  paid Duck.ai, parked on a hidden Hyprland special workspace.
- A tiny daemon types your prompt into the page (the page computes the hash and
  carries your session) and reads the reply by **tee-ing the page's own `fetch`
  stream** — immune to DDG's obfuscated, ever-changing DOM class names.
- Headless gets flagged with an image CAPTCHA; **headed does not**
  (`--disable-blink-features=AutomationControlled` clears the `webdriver` flag).

## Install

```bash
uv venv .venv && uv pip install --python .venv/bin/python playwright
.venv/bin/playwright install chromium
ln -sf "$PWD"/bin/* ~/.local/bin/      # duckai, duckai-rofi, duckaid-start
```

## Log in (once)

`duckaid-start` launches the daemon (it autostarts via Hyprland `exec-once`).
The browser opens on **`special:duckai`** showing the *free* tier. To get your
paid models:

1. `Super+Shift+A` — reveal the daemon browser.
2. Sign in (Settings → your DuckDuckGo subscription → passphrase). The session
   persists in `~/.local/share/duckai/profile`, and the model you pick in the
   dropdown is the one the daemon uses.
3. `Super+Shift+A` — hide it again.

## Use

- **`Super+A`** — rofi prompt; the reply opens in a floating window
  (`glow`-rendered if installed, else a pager) and is copied to the clipboard.
- CLI: `duckai how do I tail a file` · `echo "explain" | duckai` · `duckai --new`

## Hyprland snippet

```
exec-once = ~/.local/bin/duckaid-start
windowrule = match:class (duckai), workspace special:duckai silent
windowrule = match:class (duckai-answer), float on
windowrule = match:class (duckai-answer), size 55% 60%
bind = $mainMod, A, exec, ~/.local/bin/duckai-rofi
bind = $mainMod SHIFT, A, exec, hyprctl dispatch togglespecialworkspace duckai
```

## Limitations / upkeep

- **Re-auth** when your passphrase session expires (just sign in again via
  `Super+Shift+A`).
- A background Chromium process is always running.
- It's automating a real web app: if DDG significantly changes the consent gate
  or input box, the selectors in `duckaid.py` may need a tweak. The recon
  helpers in `dev/` (`recon.py`, `probe_network.py`, …) are there for exactly
  that.
- Unofficial; respect DuckDuckGo's terms. This drives *your own* logged-in
  session — it doesn't bypass auth or rate limits.

## Files

- `duckaid.py` — the daemon (persistent browser + Unix socket).
- `bin/duckai` — socket client (CLI).
- `bin/duckai-rofi` — rofi front-end.
- `bin/duckaid-start` — venv launcher (idempotent).
- `dev/` — recon/probe scripts used to reverse-engineer the flow.
