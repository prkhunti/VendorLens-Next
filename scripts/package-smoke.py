"""Exercise an installed VendorLens CLI outside the source checkout."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path


def main() -> None:
    """Validate a supplied installed CLI executable with synthetic evidence."""
    executable = str(Path(sys.argv[1]).resolve())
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
        run("init")
        run("review", "vendorlens-case.json", "--output", "reports")
        data = json.loads((cwd / "reports/review.json").read_text())
        assert data["status"] == "requires_human_review"
        assert data["result"]["model_backend"] == "deterministic"
        assert len(data["result"]["findings"]) == 4
        run("report", "reports/review.json", "--output", "export.md")
        assert (cwd / "export.md").read_text() == (cwd / "reports/report.md").read_text()
        assert "Missing evidence; needs review" in (cwd / "export.md").read_text()
    print("Installed package passed: init, draft review, evidence report and export roundtrip.")


if __name__ == "__main__":
    main()
