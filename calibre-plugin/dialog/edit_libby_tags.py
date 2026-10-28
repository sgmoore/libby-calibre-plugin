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
from typing import ClassVar, Dict, List, Optional, Tuple, TYPE_CHECKING

from calibre.gui2 import error_dialog
from qt.core import (
    QComboBox,
    QDialog,
    QGridLayout,
    QLabel,
    QLineEdit,
    Qt,
)

from .widgets import DefaultQPushButton
from ..compat import _c
from ..libby import LibbyClient, LibbyTagBehaviors, LibbyTagTypes
from ..utils import PluginImages
from ..tools.CustomLogger import CustomLogger
from ..data.tags_classes import LibbyTag, LibbyTagsClass # , Behaviors
from ..data.from_dict import from_dict

if TYPE_CHECKING:
    from ..tools.lint_helper import load_translations
    from calibre.utils.localization import _


load_translations()


class EditLibbyTagDialog(QDialog):
    """
    Dialog for creating a new Libby tag, or editing the name/description/type of an existing one.

    Prefer the create_new_tag()/edit_existing_tag() classmethods over calling
    __init__ directly - Python doesn't support overloaded constructors, so
    they're the closest equivalent: two clearly-named entry points that both
    end up at this one __init__, distinguished only by whether `tag` is given.
    """

    # (display text, LibbyTagBehaviors value or None for a plain/"Regular" tag).
    # Order matches what's shown in the combobox.
    TAG_TYPES : ClassVar[List[Tuple[str, Optional[str]]]] = [
        (_c("Regular"), None),
        (_c("Wishlist"), LibbyTagBehaviors.WishlistSync),
        (_c("Sampled"), LibbyTagBehaviors.Sampled),
        (_c("Borrowed"), LibbyTagBehaviors.Borrowed),
        (_c("Notify Me"), LibbyTagBehaviors.NotifyMe),
    ]

    def __init__(
        self,
        parent,
        gui,
        resources: Dict,
        client: LibbyClient,
        tag: Optional[LibbyTag] = None,
    ):
        super().__init__(parent)
        self.gui = gui
        self.resources = resources
        self.client = client
        self.existing_tag = tag
        # Set by save_btn_clicked() before accept() - the edited tag, or the newly created one
        self.saved_tag : Optional[LibbyTag] = None

        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle(_("Edit Tag") if tag else _("Create New Tag"))

        layout = QGridLayout()
        self.setLayout(layout)
        widget_row_pos = 0

        # Type of Tag
        layout.addWidget(QLabel(_("Type of Tag")), widget_row_pos, 0)
        self.type_cbbox = QComboBox(self)
        for label, behavior in self.TAG_TYPES:
            self.type_cbbox.addItem(label, behavior)
        self.type_cbbox.currentIndexChanged.connect(self.type_cbbox_changed)
        layout.addWidget(self.type_cbbox, widget_row_pos, 1)
        widget_row_pos += 1

        # Name and Description share a minimum width (twice a QLineEdit's usual
        # default of ~200px) so the two fields line up in the same grid column.
        text_field_min_width = 400

        # Name
        layout.addWidget(QLabel(_c("Name")), widget_row_pos, 0)
        self.name_txt = QLineEdit(self)
        self.name_txt.setMinimumWidth(text_field_min_width)
        self.name_txt.textChanged.connect(self._update_save_enabled)
        layout.addWidget(self.name_txt, widget_row_pos, 1)
        widget_row_pos += 1

        # Description
        layout.addWidget(QLabel(_c("Description")), widget_row_pos, 0)
        self.description_txt = QLineEdit(self)
        self.description_txt.setMinimumWidth(text_field_min_width)
        layout.addWidget(self.description_txt, widget_row_pos, 1)
        widget_row_pos += 1

        # Multi-line info label - content is set by type_cbbox_changed().
        # Tall enough for 5 lines even before any text is set, so the dialog
        # doesn't visibly resize itself once a longer message appears.
        self.info_lbl = QLabel("")
        self.info_lbl.setWordWrap(True)
        self.info_lbl.setMinimumHeight(self.info_lbl.fontMetrics().lineSpacing() * 5)
        layout.addWidget(self.info_lbl, widget_row_pos, 0, 1, 2)
        widget_row_pos += 1

        # Cancel / Save
        self.cancel_btn = DefaultQPushButton(_c("Cancel"), self.resources[PluginImages.Cancel], self )
        self.cancel_btn.clicked.connect(self.reject)
        layout.addWidget(self.cancel_btn, widget_row_pos, 0)

        self.save_btn = DefaultQPushButton(_c("Save"), self.resources[PluginImages.Okay], self )
        self.save_btn.clicked.connect(self.save_btn_clicked)
        layout.addWidget(self.save_btn, widget_row_pos, 1)
        widget_row_pos += 1

        # No SetFixedSize constraint here (unlike some other dialogs in this
        # codebase) - the window should be freely resizable. resize() only sets
        # the initial size; QDialog is resizable by default unless constrained.
        self.resize(550, 400)

        if tag:
            self.name_txt.setText(tag.name)
            self.description_txt.setText(tag.description)
            self.type_cbbox.setCurrentIndex(self._index_for_tag(tag))
            # Changing an existing "smart" tag's type after creation isn't
            # something we've confirmed the API supports - disabled rather
            # than risk silently sending a change that doesn't do what the
            # combobox implies. Revisit once create/edit are actually wired up.
            self.type_cbbox.setEnabled(False)

        self.type_cbbox_changed(self.type_cbbox.currentIndex())
        self._update_save_enabled()

    @classmethod
    def create_new_tag(cls, parent, gui, resources: Dict, client: LibbyClient) -> "EditLibbyTagDialog":
        return cls(parent, gui, resources, client, tag=None)

    @classmethod
    def edit_existing_tag(cls, parent, gui, resources: Dict, client: LibbyClient, tag: LibbyTag ) -> "EditLibbyTagDialog":
        return cls(parent, gui, resources, client, tag=tag)

    @staticmethod
    def _behavior_for_tag(tag: LibbyTag) -> Optional[str]:
        # A tag should only ever have one of these set - if more than one is
        # somehow present, the first match here wins.
        b = tag.behaviors
        if b.borrowed is not None:
            return LibbyTagBehaviors.Borrowed
        if b.wish_list_sync is not None:
            return LibbyTagBehaviors.WishlistSync
        if b.sampled is not None:
            return LibbyTagBehaviors.Sampled
        if b.notify_me is not None:
            return LibbyTagBehaviors.NotifyMe
        return None  # Regular

    def _index_for_tag(self, tag: LibbyTag) -> int:
        behavior = self._behavior_for_tag(tag)
        for i, (_label, value) in enumerate(self.TAG_TYPES):
            if value == behavior:
                return i
        return 0  # fall back to "Regular" if nothing matches

    def _update_save_enabled(self):
        self.save_btn.setEnabled(bool(self.name_txt.text().strip()))

    def type_cbbox_changed(self, index):
        behavior = self.type_cbbox.currentData()
        self.info_lbl.setText(self._info_text_for_behavior(behavior))

    def _info_text_for_behavior(self, behavior: Optional[str]) -> str:
        if behavior :
            if behavior == "sampled" :
                return 'Warning : This feature has not been tested\r\nPlease report any successes or failures\r\nat https://github.com/sgmoore/libby-calibre-plugin'
        return ""

    def save_btn_clicked(self):
        name = self.name_txt.text().strip()
        description = self.description_txt.text().strip()
        behavior = self.type_cbbox.currentData()

        existing_names = {
            t.name.casefold()
            for t in (LibbyTagsClass.get_libby_tags(True) or [])
            if t is not self.existing_tag
        }
        if name.casefold() in existing_names:
            error_dialog(
                self,
                _("Duplicate tag name"),
                _("A tag named '{name}' already exists.").format(name=name),
                show=True,
            )
            return

        if self.existing_tag:
            self._save_edited_tag(self.existing_tag, name, description, behavior)
            self.saved_tag = self.existing_tag
        else:
            self.saved_tag = self._save_new_tag(name, description, behavior)

        self.accept()

    def _save_new_tag(self, name: str, description: str, behavior: Optional[str]) -> Optional[LibbyTag]:
        CustomLogger.log_and_format(f" create tag name={name!r} description={description!r} behavior={behavior!r}")
        # behavior is the LibbyTagBehaviors value stored as the type combobox's item data
        if not behavior :
            res = self.client.create_tag(name, description)
        elif behavior == LibbyTagBehaviors.Borrowed :
            res = self.client.create_tag(name, description , LibbyTagBehaviors.Borrowed, LibbyTagTypes.Autonomous)
        elif behavior == LibbyTagBehaviors.Sampled :
            res = self.client.create_tag(name, description , LibbyTagBehaviors.Sampled, LibbyTagTypes.Autonomous)
        elif behavior == LibbyTagBehaviors.WishlistSync :
            res = self.client.create_tag(name, description , LibbyTagBehaviors.WishlistSync, LibbyTagTypes.Coordination, "wishlist")
        elif behavior == LibbyTagBehaviors.NotifyMe :
            res = self.client.create_notifyme_tag(name, description)
        else :
            CustomLogger.log_and_format(f"Unknown behaviour {behavior} when attempting to create new Tag {name} {description}")
            return None

        new_tag : LibbyTag = from_dict(LibbyTag, res["tag"])
        if new_tag.taggings is None :
            new_tag.taggings = []
        return new_tag



    def _save_edited_tag(self, tag: LibbyTag, name: str, description: str, behavior: Optional[str] ) -> None:

        CustomLogger.log_and_format(f"edit tag {tag.uuid} name={name!r} description={description!r} behavior={behavior!r}" )

        # reread the tag details and only update if there are correct
        dict = self.client.tag(tag.uuid, tag.name)
        assert dict , "Tag not found"
        current_tag = dict.get("tag", None)         
        assert current_tag , "Respsonse should contain a tag"

        assert current_tag["name"]          == tag.name        
        assert current_tag["description"]   == tag.description 

        current_tag["name"] = name
        current_tag["description"] = description

        res = self.client.update_tag(current_tag)
        if res["result"] == "updated" :
            tag.name = name
            tag.description = description

        else :
            CustomLogger.log_response(res , "unknown result")
            


    # def set_behaviours_for_tag(self , tag : LibbyTag , behaviour_str : str) -> Optional[LibbyTagBehaviors] :
    #     if not behaviour_str :
    #         return None

    #     return None                    
                
def tags_test_btn_clicked(self) :
    pass
       # if self.client :
        #    _res = self.client.create_tag("Test Regular Tag", "Regular tag1" , )
        #    _res = self.client.create_tag("Test borrowed" , "Smart 1" , "borrowed" , "autonomous")
        #    _res = self.client.create_tag("Test sampled"  , "Smart 2" , "sampled"  , "autonomous")
        #    _res = self.client.create_tag("Test wishlist" , "Smart 3" , "wish-list-sync"  , "coordination" ,  "wishlist")
                
                # b = tag.behaviors
                # if b.borrowed is not None:
                #     return LibbyTagBehaviors.Borrowed
                # if b.wish_list_sync is not None:
                #     return LibbyTagBehaviors.WishlistSync
                # if b.sampled is not None:
                #     return LibbyTagBehaviors.Sampled
                # if b.notify_me is not None:
                #     return LibbyTagBehaviors.NotifyMe
                # return None  # Regular