"""The scenarios of the live test, one in each module here. A new one only needs a module: they are found by name.

A scenario is a function run(world, results). Its module's docstring says what it checks, and list shows the first
paragraph. All of them share one Mac, so each sets up what it needs and relies on nothing that another one left. One
that needs a Mac of its own says ALONE = True in its module, and runs only when --only names it."""

import importlib
import pkgutil
from collections.abc import Callable
from dataclasses import dataclass

from machines import Results, World


class Skip(Exception):
    """What a scenario raises when this Mac can't show what it checks. Its message says why."""


@dataclass(frozen=True)
class Scenario:
    name: str
    about: str  # what it checks
    run: Callable[[World, Results], None]
    alone: bool = False  # whether it needs a Mac of its own


def every() -> list[Scenario]:
    """Every scenario, by name."""
    found = []
    for module in pkgutil.iter_modules(__path__):
        loaded = importlib.import_module(f"{__name__}.{module.name}")
        about = " ".join((loaded.__doc__ or "").split("\n\n")[0].split())
        found.append(Scenario(module.name.replace("_", "-"), about, loaded.run, alone=getattr(loaded, "ALONE", False)))
    return found
