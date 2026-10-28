from typing import List, Optional

from qt.core import QObject, QPlainTextEdit, pyqtSignal

from ..compat import compat_enum


class _DebugBridge(QObject):
    """Lets any thread post text to the panel; Qt queues it onto the GUI thread."""

    message = pyqtSignal(str)


_bridge: Optional[_DebugBridge] = None
_panel: Optional["DebugPanel"] = None
_backlog: List[str] = []  # lines added while the dialog (and so the panel) isn't open
_MAX_BACKLOG = 5000


class DebugPanel(QPlainTextEdit):
    """Read-only, scrollable text box for the Debug tab."""

    def __init__(self, parent=None):
        super().__init__(parent)
        global _bridge, _panel
        self.setReadOnly(True)
        self.setLineWrapMode(compat_enum(QPlainTextEdit, "LineWrapMode.NoWrap"))
        if _bridge is None:
            _bridge = _DebugBridge()
        _bridge.message.connect(self._append_and_scroll)
        _panel = self
        self.destroyed.connect(DebugPanel._panel_destroyed)
        if _backlog:
            self.setPlainText("\n".join(_backlog))
            self._scroll_to_bottom()

    @staticmethod
    def _panel_destroyed(*_args) -> None:
        global _panel
        _panel = None

    def _scroll_to_bottom(self) -> None:
        bar = self.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _append_and_scroll(self, text: str) -> None:
        self.appendPlainText(text)
        self._scroll_to_bottom()

    @staticmethod
    def add(text: str) -> None:
        """
        Append text to the Debug tab, scrolling so it is visible. Safe to call from any thread,
        and before the dialog is opened (the text is shown when the tab is next created).
        """
        _backlog.append(text)
        if len(_backlog) > _MAX_BACKLOG:
            del _backlog[: len(_backlog) - _MAX_BACKLOG]
        if _panel is not None and _bridge is not None:
            _bridge.message.emit(text)
