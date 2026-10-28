from .base import BaseDialogMixin
from ..tools.debug_panel import DebugPanel

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..tools.lint_helper import load_translations
    from calibre.utils.localization import _

load_translations()


class DebugDialogMixin(BaseDialogMixin):
    def __init__(self, *args):
        super().__init__(*args)
        self.debug_panel = DebugPanel(self)
        self.debug_tab_index = self.add_tab(self.debug_panel, _("Debug"))
