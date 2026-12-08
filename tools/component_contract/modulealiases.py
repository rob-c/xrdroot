"""Allow only reviewed downward compatibility names for one actual source module."""

from __future__ import annotations

import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .model import Policy


@dataclass(frozen=True)
class ModuleAlias:
    target: str
    reason: str


def parse_aliases(raw: dict[str, Any]) -> dict[str, ModuleAlias]:
    from .model import ContractError

    result = {}
    for name, value in raw.items():
        if set(value) != {"target", "reason"} or not isinstance(value["reason"], str):
            raise ContractError(f"Module alias {name} needs an exact target and review reason.")
        if not isinstance(value["target"], str) or not value["reason"].strip():
            raise ContractError(f"Module alias {name} needs an exact target and review reason.")
        result[name] = ModuleAlias(**value)
    return result


def validate_aliases(policy: Policy) -> None:
    from .imports import modules
    from .model import ContractError

    if not policy.module_aliases:
        return
    known = modules(policy)
    for name, alias in policy.module_aliases.items():
        if name == policy.package or name not in known:
            raise ContractError(f"Module alias {name} must name two concrete source modules.")
        if alias.target == name or alias.target in policy.module_aliases:
            raise ContractError(f"Module alias {name} cannot chain or refer to itself.")
        if alias.target in known:
            if policy.owner(alias.target) not in policy.closure(policy.owner(name)):
                raise ContractError(
                    f"Module alias {name} points outside its downward component closure."
                )
        elif not _names_hard_package(policy, name, alias.target):
            raise ContractError(
                f"Module alias {name} must name a source module of a component below its "
                "owner, or a module of a hard package its owner declares."
            )


def _names_hard_package(policy: Policy, name: str, target: str) -> bool:
    """Whether ``target`` is a module of a hard package the alias's owner declares.

    A compatibility name for a module that moved out of the library - as the
    RNTuple reader moved to ``pyntuple`` - is answered by the installed hard
    package, whose origin no source tree in this checkout can vouch for; the
    hard dependency the owner declares vouches for it instead, and the loaded
    module's identity is the rest of the guarantee.
    """
    hard = policy.components[policy.owner(name)].hard
    return target.partition(".")[0] in hard


def _installed_under(module: Any, origin: Path, engines: Sequence[str]) -> bool:
    """Whether ``module`` came from an installed hard engine package declared in ``engines``."""
    mod_name = getattr(module, "__name__", "")
    if not isinstance(mod_name, str) or not mod_name:
        return False
    top = mod_name.partition(".")[0]
    if top not in engines:
        return False
    pkg_file = getattr(sys.modules.get(top), "__file__", None)
    if not isinstance(pkg_file, str):
        return False
    pkg_path = Path(pkg_file).resolve()
    return origin == pkg_path or pkg_path.parent in origin.parents


def verify_origin(
    module: Any, source: Path, name: str, root: Path | None = None, engines: Sequence[str] = ()
) -> None:  # fmt: skip
    """The loaded module must come from this checkout, or from an engine it declares.

    A wrapper module assigns the engine's module over its own name, so what a deep
    import loaded is the engine's module and its origin is the engine's tree - either
    a sibling source tree in this checkout or an installed hard package the owner's
    dependencies declare. The identity of the loaded module is the rest of the
    guarantee, and every other origin is another tree's.
    """
    origin = getattr(module, "__file__", None)
    if isinstance(origin, str):
        resolved = Path(origin).resolve()
        if resolved == source.resolve():
            return
        if root is not None:
            for engine in engines:
                if (root / engine / "src").resolve() in resolved.parents:
                    return
        if _installed_under(module, resolved, engines):
            return
    raise ImportError(f"Component isolation loaded {name} from another source tree.")


def verify_alias(policy: Policy, name: str, module: Any, loaded: dict[str, Any]) -> None:
    from .imports import modules

    target = policy.module_aliases[name].target
    if module is not loaded.get(target):
        raise ImportError(f"Declared module alias {name} is not the loaded {target} module.")
    known = modules(policy)
    if target in known:
        hard = policy.components[policy.owner(name)].hard
        verify_origin(module, policy.root / known[target].path, name, policy.root, hard)
