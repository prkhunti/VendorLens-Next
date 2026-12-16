"""Check model routing and evidence grounding without sending data to a provider."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from vendorlens import DraftReview, SupplierCaseCreate, review_case

from apps.cli.main import main
from packages.model_gateway.factory import create_model_backend
from packages.model_gateway.structured import ModelError
from packages.settings import ModelProvider, Settings

_CLAIM = {
    "source_id": "S1",
    "title": "Shared login",
    "severity": "high",
    "summary": "Credentials are shared.",
    "remediation": "Use named accounts.",
    "confidence": "0.75",
}
_ADVICE = {
    "decision": "remediate",
    "rationale": "Review the login policy.",
    "required_actions": ["Use named accounts."],
    "confidence": "0.50",
}


def _case(text: str = "Support uses shared credentials.") -> SupplierCaseCreate:
    return SupplierCaseCreate(
        supplier_name="Test supplier",
        documents=[{"title": "Security", "content": text, "source_uri": "private://label"}],
    )


def _answer(prompt: str) -> str:
    data = json.loads(prompt)
    if data["task"] == "synthesize":
        assert data["findings"][0]["summary"] == _CLAIM["summary"]
        assert "evidence_confirmation" in data
        return json.dumps(_ADVICE)
    assert "private://label" not in prompt
    assert data["sources"][0]["passage"] == "Support uses shared credentials."
    return json.dumps({"findings": [_CLAIM] if data["task"] == "security_review" else []})


def test_ollama_cli_routes_model_and_resolves_sources(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    requests = []

    async def post(client: httpx.AsyncClient, url: str, **kwargs: Any) -> httpx.Response:
        body = kwargs["json"]
        assert url == "http://127.0.0.1:11434/api/chat"
        assert body["model"] == "chosen:local"
        assert body["format"]["additionalProperties"] is False
        assert body["stream"] is False
        requests.append(body)
        answer = _answer(body["messages"][1]["content"])
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={"done": True, "message": {"content": answer}},
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434/")
    case = tmp_path / "case.json"
    case.write_text(_case().model_dump_json())
    output = tmp_path / "result"
    assert (
        main(
            [
                "review",
                str(case),
                "--output",
                str(output),
                "--provider",
                "ollama",
                "--model",
                "chosen:local",
            ]
        )
        == 0
    )
    draft = DraftReview.model_validate_json((output / "review.json").read_bytes())
    assert len(requests) == 4
    assert draft.model == "chosen:local"
    assert draft.status == "requires_human_review"
    (finding,) = draft.result.findings
    assert finding.category.value == "security"
    assert finding.evidence[0].quote == _case().documents[0].content
    assert finding.evidence[0].source_uri == "private://label"
    assert "ollama (chosen:local)" in (output / "report.md").read_text()


@pytest.mark.parametrize("provider", ["openai", "litellm", "bedrock"])
async def test_hosted_model_override_and_review_context(
    provider: ModelProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = MagicMock()
    if provider == "bedrock":

        def converse(**kwargs: Any) -> dict[str, Any]:
            assert kwargs["modelId"] == "selected"
            prompt = kwargs["messages"][0]["content"][0]["text"].split("\n\n")[0]
            return {"output": {"message": {"content": [{"text": _answer(prompt)}]}}}

        client.converse.side_effect = converse
        monkeypatch.setattr("boto3.client", lambda *a, **kw: client)
    else:
        module = "openai_responses" if provider == "openai" else "litellm"

        def response(**kwargs: Any) -> SimpleNamespace:
            assert kwargs["model"] == "selected"
            assert kwargs["text"]["format"]["strict"]
            return SimpleNamespace(output_text=_answer(kwargs["input"]))

        client.responses.create = AsyncMock(side_effect=response)
        monkeypatch.setattr(f"packages.model_gateway.{module}.AsyncOpenAI", lambda **kw: client)
        monkeypatch.setenv("OPENAI_API_KEY", "test-placeholder")
    draft = await review_case(_case(), provider=provider, model="selected")
    assert draft.model == "selected"
    assert draft.result.recommendation.decision.value == "remediate"
    assert draft.result.findings[0].confidence == 0.75


@pytest.mark.parametrize(
    "override", [{"source_id": "absent"}, {"confidence": "2"}, {"quote": "fake"}]
)
async def test_invalid_live_evidence_fails_closed(
    monkeypatch: pytest.MonkeyPatch, override: dict[str, str]
) -> None:
    answer = json.dumps({"findings": [{**_CLAIM, **override}]})
    monkeypatch.setattr(
        "packages.model_gateway.ollama.OllamaBackend._complete", AsyncMock(return_value=answer)
    )
    with pytest.raises(ModelError, match="invalid data"):
        await review_case(_case(), provider="ollama")


async def test_cannot_approve_high_risk(monkeypatch: pytest.MonkeyPatch) -> None:
    async def complete(self: Any, request: Any) -> str:
        if request.task == "synthesize":
            return json.dumps({**_ADVICE, "decision": "approve"})
        return _answer(request.user_prompt)

    monkeypatch.setattr("packages.model_gateway.ollama.OllamaBackend._complete", complete)
    with pytest.raises(ModelError):
        await review_case(_case(), provider="ollama")


async def test_model_input_limit_and_explicit_selection() -> None:
    with pytest.raises(ModelError, match="6000 bytes"):
        await review_case(_case("x" * 6001), provider="ollama")
    with pytest.raises(ValueError):
        await review_case(_case(), model="implicit")
    with pytest.raises(ValueError):
        create_model_backend(Settings(model_backend="ollama"), model="qwen:cloud")


def test_provider_failure_never_echoes_text_or_writes_draft(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    monkeypatch.setattr(
        httpx.AsyncClient, "post", AsyncMock(side_effect=httpx.ConnectError("SECRET"))
    )
    case = tmp_path / "case.json"
    case.write_text(_case("SECRET").model_dump_json())
    output = tmp_path / "reports"
    assert main(["review", str(case), "--provider", "ollama", "--output", str(output)]) == 2
    assert "SECRET" not in capsys.readouterr().err
    assert not output.exists()
