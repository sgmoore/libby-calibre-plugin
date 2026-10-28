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
import copy

from ..data.tags_classes import LibbyTagsClass
from qt.core import Qt, QMenu, QIcon, QCursor

from .base import BaseDialogMixin
from .. import DEMO_MODE
from ..compat import _c
from ..config import PREFS, PreferenceKeys # , BorrowActions
from ..libby import LibbyClient
from ..models import get_media_title, truncate_for_display, get_waitdays_integer 
from ..utils import PluginImages, obfuscate_name
from ..tools.CustomLogger import CustomLogger

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..tools.lint_helper import load_translations
    from calibre.utils.localization import _, ngettext

load_translations()


class SearchBaseDialog(BaseDialogMixin):
    def __init__(self, *args):
        super().__init__(*args)

    def _wrap_for_rich_text(self, txt):
        return f"<p>{txt}</p>"

    def _borrow_tooltip(self, media, site_availability):
        available_copies = site_availability.get(
            "luckyDayAvailableCopies", 0
        ) + site_availability.get("availableCopies", 0)
        owned_copies = site_availability.get(
            "luckyDayOwnedCopies", 0
        ) + site_availability.get("ownedCopies", 0)
        texts = [f'<b>{site_availability["__library"]["name"]}</b>']
        if available_copies:
            texts.append(
                ngettext(
                    "<b>{n}</b> copy available.",
                    "<b>{n}</b> copies available.",
                    available_copies,
                ).format(n=available_copies)
            )
        if owned_copies:
            texts.append(
                ngettext("{n} copy owned.", "{n} copies owned.", owned_copies).format(
                    n=owned_copies
                )
            )
        return self._wrap_for_rich_text("<br>".join(texts))

    def _hold_tooltip(self, media, site_availability):
        owned_copies = site_availability.get("ownedCopies", 0)
        texts = [
            f'<b>{site_availability["__library"]["name"]}</b>',
            _("Estimated wait days: <b>{n}</b>.").format(
                n=site_availability.get("estimatedWaitDays", 0) or _c("Unknown")
            ),
            _("You will be number {n} in line.").format(
                n=site_availability.get("holdsCount", 0) + 1
            ),
            ngettext("{n} copy ordered.", "{n} copies ordered.", owned_copies).format(
                n=owned_copies
            )
            if media.get("isPreReleaseTitle", False)
            else ngettext(
                "{n} copy in use.", "{n} copies in use.", owned_copies
            ).format(n=owned_copies),
        ]
        return self._wrap_for_rich_text("<br>".join(texts))

    def view_selection_model_selectionchanged(self, borrow_btn, hold_btn, view, model):
        selection_model = view.selectionModel()
        if not selection_model.hasSelection():
            # selection cleared
            borrow_btn.borrow_menu = None
            borrow_btn.setMenu(None)
            hold_btn.borrow_menu = None
            hold_btn.setMenu(None)
            CustomLogger.logger.debug("view_selection_model_selectionchanged  : no selection so clearing menu")
            return

        indices = selection_model.selectedRows()
        media = indices[-1].data(Qt.UserRole)
        self.status_bar.showMessage(get_media_title(media, include_subtitle=True), 3000)

     
        self.update_borrow_btn_text(media, borrow_btn)

   

        available_sites = self.get_available_sites(media, model)

        borrow_sites = [
            s
            for s in available_sites
            if s.get("isAvailable") or s.get("luckyDayAvailableCopies")
        ]
        hold_sites = [
            s
            for s in available_sites
            if not (s.get("isAvailable") or s.get("luckyDayAvailableCopies"))
        ]
        if borrow_sites:
            borrow_menu = QMenu()
            borrow_menu.setToolTipsVisible(True)
            for site in borrow_sites:
                cards = model.get_cards_for_library_key(site["advantageKey"])
                for card in cards:
                    card_action = borrow_menu.addAction(
                        QIcon(self.get_card_pixmap(site["__library"])),
                        truncate_for_display(
                            f'{card["advantageKey"]}: {card.get("cardName") or ""}',
                            font=borrow_menu.font(),
                        ),
                    )
                    if not LibbyClient.can_borrow(card):
                        card_action.setToolTip(
                            self._wrap_for_rich_text(
                                "<br>".join(
                                    [
                                        f'<b>{site["__library"]["name"]}</b>',
                                        _("This card is out of loans."),
                                    ]
                                )
                            )
                        )
                        card_action.setEnabled(False)
                        continue

                    if model.has_loan(media["id"], card["cardId"]):
                        card_action.setToolTip(
                            self._wrap_for_rich_text(
                                "<br>".join(
                                    [
                                        f'<b>{site["__library"]["name"]}</b>',
                                        _("You already have a loan for this title."),
                                    ]
                                )
                            )
                        )
                        card_action.setEnabled(False)
                        continue

                    card_action.setToolTip(self._borrow_tooltip(media, site))
                    media_for_borrow = copy.deepcopy(media)
                    media_for_borrow["cardId"] = card["cardId"]
                    card_action.triggered.connect(
                        # this is from the holds tab
                        lambda checked, m=media_for_borrow, s=site: self.borrow_book(
                            m,
                            availability=s
                        )
                    )
            borrow_btn.setEnabled(True)
            # borrow_btn.setText()
            borrow_btn.borrow_menu = borrow_menu
            CustomLogger.logger.debug("view_selection_model_selectionchanged  : setting menu")
            borrow_btn.setMenu(borrow_menu)
        else:
            borrow_btn.borrow_menu = None
            CustomLogger.logger.debug("view_selection_model_selectionchanged  :no sites so clearing menu")
            borrow_btn.setMenu(None)
            borrow_btn.setEnabled(False)

        if hold_sites:
            hold_menu = QMenu()
            hold_menu.setToolTipsVisible(True)

            title = media.get("title")
            print()
            CustomLogger.logger.debug(f"Creating Hold site menu for {title}")

            for site in hold_sites:
                libraryName = site["advantageKey"] 
                cards = model.get_cards_for_library_key(site["advantageKey"])
                for card in cards:

                    wait_days_old = site.get("estimatedWaitDays", 0) 
                    wait_days = get_waitdays_integer(title , libraryName , site)
                    if (wait_days_old != wait_days) :
                        CustomLogger.logger.warning(f">>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>  Wait days different {wait_days} <> {wait_days_old} for {title} {libraryName}")

                    card_action = hold_menu.addAction(
                        QIcon(self.get_card_pixmap(site["__library"])),

                        truncate_for_display(
                            f'ETA {wait_days} days from {card["advantageKey"]}: {card.get("cardName") or ""}',
                            font=hold_menu.font(),
                        ),
                    )
                    if not LibbyClient.can_place_hold(card):
                        card_action.setToolTip(
                            self._wrap_for_rich_text(
                                "<br>".join(
                                    [
                                        f'<b>{site["__library"]["name"]}</b>',
                                        _("This card is out of holds."),
                                    ]
                                )
                            )
                        )
                        card_action.setEnabled(False)
                        continue
                    if model.has_hold(media["id"], card["cardId"]):
                        card_action.setToolTip(
                            self._wrap_for_rich_text(
                                "<br>".join(
                                    [
                                        f'<b>{site["__library"]["name"]}</b>',
                                        _("You already have a hold for this title."),
                                    ]
                                )
                            )
                        )
                        card_action.setEnabled(False)
                        continue

                    card_action.setToolTip(self._hold_tooltip(media, site))
                    card_action.triggered.connect(
                        lambda checked, m=media, c=card: self.create_hold(m, c)
                    )
            
            CustomLogger.logger.debug("Finished Creating Hold site menu")
            print()
            hold_btn.setEnabled(True)
            hold_btn.hold_menu = hold_menu
            hold_btn.setMenu(hold_menu)
        else:
            hold_btn.borrow_menu = None
            hold_btn.setMenu(None)
            hold_btn.setEnabled(False)

    def view_context_menu_requested(self, pos, view, model):
        selection_model = view.selectionModel()
        if not selection_model.hasSelection():
            return
        mi = view.indexAt(pos)
        media = mi.data(Qt.UserRole)

        menu = QMenu(self)
        menu.setToolTipsVisible(True)
        available_sites = self.get_available_sites(media, model, True)
        view_in_libby_menu = QMenu(_("View in Libby"))
        view_in_libby_menu.setIcon(self.resources[PluginImages.ExternalLink])
        view_in_libby_menu.setToolTipsVisible(True)
        for site in available_sites:
            _card = site["__card"]
            library = site["__library"]
            libby_action = view_in_libby_menu.addAction(
                QIcon(self.get_card_pixmap(site["__library"])),
                _card["advantageKey"]
                if not DEMO_MODE
                else obfuscate_name(_card["advantageKey"]),
            )
            libby_action.setToolTip(library["name"])
            libby_action.triggered.connect(
                lambda checked, c=_card: self.view_in_libby_action_triggered(
                    [mi], model, c
                )
            )
        menu.addMenu(view_in_libby_menu)
        view_in_overdrive_menu = QMenu(_("View in OverDrive"))
        view_in_overdrive_menu.setIcon(self.resources[PluginImages.ExternalLink])
        view_in_overdrive_menu.setToolTipsVisible(True)
        for site in available_sites:
            _card = site["__card"]
            library = site["__library"]
            overdrive_action = view_in_overdrive_menu.addAction(
                QIcon(self.get_card_pixmap(site["__library"])),
                _card["advantageKey"]
                if not DEMO_MODE
                else obfuscate_name(_card["advantageKey"]),
            )
            overdrive_action.setToolTip(library["name"])
            overdrive_action.triggered.connect(
                lambda checked, c=_card: self.view_in_overdrive_action_triggered(
                    [mi], model, c
                )
            )
        menu.addMenu(view_in_overdrive_menu)

        if PREFS[PreferenceKeys.ENABLE_LIBBY_TAGS] :

            libby_tags_menu = QMenu(_("Tags as ..."))
            libby_tags_menu.setIcon(self.resources[PluginImages.Information])
            libby_tags_menu.setToolTipsVisible(True)

            libby_tags = LibbyTagsClass.get_libby_tags(False)
            if libby_tags :
                for tag in libby_tags :

                    # Create a new Submenu for each tag. Note - we need to set the parent to libby_tags_menu so Qt's own ownership keeps this submenu alive.
                    # Without a parent, each one loses its only Python reference on the next loop iteration and gets garbage collected before the menu is ever
                    # shown, which results in just the last submenu being displayed.
                    libby_tag_submenu = QMenu(tag.name, libby_tags_menu)
                    libby_tag_submenu.setToolTip(tag.description)
                    libby_tags_menu.addMenu(libby_tag_submenu)

                    for site in available_sites:
                        _card = site["__card"]
                        card_id    = _card["cardId"]
                        library    = site["__library"]
                        website_Id = library["websiteId"]
                        tag_action = libby_tag_submenu.addAction(
                                    QIcon(self.get_card_pixmap(site["__library"])),
                                    _card["advantageKey"]
                                    if not DEMO_MODE
                                    else obfuscate_name(_card["advantageKey"]),
                                )
                        tag_action.setToolTip(library["name"])
                        tag_action.triggered.connect(
                            lambda checked, tag=tag, card_id=card_id, website_Id=website_Id: 
                            self.tag_action_triggered([mi], model, tag, card_id, website_Id)
                        )
                    CustomLogger.log_simple_string(f'Added {tag.name} to context_menu')
            else :
                CustomLogger.log_simple_string('No libby tags added to context_menu')
            menu.addMenu(libby_tags_menu)

        selected_search = view.indexAt(pos).data(Qt.UserRole)
        # view book details
        self.add_view_book_details_menu_action(menu, selected_search)
        # copy share link
        self.add_copy_share_link_menu_action(menu, selected_search)
        # find calibre matches
        self.add_find_library_match_menu_action(menu, selected_search)
        # search for author
        self.add_search_for_title_menu_action(
            menu, selected_search, search_for_author=True
        )

        menu.exec(QCursor.pos())
