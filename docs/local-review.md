# Local draft reviews

Install from the checkout with `python -m pip install .` (Python 3.12+).
Run `vendorlens demo` for an in-memory preview. It prints the findings and
suggested outcome, then exits without creating case or report files.

`vendorlens init` writes a synthetic JSON case. Replace its supplier name and
extracted text, then run:

```bash
vendorlens review vendorlens-case.json --output vendorlens-output
vendorlens report vendorlens-output/review.json --output another-report.md
```

Output locations must not already exist. Input failures return exit code 2 without
printing private validation payloads. A successful draft returns 0 even when severe
risks are found: that status is command completion, never supplier approval.

Documents require unique titles and nonempty text. The CLI accepts up to 4 MB of
JSON; review text is capped at 1 MB total and 50 documents. Supply extracted text,
not raw PDF/DOCX bytes. `source_uri` is a label, not a URL to fetch. Output files
are created with owner-only POSIX permissions; local storage is not encrypted.

## Python SDK

```python
import asyncio
from pathlib import Path
from vendorlens import SupplierCaseCreate, review_case, render_markdown

case = SupplierCaseCreate.model_validate_json(Path("vendorlens-case.json").read_text(encoding="utf-8"))
draft = asyncio.run(review_case(case))
print(render_markdown(draft))
```

The SDK reuses the existing LangGraph workflow and explicitly selects the deterministic
backend and disables ambient LangSmith tracing for the review. `MODEL_BACKEND` does not enable a hosted provider in this path. No enterprise
action is proposed, approved or executed. This local run has no durable checkpoint or
shared tenant authentication; use the governed API for that lifecycle.

## What the report proves

Quotes resolve to a unique title, matching source URI and a literal substring of the
supplied text. SHA-256 hashes identify UTF-8 source content. Findings without quoted
evidence are marked as missing evidence, not verified. Export rechecks these properties.

The deterministic backend uses a small fixed keyword set. It can misread negation,
miss risks and treat a mere mention of assurance as supplied assurance. Numeric model
confidence in JSON is a fixture value, not a calibrated probability. A suggested
`approve` outcome is still an unapproved draft and is not a recommendation to rely
on these rules for real supplier acceptance. Human review is always required.

Hashes do not authenticate a supplier or prevent someone from editing both source
and hash. Literal matching does not prove a quote supports the finding. Reports are
unsigned, contain source text, and are not immutable audit records. Markdown escapes
source markup; JSON retains the original evidence. Control access to both outputs.

## Drafts versus governed services

The local path produces a risk register and proposed remediation text; it has no task
assignment, renewal scheduler or vendor registry. For durable review state, analyst
confirmation, separate human approval and approved action IDs, follow the Docker
workflow in README.md. Database and AWS identifiers are retained for compatibility.
