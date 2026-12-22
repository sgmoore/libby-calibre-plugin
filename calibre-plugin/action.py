#
# Copyright (C) 2023 github.com/ping
#
# This file is part of the OverDrive Libby Plugin by ping
# OverDrive Libby Plugin for calibre / libby-calibre-plugin
#
# See https://github.com/ping/libby-calibre-plugin for more
# information
#
# Now being maintained at https://github.com/sgmoore/libby-calibre-plugin
#
import logging
from pathlib import Path

from calibre.constants import DEBUG, config_dir
from calibre.gui2 import error_dialog, open_url
from calibre.gui2.actions import InterfaceAction
from qt.core import QIcon, QPixmap, QSize, QToolButton

from . import (
    DEMO_MODE,
    PLUGINS_FOLDER_NAME,
    PLUGIN_ICON,
    PLUGIN_NAME,
    __version__,
    logger,
)
from .compat import QColor_fromString, _c
from .config import PREFS, PreferenceKeys, SearchMode
from .dialog import (
    BaseDialogMixin,
    CardsDialogMixin,
    HoldsDialogMixin,
    LoansDialogMixin,
    MagazinesDialogMixin,
    SearchDialogMixin,
    AdvancedSearchDialogMixin,
    TagsDialogMixin,
    DebugDialogMixin,
)
from .utils import (
    CARD_ICON,
    COVER_PLACEHOLDER,
    ICON_MAP,
    PluginImages,
    SimpleCache,
    svg_to_qicon,
)
from .tools.guiMode import GuiMode
from .workers import TagsWorker

from .tools.CustomLogger import CustomLogger
from typing import Optional, Tuple, TYPE_CHECKING


PLUGIN_DIR = Path(config_dir, PLUGINS_FOLDER_NAME)
CI_COMMIT_TXT = "commit.txt"


if TYPE_CHECKING:
    from calibre.utils.localization import _
    from .tools.lint_helper import load_translations , get_resources


load_translations()


class OverdriveLibbyAction(InterfaceAction):
    name = PLUGIN_NAME
    action_spec = (
        "OverDrive Libby",
        None,
        _("Import loans from your OverDrive Libby account"),
        (),
    )
    popup_type = QToolButton.MenuButtonPopup
    action_type = "current"
    action_add_menu = True
    action_menu_clone_qaction = _("Libby")
    dont_add_to = frozenset(["context-menu-device"])
    main_dialog = None
    development_version = None

    def genesis(self):
        # This method is called once per plugin, do initial setup here
        GuiMode.IsAvailable = True
        

        # extract icons
        try:
            image_resources = get_resources(
                [v.file for v in ICON_MAP.values()]
                + [PLUGIN_ICON, CARD_ICON, COVER_PLACEHOLDER],
                print_tracebacks_for_missing_resources=DEBUG,  # noqa
            )               
        except TypeError:
            # older than 6.2.0
            # ref: https://github.com/kovidgoyal/calibre/commit/ef6c2b439f3870c9b87184a63441ede054db0e34
            image_resources = get_resources(
                [v.file for v in ICON_MAP.values()]
                + [PLUGIN_ICON, CARD_ICON, COVER_PLACEHOLDER],
            )

        self.resources = {}
        for k, v in ICON_MAP.items():
            self.resources[k] = svg_to_qicon(
                image_resources.pop(v.file), QColor_fromString(v.color)
            )

        # card icon
        self.resources[PluginImages.Card] = image_resources.pop(CARD_ICON)

        # check if development, i.e. zip file contains commit.txt
        try :
            ci_commit = get_resources(CI_COMMIT_TXT , print_tracebacks_for_missing_resources=False)
            if ci_commit :
                if isinstance(ci_commit, bytes) :
                    ci_commit = ci_commit.decode("utf-8")
                if isinstance(ci_commit, str) :
                    self.development_version = ci_commit.strip() 
                        
                    formatter = logging.Formatter(
                                f'[{PLUGIN_NAME}/{".".join([str(d) for d in __version__])}'
                                f"*{self.development_version[:7]}] %(message)s"
                            )
                    if logger.handlers:
                        logger.handlers[0].setFormatter(formatter)
                    CustomLogger.ch.setFormatter(formatter)
        except Exception as err:
            print(err) 


        # book cover placeholder
        cover_pixmap = QPixmap(150, 200)
        cover_pixmap.loadFromData(image_resources.pop(COVER_PLACEHOLDER))
        cover_pixmap.setDevicePixelRatio(self.gui.devicePixelRatio())
        self.resources[PluginImages.CoverPlaceholder] = cover_pixmap

        # action icon
        plugin_icon = svg_to_qicon(image_resources.pop(PLUGIN_ICON), size=(300, 300))
        self.qaction.setIcon(plugin_icon)
        # set the cloned menu icon
        mini_plugin_icon = QIcon(
            plugin_icon.pixmap(QSize(32, 32), self.gui.devicePixelRatio())
        )
        self.menuless_qaction.setIcon(mini_plugin_icon)
        self.qaction.triggered.connect(self.show_dialog)
        qaction_menu = self.qaction.menu()
        qaction_menu.setToolTipsVisible(True)

        self.create_menu_action(
            qaction_menu,
            "overdrive-libby-config",
            _c("&Customize plugin"),
            "config.png",
            triggered=lambda: self.interface_action_base_plugin.do_user_config(
                self.gui
            ),
        )
        self.create_menu_action(
            qaction_menu,
            "overdrive-libby-search-book",
            _("Search for this book"),
            self.resources[PluginImages.Search],
            description=_("Search Libby for the book selected in calibre"),
            triggered=lambda: self.search_for_selected_book(author_only=False),
        )
        self.create_menu_action(
            qaction_menu,
            "overdrive-libby-search-author",
            _("Search for books by this author"),
            self.resources[PluginImages.Search],
            description=_("Search Libby for books by the author of the book selected in calibre"),
            triggered=lambda: self.search_for_selected_book(author_only=True),
        )
        self.create_menu_action(
            qaction_menu,
            "overdrive-libby-clear-cache",
            _("Clear cache"),
            self.resources[PluginImages.Delete],
            description=_("Clear cached data, e.g. titles, libraries"),
            triggered=self.clear_cache,
        )
        self.create_menu_action(
            qaction_menu,
            "overdrive-libby-help",
            _c("Help"),
            "help.png",
            description=_("View setup and usage help"),
            triggered=lambda: open_url(
                "https://github.com/sgmoore/libby-calibre-plugin#setup"
            ),
        )
        self.create_menu_action(
            qaction_menu,
            "overdrive-libby-changelog",
            _("What's New"),
            self.resources[PluginImages.Information],
            description=_("See what's changed in the latest release"),
            triggered=lambda: open_url(
                "https://github.com/sgmoore/libby-calibre-plugin/blob/main/CHANGELOG.md"
            ),
        )
        self.create_menu_action(
            qaction_menu,
            "overdrive-libby-mr",
            _("MobileRead"),
            self.resources[PluginImages.ExternalLink],
            description=_("Plugin thread on the MobileRead forums"),
            triggered=lambda: open_url(
                "https://www.mobileread.com/forums/showthread.php?t=354816"
            ),
        )
        self.libraries_cache = SimpleCache(
            persist_to_path=PLUGIN_DIR.joinpath(f"{PLUGIN_NAME}.libraries.json"),
            cache_age_days=PREFS[PreferenceKeys.CACHE_AGE_DAYS],
        )
        self.media_cache = SimpleCache(
            persist_to_path=PLUGIN_DIR.joinpath(f"{PLUGIN_NAME}.media.json"),
            cache_age_days=PREFS[PreferenceKeys.CACHE_AGE_DAYS],
        )

    def main_dialog_finished(self):
        self.main_dialog = None

    def clear_cache(self):
        self.libraries_cache.clear()
        self.libraries_cache.save()
        self.media_cache.clear()
        self.media_cache.save()
        TagsWorker.clear_series_cache()

    def search_for_selected_book(self, author_only: bool):
        """
        Opens the plugin and searches Libby for the title/author of the book currently selected in calibre.
        """
        book_ids = list(self.gui.library_view.get_selected_ids())
        if len(book_ids) != 1:
            error_dialog(
                self.gui,
                _("Search Libby"),
                _("Please select a single book in calibre to search for."),
                show=True,
            )
            return

        db = self.gui.current_db.new_api
        title = (db.field_for("title", book_ids[0]) or "").strip()
        authors = db.field_for("authors", book_ids[0]) or ()
        author = authors[0].strip() if authors else ""
        if author.casefold() == "unknown":
            author = ""

        if author_only and not author:
            error_dialog(
                self.gui,
                _("Search Libby"),
                _("The selected book does not have an author."),
                show=True,
            )
            return

        self.show_dialog()
        if self.main_dialog:  # it will not be open if the plugin still has no token
            self.main_dialog.search_for_book("" if author_only else title, author, force_advanced=True)

    def show_dialog(self):
        base_plugin_object = self.interface_action_base_plugin
        do_user_config = base_plugin_object.do_user_config

        # Jump into configuration if we are missing a token.
        if (not bool(PREFS[PreferenceKeys.LIBBY_TOKEN])) :
            self.interface_action_base_plugin.do_user_config(self.gui )

            # If we still do not have a token, then exit
            if (not bool(PREFS[PreferenceKeys.LIBBY_TOKEN])) :
                return     



        if not self.main_dialog:
            self.main_dialog = OverdriveLibbyDialog(
                self.gui,
                self.qaction.icon(),
                do_user_config,
                self.resources,
                self.libraries_cache,
                self.media_cache,
            )
            self.main_dialog.finished.connect(self.main_dialog_finished)
            window_title = _("OverDrive Libby v{version}{dev}").format(
                version=".".join([str(d) for d in __version__]),
                dev=f"*{self.development_version[:7]}"
                if self.development_version
                else "",
            )
            if DEMO_MODE:
                window_title = "OverDrive Libby"
            self.main_dialog.setWindowTitle(window_title)
        self.main_dialog.show()
        self.main_dialog.raise_()
        self.main_dialog.activateWindow()

    def apply_settings(self):
        self.libraries_cache.cache_age_days = PREFS[PreferenceKeys.CACHE_AGE_DAYS]
        self.media_cache.cache_age_days = PREFS[PreferenceKeys.CACHE_AGE_DAYS]
        self.libraries_cache.reload()
        self.media_cache.reload()
        if self.main_dialog:
            # close off main UI to make sure everything is consistent
            self.main_dialog.close()


class OverdriveLibbyDialog(
    DebugDialogMixin,
    CardsDialogMixin,
    AdvancedSearchDialogMixin,
    SearchDialogMixin,
    MagazinesDialogMixin,
    TagsDialogMixin,
    HoldsDialogMixin,
    LoansDialogMixin,
    BaseDialogMixin,
):
    def __init__(self, gui, icon, do_user_config, icons, libraries_cache, media_cache):
        super().__init__(gui, icon, do_user_config, icons, libraries_cache, media_cache)

        # this non-intuitive code is because Windows
        size_hint = self.sizeHint()
        w = size_hint.width()
        h = size_hint.height()
        if (
            PREFS[PreferenceKeys.MAIN_UI_WIDTH]
            and PREFS[PreferenceKeys.MAIN_UI_WIDTH] > 0
        ):
            w = PREFS[PreferenceKeys.MAIN_UI_WIDTH]
            CustomLogger.logger.debug("Using saved window width : %d", w)
        if (
            PREFS[PreferenceKeys.MAIN_UI_HEIGHT]
            and PREFS[PreferenceKeys.MAIN_UI_HEIGHT] > 0
        ):
            h = PREFS[PreferenceKeys.MAIN_UI_HEIGHT]
            CustomLogger.logger.debug("Using saved window height: %d", h)

        CustomLogger.logger.debug("Resizing window to: (%d, %d)", w, h)
        self.resize(QSize(w, h))

        if PREFS[PreferenceKeys.DISABLE_TAB_MAGAZINES]:
            self.tabs.setTabVisible(self.magazines_tab_index, False)

        if (
            PREFS[PreferenceKeys.LAST_SELECTED_TAB]
            and self.tabs.count() > PREFS[PreferenceKeys.LAST_SELECTED_TAB]
        ):
            self.tabs.setCurrentIndex(PREFS[PreferenceKeys.LAST_SELECTED_TAB])

        self.search_mode_changed.connect(lambda s: self.toggle_search_mode(s))
        self.search_mode_changed.emit(PREFS[PreferenceKeys.SEARCH_MODE])

        # A search requested from calibre's menu while the dialog is still syncing waits for the sync to finish,
        # as the search needs the library cards. This is connected after all the tabs' sync_ended handlers, so
        # they have already loaded the new data by the time it runs.
        self._pending_search: Optional[Tuple[str, str, bool]] = None
        self.sync_ended.connect(self.run_pending_search)

        self.sync(refresh =False)

    def search_for_book(self, title: str, author: str, force_advanced: bool = False):
        if self._sync_thread.isRunning():
            self._pending_search = (title, author, force_advanced)
        else:
            self._search_for(title, author, force_advanced)

    def run_pending_search(self, value: dict):
        pending, self._pending_search = self._pending_search, None
        if pending and value:  # value is empty if the sync failed
            self._search_for(*pending)

    def _search_for(self, title: str, author: str, force_advanced: bool):
        if force_advanced and PREFS[PreferenceKeys.SEARCH_MODE] != SearchMode.ADVANCED:
            # Same as the toggle button on the basic search tab. The basic search can't search by author alone, it
            # returns lots of books by other authors. This also hides the basic search tab.
            PREFS[PreferenceKeys.SEARCH_MODE] = SearchMode.ADVANCED
            self.search_mode_changed.emit(SearchMode.ADVANCED)

        # Otherwise do the same as the context menus: use whichever type of search is currently in use
        if PREFS[PreferenceKeys.SEARCH_MODE] == SearchMode.ADVANCED:
            self.adv_search_for(title, author)
        else:
            self.search_for(f"{title} {author}".strip())

    def toggle_search_mode(self, search_mode: str):
        # The Return key presses the dialog's default button. setAutoDefault() alone does not change which
        # button that is once the dialog has been shown, so the previous mode's (now hidden) Search button
        # would stay the default. Clear the old one first, then explicitly make the new one the default.
        if search_mode == SearchMode.BASIC:
            old_btn = getattr(self, "adv_search_btn", None)
            new_btn = getattr(self, "search_btn", None)
        elif search_mode == SearchMode.ADVANCED:
            old_btn = getattr(self, "search_btn", None)
            new_btn = getattr(self, "adv_search_btn", None)
        else:
            old_btn = new_btn = None
        if old_btn is not None:
            old_btn.setDefault(False)
            old_btn.setAutoDefault(False)
        if new_btn is not None:
            new_btn.setAutoDefault(True)
            new_btn.setDefault(True)

        if (
            search_mode == SearchMode.ADVANCED
            and hasattr(self, "search_tab_index")
            and hasattr(self, "adv_search_tab_index")
        ):
            self.tabs.setTabVisible(self.search_tab_index, False)
            self.tabs.setTabVisible(self.adv_search_tab_index, True)
        elif (
            search_mode == SearchMode.BASIC
            and hasattr(self, "search_tab_index")
            and hasattr(self, "adv_search_tab_index")
        ):
            self.tabs.setTabVisible(self.adv_search_tab_index, False)
            self.tabs.setTabVisible(self.search_tab_index, True)
