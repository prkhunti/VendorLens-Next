# Contributing to VendorLens

External issues and pull requests are welcome. Start with a reproducible problem,
a synthetic fixture or a small documentation improvement. Discuss new framework
packs and consequential-action connectors before implementing them.

## Local checks

Python 3.12+ is required:

```bash
python -m pip install -e '.[dev]'
python -m ruff check apps packages tests
python -m mypy apps packages
python -m pytest
```

The Docker Makefile remains available. Tests use deterministic generation unless
live-provider testing is explicitly requested. The PostgreSQL restart test requires
`TEST_LANGGRAPH_DATABASE_URL`; an unconfigured skip is not a durability validation.

## Contribution surfaces

- `packages/vendorlens/`, `apps/cli/`: local draft SDK, reports and CLI.
- `packages/ingestion/`, `packages/retrieval/`: document parsing and evidence retrieval.
- `packages/model_gateway/`: typed model adapters, never authorization.
- `frameworks/`: proposed original review checklists with source and coverage notes.
- `connectors/`, `packages/governance/`: approved-action integration designs.
- `examples/`, `tests/`: synthetic workflow cases and regressions.

LangGraph remains the cognitive orchestrator. Step Functions owns the formal outer
business approval lifecycle. Never bypass independent approval or accept model-supplied
write arguments at execution. Local draft status is not an approval record.

Keep database and AWS identifiers stable unless an explicit migration is included.
Use typed payloads, focused tests and small changes. Explain the resulting behavior,
validation and remaining limits in the PR. Do not commit supplier documents, private
endpoints, credentials or generated review reports. See SECURITY.md for vulnerability
reporting and CODE_OF_CONDUCT.md for participation expectations.
