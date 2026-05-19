# UK Legislation Data Pipeline

Flask web app with a three-agent pipeline that extracts, renders, and validates structured data from any `legislation.gov.uk` URL.

## Quick Start

```bash
pip install -r requirements.txt
python app.py
```

Open `http://localhost:5000`, paste any legislation.gov.uk URL, click **Run Pipeline**.

## CLI Usage

```bash
# JSON output
curl "http://localhost:5000/json?url=https://www.legislation.gov.uk/ukpga/2024/15"

# Raw HTML report
curl "http://localhost:5000/output?url=https://www.legislation.gov.uk/ukpga/2024/15" > report.html
```

## Architecture

### Agent 1 — Extractor (`agents/agent1_extractor.py`)

Fetches the XML endpoint (`/data.xml`) for any legislation.gov.uk URL and extracts all structured fields using `lxml`. Pure extraction only — no inference, no enrichment.

Extracts:
- Core metadata: title, type, year, number, status, ISBN, publisher, description, subjects
- Dates: enactment, last modified, valid from/to
- Identifiers: document URI, ID URI
- Available formats: XML, HTML, RDF, CSV, AKN, PDF
- Structure links: introduction, body, schedules, contents
- Version history: date and URI per version
- Unapplied effects: all attributes and child elements

Returns a `LegislationData` dataclass with a pipeline log, errors, and warnings.

### Agent 2 — Renderer (`agents/agent2_renderer.py`)

Takes the `LegislationData` from Agent 1 and renders a clean HTML report. Only renders what was extracted — no defaults, no fabricated values. Missing fields render as `—`.

### Agent 3 — Validator (`agents/agent3_validator.py`)

Validates the extracted data for completeness and internal consistency:
- Required fields: title, type, year, number, status, enactment date, document URI
- Optional fields: ISBN, extent, provisions, last modified, valid from, all format links
- Date format validation (YYYY-MM-DD)
- URI format validation
- Cross-field consistency: year matches URL, enactment year matches year field

Returns a `ValidationReport` with per-check pass/warn/fail status.

## Design Decisions

**lxml over ElementTree**: CLML uses multiple XML namespaces extensively. lxml handles these more cleanly and is more forgiving of namespace variations across legislation types.

**Dataclass for extraction output**: `LegislationData` is a typed dataclass so each agent has a clear contract. Agent 2 and Agent 3 never touch the raw XML.

**Derived links**: Standard format URLs (`/data.xml`, `/data.html`, etc.) are constructed deterministically from the base URI when not found in the XML. This is labelled as derived, not extracted.

**Iframe for HTML preview**: The rendered HTML is shown in a sandboxed iframe inside the result page. It's also available as a standalone file via `/output?url=...`.

## Supported Legislation Types

Works with any type on legislation.gov.uk, including:
- `ukpga` — UK Public General Acts
- `uksi` — UK Statutory Instruments
- `asp` — Scottish Acts
- `nia` — Northern Ireland Acts
- `mwa` — Welsh Measures

## What I Would Improve With More Time

1. **Async fetching**: For version history, fetching each version's XML could be parallelised.
2. **Caching**: Add a short TTL cache (Redis or simple dict) to avoid re-fetching the same URL.
3. **Full effects extraction**: Unapplied effects can be complex nested structures; a dedicated parser would handle edge cases better.
4. **Export**: One-click JSON/CSV download from the result page.
5. **Tests**: Unit tests for each agent with fixture XML files covering edge cases (missing metadata, old format, devolved legislation).
6. **Pagination for versions**: Some Acts have many versions; the UI caps the display but a full list endpoint would be useful.
