"""Exercise an installed VendorLens CLI outside the source checkout."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def main() -> None:
    """Validate a supplied installed CLI executable with synthetic evidence."""
    binary = sys.argv[1] if len(sys.argv) > 1 else shutil.which("vendorlens")
    if not binary:
        raise SystemExit("Install VendorLens first or pass the CLI executable path.")
    executable = str(Path(binary).resolve())
    with tempfile.TemporaryDirectory(prefix="vendorlens-smoke-") as folder:
        cwd = Path(folder)

        def run(*args: str) -> subprocess.CompletedProcess[str]:
            return subprocess.run(
                [executable, *args],
                cwd=cwd,
                text=True,
                capture_output=True,
                timeout=30,
                check=True,
            )

        run("--help")
        demo = run("demo")
        assert "4 findings" in demo.stdout and "requires human review" in demo.stdout
        assert not list(cwd.iterdir())
        run("init")
        run("review", "vendorlens-case.json", "--output", "reports")
        data = json.loads((cwd / "reports/review.json").read_text(encoding="utf-8"))
        assert data["status"] == "requires_human_review"
        assert data["result"]["model_backend"] == "deterministic"
        assert len(data["result"]["findings"]) == 4
        run("report", "reports/review.json", "--output", "export.md")
        exported = (cwd / "export.md").read_text(encoding="utf-8")
        assert exported == (cwd / "reports/report.md").read_text(encoding="utf-8")
        assert "Missing evidence; needs review" in exported
    print("Installed package passed demo, init, draft review and export roundtrip.")


if __name__ == "__main__":
    main()
