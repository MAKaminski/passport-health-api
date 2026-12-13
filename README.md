<p align="center"><img src="assets/icon.png" width="120" alt="phmcp icon: a document with a green check"></p>

# Passport Health API

> **Unofficial.** Not affiliated with, endorsed by or sponsored by Passport Health or Passageware. A community tool for patients to read their own records. See [Disclaimer](#disclaimer).

**Ask Claude about your own Passport Health invoices. Read-only, on your machine, and it never touches your password.**

![phmcp demo on an invented invoice](assets/demo.gif)

*Invented sample data. [Watch the 58-second walkthrough with voiceover](assets/demo.mp4). One-click install and video: [phmcp.vercel.app](https://phmcp.vercel.app). Music: The Builder, Kevin MacLeod (incompetech.com), CC BY 4.0.*

## Why this exists

Your invoices are your records. Getting them into a spreadsheet, an HSA claim or a chat with Claude means downloading PDFs and retyping numbers.

phmcp does that one job and nothing else:

- **Your records, your machine.** It reuses a browser you already signed into. Nothing leaves your computer.
- **No password handling.** You sign in yourself. phmcp never sees, types or stores a credential.
- **Rules, not guesses.** The PDF is parsed with plain rules (no AI model), and phmcp refuses to return an invoice unless its line items add up to the total.
- **Read-only.** It lists and downloads. It cannot pay, edit or send anything.

## Quickstart (about two minutes)

You need macOS or Linux, [Brave](https://brave.com) (Chrome or Chromium also work) and [uv](https://docs.astral.sh/uv/) (or Python 3.11+).

```bash
git clone https://github.com/MAKaminski/passport-health-api.git && cd passport-health-api
./scripts/setup.sh
```

The script:

1. builds a virtual environment and installs phmcp;
2. runs the offline tests and parses an invented sample invoice, so you see it work before you touch the portal;
3. opens a **dedicated browser profile** (separate from your everyday one) at https://mypassporthealth.com;
4. waits while you sign in, then runs `phmcp invoices list`.

Then pull an invoice:

```bash
.venv/bin/phmcp invoices get <invoice-id>
```

Install only, no browser: `./scripts/setup.sh --no-browser`. Start the browser later: `./scripts/launch-browser.sh`.

## Use it from Claude

### Claude Code plugin (one line)

```
/plugin install phmcp --marketplace MAKaminski/passport-health-api
```


### Claude Code

```bash
claude mcp add phmcp -- "$PWD/.venv/bin/phmcp" serve
```

Run that from the repo folder after setup. Then ask: "List my Passport Health invoices" or "What did the typhoid shot cost me?"

No clone? Run straight from a checkout with uv: `claude mcp add phmcp -- uvx --from /path/to/phmcp phmcp serve`.

### Claude Desktop

Either add this to `claude_desktop_config.json` (use the absolute path to your checkout):

```json
{
  "mcpServers": {
    "phmcp": { "command": "/path/to/phmcp/.venv/bin/phmcp", "args": ["serve"] }
  }
}
```

Or build the one-file extension and double-click it:

```bash
npx @anthropic-ai/mcpb pack . build/phmcp.mcpb
```

The extension runs the same server through `uv`. Start the browser first with `./scripts/launch-browser.sh`; the extension does not launch it.

## Commands

The CLI and the MCP tools are both generated from `src/phmcp/commands.yaml`.

| Command | MCP tool | Args | Returns | Exit codes |
|---|---|---|---|---|
| `phmcp session check` | `session_check` | none | `{ok, path}` | 0 signed in · 2 signed out or browser unreachable |
| `phmcp invoices list` | `invoices_list` | `--since YYYY-MM-DD` | `InvoiceRef[]` | 0 · 1 · 2 |
| `phmcp invoices get <id>` | `invoices_get` | invoice id | `Invoice` + `pdf_path` | 0 · 1 · 2 |
| `phmcp invoices parse <pdf>` | `invoices_parse` | path | `Invoice` | 0 · 1 not an invoice · 2 doesn't tie out |
| `phmcp pricing lookup <item>` | `pricing_lookup` | item, `--clinic <zip or name>` | `{item, price_usd, source, as_of, clinic, reason, matches}` | 0 · 1 empty item · 2 no source reachable |
| `phmcp serve` | (all of the above) | none | stdio MCP server | n/a |

Every command accepts `--json`. Data goes to stdout and errors to stderr.

**Pricing.** `pricing lookup` first reads the public vaccine page on passporthealthusa.com (no sign-in). That site publishes no prices today, so it falls back to the unit price on the newest matching line in your own invoices, with `source: "your invoices"`. It never invents a price: if nothing matches, `price_usd` is `null` and `reason` says why.

## Privacy

- **Local only.** Downloaded PDFs are saved to `~/.phmcp/invoices/` with mode 0600.
- **Nothing sent.** No analytics, no telemetry. The only network traffic is your own browser talking to the portal, plus `pricing lookup` reading one public page (an anonymous GET carrying no personal data).
- **No secrets logged.** The portal's signed PDF links are never written to logs.
- **Dedicated profile.** phmcp uses its own browser profile under `~/.phmcp/`. Your everyday profile is untouched. The debugging port listens on `127.0.0.1` only; close the browser when you are done.
- **Synthetic tests and demos.** Fixtures and the demo use invented data. `*.pdf` is gitignored so a real invoice cannot be committed by accident.

An invoice contains health information (visit, vaccines, billing codes). Treat `~/.phmcp/invoices/` like any other medical record.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `cannot reach your browser at http://127.0.0.1:9222` | Run `./scripts/launch-browser.sh`. If it says the port never opened, quit every window that uses the `~/.phmcp` profile and retry. |
| `session: signed OUT` / exit 2 | Sign in at https://mypassporthealth.com in the phmcp browser window, then rerun `phmcp session check`. |
| Browser opens but port 9222 stays closed | Chromium ignores `--remote-debugging-port` on your default profile. Use the dedicated profile that `launch-browser.sh` creates. |
| No Brave on this machine | The launcher falls back to Chrome, then Chromium. Or set `PHMCP_BROWSER=/path/to/browser`. |
| Port 9222 is taken | Set `PHMCP_CDP_PORT` for the launcher and `PHMCP_CDP_URL=http://127.0.0.1:<port>` for phmcp. |
| `line items sum X != total due Y` (exit 2) | The invoice layout changed, or the PDF is not a Passport Health invoice. phmcp refuses rather than guess. Open an issue with a **redacted or invented** example, never a real one. |
| `claude mcp add` can't find `phmcp` | Use the absolute path to `.venv/bin/phmcp`, as in the command above. |

## Development

```bash
./scripts/setup.sh --no-browser
.venv/bin/python -m pytest -q
```

Architecture, ERD, sequence diagrams and the process directory are in [ARCHITECTURE.md](ARCHITECTURE.md). `src/phmcp/commands.yaml` and `src/phmcp/processes.yaml` are the source of truth.

## Disclaimer

**Unofficial.** phmcp is not affiliated with, endorsed by or sponsored by Passport Health or Passageware, the platform the portal runs on. Use it only on your own account and in line with the portal's terms. The software is provided as is.

## Credits and license

- Code: [MIT](LICENSE), copyright (c) 2026 Michael Kaminski.
- Icon: original artwork in `assets/icon.svg`, MIT like the code. It is not Passport Health's logo or colors.
- Demo video music: "The Builder" by Kevin MacLeod (incompetech.com), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Music: The Builder — Kevin MacLeod (incompetech.com), CC BY 4.0
- Demo video voiceover: synthesized with the open-source Kokoro text-to-speech model (Apache-2.0), run locally.

## Privacy Policy

_Last updated: 2026-12-12._ Also at https://phmcp.vercel.app/privacy

- **Data collection:** phmcp collects nothing about you. It runs only on your computer and reads invoices from the Passport Health patient portal through a browser session that you signed in to yourself. It never sees, types or stores your password.
- **Usage and storage:** invoices are downloaded to `~/.phmcp/invoices` on your machine so they can be parsed. Parsed results go only to the MCP client you are using (for example Claude), when you ask for them.
- **Third-party sharing:** phmcp sends no data to the author or any third party. It has no server, analytics or telemetry. The only network requests are to the Passport Health portal you are signed in to and, for `pricing_lookup`, to Passport Health's public web pages. What you share with your AI assistant is governed by that assistant's own privacy policy.
- **Data retention:** downloaded invoices stay in `~/.phmcp/invoices` until you delete them. Delete that folder, and the `~/.phmcp/brave-profile` browser profile, to remove everything phmcp stored.
- **Contact:** open an issue at https://github.com/MAKaminski/passport-health-api/issues
