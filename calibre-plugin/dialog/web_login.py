#
# Log in to Libby using an embedded browser (Qt WebEngine, which ships with calibre) and
# capture the identity token, so the user does not need to hunt for a setup code.
#
# The token is looked for in two places:
#   1. The browser's local storage, under the key "dewey:sentry.identity"
#   2. The "Authorization: Bearer ..." header sent to the Libby API (where Qt supports reading it)
#
# A candidate token is only accepted once Libby confirms that it belongs to an account
# with at least one library card, because libbyapp.com creates an anonymous token as soon as
# the page loads.
#
# The token is a credential, so it must never be written to the log.
#
import json
import re
import threading
from typing import Optional

from qt.core import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTimer,
    QVBoxLayout,
    pyqtSignal,
)

from .. import PLUGIN_NAME
from ..config import PREFS, PreferenceKeys
from ..tools.CustomLogger import CustomLogger

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from calibre.utils.localization import _

LIBBY_LOGIN_URL = "https://libbyapp.com/"
LOCAL_STORAGE_KEY = "dewey:sentry.identity"
POLL_INTERVAL_MS = 1500

_JWT_RE = re.compile(r"eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+")


def web_login_available() -> bool:
    """True if this calibre can show an embedded browser."""
    try:
        _import_webengine()
        return True
    except Exception:  # noqa
        return False


def _import_webengine():
    try:
        from qt.webengine import (  # type: ignore
            QWebEnginePage,
            QWebEngineProfile,
            QWebEngineUrlRequestInterceptor,
            QWebEngineView,
        )
    except ImportError:
        from qt.core import (  # type: ignore
            QWebEnginePage,
            QWebEngineProfile,
            QWebEngineUrlRequestInterceptor,
            QWebEngineView,
        )
    return QWebEnginePage, QWebEngineProfile, QWebEngineUrlRequestInterceptor, QWebEngineView


def extract_token(raw: Optional[str]) -> str:
    """
    Pull the identity token out of whatever was stored/sent. Accepts a bare token,
    "Bearer <token>", a JSON string, or a JSON object containing the token.
    Returns "" if nothing token-like is found.
    """
    if not raw:
        return ""
    raw = raw.strip()
    if raw.lower().startswith("bearer "):
        raw = raw[7:].strip()
    try:
        value = json.loads(raw)
    except (ValueError, TypeError):
        value = raw
    if isinstance(value, dict):
        for key in ("identity", "libby_token", "token", "value"):
            if isinstance(value.get(key), str) and value[key]:
                return extract_token(value[key])
        value = json.dumps(value)
    if isinstance(value, str):
        match = _JWT_RE.search(value)
        if match:
            return match.group(0)
        value = value.strip().strip('"')
        # Not a JWT, but long enough to be treated as a token the same way a pasted one is.
        if len(value) > 100 and " " not in value:
            return value
    return ""


def _make_interceptor_class(base, token_found_signal_owner):
    class _AuthHeaderInterceptor(base):
        # Runs on the network thread, so only emit a (queued) signal from here.
        def interceptRequest(self, info):
            try:
                headers = info.httpHeaders()  # Qt >= 6.2 only
            except Exception:  # noqa
                return
            for name, value in headers.items():
                if bytes(name).lower() == b"authorization":
                    token_found_signal_owner.header_seen.emit(bytes(value).decode("latin-1"))

    return _AuthHeaderInterceptor


class LibbyWebLoginDialog(QDialog):
    header_seen = pyqtSignal(str)
    validated = pyqtSignal(str, bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.token: str = ""
        self._tried: set = set()
        self._validating = False

        QWebEnginePage, QWebEngineProfile, QWebEngineUrlRequestInterceptor, QWebEngineView = _import_webengine()

        self.setWindowTitle(_("{plugin}: Log in to Libby").format(plugin=PLUGIN_NAME))
        self.resize(520, 780)

        layout = QVBoxLayout(self)
        self.status_lbl = QLabel(
            _("Log in to Libby below and add your library card if asked. This window closes automatically when you are done.")
        )
        self.status_lbl.setWordWrap(True)
        layout.addWidget(self.status_lbl)

        # A profile with no name is off the record: nothing is written to disk.
        self.profile = QWebEngineProfile(self)
        self._interceptor = _make_interceptor_class(QWebEngineUrlRequestInterceptor, self)(self)
        if hasattr(self.profile, "setUrlRequestInterceptor"):  # Qt6
            self.profile.setUrlRequestInterceptor(self._interceptor)
        elif hasattr(self.profile, "setRequestInterceptor"):  # Qt5
            self.profile.setRequestInterceptor(self._interceptor)

        self.page = QWebEnginePage(self.profile, self)
        self.view = QWebEngineView(self)
        self.view.setPage(self.page)
        layout.addWidget(self.view, stretch=1)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.cancel_btn = QPushButton(_("Cancel"), self)
        self.cancel_btn.clicked.connect(self.reject)
        buttons.addWidget(self.cancel_btn)
        layout.addLayout(buttons)

        self.header_seen.connect(self._on_candidate_raw)
        self.validated.connect(self._on_validated)

        self.timer = QTimer(self)
        self.timer.setInterval(POLL_INTERVAL_MS)
        self.timer.timeout.connect(self._poll_local_storage)
        self.timer.start()

        self.view.load(self._qurl(LIBBY_LOGIN_URL))

    @staticmethod
    def _qurl(url: str):
        from qt.core import QUrl

        return QUrl(url)

    # --- finding the token -------------------------------------------------------------
    def _poll_local_storage(self):
        if self._validating:
            return
        host = self.page.url().host()
        if host != "libbyapp.com" and not host.endswith(".libbyapp.com"):
            return
        js = "localStorage.getItem(%s)" % json.dumps(LOCAL_STORAGE_KEY)
        self.page.runJavaScript(js, self._on_candidate_raw)

    def _on_candidate_raw(self, raw):
        token = extract_token(raw if isinstance(raw, str) else "")
        if not token or token in self._tried or self._validating:
            return
        self._tried.add(token)
        self._validating = True
        self.status_lbl.setText(_("Checking your Libby account..."))
        threading.Thread(target=self._validate, args=(token,), daemon=True).start()

    def _validate(self, token: str):
        # Worker thread: no Qt widgets here, only emit a signal.
        ok = False
        try:
            from ..libby import LibbyClient

            client = LibbyClient(
                identity_token=token,
                timeout=PREFS[PreferenceKeys.NETWORK_TIMEOUT],
                max_retries=PREFS[PreferenceKeys.NETWORK_RETRY],
            )
            ok = client.is_logged_in()
        except Exception as err:  # noqa
            CustomLogger.logger.warning("Web login token check failed: %s", type(err).__name__)
        self.validated.emit(token, ok)

    def _on_validated(self, token: str, ok: bool):
        self._validating = False
        if ok:
            self.token = token
            self.accept()
        else:
            self.status_lbl.setText(
                _("Waiting for you to log in to Libby and add a library card. This window closes automatically when you are done.")
            )

    # --- cleanup -----------------------------------------------------------------------
    def done(self, result):
        self.timer.stop()
        # The page must be destroyed before its profile.
        self.view.setPage(None)
        self.page.deleteLater()
        self.profile.deleteLater()
        super().done(result)
