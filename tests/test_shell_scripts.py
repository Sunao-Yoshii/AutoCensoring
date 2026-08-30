from pathlib import Path
import re


PROJECT_ROOT = Path(__file__).resolve().parents[1]
AMBIGUOUS_VARIABLE_PATTERN = re.compile(
    r"\$[A-Za-z_][A-Za-z0-9_]*[^\x00-\x7f]"
)


def test_powershell_variables_use_braces_before_japanese_text() -> None:
    violations: list[str] = []

    for script_path in sorted((PROJECT_ROOT / "shells").rglob("*.ps1")):
        text = script_path.read_text(encoding="utf-8-sig")
        for line_number, line in enumerate(text.splitlines(), start=1):
            if AMBIGUOUS_VARIABLE_PATTERN.search(line):
                relative_path = script_path.relative_to(PROJECT_ROOT)
                violations.append(f"{relative_path}:{line_number}: {line.strip()}")

    assert not violations, (
        "PowerShell may treat Japanese text after an unbraced variable as part "
        "of its name:\n" + "\n".join(violations)
    )
