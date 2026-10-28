from contextlib import contextmanager
from datetime import datetime
from timeit import default_timer as timer
from typing import Iterator, Optional
from urllib.parse import urlsplit

from .CustomLogger import CustomLogger, Redactor

@contextmanager
def time_api_call(client_name: str, endpoint: str, method: Optional[str] = None) -> Iterator[None]:
    """
    Times an api call and reports it on the Debug tab (and the log), whether it succeeds or not.
    Only the path of the endpoint is reported, never the query string.
    """
    start = timer()
    outcome = ""
    try:
        yield
    except Exception as err:
        outcome = f" FAILED ({type(err).__name__})"
        raise
    finally:
        elapsed = timer() - start
        path = urlsplit(endpoint).path or endpoint

        path = Redactor.redact_sensitive_data_from_simple_string(path)

        line = f"{datetime.now():%H:%M:%S} : API {client_name:<9} {(method or ''):<4} {path} took {elapsed:.3f}s{outcome}"
        CustomLogger.logger.info(line)
        try:
            from .debug_panel import DebugPanel
            DebugPanel.add(line)
        except ImportError:  # no Qt available, e.g. when running the unit tests
            pass
