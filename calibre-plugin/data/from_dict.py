from dataclasses import fields, is_dataclass
from typing import get_origin, get_args, get_type_hints, List, Any, Dict, Type, Tuple, Union
import sys


# `X | None` (PEP 604, types.UnionType) is a 3.10+ addition - types.UnionType
# doesn't exist as an attribute pre-3.10, so it's only referenced when available.
# Annotated as Tuple[object, ...] so mypy doesn't narrow it to the type of the first
# assignment (a 1-tuple of just Union) and then flag the later reassignment below.
_UNION_ORIGINS : Tuple[object, ...] = (Union,)
if sys.version_info >= (3, 10):
    import types
    _UNION_ORIGINS = (Union, types.UnionType)

# get_type_hints() re-evaluates every string annotation and walks the whole MRO -
# expensive enough that calling it fresh for every dict in a list (e.g. once per
# item when parsing hundreds of same-shaped taggings) was a major cost. A class's
# hints don't change at runtime, so cache them the first time they're resolved.
_type_hints_cache : Dict[Any, Dict[str, Any]] = {}

def _cached_type_hints(cls):
    hints = _type_hints_cache.get(cls)
    if hints is None:
        hints = get_type_hints(cls)
        _type_hints_cache[cls] = hints
    return hints

def _is_optional(tp):
    # `Optional[X]` (typing.Union) and `X | None` (types.UnionType, PEP 604) are
    # both used across the dataclasses here, so both must be recognized.
    return get_origin(tp) in _UNION_ORIGINS and type(None) in get_args(tp)

def _strip_optional(tp):
    if _is_optional(tp):
        return next(t for t in get_args(tp) if t is not type(None))
    return tp

_PRIMITIVE_SCALARS = (int, float, str, bool)

def from_dict(cls: Type[Any], data: Any, debug=False) -> Any:
    """
    Convert data (from json.loads) into an instance of dataclass `cls`.
    `cls` may be a dataclass type, a basic type, a list[...] annotation, or Optional[...] wrapper.
    """
    if data is None:
        return None

    if debug :
        print("------")
        print(cls)
        print("------")
        
        print(data)
        print('------')

    # Handle Optional[T]
    if _is_optional(cls):
        inner = _strip_optional(cls)
        return from_dict(inner, data)

    # Handle dataclass
    if is_dataclass(cls) and isinstance(data, dict):

        # Resolve real type objects, not the string forward-refs that dataclasses
        # stores in f.type when the defining module uses `from __future__ import annotations`.
        hints = _cached_type_hints(cls)

        init_kwargs : Dict[str, Any] = {}
        for f in fields(cls):
            name = f.name
            # Field name is the JSON key unless overridden, e.g. for keys that aren't
            # valid Python identifiers: field(metadata={"json_key": "wish-list-sync"})
            json_key = f.metadata.get("json_key", name)
            if debug :
                print(name)
            ftype = hints.get(name, f.type)
            if json_key not in data:
                # missing key -> use default if provided, else None for Optional
                if _is_optional(ftype):
                    init_kwargs[name] = None
                # else leave it out so dataclass default or required behavior applies
                else :
                    print(f'{json_key} is not found in keys {data.keys()}')
                continue
            value = data[json_key]
            init_kwargs[name] = from_dict(ftype, value)

        if debug :
            print(init_kwargs)
        return cls(**init_kwargs)

    # Handle lists / sequences: annotation like List[T]
    origin = get_origin(cls)
    if origin is list or origin is List:
        (elem_type,) = get_args(cls)
        if not isinstance(data, list):
            raise TypeError(f"Expected list for {cls}, got {type(data)}")
        return [from_dict(elem_type, item) for item in data]

    # Handle dicts with known value type: Dict[K, V]
    if origin is dict or origin is Dict:
        key_type, val_type = get_args(cls)
        if not isinstance(data, dict):
            raise TypeError(f"Expected dict for {cls}, got {type(data)}")
        return {from_dict(key_type, k): from_dict(val_type, v) for k, v in data.items()}

    # Fallback: assume primitive (int, str, float, bool) or passthrough.
    # The API is inconsistent about whether numeric-looking fields (e.g. ids) come
    # back as JSON numbers or JSON strings, so coerce between primitive scalars
    # rather than leaving a str where an int (or vice versa) was declared.
    if cls in _PRIMITIVE_SCALARS and isinstance(data, _PRIMITIVE_SCALARS) and not isinstance(data, cls):
        return cls(data)
    return data



