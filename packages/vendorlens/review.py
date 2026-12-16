"""Portable draft review boundary around the existing LangGraph workflow."""

from __future__ import annotations

import hashlib
import html
from datetime import UTC, datetime
from typing import Literal, Self
from uuid import uuid4

from langsmith import tracing_context
from pydantic import BaseModel, ConfigDict, model_validator

from packages.graphs.supplier_review import SupplierReviewWorkflow
from packages.model_gateway.deterministic import DeterministicBackend
from packages.model_gateway.factory import create_model_backend
from packages.model_gateway.structured import ModelError, StructuredBackend
from packages.schemas.cases import CaseStatus, SupplierCase, SupplierCaseCreate
from packages.schemas.reviews import ReviewResult
from packages.settings import ModelProvider, Settings


class DraftReview(BaseModel):
    """Store source text and a recommendation without granting approval.

    Notes
    -----
    Literal evidence matching does not prove semantic support or completeness.
    This unsigned local artifact is not a business approval record.
    """

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    status: Literal["requires_human_review"] = "requires_human_review"
    source: SupplierCase
    source_sha256: dict[str, str]
    result: ReviewResult
    model: str | None = None

    @model_validator(mode="after")
    def _validate_evidence(self) -> Self:
        if self.source.id != self.result.case_id:
            raise ValueError("Review and source case IDs differ")
        titles = [doc.title for doc in self.source.documents]
        if len(titles) != len(set(titles)):
            raise ValueError("Document titles must be unique for unambiguous evidence")
        documents = {doc.title: doc for doc in self.source.documents}
        hashes = {title: _hash(doc.content) for title, doc in documents.items()}
        if self.source_sha256 != hashes:
            raise ValueError("Source content hashes do not match")
        for finding in self.result.findings:
            for evidence in finding.evidence:
                doc = documents.get(evidence.document_title)
                if (
                    doc is None
                    or evidence.source_uri != doc.source_uri
                    or evidence.quote not in doc.content
                ):
                    raise ValueError("Evidence does not resolve literally to its source")
        return self


def _hash(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


async def review_case(
    case: SupplierCaseCreate, *, provider: ModelProvider = "deterministic", model: str | None = None
) -> DraftReview:
    """Run the selected review workflow and validate its cited quotations.

    Parameters
    ----------
    case : SupplierCaseCreate
        Supplier identity and extracted document text; titles must be unique.
    provider : ModelProvider
        Explicit live provider or the offline deterministic default.
    model : str | None
        Override the selected provider's configured model or proxy alias.

    Returns
    -------
    DraftReview
        Unapproved draft with original text and content hashes. No tools execute.
    """
    if not case.documents:
        raise ValueError("Supply at least one document")
    if len({doc.title for doc in case.documents}) != len(case.documents):
        raise ValueError("Document titles must be unique")
    if sum(len(doc.content.encode("utf-8")) for doc in case.documents) > 1_000_000:
        raise ValueError("Document text exceeds the 1 MB local review limit")
    if provider == "deterministic" and model is not None:
        raise ValueError("Choose a model provider before setting model")
    try:
        backend = (
            DeterministicBackend()
            if provider == "deterministic"
            else create_model_backend(Settings(model_backend=provider), model=model)
        )
    except Exception:
        raise ModelError(
            "Invalid provider configuration. Check model, endpoint and credentials"
        ) from None
    now = datetime.now(UTC)
    source = SupplierCase(
        **case.model_dump(),
        id=uuid4(),
        tenant_id="local-draft",
        status=CaseStatus.NEW,
        created_at=now,
        updated_at=now,
    )
    # Suppress ambient tracing so local source text is not sent to a tracing service.
    with tracing_context(enabled=False):
        result = await SupplierReviewWorkflow(backend).run(source)
    return DraftReview(
        source=source,
        source_sha256={doc.title: _hash(doc.content) for doc in source.documents},
        result=result,
        model=backend.model if isinstance(backend, StructuredBackend) else None,
    )


def _text(value: str) -> str:
    # Render untrusted document text as plain text, not active Markdown or HTML.
    value = html.escape(value, quote=True)
    for char in "\\`*_{}[]()#+-.!|":
        value = value.replace(char, "\\" + char)
    return value.replace("\r", " ").replace("\n", " ")


def render_markdown(draft: DraftReview) -> str:
    """Render an evidence-linked draft risk register for human review.

    Parameters
    ----------
    draft : DraftReview
        Local artifact, revalidated before rendering.

    Returns
    -------
    str
        Markdown with literal quotation status, source hashes and suggested tasks.
    """
    draft = DraftReview.model_validate(draft.model_dump())
    lines = [
        f"# VendorLens: {_text(draft.source.supplier_name)}",
        "",
        "**DRAFT — requires human review. No approval or enterprise action has occurred.**",
        "",
        (
            "Backend: deterministic keyword rules."
            if draft.result.model_backend == "deterministic"
            else f"Model backend: {_text(draft.result.model_backend)} "
            f"({_text(draft.model or 'unspecified')})."
        ),
        "Literal quotation checks do not prove semantic support or complete risk coverage.",
        "",
        f"Suggested outcome: **{draft.result.recommendation.decision.value}**",
        "",
        _text(draft.result.recommendation.rationale),
        "",
        "## Risk register",
        "",
        "| Domain | Severity | Finding | Evidence |",
        "| --- | --- | --- | --- |",
    ]
    findings = sorted(draft.result.findings, key=lambda f: (f.category.value, f.title))
    for finding in findings:
        status = (
            "Literal quotation matched" if finding.evidence else "Missing evidence; needs review"
        )
        lines.append(
            f"| {finding.category.value} | {finding.severity.value} | "
            f"{_text(finding.title)} | {status} |"
        )
    if not findings:
        lines.extend(["", "No findings. This does not establish that the supplier is safe."])
    for finding in findings:
        lines.extend(
            [
                "",
                f"### {_text(finding.title)}",
                "",
                _text(finding.summary),
                "",
                f"Suggested remediation: {_text(finding.remediation)}",
                "",
                "Task status: proposed; owner and due date not assigned.",
            ]
        )
        for evidence in finding.evidence:
            lines.extend(
                ["", f"Source: {_text(evidence.document_title)}", "", f"> {_text(evidence.quote)}"]
            )
    lines.extend(["", "## Source manifest", ""])
    for doc in draft.source.documents:
        lines.extend([f"- {_text(doc.title)}: SHA-256 `{draft.source_sha256[doc.title]}`"])
    lines.extend(
        [
            "",
            "This local report is unsigned and contains supplied source material.",
            "Use the governed service for analyst confirmation, "
            "independent approval and execution.",
            "",
        ]
    )
    return "\n".join(lines)
