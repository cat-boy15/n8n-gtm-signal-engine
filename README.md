# n8n GTM Signal Engine

A self-hosted, **Evidence-Only** Go-to-Market automation engine built on **n8n**, **PostgreSQL 16**, **Python**, and **LLM APIs** (OpenAI / OpenRouter compatible), with strict **80/20 Human-in-the-Loop** outreach safety.

## Architecture

```mermaid
flowchart LR
    A["RSS & Signal Feeds (RemoteOK / WWR / n8n.io)"] --> B["Filter & Deduplicate"]
    B --> C["Fetch Target HTML"]
    C --> D["Evidence-Only Funnel Audit"]
    D --> E["LLM ICP Score & Pitch Draft"]
    E --> F["PostgreSQL 16 (gtm_leads)"]
    E --> G["Telegram HITL Card (Approve / Skip)"]
    G --> H["Manual 1-Click Send & Live Reply"]
```

## Key Engineering Decisions

1. **Evidence-Only Funnel Auditing (`src/funnel_auditor.py`):**
   Deterministically extracts verifiable signals (`<form>`, booking widgets, chat widgets, analytics pixels, pricing links, CTA paths) from target HTML before the LLM ever runs. The scoring prompt is forbidden from inventing missing pixels or broken forms when a site cannot be fetched.
2. **SSRF Guardrails:**
   `is_safe_public_url()` validates URL schemes and blocks loopback, private, link-local, and cloud metadata endpoints (`127.0.0.1`, `localhost`, `169.254.169.254`, RFC1918 ranges, `::1`, `file://`).
3. **80/20 Human-in-the-Loop Anti-Ban Boundary:**
   Ingestion, enrichment, scoring, and draft generation run autonomously 24/7. Actual sending stays strictly manual via a Telegram approval card (`Approve & Copy`, `Rewrite`, `Skip: Not Remote`, `Skip: Low Fit`), eliminating blind spam and account bans.
4. **Idempotent Persistence (`sql/schema.sql`):**
   PostgreSQL 16 schema with `signal_url UNIQUE` deduplication, `icp_score CHECK (0..100)`, `JSONB` storage for raw verified evidence, and explicit status constraints.
5. **Automated Workflow Linting (`scripts/validate_workflows.py`):**
   Validates graph integrity (all connection sources/targets exist), checks JS Code nodes for doubled-quote regressions after n8n API updates, and scans for accidental hardcoded secrets.

## Repository Structure

```text
workflows/
  01_signal_ingest_score_tg_digest.json   # Scheduled RSS ingest -> audit -> LLM score -> TG card
  02_tg_manual_drop_and_feedback.json     # TG manual URL drop -> instant audit + callback handler
src/
  funnel_auditor.py                       # Stdlib-only SSRF-guarded HTML funnel auditor CLI
tests/
  test_funnel_auditor.py                  # Unit tests (extraction + SSRF guard)
scripts/
  validate_workflows.py                   # Static validator & secret scanner for n8n JSONs
sql/
  schema.sql                              # Idempotent PostgreSQL 16 schema
.env.example                              # Environment variables template
```

## Quickstart

### 1. Run tests & workflow validator (zero extra dependencies, Python 3.10+)

```bash
python -m unittest discover -s tests -v
python scripts/validate_workflows.py
```

### 2. Audit a landing page from the CLI

```bash
python src/funnel_auditor.py --url https://example.com
```

### 3. Deploy to self-hosted n8n

1. Copy `.env.example` to `.env` and fill in `LLM_API_KEY`, `TELEGRAM_CHAT_ID`, and database credentials.
2. Apply `sql/schema.sql` to your PostgreSQL 16 database.
3. Import both JSON files from `workflows/` into n8n (`Workflows -> Import from File`), attach your Telegram bot credential, and activate.

## License

MIT — built by Ilia Gaidaenko.
