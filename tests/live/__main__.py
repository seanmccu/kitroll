"""Tests kitroll for real, on a Mac that is thrown away: the real git, gitleaks and Homebrew, and the Mac's own settings
and apps. pytest doesn't run it, and it refuses to run on a Mac that isn't a VM. CI runs it on pull requests into main.

  uv run --locked python tests/live list                      what each scenario checks
  uv run --locked python tests/live run                       every scenario, with this checkout's kitroll, but not
                                                              one that needs a Mac of its own
  uv run --locked python tests/live run --only config-files   one scenario
  uv run --locked python tests/live run --kitroll <wheel>     with the kitroll in that wheel

How to use it: .agents/skills/live-test/SKILL.md"""

import argparse
import os
import tempfile
import time
import traceback
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from machines import Kitroll, Results, Stopped, World, install, prepare, refuse_a_real_mac, this_checkout, versions
from scenarios import Scenario, Skip, every


@dataclass(frozen=True)
class Outcome:
    scenario: str
    result: str  # passed, failed, or skipped with why
    seconds: float


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="tests/live", description="Tests kitroll on a Mac that is thrown away.")
    parser.add_argument("what", choices=("list", "run"), help="list what each scenario checks, or run them")
    parser.add_argument("--only", action="append", metavar="SCENARIO", help="run only this one. Can be repeated")
    parser.add_argument("--keep", action="store_true", help="keep each scenario's folder, also if it passed")
    parser.add_argument("--kitroll", type=Path, metavar="WHEEL", help="the kitroll to test (default: this checkout's)")
    args = parser.parse_args(argv)
    scenarios = every()
    if args.what == "list":
        for scenario in scenarios:
            print(f"{scenario.name}\n  {scenario.about}")
            if scenario.alone:
                print("  It needs a Mac of its own, so it runs only with --only.")
        return 0
    refuse_a_real_mac()
    chosen = [scenario for scenario in scenarios if (scenario.name in args.only if args.only else not scenario.alone)]
    if unknown := set(args.only or ()) - {scenario.name for scenario in chosen}:
        parser.error(f"there is no scenario {', '.join(sorted(unknown))}: list shows them")

    with tempfile.TemporaryDirectory(prefix="kitroll-under-test-") as folder:
        kitroll = install(args.kitroll, Path(folder)) if args.kitroll else this_checkout()
        prepare()
        outcomes = [run(scenario, kitroll, keep=args.keep) for scenario in chosen]
        text = report(kitroll, outcomes, [scenario.name for scenario in scenarios if scenario not in chosen])
    print(f"\n{text}", flush=True)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):  # the page of the CI run
        with open(summary, "a", encoding="utf-8") as page:
            page.write(text)
    return 1 if any(outcome.result == "failed" for outcome in outcomes) else 0


def run(scenario: Scenario, kitroll: Kitroll, *, keep: bool) -> Outcome:
    """Run a scenario in a world of its own. A folder of one that failed stays."""
    print(f"\n== {scenario.name}", flush=True)
    started = time.monotonic()
    results, skipped = Results(), ""
    world = World(kitroll)
    try:
        try:
            scenario.run(world, results)
        except Skip as why:
            skipped = f"skipped: {why}"
            print(f"SKIP {why}", flush=True)
        except Stopped as why:
            results.check("the scenario ran to its end", False, str(why))
        except Exception:
            results.check("the scenario ran to its end", False, traceback.format_exc())
        if not skipped:
            world.after(results)
    finally:
        world.close(keep=keep or results.failed > 0)
    return Outcome(scenario.name, "failed" if results.failed else skipped or "passed", time.monotonic() - started)


def report(kitroll: Kitroll, outcomes: Sequence[Outcome], not_run: Sequence[str]) -> str:
    """What goes in the pull request, as Markdown."""
    lines = [
        "### Live test",
        "",
        f"- kitroll {kitroll.version}, {kitroll.about}",
        *(f"- {line}" for line in versions()),
    ]
    lines += ["", "| Scenario | Result | Time |", "|---|---|---|"]
    lines += [f"| {outcome.scenario} | {outcome.result} | {outcome.seconds:.0f} s |" for outcome in outcomes]
    if not_run:
        lines += ["", f"Not run: {', '.join(not_run)}"]
    return "\n".join([*lines, ""])


if __name__ == "__main__":
    raise SystemExit(main())
