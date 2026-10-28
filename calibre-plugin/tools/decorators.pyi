# Type stub for decorators.py, giving `enforce_types` a signature-preserving
# type for static type checkers.
#
# The real implementation in decorators.py is deliberately left unannotated:
# it must run on Python 3.8, and ParamSpec - needed to express "returns a
# callable with the same signature it was given" - only exists from 3.10
# onward. Without this stub, mypy infers `Any` for every @enforce_types
# -decorated method (it doesn't special-case @functools.wraps the way
# pyright does), which silently disables mypy's own checks - e.g.
# `if not tag.is_fully_loaded:` (a forgotten call) - for anything this
# decorator touches. Stub files are exempt from the runtime-syntax
# constraint that applies to decorators.py itself: mypy always reads .pyi
# files with the latest typing features, regardless of the target
# python_version being checked.
#
# Keep in sync with decorators.py's public surface (currently just these two
# names are imported elsewhere in the codebase).

from typing import Any, Callable, TypeVar, overload
# ParamSpec needs typing_extensions here, not typing: mypy resolves `typing`
# against the *checked* python_version's typeshed profile even inside a .pyi
# file, and ParamSpec isn't in the 3.8 profile. typing_extensions backports it
# for type-checking purposes regardless of target version - and since .pyi
# files are never imported by the real interpreter, this isn't a runtime
# dependency, only a dev-time one (already present wherever mypy is installed).
from typing_extensions import ParamSpec

_P = ParamSpec("_P")
_R = TypeVar("_R")
_T = TypeVar("_T", bound=type)

@overload
def enforce_types(func: _T) -> _T: ...  # applied to a class
@overload
def enforce_types(func: Callable[_P, _R]) -> Callable[_P, _R]: ...  # applied to a function/method
def check_type(value: Any, expected_type: Any) -> bool: ...
