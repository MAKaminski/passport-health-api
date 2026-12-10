# phmcp: Architecture

The source of truth is `src/phmcp/commands.yaml` (interface) plus `src/phmcp/processes.yaml` (state, processes and traces). Edit those two files first; this document follows them.

## Systems architecture (five layers)

| Layer | MVP (v0.1) | Components |
|---|---|---|
| Front-end | A CLI (`phmcp <noun> <verb>`) and an MCP stdio server. No web UI; Claude is the main consumer. | `cli.py`, `server.py`, `commands.yaml` |
| Back-end | **No database.** Downloaded PDFs are files under `~/.phmcp/invoices/` with mode 0600. | `invoice_file` state card |
| Middleware | Playwright attaches to your Brave profile over CDP and reads the rendered invoice list. It clicks a row, captures the signed PDF, and parses it. `pricing.lookup` (2026-12-10) reads one public page, then falls back to your parsed invoices. | `portal.py`, `parser.py`, `pricing.py`, `handlers.py` |
| Middleware — AI | **Tier 0 only, $0.** Parsing is regex plus a check that the line items add up to the total. Price lookup is token matching on line descriptions; no model picks or estimates a price. An AI step, Ollama on PDF text, is held back for layouts the rules can't parse (rung E2). | none |
| Infrastructure | One local Python process. No container, and no services beyond your own browser. Setup is one script; distribution is a git clone, a `claude mcp add` line, or a Claude Desktop `.mcpb` bundle. | `pyproject.toml`, `uv`/`pip`, `scripts/setup.sh`, `scripts/launch-browser.sh`, `manifest.json` |

### Setup and distribution (added 2026-12-10)

| Piece | File | State | Process (input → processing → output) |
|---|---|---|---|
| Installer | `scripts/setup.sh` | creates `.venv/` | repo checkout → `uv` (or Python 3.11+ venv) installs the package, runs the offline tests and parses a generated invented invoice → ready CLI at `.venv/bin/phmcp` |
| Browser launcher | `scripts/launch-browser.sh` | profile dir `~/.phmcp/brave-profile` (Brave) or `~/.phmcp/chrome-profile` (Chrome/Chromium) | none → reuse a listener on port 9222, else start Brave, then Chrome, then Chromium with `--remote-debugging-port` and the dedicated profile → debuggable browser at the portal sign-in |
| Sample generator | `scripts/make_sample.py` | `examples/sample_invoice.pdf` (gitignored) | none → reportlab writes an invented invoice → offline demo input |
| Desktop bundle | `manifest.json`, `server/main.py`, `.mcpbignore`, `assets/icon.png` | `build/phmcp.mcpb` (gitignored) | `npx @anthropic-ai/mcpb pack . build/phmcp.mcpb` → one-file Claude Desktop extension that runs the same stdio server through `uv` |

```mermaid
sequenceDiagram
    actor U as You
    participant S as setup.sh
    participant V as .venv + phmcp
    participant L as launch-browser.sh
    participant B as Brave (dedicated profile)
    U->>S: ./scripts/setup.sh
    S->>V: uv venv + pip install -e
    S->>V: pytest + parse invented sample
    S->>L: start browser
    L->>B: --remote-debugging-port=9222
    U->>B: sign in at mypassporthealth.com (you type, phmcp never sees it)
    S->>V: session check (poll)
    V->>B: CDP attach, read-only
    V-->>U: signed in, invoices list
```

The Claude Desktop bundle uses manifest `0.4` with `server.type: "uv"` and was validated and packed with `@anthropic-ai/mcpb`. The browser still has to be started with `launch-browser.sh`; the bundle does not launch it.

### Portal backend (found 2026-12-07)

The portal app at `mypassporthealth.com` is a front end over the Passageware platform.

| Host | Call | Role |
|---|---|---|
| `api-v2.vaccineregistry.com/v3/api` | `POST CustomerDataByToken` | Customer data, loaded once at boot |
| `api-v2.vaccineregistry.com/v3/api` | `POST LogEvent` | Telemetry on each page view |
| `mvc.passageware.com` | `GET Appointment/MyInvoices?s=<signed>` | **The invoice, as a PDF** |
| `mvc.passageware.com` | `POST Customer/GetQuestions/{id}` | Intake form |

There is no JSON endpoint for invoices, which is why phmcp reads the PDF. It drives the UI rather than replaying tokens.

### Architecture graph

```mermaid
graph LR
  subgraph FE[Front-end]
    CLI["phmcp CLI"]
    MCP["MCP stdio tools"]
    REG[("commands.yaml")]
  end
  subgraph MW[Middleware]
    S["MW.session.attach"]
    L["MW.invoice.list"]
    G["MW.invoice.get"]
    P["MW.invoice.parse · rule"]
    PR["MW.pricing.lookup · rule"]
  end
  subgraph BE[Back-end]
    F[("~/.phmcp/invoices · 0600")]
  end
  subgraph AI[Middleware — AI]
    X["none in MVP · E2: Ollama 7B Q4 ~5GB"]
  end
  subgraph IN[Infrastructure]
    PY["python process ~120MB est."]
    BR["Brave :9222 · phmcp profile"]
  end
  subgraph EXT[Portal]
    PH["mypassporthealth.com"]
    PW["mvc.passageware.com PDF"]
    PUB["passporthealthusa.com (public)"]
  end
  REG --> CLI
  REG --> MCP
  CLI --> S
  MCP --> S
  S --> BR
  L --> BR
  G --> BR
  BR --> PH
  BR --> PW
  G --> F
  F --> P
  P -.-> X
  CLI --> PR
  MCP --> PR
  PR -->|GET, 10s| PUB
  PR --> F
  PR --> P
```

### Sequence: Claude asks "what did I pay?"

```mermaid
sequenceDiagram
  participant C as Claude
  participant M as phmcp (stdio)
  participant B as Brave (your session)
  participant P as mypassporthealth.com
  participant V as mvc.passageware.com
  participant R as parser (rules, Tier 0)
  C->>M: invoices_list (MW.invoice.list) p95 5s
  M->>B: attach over CDP (MW.session.attach) p95 300ms
  B->>P: GET /tabs/invoices
  P-->>M: rendered rows "Mon D, YYYY - Invoice #id"
  M-->>C: InvoiceRef[]
  C->>M: invoices_get id (MW.invoice.get) p95 8s
  M->>B: click row, capture popup
  B->>V: GET MyInvoices?s=signed
  V-->>M: PDF bytes, saved 0600
  M->>R: MW.invoice.parse p95 400ms
  R-->>M: Invoice, line items tie to total
  M-->>C: Invoice JSON
```

### Sequence: Claude asks "what does a typhoid shot cost?"

```mermaid
sequenceDiagram
  participant C as Claude
  participant M as phmcp (stdio)
  participant W as passporthealthusa.com
  participant F as ~/.phmcp/invoices
  participant R as parser (rules, Tier 0)
  C->>M: pricing_lookup item (MW.pricing.lookup) p95 3s
  M->>W: GET /vaccinations/<slug>/ (timeout 10s)
  alt $ figure in the "cost" section
    W-->>M: price
    M-->>C: PriceQuote source=passporthealthusa.com
  else no price published / 404 / unreachable
    M->>F: list *.pdf
    M->>R: MW.invoice.parse per PDF p95 400ms
    R-->>M: line items
    alt a line matches every query token
      M-->>C: PriceQuote source="your invoices", newest line, all matches
    else no match
      M-->>C: price_usd null + reason (exit 0)
    end
  end
  Note over M: unreachable AND no invoices -> exit 2 · empty item -> exit 1
```

### Sequence: degraded (signed out or browser closed)

```mermaid
sequenceDiagram
  participant U as You / Claude
  participant M as phmcp
  participant B as Brave
  U->>M: any portal command
  M->>B: attach (MW.session.attach)
  alt browser not running
    B--xM: connect refused
    M-->>U: exit 2, start Brave with phmcp profile
  else redirected to /login
    B-->>M: path=/login
    M-->>U: exit 2, sign in at mypassporthealth.com
  end
```

### State: invoice_file

```mermaid
stateDiagram-v2
  [*] --> listed: MW.invoice.list
  listed --> downloaded: MW.invoice.get
  downloaded --> parsed: MW.invoice.parse
  parsed --> verified: MW.invoice.parse (line items tie)
  parsed --> [*]: ParseError (delta shown)
```

### CLI command tree

```mermaid
graph LR
  T["phmcp"] --> S["session"] --> SC["check"]
  T --> I["invoices"]
  I --> IL["list --since"]
  I --> IG["get id"]
  I --> IP["parse pdf"]
  T --> PRN["pricing"] --> PRL["lookup item --clinic"]
  T --> SV["serve (MCP stdio)"]
```

## ERD

The MVP has no database, so there are no tables yet. The planned schema for rung E3 is a local SQLite cache at `~/.phmcp/cache.db`:

```mermaid
erDiagram
  INVOICE ||--|{ LINE_ITEM : has
  INVOICE {
    text invoice_id PK
    text patient_id
    date date_of_service
    text clinic_npi
    numeric total_due
    numeric amount_paid
    numeric balance_due
    text payment_method
    text pdf_sha256
  }
  LINE_ITEM {
    int id PK
    text invoice_id FK
    text description
    text ndc
    text cpt
    text icd10
    numeric price
    numeric qty
    numeric total
  }
```

## Process directory

| ID | Trigger | Input | Processing | Output | Fails as | Accept | Budget |
|---|---|---|---|---|---|---|---|
| MW.session.attach | any portal command | `cdp_url` | rule: CDP attach; rule: signed in if the page isn't redirected to `/login` | `{ok, path}` | exit 2 | manual smoke | 4 s · $0 |
| MW.invoice.list | `invoices.list` | session, `since?` | rule: row regex, filter, sort | `InvoiceRef[]` | exit 2 · `[]` | `test_row_regex` | 5 s · $0 |
| MW.invoice.get | `invoices.get` | session, `invoice_id` | rule: click → popup → GET → check the file starts with `%PDF` → save 0600 → parse | `Invoice` | 1 unknown id · 2 not a PDF | manual smoke + parse accept | 8 s · $0 |
| MW.invoice.parse | `invoices.parse` / get | `path` | rule: keep only horizontal glyphs, regex, check the total ties | `Invoice` | 1 not an invoice · 2 doesn't tie out | `tests/test_parser.py` | 400 ms · $0 |
| MW.pricing.lookup | `pricing.lookup` | `item` (MVD), `clinic?` (E1) | rule: reject empty; rule: $ figure in the public page's cost section; rule: else parse every invoice PDF, token-match line descriptions, newest wins | `PriceQuote` | 1 empty item · 2 public unreachable and no invoices · null + reason when unknown | `tests/test_pricing.py` (golden, edge, must-refuse) | 3 s · $0 |

### Interaction directory

| From | To | Via | Sync | Payload | Timeout / retry / fallback |
|---|---|---|---|---|---|
| CLI / MCP | handlers | in-process | async | typed args | none |
| MW.session.attach | Brave | CDP :9222 | sync | none | 15 s, no retry, exit 2 |
| MW.invoice.list | portal | the browser page | sync | rendered DOM | 15 s, `[]` if no rows |
| MW.invoice.get | passageware | `ctx.request` (same session) | sync | PDF bytes | 15 s, exit 2 |
| MW.invoice.get | MW.invoice.parse | in-process | sync | file path | none |
| MW.pricing.lookup | passporthealthusa.com | HTTPS GET (urllib) | sync | none sent; HTML back | 10 s, no retry, fall back to invoices |
| MW.pricing.lookup | MW.invoice.parse | in-process | sync | each PDF in `~/.phmcp/invoices` | unparseable PDFs skipped and counted |

### Use-case traces

| Actor | Trigger | Processes | End state |
|---|---|---|---|
| Claude via MCP | "what did I pay?" | session.attach → invoice.list → invoice.get → invoice.parse | Invoice verified |
| You via CLI | `phmcp invoices parse <pdf>` | invoice.parse | Invoice verified |
| You via CLI | signed out (degraded) | session.attach | exit 2 with sign-in instruction |
| Claude via MCP | "what does a typhoid shot cost?" | pricing.lookup → invoice.parse | PriceQuote, or null with reason |

## MVP and extension ladder

**Minimum viable dataset:**

| Field | Type | Source | Needed for |
|---|---|---|---|
| invoice_id | str | list row / PDF | get |
| date_of_service | date | PDF | `--since`, HSA date |
| line_items.total | decimal | PDF | the tie-out check |
| total_due | decimal | PDF | answering "what did I pay?" |

| Rung | Adds | Unlocks | Parent |
|---|---|---|---|
| MVP | the fields above | list, get, parse, tie-out | none |
| E1 | CPT / ICD-10 / NDC (already parsed) | itemized HSA claim packet | MVP |
| E2 | Ollama fallback on PDF text | other clinic layouts on the same platform | MVP |
| E3 | SQLite cache | offline queries, reconciling against Gmail receipts | MVP |
| E4 | Medical Records / Travel Itineraries tabs | immunization history for travel | MVP |
| E5 | `pricing.lookup`: public page, then your invoices (shipped 2026-12-10) | "what does X cost?" without inventing a price | MVP |

**Stop rule:** stop at E1 unless a second clinic's layout fails to parse.

## Operating envelope (estimates; measure with `time` and `ps`)

| Layer | Metric | Target | Est. | Actual |
|---|---|---|---|---|
| Front-end | CLI startup to first output (`parse`) | ≤ 300 ms | ~250 ms | TBD — measure with `time` |
| Middleware | `invoices get` end to end | ≤ 8 s | ~4 s | TBD |
| Middleware | `invoices parse` | ≤ 400 ms | ~150 ms | TBD |
| AI | tokens per call | 0 | 0 | 0 |
| Infra | peak RSS | ≤ 200 MB | ~120 MB | TBD — measure with `ps` |
| Middleware | `pricing lookup` end to end (live public GET + 1 invoice) | ≤ 3 s | ~1 s | 0.87 s (2026-12-10, `/usr/bin/time`, Linux VM) |
| Infra | peak RSS, `pricing lookup` | ≤ 200 MB | ~60 MB | 48 MB (2026-12-10) |

## Pattern section

- **One shape:** every command goes registry entry → async handler → typed model. Adding a command means one YAML row and one handler.
- **No new layout or grammar** without a written reason in this section.
- **pricing.lookup (2026-12-10)** reuses the one shape (YAML row → async handler → typed model) and `MW.invoice.parse` unchanged. Its only new dependency is an anonymous `urllib` GET, chosen over Playwright because the public page needs no session.
