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
from urllib.parse import quote_plus

from calibre.gui2.dialogs.confirm_delete import confirm
from calibre.gui2 import error_dialog, open_url, question_dialog

from qt.core import (
    QComboBox,
    QCursor,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QThread,
    QWidget,
    Qt,
)

from .base import BaseDialogMixin
from .widgets import DefaultQPushButton, DefaultQTableView
# from ..borrow_book import LibbyBorrowMedia
from ..compat import (
    QHeaderView_ResizeMode_ResizeToContents,
    QHeaderView_ResizeMode_Stretch,
  #  QSlider_TickPosition_TicksBelow,
    _c,
)
from ..config import PREFS, PreferenceKeys
# from ..hold_actions import LibbyHoldCancel, LibbyHoldUpdate
# from ..libby import LibbyClient
from ..models import (
    LibbyTagsClass,
    LibbyTaggedBooksModel,
    LibbyTagNamesModel,
    LibbyTaggedBooksSortFilterModel,
    get_waitdays_integer,
    NEVER_AVAILABLE
#    get_media_title,
#   is_valid_type,
)
from ..utils import PluginImages
from ..tools.CustomLogger import CustomLogger
from ..data.tags_classes import LibbyTag , LibbyTagging
# from ..data.from_dict import from_dict
from ..workers import TagsWorker, WaitDaysWorker

from typing import List, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from ..tools.lint_helper import load_translations
    from calibre.utils.localization import _ 


load_translations()

class TagsDialogMixin(BaseDialogMixin):
    def __init__(self, *args):

        
        super().__init__(*args)
        if not PREFS[PreferenceKeys.ENABLE_LIBBY_TAGS] :
            return 
        
        widget = QWidget()
        widget.layout = QGridLayout()
        for col_num in range(1, self.view_hspan - 2):
            widget.layout.setColumnStretch(col_num, 1)
        widget.layout.setColumnMinimumWidth(0, self.min_button_width)
        widget.layout.setColumnMinimumWidth(self.view_hspan - 1, self.min_button_width)
        widget.setLayout(widget.layout)
        widget_row_pos = 0

        # tag names combobox
        self.tag_names_model = LibbyTagNamesModel(None, [], self.db)  # model
        self.tags_cbbox = QComboBox(self)  # combobox
        self.tags_cbbox.setModel(self.tag_names_model)
        self.tags_cbbox.setModelColumn(0)
          
        self.tags_cbbox.currentIndexChanged.connect(self.tags_cbbox_change)
        widget.layout.addWidget(
            self.tags_cbbox, widget_row_pos, self.view_hspan - 2, 1, 2
        )
        widget_row_pos += 1

        # Refresh button
        self.tags_refresh_btn = DefaultQPushButton(
            _c("Refresh Tag"), self.resources[PluginImages.Refresh], self
        )
        self.tags_refresh_btn.setToolTip(_("Get latest tags"))
        self.tags_refresh_btn.clicked.connect(self.tags_refresh_btn_clicked)
        widget.layout.addWidget(self.tags_refresh_btn, widget_row_pos, 0)

        # Edit Tag button (Not tesed, so not yet available)
        self.edit_tag_btn = DefaultQPushButton(
            _c("Edit Tag"), self.resources[PluginImages.Information], self
        )
        self.edit_tag_btn.clicked.connect(self.edit_tag_btn_clicked)
        widget.layout.addWidget(self.edit_tag_btn, widget_row_pos, 1)

        # Create New Tag button
        self.create_new_tag_btn = DefaultQPushButton(
            _c("Create New Tag"), self.resources[PluginImages.Information], self
        )
        self.create_new_tag_btn.clicked.connect(self.create_new_tag_btn_clicked)
        widget.layout.addWidget(self.create_new_tag_btn, widget_row_pos, 2)

        # View in libbyapp.com button
        self.view_in_libby_btn = DefaultQPushButton(
            _c("View in libbyapp.com"), self.resources[PluginImages.Information], self
        )
        self.view_in_libby_btn.clicked.connect(self.view_in_libby_btn_clicked)
        widget.layout.addWidget(self.view_in_libby_btn, widget_row_pos, 3)

        self.tags_filter_txt = QLineEdit(self)
        self.tags_filter_txt.setMinimumWidth(self.min_button_width)
        self.tags_filter_txt.setClearButtonEnabled(True)
        self.tags_filter_txt.setToolTip(_("Filter by Title, Author, Library"))
        self.tags_filter_txt.textChanged.connect(self.tags_filter_txt_textchanged)
        self.tags_filter_lbl = QLabel(_c("Filter"))
        self.tags_filter_lbl.setBuddy(self.tags_filter_txt)
        tags_filter_layout = QHBoxLayout()
        tags_filter_layout.addWidget(self.tags_filter_lbl)
        tags_filter_layout.addWidget(self.tags_filter_txt, 1)
        widget.layout.addLayout(
            tags_filter_layout, widget_row_pos, self.view_hspan - 2, 1, 2
        )
        widget_row_pos += 1

        self.tagged_books_model = LibbyTaggedBooksModel(None, [], self.db)

        self.tagged_books_search_proxy_model = LibbyTaggedBooksSortFilterModel(self)
        self.tagged_books_search_proxy_model.setSourceModel(self.tagged_books_model)
        # self.tagged_books_search_proxy_model.modelReset.connect(
        #     self.tagged_books_search_proxy_model_reset, type=Qt.QueuedConnection
        # )
        # self.tagged_books_search_proxy_model.filter_text_set.connect(
        #     self.ltagged_books_search_proxy_model_reset, type=Qt.QueuedConnection
        # )

        # self.tags_search_proxy_model = LibbyHoldsSortFilterModel(
        #     self, model=self.tagged_books_model, db=self.db
        # )

        self.tagged_books_model.modelReset.connect(self.tagged_books_model_changed)
        self.tagged_books_model.rowsRemoved.connect(self.tagged_books_model_changed)
        self.tagged_books_model.dataChanged.connect(self.tagged_books_model_changed)

        # # The main Tagged books list
        self.tagged_books_view = DefaultQTableView(
             self, model=self.tagged_books_search_proxy_model, min_width=self.min_view_width
        )
        horizontal_header = self.tagged_books_view.horizontalHeader()
        for col_index in range(self.tagged_books_model.columnCount()):
            horizontal_header.setSectionResizeMode(
                col_index,
                QHeaderView_ResizeMode_Stretch
                if col_index == 0 or col_index == 1
                else QHeaderView_ResizeMode_ResizeToContents,
            )
        # self.tagged_books_view.setSelectionMode(QAbstractItemView.SingleSelection)
        # # add debug trigger
        # self.tagged_books_view.doubleClicked.connect(
        #     lambda mi: self.display_debug("Tag", mi.data(Qt.UserRole))
        #     if DEBUG and mi.column() == self.tagged_books_model.columnCount() - 1
        #     else self.show_book_details(mi.data(Qt.UserRole))
        # )

        # add context menu
        self.tagged_books_view.customContextMenuRequested.connect(self.tagged_books_view_context_menu_requested)

        tagged_books_view_selection_model = self.tagged_books_view .selectionModel()
        tagged_books_view_selection_model.selectionChanged.connect(self.tagged_books_view_selection_model_selectionchanged)

        widget.layout.addWidget(self.tagged_books_view, widget_row_pos, 0, self.view_vspan, self.view_hspan)
        widget_row_pos += self.view_vspan

        self.status_text = QLabel()
        widget.layout.addWidget(self.status_text, widget_row_pos, 0, 1, 2)


        self.remove_from_tag = DefaultQPushButton(("Remove from Taglist"), None, self)
        self.remove_from_tag.setToolTip(_("Removes the selected book from this taglist"))
        self.remove_from_tag.clicked.connect(self.remove_from_tag_clicked)
        widget.layout.addWidget(self.remove_from_tag, widget_row_pos, self.view_hspan - 3,)

        # Create empty calibre book 
        self.empty_book_btn = DefaultQPushButton(("Create empty entry in calibre"), None, self )
        self.empty_book_btn.setToolTip(_("Creates an empty entry in Calibre with the details of the book"))
        self.empty_book_btn.clicked.connect(self.tags_empty_book_btn_clicked)
        widget.layout.addWidget(self.empty_book_btn, widget_row_pos, self.view_hspan - 2,)
               
        # Borrow button
        self.tags_borrow_btn = self.init_borrow_btn(self.do_tags_borrow_action)
        widget.layout.addWidget(self.tags_borrow_btn, widget_row_pos, self.view_hspan - 1)
        widget_row_pos += 1

        self.tags_tab_index = self.add_tab(widget, _("Tags"))
     
        self.sync_starting.connect(self.base_sync_starting_tags)
        self.sync_ended.connect(self.base_sync_ended_tags)

        # Wait days take several seconds to fetch, so they are only fetched (in a background thread) once the
        # Tags tab is shown after a sync, or when a tag is refreshed.
        self._wait_days_thread : Optional[QThread] = None
        self._wait_days_pending : Optional[List[LibbyTag]] = None
        self._wait_days_stale = True
        self.tabs.currentChanged.connect(self.tags_tab_changed)

        # loan_added is emitted whenever a borrow succeeds, wherever it was started from
        self.loan_added.connect(self.remove_borrowed_from_wishlist)
        self.loan_added.connect(self.add_borrowed_to_borrowed_tag)

        # holds are shown as a tag called "On Hold", so the Other Tags column needs to know when they change
        self.hold_added.connect(self.tagged_books_model.add_hold)
        self.hold_removed.connect(self.tagged_books_model.remove_hold)
        # likewise loans are shown as a tag called "On Loan"
        self.loan_added.connect(self.tagged_books_model.add_loan)
        self.loan_removed.connect(self.tagged_books_model.remove_loan)

        LibbyTagsClass.validate()

 

    def base_sync_starting_tags(self):
        self.tags_refresh_btn.setEnabled(False)
        self.tags_borrow_btn.setEnabled(False)
        self.tagged_books_model.sync({})
        self.tag_names_model.sync({})

    def base_sync_ended_tags(self, value):
        self.tags_refresh_btn.setEnabled(True)
        self.tags_borrow_btn.setEnabled(True)
        self.tagged_books_model.sync(value)
        self.tag_names_model.sync(value)
        self.select_initial_tag()
        self._wait_days_stale = True
        self.update_wait_days_if_needed()

    def tags_tab_changed(self, index: int):
        if index == self.tags_tab_index:
            self.update_wait_days_if_needed()

    def update_wait_days_if_needed(self):
        if self._wait_days_stale and self.tabs.currentIndex() == self.tags_tab_index:
            tags = LibbyTagsClass.get_libby_tags(True)
            if tags:
                self._wait_days_stale = False
                self.start_wait_days_update(tags)

    def start_wait_days_update(self, tags: List[LibbyTag]):
        """
        Fetches the wait days for the tags in a background thread so the UI doesn't hang. If a fetch is already
        running, then this one starts when it finishes.
        """
        if self._wait_days_thread is not None:
            self._wait_days_pending = tags
            return

        thread = QThread()
        worker = WaitDaysWorker()
        worker.setup(self.overdrive_client, self.tagged_books_model.get_library_for_tagged_book, tags, self.media_cache,
                     self.get_selected_tag())
        worker.moveToThread(thread)
        thread.worker = worker      # type: ignore[attr-defined]  # keeps the worker alive, as in _get_sync_thread
        thread.started.connect(worker.run)

        def series_updated():
            self.refresh_wait_days_and_series_columns()

        def finished():
            thread.quit()
            thread.wait()
            self._wait_days_thread = None
            if not self.refresh_wait_days_and_series_columns():
                return
            pending, self._wait_days_pending = self._wait_days_pending, None
            if pending:
                self.start_wait_days_update(pending)

        worker.series_updated.connect(series_updated)
        worker.finished.connect(finished)
        self._wait_days_thread = thread
        thread.start()

    def refresh_wait_days_and_series_columns(self) -> bool:
        # the Series and Wait days columns, which are filled in by the background thread. Returns False if the UI has gone
        try:
            model = self.tagged_books_model
            if model.rowCount() > 0:
                model.dataChanged.emit(model.index(0, 5), model.index(model.rowCount() - 1, 6))
        except RuntimeError as err:
            CustomLogger.logger.warning("Error showing wait days and series: %s", err)  # UI closed while fetching
            return False
        return True

    def get_selected_tag(self) -> Optional[LibbyTag]:
        # The combobox is the single source of truth for "which tag is selected" -
        rows = self.tag_names_model._rows
        index = self.tags_cbbox.currentIndex()
        if not rows or index < 0 or index >= len(rows):
            return None
        return rows[index]

    def view_in_libby_btn_clicked(self):
        tag = self.get_selected_tag()
        if not tag :
            return
        # eg "Notify me" becomes https://libbyapp.com/tags/tag/notify+me
        open_url(f"https://libbyapp.com/tags/tag/{quote_plus(tag.name.lower())}")

    def refresh_tags_combobox(self):
        self.tag_names_model.beginResetModel()
        self.tag_names_model.endResetModel()

    def refresh_tagged_books_view(self):
        # Tells Qt the table's underlying data changed
        self.tagged_books_model.beginResetModel()
        self.tagged_books_model.endResetModel()

    def refresh_current_tag_views(self) -> None:
        # Redraws both the combobox row and the tagged books view for whichever tag is currently selected, without disturbing the selection itself.
        # unlike refresh_tags_combobox(), which resets the whole combobox model and loses the current selection.
        tag = self.get_selected_tag()
        if not tag :
            return
        self.tag_names_model.notify_tag_changed(tag)
        self.refresh_tagged_books_view()

    def select_initial_tag(self):
        # Defaults to your wishlist, otherwise the tags are probably sorted alphabetically, so the 'Borrowed' tag 
        # may well be first on the list, but is unlikely to be the one you want to see, so skip it.


        rows = self.tag_names_model._rows
        if not rows:
            return

        default_index = next( (i for i, t in enumerate(rows) if t.is_wishlist()), 0)

        if default_index == 0 :
            default_index = next( (i for i, t in enumerate(rows) if not t.is_borrowed_tag()), 0 )

        # We are going to set the compbobox to the new tag and if the index changes it will call currentIndexChanged
        # and hence tags_cbbox_change, which updates the view to show the tagged books for the new tag.
        # But if the comboxbos is already at the right value, currentIndexChanged will not be called,
        # so we need to call tags_cbbox_change manually 

        if self.tags_cbbox.currentIndex() == default_index:
            self.tags_cbbox_change(default_index)
        else:
            self.tags_cbbox.setCurrentIndex(default_index)

    def tagged_books_model_changed(self):
        try :
            current_libby_tag = self.get_selected_tag()
            if current_libby_tag :
                if current_libby_tag.is_fully_loaded() :
                    text = f'{current_libby_tag.name} {current_libby_tag.totalTaggings}'
                else :
                    text = f'{current_libby_tag.name} only {len(current_libby_tag.taggings)} of {current_libby_tag.totalTaggings} loaded'
                tooltip = ""
                missing = TagsWorker.missing_loan_counts.get(current_libby_tag.uuid, 0)
                if current_libby_tag.is_borrowed_tag() and missing :
                    text += ' - ' + _('may be out of date')
                    tooltip = _("{count} book(s) that are on loan were missing from this tag and have been added.").format(count=missing)
                self.status_text.setText(text)
                self.status_text.setToolTip(tooltip)
            else :
                self.status_text.setText('No tag selected')
        except Exception as err :
            self.status_text.setText(str(err))

        self.update_remove_from_tag_btn()

        # available_tags_count = 0
        # for r in range(self.tagged_books_model.rowCount()):
        #     tagged_book = self.tagged_books_model.index(r, 0).data(Qt.UserRole)
        #     if not is_valid_type(tagged_book):
        #         continue
        #     # if self.can_hold_be_borrowed(tagged_book) :
        #     #     available_tags_count += 1
        # if available_tags_count:
        #     self.tabs.setTabText(
        #         self.tags_tab_index,
        #         _("Tags ({n})").format(n=available_tags_count),
        #     )
        # else:
        #     self.tabs.setTabText(self.tags_tab_index, _("Tags"))

    def rebind_tags_download_button_and_menu(self, borrow_action):
        self.rebind_borrow_btn(
            borrow_action, self.tags_borrow_btn, self.do_tags_borrow_action
        )

    def update_tags_borrow_btn_text(self, taggedBook : LibbyTagging )  -> None:
        if taggedBook is None :
            return 

        # This differs from the normal self.update_borrow_btn_text routine as tagged books does not tell us enough to 
        # determine if the format is downloadable (i.e. it may say it is a book, but not epub or overdrive only)
            
        downloadable = taggedBook.is_downloadable()

        CustomLogger.log_simple_string(f"update_tags_borrow_btn_text downloadable = {downloadable} audio = {taggedBook.is_audiobook()} from {taggedBook.show_details()} ")

        self.update_borrow_btn_text2(downloadable, taggedBook.is_audiobook(), True, self.tags_borrow_btn )
    
     
    def do_tags_borrow_action(self, do_download=False):
        if not self.overdrive_client :
            return 

        selection_model = self.tagged_books_view.selectionModel()
        if not selection_model.hasSelection():
            return
        indices = selection_model.selectedRows()
        for index in reversed(indices):
            libby_tagging : LibbyTagging = index.data(Qt.UserRole)
            if libby_tagging :
                CustomLogger.log_simple_string(f"Attempting to borrow {libby_tagging.titleId} {libby_tagging.cardId} {libby_tagging.show_details()}" )

                title_id_str = str(libby_tagging.titleId)
                library_key = self.tagged_books_model.get_library_for_tagged_book(libby_tagging)
                if libby_tagging.cardId :
                    card = self.tag_names_model.get_card(libby_tagging.cardId)
                else :
                    card = self.tag_names_model.get_card_for_library(libby_tagging.websiteId)
                if not card :
                    CustomLogger.log_simple_string(f"No card found for {libby_tagging.show_details()}")
                    continue

                availability = self.overdrive_client.library_media_availability(library_key, title_id_str)
                if not availability.get("isAvailable", False) :
                    wait_days = get_waitdays_integer(libby_tagging.sortTitle, library_key, availability)

                    description = _c("This title is currently unavailable") + \
                        "\r\n" + _c("Estimated wait time is") + \
                        " " + str(wait_days) + \
                        " " + _c("days") 
                    
                    if (wait_days == NEVER_AVAILABLE) :
                        description = _c("This title is no longer available at this library")
                    
                    error_dialog(self, _c("Unavailable"), description , show=True,)
                    continue

                media = self.overdrive_client.media(title_id_str)
                media_for_borrow = copy.deepcopy(media)
                media_for_borrow["cardId"] = card["cardId"]

                
                self.borrow_book(media_for_borrow, availability)
            
    def tags_filter_txt_textchanged(self, text):
        
        self.tagged_books_search_proxy_model.set_filter_text(text)

    def tags_refresh_btn_clicked(self):
        LibbyTagsClass.validate()
        current_libby_tag : Optional[LibbyTag] = self.get_selected_tag()
        if current_libby_tag and self.client :
            TagsWorker.full_refresh_of_libby_tag(self.client, current_libby_tag, saveToCache=True)
            if TagsWorker.add_missing_loans(current_libby_tag, self.tagged_books_model._loans, self.tagged_books_model._cards, self.client) :
                TagsWorker.update_cache()
            self.refresh_current_tag_views()
            self.start_wait_days_update([current_libby_tag])
        

   
    def create_new_tag_btn_clicked(self) :
        LibbyTagsClass.validate()
        if not self.client :
            return
        from .edit_libby_tags import EditLibbyTagDialog
        dlg = EditLibbyTagDialog.create_new_tag(self, self.gui, self.resources, self.client)

        dlg.accepted.connect(lambda: self.new_tag_created(dlg.saved_tag))
        dlg.setModal(True)
        dlg.open()

    def new_tag_created(self, tag : Optional[LibbyTag]) -> None :
        if not tag :
            return
        row = self.tag_names_model.add_tag(tag)
        root = LibbyTagsClass.get_libby_tags_root()
        if root :
            # The combobox model's rows are usually the root's tags list itself, so only append if they differ
            if root.tags is not self.tag_names_model._rows :
                root.tags.append(tag)
            root.totalTags += 1
            LibbyTagsClass.validate()
            TagsWorker.update_cache()
        self.tags_cbbox.setCurrentIndex(row)

    def tag_edited(self) -> None :
        self.refresh_current_tag_views()
        self.tagged_books_model_changed()
        LibbyTagsClass.validate()
        TagsWorker.update_cache()

    def edit_tag_btn_clicked(self) :
        LibbyTagsClass.validate()
        if not self.client :
            return
        current_libby_tag : Optional[LibbyTag] = self.get_selected_tag()
        if not current_libby_tag :
            return
        
        from .edit_libby_tags import EditLibbyTagDialog
        dlg = EditLibbyTagDialog.edit_existing_tag(
            self, self.gui, self.resources, self.client, current_libby_tag
        )
        dlg.accepted.connect(self.tag_edited)
        dlg.setModal(True)
        dlg.open()



    def tags_get_all_books_for_tag(self, tag_name : str) :
        try :
            # self.tagged_books_model
            # CustomLogger.log_and_format(sync_state)
            pass            
        except :  # noqa: E722, S110
            pass 

    def tags_cbbox_change(self, index):

        from calibre.gui2.widgets import BusyCursor

        try :
            libbytag : Optional[LibbyTag] = self.get_selected_tag()
            if libbytag :
                CustomLogger.log_simple_string(f"TagsModel : tagged_books_model  Selected tag is {libbytag.show_details()}")

                with BusyCursor():
                    self.tagged_books_model.beginResetModel()
                    self.tagged_books_model.current_tag_uuid = libbytag.uuid
                    self.tagged_books_model._rows = libbytag.taggings
                    self.tagged_books_model.endResetModel()

            else :
                CustomLogger.log_simple_string(f"Selected tag is {libbytag} ")

            # all_tagged_records = self.client.tag(selected_item["uuid"], selected_item["name"], (0,  selected_item["totalTaggings"]))
            # books = all_tagged_records["tag"]["taggings"]

        

        except Exception as err :
            CustomLogger.logger.exception(err)
        self.update_remove_from_tag_btn()
        LibbyTagsClass.validate()

    def update_remove_from_tag_btn(self):
        # Books can't be removed from (or the tag deleted from) the autonomous tags, eg Borrowed, as Libby manages those
        # The same button deletes the tag itself if it is empty.
        tag = self.get_selected_tag()
        autonomous = bool(tag and tag.is_autonomous_tag())
        empty = tag is not None and not tag.taggings and tag.totalTaggings == 0

        if empty:
            self.remove_from_tag.setText(_("Delete Tag"))
            tooltip = _("Deletes this empty tag")
        else:
            self.remove_from_tag.setText(_("Remove from Taglist"))
            tooltip = _("Removes the selected book from this taglist")
        if autonomous:
            tooltip = _("This tag is managed automatically so can not be changed")

        self.remove_from_tag.setEnabled(not autonomous)
        self.remove_from_tag.setToolTip(tooltip)


    def tagged_books_view_selection_model_selectionchanged(self, selected, deselected):
        # enables/disables the borrow button
        selection_model = self.tagged_books_view.selectionModel()
        if not selection_model.hasSelection():
            return
        indices = selection_model.selectedRows()
        if len(indices) != 1 :
            self.tags_borrow_btn.setEnabled(False)
        else :
            for index in indices:
                tagged_book : LibbyTagging = index.data(Qt.UserRole)
                self.update_tags_borrow_btn_text(tagged_book)
            self.tags_borrow_btn.setEnabled(True)

        #     card = self.tagged_books_model.get_card(hold["cardId"])
        #     self.tags_borrow_btn.setEnabled(self.can_hold_be_borrowed(hold))
        #     owned_copies = hold.get("ownedCopies", 0)
        #     if hold.get("estimatedWaitDays") and not self.can_hold_be_borrowed(hold):
        #         self.status_bar.showMessage(
        #             " ".join(
        #                 [
        #                     f'{get_media_title(hold)} @{card.get("advantageKey")}:',
        #                     _("Estimated wait days: {n}.").format(
        #                         n=hold["estimatedWaitDays"]
        #                     ),
        #                     _("You are number {n} in line.").format(
        #                         n=hold.get("holdListPosition", 0)
        #                     ),
        #                     ngettext(
        #                         "{n} copy ordered.", "{n} copies ordered.", owned_copies
        #                     ).format(n=owned_copies)
        #                     if hold.get("isPreReleaseTitle", False)
        #                     else ngettext(
        #                         "{n} copy in use.", "{n} copies in use.", owned_copies
        #                     ).format(n=owned_copies),
        #                 ]
        #             ),
        #             3000,
        #         )
        #         continue
        #     elif self.can_hold_be_borrowed(hold):
        #         # check card loan limit
        #         loan_limit = card.get("limits", {}).get("loan", 0)
        #         used_loan_limit = card.get("counts", {}).get("loan", 0)
        #         available_loan_limit = loan_limit - used_loan_limit
        #         if available_loan_limit < 1:
        #             self.tags_borrow_btn.setEnabled(False)
        #             self.status_bar.showMessage(
        #                 _(
        #                     "You have reached your loan limit for this card. To update limits, click on Refresh."
        #                 ),
        #                 3000,
        #             )
        #         else:
        #             tags_count = hold.get("holdsCount", 0)
        #             self.status_bar.showMessage(
        #                 " ".join(
        #                     [
        #                         f'{get_media_title(hold)} @{card.get("advantageKey")}:',
        #                         ngettext(
        #                             "{n} hold placed.",
        #                             "{n} holds placed.",
        #                             tags_count,
        #                         ).format(n=tags_count),
        #                         ngettext(
        #                             "{n} copy ordered.",
        #                             "{n} copies ordered.",
        #                             owned_copies,
        #                         ).format(n=owned_copies)
        #                         if hold.get("isPreReleaseTitle", False)
        #                         else ngettext(
        #                             "{n} copy in use.",
        #                             "{n} copies in use.",
        #                             owned_copies,
        #                         ).format(n=owned_copies),
        #                     ]
        #                 ),
        #                 3000,
        #             )
        #         continue
        #     self.status_bar.showMessage(get_media_title(hold), 3000)

    def tagged_books_view_context_menu_requested(self, pos):
        # displays context menu in the view
        selection_model = self.tagged_books_view.selectionModel()
        if not selection_model.hasSelection():
            return
        indices = selection_model.selectedRows()
        menu = QMenu(self)
        menu.setToolTipsVisible(True)

        # add view in OverDrive/Libby menu actions
        self.add_view_in_menu_actions(menu, indices, self.tagged_books_model)

        selected_hold = self.tagged_books_view.indexAt(pos).data(Qt.UserRole)
        # view book details
        self.add_view_book_details_menu_action(menu, selected_hold)
        # copy share link
        self.add_copy_share_link_menu_action(menu, selected_hold)
        # find calibre matches
        self.add_find_library_match_menu_action(menu, selected_hold)
        # search for title
        if isinstance(selected_hold, LibbyTagging):
            self.add_search_for_title_menu_action(menu, selected_hold.to_search_media(), search_for_author=True)

        # edit_hold_action = menu.addAction(_("Manage hold"))
        # edit_hold_action.setIcon(self.resources[PluginImages.Edit])
        # edit_hold_action.triggered.connect(
        #     lambda: self.edit_hold_action_triggered(indices)
        # )

        # cancel_action = menu.addAction(_("Cancel hold"))
        # cancel_action.setIcon(self.resources[PluginImages.Delete])
        # cancel_action.triggered.connect(lambda: self.cancel_action_triggered(indices))
        menu.exec(QCursor.pos())

    # def edit_hold_action_triggered(self, indices):
    #     for index in reversed(indices):
    #         hold = index.data(Qt.UserRole)
    #         # open dialog
    #         d = SuspendHoldDialog(self, self.gui, self.resources, self.client, hold)
    #         d.setModal(True)
    #         d.open()

    # def borrow_hold(self, hold, availability=None, do_download=False):

    #     # Attempted fix for code to determine if a hold is a 'lucky day' loan. It is almost impossible to
    #     # test this as it would require you to place a hold on a book that is not marked as a lucky day loan
    #     # but then have the book changed to be a lucky day loan during the period you have it on hold. Since
    #     # the number of lucky day loans is extremely low, that is virtually impossible to predict and test.
    #     # Hence if this throws an exception then we fall back to the old code

    #     try :
    #         CustomLogger.log_and_format (hold, "Borrowing book")
    #         if availability is not None :
    #             CustomLogger.log_and_format(availability, "Borrowing non-hold availability" )
    #     except Exception as err :
    #          CustomLogger.logger.error(f"Error when logging info on book being borrowed{err}")
    #          return 

      
    #     try :
    #         availability_source = availability if availability is not None else hold
    #         is_lucky_day_loan = bool(availability_source.get("luckyDayAvailableCopies", 0) and not availability_source.get("availableCopies", 0))
    #     except Exception as err :
    #         CustomLogger.logger.error(f"Error determining is_lucky_day_loan when borrowing book {err} ")

    #         if not availability:            
    #             # this is supplied from the search tab, but not the holds tab
    #             availability = {}
    #         is_lucky_day_loan = bool(
    #             availability.get("luckyDayAvailableCopies", 0)
    #             and not availability.get("availableCopies", 0)
    #         )

    #     # do the actual borrowing
    #     card = self.tagged_books_model.get_card(hold["cardId"])
    #     description = _("Borrowing {book}").format(
    #         book=as_unicode(get_media_title(hold), errors="replace")
    #     )
    #     callback = Dispatcher(
    #         self.borrowed_book_and_download if do_download else self.borrowed_book
    #     )
    #     job = ThreadedJob(
    #         "overdrive_libby_borrow_book",
    #         description,
    #         gui_libby_borrow_hold,
    #         (self.gui, self.client, hold, card, is_lucky_day_loan),
    #         {},
    #         callback,
    #         max_concurrent_count=2,
    #         killable=False,
    #     )
    #     self.gui.job_manager.run_threaded_job(job)
    #     self.gui.status_bar.show_message(description, 3000)

    # def borrowed_book(self, job):
    #     # callback after book is borrowed
    #     if job.failed:
    #         return self.unhandled_exception(
    #             job.exception, msg=_("Failed to borrow book")
    #         )

    #     self.loan_added.emit(job.result)
    #     # the loan dict is returned, but it doesn't matter because only title ID and card ID is required
    #     # even if the loan was not created from a hold, it shouldn't matter
    #     self.hold_removed.emit(job.result)
    #     self.gui.status_bar.show_message(job.description + " " + _c("finished"), 5000)

    # def borrowed_book_and_download(self, job):
    #     # callback after book is borrowed
    #     self.borrowed_book(job)
    #     if (not job.failed) and job.result and hasattr(self, "download_loan"):
    #         # this is actually from the loans tab
    #         self.download_loan(job.result)

    # def cancel_action_triggered(self, indices):
    #     msg = (
    #         _("Cancel this hold?")
    #         + "\n- "
    #         + "\n- ".join(
    #             [get_media_title(index.data(Qt.UserRole)) for index in indices]
    #         )
    #     )
    #     if confirm(
    #         msg,
    #         name=PreferenceKeys.CONFIRM_RETURNS,
    #         parent=self,
    #         title=_("Cancel Holds"),
    #         config_set=PREFS,
    #     ):
    #         for index in reversed(indices):
    #             hold = index.data(Qt.UserRole)
    #             self.cancel_hold(hold)

    # def cancel_hold(self, hold: Dict):
    #     # actual cancelling of the hold
    #     description = _("Cancelling hold on {book}").format(
    #         book=as_unicode(get_media_title(hold), errors="replace")
    #     )
    #     callback = Dispatcher(self.cancelled_hold)
    #     job = ThreadedJob(
    #         "overdrive_libby_cancel_hold",
    #         description,
    #         gui_libby_cancel_hold,
    #         (self.gui, self.client, hold),
    #         {},
    #         callback,
    #         max_concurrent_count=2,
    #         killable=False,
    #     )
    #     self.gui.job_manager.run_threaded_job(job)
    #     self.gui.status_bar.show_message(description, 3000)

    # def cancelled_hold(self, job):
    #     # callback after hold is cancelled
    #     if job.failed:
    #         return self.unhandled_exception(
    #             job.exception, msg=_("Failed to cancel hold")
    #         )
    #     self.hold_removed.emit(job.result)
    #     self.gui.status_bar.show_message(job.description + " " + _c("finished"), 5000)

    # def updated_hold(self, job):
    #     # callback after hold is updated
    #     if job.failed:
    #         return self.unhandled_exception(
    #             job.exception, msg=_("Failed to update hold")
    #         )

    #     else:
    #         updated_hold = job.result
    #         for r in range(self.tagged_books_model.rowCount()):
    #             index = self.tagged_books_model.index(r, 0)
    #             hold = index.data(Qt.UserRole)
    #             if (
    #                 hold["id"] == updated_hold["id"]
    #                 and hold["cardId"] == updated_hold["cardId"]
    #             ):
    #                 self.tagged_books_model.setData(index, updated_hold)
    #                 break
    #     self.gui.status_bar.show_message(job.description + " " + _c("finished"), 5000)

    def empty_tag_callback (self, job):
        if job.failed:
            self.unhandled_exception(job.exception, msg=_c("Failed to create empty e-book"))

        # try:
        #     if job.result:
        #         self.tags_search_proxy_model.unhide(job.result)
        # except RuntimeError as runtime_err:
        #     # most likely because the plugin UI was closed before download was completed
        #     self.logger.warning("Error displaying media results: %s", runtime_err)
        
        self.gui.status_bar.show_message(job.description + " " + _c("finished"), 5000)

    def tags_empty_book_btn_clicked(self):
        selection_model = self.tagged_books_view.selectionModel() 
        if selection_model and selection_model.hasSelection() :
            rows = self.tagged_books_view.selectionModel().selectedRows()
            for row in reversed(rows):
                libby_tagging : LibbyTagging = row.data(Qt.UserRole)
                # A LibbyTagging only carries a few details, but create_empty_book needs the
                # full media dict (formats, title, covers etc), so fetch it
                media = self._media_for(libby_tagging)
                if not media :
                    continue

                # The media endpoint has no card details, so attach one so that
                # download_empty_book can work out the library
                if libby_tagging.cardId :
                    card = self.tagged_books_model.get_card(libby_tagging.cardId)
                else :
                    card = self.tagged_books_model.get_card_for_library(libby_tagging.websiteId)
                if not card :
                    CustomLogger.log_simple_string(f"No card found for {libby_tagging.show_details()}")
                    continue

                book = copy.deepcopy(media)    # don't mutate the cached media
                book["cardId"] = card["cardId"]
                self.create_empty_book(self.empty_tag_callback, self.tagged_books_model , book)


    def remove_from_tag_clicked(self):
        if not self.client :
            return 
        tag = self.get_selected_tag()
        if not tag or tag.is_autonomous_tag() :
            return

        selection_model = self.tagged_books_view.selectionModel()
        if selection_model and selection_model.hasSelection() :
            self.remove_selected_books_from_tag(selection_model.selectedRows() , tag)
        else :
            self.delete_empty_libby_tag(tag)

    def delete_empty_libby_tag(self,  tag : LibbyTag ) :
        if not self.client or tag.is_autonomous_tag() :
            return
        # Before we delete the tag we should just confirm it is empty
        self.tags_refresh_btn_clicked()

        if tag.totalTaggings != 0 or tag.taggings :
            self.update_remove_from_tag_btn()
            return

        msg = ( _("Remove empty tag?") + f" {tag.show_details()}" )
        # Always asks, so unlike confirm() there is no checkbox to stop it being shown
        if question_dialog(self, _("Delete Tag "), msg, default_yes=False):
            _res = self.client.delete_tag_by_id(tag.uuid, tag.name)

            # The tag has gone from Libby, so remove it here too
            root = LibbyTagsClass.get_libby_tags_root()
            if root and tag in root.tags :
                root.tags.remove(tag)
                root.totalTags = max(0, root.totalTags - 1)
            self.refresh_tags_combobox()
            self.select_initial_tag()

        LibbyTagsClass.validate()
        TagsWorker.update_cache()

        
    def add_borrowed_to_borrowed_tag(self, loan : dict) -> None :
        """
        Libby's own apps add a borrowed book to the 'Borrowed' tag, but nothing does that for a book borrowed here,
        so add it to the tag on Libby, and to the cached tags so the Tags column shows it straight away.
        """
        try :
            if not loan or not self.client :
                return
            tags = LibbyTagsClass.get_libby_tags(True)
            if not tags :
                return

            changed = False
            for tag in tags :
                if TagsWorker.add_missing_loans(tag, [loan], self.tagged_books_model._cards, self.client) :
                    changed = True

            if changed :
                # The new tagging is picked up by the Other Tags / Tags columns, along with the loan
                self.refresh_tagged_books_view()
                self.refresh_current_tag_views()
                TagsWorker.update_cache()
        except Exception as err :
            # never let a problem with the tags get in the way of the borrow
            CustomLogger.logger.exception(err)

    def remove_borrowed_from_wishlist(self, loan : dict) -> None :
        """
        Once a book has been borrowed, it no longer needs to be on the wishlist, so take it off any wishlist tag.
        Other types of tag are left alone.
        """
        try :
            if not self.client or not loan :
                return
            tags = LibbyTagsClass.get_libby_tags(True)
            if not tags :
                return
            title_id = int(loan["id"])

            changed = False
            for tag in tags :
                if not tag.is_wishlist() or not tag.taggings :
                    continue
                matches = [t for t in tag.taggings if t.titleId == title_id]
                if not matches :
                    continue
                self.client.delete_title_tag_by_id(tag.uuid, tag.name, str(title_id))
                for tagging in matches :
                    tag.taggings.remove(tagging)
                tag.totalTaggings = max(0, tag.totalTaggings - len(matches))
                changed = True
                self.status_bar.showMessage(
                    _("Removed {title} from {tag}").format(title=matches[0].sortTitle, tag=tag.name), 5000
                )

            if changed :
                self.refresh_tagged_books_view()
                self.refresh_current_tag_views()
                LibbyTagsClass.validate()
                TagsWorker.update_cache()
        except Exception as err :
            # never let a problem with the wishlist get in the way of the borrow
            CustomLogger.logger.exception(err)

    def remove_selected_books_from_tag(self, rows , tag : LibbyTag) :
        if not self.client or not tag or not tag.taggings :
            return 

        msg = (
            _("Remove from tag?")
            + "\n- "
            + "\n- ".join(
                [f"{(book := row.data(Qt.UserRole)).sortTitle} - {book.sortAuthor} ({book.titleFormat})" for row in rows]
            )
        )
        if confirm(
            msg,
            name=PreferenceKeys.CONFIRM_REMOVE_FROM_TAG,
            parent=self,
            title=_("Remove from Taglist"),
            config_set=PREFS,
        ):

            for row in reversed(rows):
                libby_tagging : LibbyTagging = row.data(Qt.UserRole)
                if libby_tagging :
                    CustomLogger.log_and_format(f"Remove from tag called on {libby_tagging.show_details()}")

                    _dict = self.client.delete_title_tag_by_id( tag.uuid , tag.name , str(libby_tagging.titleId)) 

                    tag.taggings.remove(libby_tagging)
                    tag.totalTaggings -= 1

            self.refresh_tagged_books_view()        
            LibbyTagsClass.validate()
            TagsWorker.update_cache()


