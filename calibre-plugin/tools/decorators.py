import traceback
import sys
from functools import wraps
from inspect import signature
from typing import Any , Dict, Tuple, Union, get_origin, get_args, get_type_hints
from dataclasses import is_dataclass, fields as dataclass_fields

from .guiMode import GuiMode

# `X | None` (PEP 604, types.UnionType) is a 3.10+ addition - types.UnionType
# doesn't exist as an attribute pre-3.10, so it's only referenced when available.
# Annotated as Tuple[object, ...] so mypy doesn't narrow it to the type of the first
# assignment (a 1-tuple of just Union) and then flag the later reassignment below.
_UNION_ORIGINS : Tuple[object, ...] = (Union,)
if sys.version_info >= (3, 10):
    import types
    _UNION_ORIGINS = (Union, types.UnionType)

# get_type_hints() re-evaluates every string annotation on the class/function and
# walks its whole MRO - expensive enough that calling it fresh on every single
# attribute assignment (as checked_setattr below does, once per field per instance)
# dominated real-world parsing time. Annotations don't change at runtime, so the
# result is cached the first time it's actually resolvable (still lazy, for the
# forward-ref reasons noted at each call site below) and reused after that.
_type_hints_cache : Dict[Any, Dict[str, Any]] = {}

def _cached_type_hints(obj):
    hints = _type_hints_cache.get(obj)
    if hints is None:
        hints = get_type_hints(obj)
        _type_hints_cache[obj] = hints
    return hints

def enforce_types(func):
    if sys.version_info >= (3, 10):

        if isinstance(func, type):
            # Applied to a class - typically stacked directly above @dataclass, e.g.:
            #   @enforce_types
            #   @dataclass
            #   class LibbyTagging: ...
            # @dataclass must run first so its generated __init__/field annotations exist for this to use. 
            # Hooking __setattr__ (rather than just __init__) covers *every* attribute assignment, not only the ones made while
            # constructing the object - so `some_tagging.titleId = "bad"` gets caught just as much as passing a bad value into 
            # LibbyTagging(...) does. The generated __init__ itself sets fields via `self.x = value`, which is why hooking 
            # __setattr__ alone is enough to also cover construction.
            cls = func
            original_setattr = cls.__setattr__

            @wraps(original_setattr)
            def checked_setattr(self, name, value):
                # Resolved lazily (not eagerly at decoration time), for the same reason
                # as the function wrapper below: a forward reference (e.g. a field typed
                # as this class's own name) may not exist in the module namespace yet
                # when the decorator runs - only by the time an instance is actually
                # used. Still cached (see _cached_type_hints) once it does resolve.
                expected_type = _cached_type_hints(type(self)).get(name)
                if expected_type and expected_type is not Any and not check_type(value, expected_type):
                    display_error(_describe_check_failure(f"Attribute '{name}'", value, expected_type, name))
                original_setattr(self, name, value)

            cls.__setattr__ = checked_setattr
            # Marks this class as self-policing every attribute it holds (both at
            # construction and on later mutation, since __init__ itself assigns via
            # self.x = value). check_type()'s dataclass branch uses this to trust an
            # already-validated nested instance with a cheap isinstance() rather than
            # walking its whole field tree again - see the comment there for why that
            # walk is otherwise pure redundant work that compounds with nesting depth.
            cls.__enforce_types_checked__ = True
            return cls


        sig = signature(func)

        @wraps(func)
        def wrapper(*args, **kwargs):
            # Resolved lazily (not eagerly at decoration time) rather than once at
            # decoration time, since a forward reference (e.g. a method returning its
            # own enclosing class) may not exist in the module namespace yet when the
            # decorator runs. Still cached (see _cached_type_hints) once it resolves.
            hints = _cached_type_hints(func)
            return_type = hints.get('return')

            bound_args = sig.bind(*args, **kwargs)
            for name, value in bound_args.arguments.items():
                expected_type = hints.get(name)
                if expected_type and expected_type is not Any and not check_type(value, expected_type):
                    display_error(_describe_check_failure(f"Argument '{name}'", value, expected_type, name))
            result = func(*args, **kwargs)

            if return_type is type(None):
                # get_type_hints() normalizes a `-> None` annotation to `type(None)`
                if result is not None:
                    display_error(f"Expected no return value, but got {type(result)} ({result})")
            elif return_type and return_type is not Any and not check_type(result, return_type):
                display_error(_describe_check_failure("Return value", result, return_type, "return value"))
            return result

        return wrapper
    else :
        return func

def check_type(value, expected_type):
    if not expected_type or expected_type is Any:
        return True

    origin = get_origin(expected_type)
    args   = get_args(expected_type)

    if origin is list:
        if not isinstance(value, list):
            return False
        if not args:  # List without parameters
            return True
        elem_type = args[0]
        if elem_type is Any:
            return True
        return all(check_type(x, elem_type) for x in value)

    if origin is dict:
        if not isinstance(value, dict):
            return False
        if not args:  # Dict without parameters
            return True
        key_type, val_type = args
        return all(
            check_type(k, key_type) and check_type(v, val_type)
            for k, v in value.items()
        )

    if origin in _UNION_ORIGINS:
        # isinstance() itself only accepts subscripted Union/Optional on 3.10+, and
        # even there it wouldn't recurse into our dataclass/list handling below -
        # so Union members are always checked explicitly rather than delegated.
        return any(check_type(value, arg) for arg in args)

    if isinstance(expected_type, type) and is_dataclass(expected_type):
        if not isinstance(value, expected_type):
            return False
        if getattr(expected_type, "__enforce_types_checked__", False):
            # This class validates every field itself, on construction and on every
            # later mutation (see enforce_types' checked_setattr) - so by the time a
            # value of this type exists at all, its own field tree already passed.
            # Re-walking that tree again here, every time this value is *referenced*
            # as someone else's field (e.g. a tag's `taggings` list gets re-verified
            # in full once for the tag and then again when the root's `tags` list is
            # set), is pure redundant work that compounds with nesting depth - it was
            # the dominant cost in real-world parsing. Trust it instead.
            return True
        # Fallback for a dataclass not decorated with @enforce_types: recurse into
        # fields so a nested dataclass tree (e.g. built by from_dict) is verified
        # field-by-field, not just checked at the top level.
        hints = _cached_type_hints(expected_type)
        return all(
            check_type(getattr(value, f.name), hints.get(f.name, f.type))
            for f in dataclass_fields(expected_type)
        )

    try :
        # fallback for non-parameterized types
        return isinstance(value, expected_type)
    except Exception :
        print(f'Error in isinstance(value, expected_type) {type(value)} {type(expected_type)}' )
        raise


def _describe_type_mismatch(value, expected_type, path):
    # Only called after check_type() has already failed, to pinpoint *why* -
    # e.g. which field of a nested dataclass was the actual problem, since the
    # top-level message alone ("must be X, got X") is uninformative whenever the
    # outer type matches and the real mismatch is buried in a nested field.
    # Returns None when there's nothing more specific to add.
    if not expected_type or expected_type is Any:
        return None

    origin = get_origin(expected_type)
    args   = get_args(expected_type)

    if origin is list:
        if not isinstance(value, list) or not args or args[0] is Any:
            return None
        elem_type = args[0]
        for i, x in enumerate(value):
            if not check_type(x, elem_type):
                nested_path = f"{path}[{i}]"
                return _describe_type_mismatch(x, elem_type, nested_path) or (
                    f"element '{nested_path}' expected {elem_type}, got {type(x)} ({x!r})"
                )
        return None

    if origin is dict:
        if not isinstance(value, dict) or not args:
            return None
        key_type, val_type = args
        for k, v in value.items():
            if not check_type(k, key_type):
                nested_path = f"{path}[key {k!r}]"
                return _describe_type_mismatch(k, key_type, nested_path) or (
                    f"key '{nested_path}' expected {key_type}, got {type(k)} ({k!r})"
                )
            if not check_type(v, val_type):
                nested_path = f"{path}[{k!r}]"
                return _describe_type_mismatch(v, val_type, nested_path) or (
                    f"value '{nested_path}' expected {val_type}, got {type(v)} ({v!r})"
                )
        return None

    if origin in _UNION_ORIGINS:
        return None  # the top-level message is already precise enough for a Union

    if isinstance(expected_type, type) and is_dataclass(expected_type):
        if not isinstance(value, expected_type):
            return None  # already covered by the top-level message
        hints = _cached_type_hints(expected_type)
        for f in dataclass_fields(expected_type):
            field_type = hints.get(f.name, f.type)
            field_value = getattr(value, f.name)
            if not check_type(field_value, field_type):
                field_path = f"{path}.{f.name}"
                return _describe_type_mismatch(field_value, field_type, field_path) or (
                    f"field '{field_path}' expected {field_type}, got {type(field_value)} ({field_value!r})"
                )
        return None

    return None  # plain isinstance mismatch - top-level message already covers it


def _describe_check_failure(label : str, value, expected_type, path : str) -> str :
    message = f"{label} must be {expected_type}, got {type(value)} ({value})"
    # Only worth enriching for a dataclass: that's the one case where "must be X,
    # got X" is genuinely uninformative (the outer type matches; the real mismatch
    # is buried in a field). For List/Union/plain-type mismatches, the message
    # above already shows the actual value and type, so leave it untouched.
    if isinstance(expected_type, type) and is_dataclass(expected_type):
        detail = _describe_type_mismatch(value, expected_type, path)
        if detail:
            message += f" — {detail}"
    return message


def display_error(message : str) :
    # For tests we thow an exception.
    # When running in developer mode we also throw an exception
    # When running normally, we only display/log a message.

    if GuiMode.IsAvailable :
        from ..config import developer_mode
        if not developer_mode() :
            stack_trace = ''.join(traceback.format_stack())

            msg = f"RunTime Validation failure {message}\r\n at {stack_trace}" 
            print(msg)

            from .CustomLogger import CustomLogger
            CustomLogger.log_and_format(msg)
            return 
        
    raise TypeError(message)


    

    
