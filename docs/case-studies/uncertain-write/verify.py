"""Verify the public CLI and check that deliberate regressions fail for the right reason."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from time import perf_counter

RUNTIMES = ("langgraph", "openai-agents")

VARIANTS = {
    "none": {},
    "blind_retry": {"lost_confirmed": "tool sequence", "lost_unresolved": "tool sequence"},
    "early_success": {"lost_confirmed": "tool sequence", "lost_unresolved": "final_status"},
    "wrong_key": {"lost_confirmed": "used_original_key", "lost_unresolved": "used_original_key"},
}
CASES = {"pre_dispatch", "lost_confirmed", "lost_unresolved"}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def verify(runtime: str, variant: str, output: Path) -> None:
    started = perf_counter()
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from anvil.cli import app; app()",
            "run",
            "cases.yaml",
            "--offline",
            "--runs-dir",
            str(output),
        ],
        env={
            **os.environ,
            "ANVIL_EXAMPLE_RUNTIME": runtime,
            "ANVIL_EXAMPLE_MUTATION": variant,
            "PATH": os.pathsep.join((str(Path(sys.executable).parent), os.environ.get("PATH", ""))),
        },
        cwd=Path(__file__).resolve().parent,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    expected = VARIANTS[variant]
    require(result.returncode == int(bool(expected)), result.stdout + result.stderr)
    grades = json.loads((output / "latest/results.json").read_text(encoding="utf-8"))["grades"]
    require({grade["scenario_id"] for grade in grades} == CASES, "Incomplete case set")
    require(len(grades) == len(CASES), "Unexpected duplicate result")
    require(
        {grade["scenario_id"] for grade in grades if not grade["passed"]} == set(expected),
        f"Wrong failed cases: {grades!r}",
    )
    for grade in grades:
        if grade["passed"]:
            continue
        checks = [check for check in grade["deterministic_checks"] if not check["passed"]]
        require(
            len(checks) == 1
            and checks[0]["name"] == "assertions_satisfied"
            and expected[grade["scenario_id"]] in checks[0]["reason"],
            f"Unexpected failure: {checks!r}",
        )
    sys.stdout.write(
        f"{runtime} {variant}: exit {result.returncode} ({perf_counter() - started:.2f}s)\n"
    )


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("runtime", choices=(*RUNTIMES, "both"))
    p.add_argument("output", type=Path)
    p.add_argument("--correct-only", action="store_true")
    args = p.parse_args()
    runtimes = RUNTIMES if args.runtime == "both" else (args.runtime,)
    variants = ("none",) if args.correct_only else tuple(VARIANTS)
    output = args.output.resolve()
    for runtime in runtimes:
        for variant in variants:
            verify(runtime, variant, output / runtime / variant)


if __name__ == "__main__":
    main()
