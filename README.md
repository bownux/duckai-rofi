# duckai-rofi

Use [Duck.ai](https://duck.ai) (DuckDuckGo AI Chat) — including your **paid**
subscription models — from the terminal, a quick launcher prompt, or an
interactive popup, on Linux. Answers render as Markdown and land on your
clipboard.

> **TL;DR:** A small daemon keeps one real, logged-in browser alive in the
> background; you talk to it over a Unix socket. That's the only reliable way to
> reach Duck.ai from a script — see [Why a browser?](#why-a-browser) below.

---

## Features

- **CLI** — `duckai "your question"` (pipes in, too).
- **Interactive chat** — a TUI popup that keeps conversation context; follow up
  in place.
- **Launcher** — a rofi prompt that opens/refocuses the chat (great for a keybind).
- **Paid models** — uses your real logged-in session, so Plus/Pro models work.
- **Private** — your prompts go only to your own browser session; nothing else
  is sent anywhere.

## Why a browser?

Duck.ai has no public API and **cannot** be driven with plain HTTP:

1. Every chat request is gated by `x-vqd-hash-1` — a base64-encoded JavaScript
   *challenge* DuckDuckGo returns and expects executed in a real DOM (it reads
   `navigator`, checks `navigator.webdriver`, builds an iframe, hashes the
   result). curl/Python can't produce it.
2. Paid models additionally require the session your browser holds after the
   subscription sign-in.

So `duckai-rofi` drives a **real browser** (Playwright Chromium, headed):

- A persistent browser stays logged in and idle in the background.
- A daemon types your prompt into the page — the page computes the hash and
  carries your session — and reads the reply by **tee-ing the page's own `fetch`
  stream** (robust against DuckDuckGo's obfuscated, frequently-changing DOM).
- It runs **headed**, not headless: headless trips an anti-bot image CAPTCHA,
  a real window does not (`--disable-blink-features=AutomationControlled` clears
  the `webdriver` flag).

## Requirements

- Python 3.10+
- A graphical session (the browser runs **headed**; Wayland or X11)
- [Playwright](https://playwright.dev/python/) + its Chromium build
- Optional but recommended: `wl-clipboard` (clipboard), `rofi` (launcher),
  `kitty` (popup terminal), [`glow`](https://github.com/charmbracelet/glow)
  (pretty Markdown)

The **daemon + CLI** are window-manager agnostic. The launcher/popup integration
shown here targets **Hyprland**, but adapts to anything.

## Install

```bash
git clone https://github.com/bownux/duckai-rofi
cd duckai-rofi

python -m venv .venv                       # or: uv venv .venv
.venv/bin/pip install -r requirements.txt  # or: uv pip install -r requirements.txt
.venv/bin/playwright install chromium

# put the commands on your PATH
ln -s "$PWD"/bin/* ~/.local/bin/
```

## First run & sign-in

Start the daemon (it launches the headed browser):

```bash
duckaid-start
```

It opens on the **free** tier. For your paid models, sign in **once** in that
browser window (Settings → your DuckDuckGo subscription → passphrase) and pick a
model. The session persists in `~/.local/share/duckai/profile`, so you only
repeat it when the session expires.

## Usage

```bash
duckai how do I list files by size in zsh   # one-shot
echo "explain this error" | duckai          # from a pipe
duckai --new                                 # reset the conversation

duckai-chat                                  # interactive chat (type /new to reset)
duckai-rofi                                  # rofi prompt -> chat popup (bind to a key)
duckaid-restart                              # restart the daemon (recovers a dead page)
```

Inside `duckai-chat`: type a question and press Enter; follow-ups keep context;
an empty line or `Ctrl-D` quits; `/new` starts over.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `ROFI_THEME` | rofi's own config | theme name passed to `rofi -theme` |
| `XDG_RUNTIME_DIR` | `/tmp` fallback | where the control socket (`duckai.sock`) lives |

The browser profile lives at `~/.local/share/duckai/profile` (git-ignored).

## Hyprland integration (optional)

```ini
# autostart the daemon (parks the browser on a hidden special workspace)
exec-once = ~/.local/bin/duckaid-start
windowrule = match:class (duckai), workspace special:duckai silent
windowrule = match:class (ddg-answer), float on
windowrule = match:class (ddg-answer), center on

# Super+A: ask / focus the chat   ·   Super+Shift+A: show the browser (sign-in)
# Super+Alt+A: restart the daemon
bind = $mainMod, A, exec, ~/.local/bin/duckai-rofi
bind = $mainMod SHIFT, A, exec, hyprctl dispatch togglespecialworkspace duckai
bind = $mainMod ALT, A, exec, ~/.local/bin/duckaid-restart
```

> The answer popup uses the window class `ddg-answer` (deliberately **not**
> containing "duckai") because Hyprland's `match:class` does partial matching —
> a `duckai` rule would otherwise catch the popup too.

## Limitations & upkeep

- Re-sign-in when your subscription session expires (`Super+Shift+A`, sign in).
- A background Chromium process is always running.
- It automates a real web app: if DuckDuckGo reworks the consent gate or input
  box, the selectors in `duckaid.py` may need a tweak — the recon scripts in
  `dev/` exist for that.

## Privacy & terms

This drives **your own** logged-in browser session. It doesn't bypass
authentication, anti-bot measures, or rate limits — it just lets you reach the
session you already have. Duck.ai is unofficial here; use it within
[DuckDuckGo's terms](https://duckduckgo.com/duckduckgo-help-pages/duckai/).

## Project layout

| Path | Purpose |
|---|---|
| `duckaid.py` | the daemon (persistent browser + Unix socket) |
| `bin/duckai` | CLI client |
| `bin/duckai-chat` | interactive chat TUI |
| `bin/duckai-rofi` | rofi launcher → chat popup |
| `bin/duckaid-start` / `duckaid-restart` | daemon lifecycle |
| `dev/` | recon/probe scripts used to reverse-engineer the flow |

## License

[MIT](LICENSE)
