"""Local report safety and CLI contract tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from vendorlens import DraftReview, render_markdown, review_case

from apps.cli.main import main
from packages.schemas.cases import SupplierCaseCreate


def _case(content: str = "Support uses shared credentials.") -> SupplierCaseCreate:
    return SupplierCaseCreate(
        supplier_name="Synthetic vendor",
        documents=[{"title": "Questionnaire", "content": content}],
    )


async def test_draft_always_requires_human_review(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MODEL_BACKEND", "openai")
    draft = await review_case(_case())
    assert draft.status == "requires_human_review"
    assert draft.result.model_backend == "deterministic"
    assert draft.result.recommendation.decision.value == "escalate"
    assert draft.source.status.value == "new"
    assert "Missing evidence; needs review" in render_markdown(draft)


async def test_late_keyword_has_relevant_literal_evidence() -> None:
    content = "Ordinary background. " * 100 + "Support uses shared credentials."
    draft = await review_case(_case(content))
    finding = next(item for item in draft.result.findings if item.evidence)
    assert "shared credentials" in finding.evidence[0].quote
    assert finding.evidence[0].quote in content


@pytest.mark.parametrize("change", ["quote", "title", "uri", "hash", "case", "status"])
async def test_export_rejects_inconsistent_artifacts(change: str) -> None:
    draft = await review_case(_case())
    data = draft.model_dump(mode="json")
    finding = next(item for item in data["result"]["findings"] if item["evidence"])
    if change == "quote":
        finding["evidence"][0]["quote"] = "invented evidence"
    elif change == "title":
        finding["evidence"][0]["document_title"] = "absent"
    elif change == "uri":
        finding["evidence"][0]["source_uri"] = "https://other.example"
    elif change == "hash":
        data["source"]["documents"][0]["content"] += " modified"
    elif change == "case":
        data["result"]["case_id"] = "00000000-0000-0000-0000-000000000000"
    else:
        data["status"] = "approved"
    with pytest.raises(ValidationError):
        DraftReview.model_validate(data)


async def test_reject_empty_duplicate_and_oversized_sources() -> None:
    with pytest.raises(ValueError, match="at least one"):
        await review_case(SupplierCaseCreate(supplier_name="Empty"))
    case = _case()
    case.documents.append(case.documents[0])
    with pytest.raises(ValueError, match="unique"):
        await review_case(case)
    with pytest.raises(ValueError, match="1 MB"):
        await review_case(_case("x" * 1_000_001))


async def test_untrusted_markup_is_plain_text() -> None:
    draft = await review_case(
        _case("<script>alert(1)</script> [click](https://evil.test) shared credentials")
    )
    report = render_markdown(draft)
    assert "<script>" not in report
    assert "[click](https://evil.test)" not in report
    assert "requires human review" in report


def test_cli_roundtrip_and_no_overwrite(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    case = tmp_path / "case.json"
    output = tmp_path / "reports"
    assert main(["init", str(case)]) == 0
    original = case.read_bytes()
    assert main(["init", str(case)]) == 2
    assert case.read_bytes() == original
    assert main(["review", str(case), "--output", str(output)]) == 0
    before = (output / "review.json").read_bytes()
    assert main(["review", str(case), "--output", str(output)]) == 2
    assert (output / "review.json").read_bytes() == before
    exported = tmp_path / "export.md"
    assert main(["report", str(output / "review.json"), "--output", str(exported)]) == 0
    assert exported.read_text() == (output / "report.md").read_text()
    assert output.stat().st_mode & 0o077 == 0
    assert exported.stat().st_mode & 0o077 == 0
    assert "requires human review" in capsys.readouterr().out


def test_invalid_input_is_not_echoed(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    case = tmp_path / "private.json"
    case.write_text(json.dumps({"supplier_name": "PRIVATE-SENTINEL", "unknown": "private"}))
    assert main(["review", str(case), "--output", str(tmp_path / "out")]) == 2
    assert "PRIVATE-SENTINEL" not in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


async def test_local_review_disables_ambient_tracing(monkeypatch: pytest.MonkeyPatch) -> None:
    from langsmith import get_tracing_context

    from packages.model_gateway.deterministic import DeterministicBackend

    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    original = DeterministicBackend.generate
    contexts = []

    async def observed(self, request):
        contexts.append(get_tracing_context()["enabled"])
        return await original(self, request)

    monkeypatch.setattr(DeterministicBackend, "generate", observed)
    await review_case(_case())
    assert contexts and all(value is False for value in contexts)


def test_demo_is_repeatable_and_writes_no_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    monkeypatch.chdir(tmp_path)
    assert main(["demo"]) == 0
    preview = capsys.readouterr().out
    assert "4 findings" in preview
    assert "[no evidence]" in preview
    assert "Suggested outcome: escalate" in preview
    assert "requires human review" in preview
    assert main(["demo"]) == 0
    assert capsys.readouterr().out == preview
    assert not list(tmp_path.iterdir())
