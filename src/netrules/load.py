"""Find and load rule files. A rule's file name is its name."""

import importlib
import sys
from pathlib import Path
from types import ModuleType

import netrules.rules
from netrules.rule import FileRule, ProjectRule, Rule, RuleName

_SHARED = Path(netrules.rules.__file__).parent
# Custom rule files load as this package, so one can `from ._helpers import ...`.
_CUSTOM_PACKAGE = "netrules_custom"


class SetupError(Exception):
    """The config, a rule file, or a checked file is unusable. The message is for the user."""


class RuleBook:
    """The shared rules and one project's custom rules, loaded when first needed."""

    def __init__(self, custom_folder: Path | None) -> None:
        self.custom = frozenset[RuleName]() if custom_folder is None else _names(custom_folder)
        self.shared = _names(_SHARED)
        repeated = sorted(self.custom & self.shared)
        if repeated:
            raise SetupError(f"custom rule has the name of a shared rule: {', '.join(repeated)}")
        if custom_folder is not None:
            package = ModuleType(_CUSTOM_PACKAGE)
            package.__path__ = [str(custom_folder)]
            sys.modules[_CUSTOM_PACKAGE] = package

    @property
    def names(self) -> frozenset[RuleName]:
        return self.shared | self.custom

    def rule(self, name: RuleName) -> Rule:
        package = _CUSTOM_PACKAGE if name in self.custom else netrules.rules.__name__
        module = importlib.import_module(f"{package}.{name.replace('-', '_')}")
        rule: object = vars(module).get("RULE")
        if not isinstance(rule, FileRule | ProjectRule):
            raise SetupError(f"{module.__file__} must set RULE to a FileRule or a ProjectRule")
        return rule


def _names(folder: Path) -> frozenset[RuleName]:
    """Name every rule file. A file that starts with `_` is a helper, not a rule."""

    files = [path for path in folder.glob("*.py") if not path.name.startswith("_")]
    for path in files:
        if not path.stem.isidentifier():
            raise SetupError(f"{path} must have a name Python can import, such as no_cast.py")
    return frozenset(RuleName(path.stem.replace("_", "-")) for path in files)
