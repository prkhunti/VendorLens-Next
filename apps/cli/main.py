"""Create supplier-review drafts without starting the service stack."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import get_args

from pydantic import ValidationError
from vendorlens import DraftReview, render_markdown, review_case

from packages.model_gateway.structured import ModelError
from packages.schemas.cases import SupplierCaseCreate
from packages.settings import ModelProvider

_EXAMPLE = {
    "supplier_name": "Northstar Analytics (synthetic)",
    "description": "Example supplier; replace with your extracted evidence.",
    "documents": [
        {"title": "Security questionnaire", "content": "Support uses shared credentials."},
        {"title": "Contract", "content": "The customer accepts unlimited liability."},
        {"title": "Financial statement", "content": "A going concern uncertainty exists."},
    ],
}


def _read(path: Path) -> str:
    with path.open("rb") as stream:
        raw = stream.read(4_000_001)
    if len(raw) > 4_000_000:
        raise ValueError("Input exceeds the 4 MB JSON limit")
    return raw.decode("utf-8")


def _write(path: Path, content: str) -> None:
    # Exclusive creation prevents accidental replacement of a user's existing report.
    with open(
        path, "x", encoding="utf-8", opener=lambda name, flags: os.open(name, flags, 0o600)
    ) as stream:
        stream.write(content)


def main(argv: list[str] | None = None) -> int:
    """Run the local draft CLI and return a process exit status."""
    parser = argparse.ArgumentParser(description="VendorLens draft supplier reviews")
    sub = parser.add_subparsers(dest="command", required=True)
    demo = sub.add_parser("demo", help="Review a synthetic supplier without writing files")
    init = sub.add_parser("init", help="Write a synthetic case JSON (never overwrites)")
    init.add_argument("path", type=Path, nargs="?", default=Path("vendorlens-case.json"))
    review = sub.add_parser("review", help="Create a draft using rules or a selected model")
    for command in (demo, review):
        command.add_argument(
            "--provider",
            choices=get_args(ModelProvider),
            default="deterministic",
            help="Default: offline rules. Live providers receive case text.",
        )
        command.add_argument("--model", help="Model tag, ID or proxy alias for the chosen provider")
    review.add_argument("case", type=Path)
    review.add_argument("--output", type=Path, required=True, help="New private output directory")
    export = sub.add_parser("report", help="Validate an existing draft and export Markdown")
    export.add_argument("draft", type=Path)
    export.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command in {"demo", "review"}:
            if args.model is not None and args.provider == "deterministic":
                parser.error("--model requires a live --provider")
            case = (
                SupplierCaseCreate.model_validate(_EXAMPLE)
                if args.command == "demo"
                else SupplierCaseCreate.model_validate_json(_read(args.case))
            )
            draft = asyncio.run(review_case(case, provider=args.provider, model=args.model))
            label = f" ({draft.model})" if draft.model else ""
            print(f"Backend: {draft.result.model_backend}{label}")
        if args.command == "demo":
            result = draft.result
            print(f"{draft.source.supplier_name} | {len(result.findings)} findings")
            for finding in sorted(result.findings, key=lambda f: (f.category.value, f.title)):
                source = finding.evidence[0].document_title if finding.evidence else "no evidence"
                print(f"  {finding.severity.value:8} {finding.title} [{source}]")
            print(f"Suggested outcome: {result.recommendation.decision.value}")
            print("Draft requires human review. No action taken.")
        elif args.command == "init":
            _write(args.path, json.dumps(_EXAMPLE, indent=2) + "\n")
            print(f"Created synthetic case: {args.path}")
        elif args.command == "review":
            markdown = render_markdown(draft)
            args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
            _write(args.output / "review.json", draft.model_dump_json(indent=2) + "\n")
            _write(args.output / "report.md", markdown)
            print(f"Draft: {len(draft.result.findings)} findings; requires human review.")
            print(f"Reports: {args.output}")
        else:
            draft = DraftReview.model_validate_json(_read(args.draft))
            _write(args.output, render_markdown(draft))
            print(f"Draft report: {args.output}")
        return 0
    except ModelError as exc:
        print(f"VendorLens: {exc}", file=sys.stderr)
        return 2
    except (OSError, ValueError, ValidationError):
        # Validation exceptions can include private input. Do not echo their payloads.
        print(
            "VendorLens: invalid input or unavailable output; "
            "check schema, paths and existing files.",
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
