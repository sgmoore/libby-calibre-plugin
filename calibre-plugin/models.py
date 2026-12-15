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
from collections import namedtuple
from functools import cmp_to_key
from typing import ClassVar, Dict, List, Optional
from datetime import datetime

from calibre.constants import DEBUG as CALIBRE_DEBUG
from calibre.gui2 import elided_text
from calibre.utils.config import tweaks
from calibre.utils.date import dt_as_local, format_date
from calibre.utils.icu import lower as icu_lower
from qt.core import (
    QAbstractTableModel,
    QFont,
    QModelIndex,
    QSortFilterProxyModel,
    Qt,
    pyqtSignal,
)

from . import DEMO_MODE
from .compat import QColor_fromString, _c
from .config import MAX_SEARCH_LIBRARIES, PREFS, PreferenceKeys
from .libby import LibbyClient
from .libby.client import LibbyFormats, LibbyMediaTypes
from .overdrive import OverDriveClient
from .data.tags_classes import LibbyTag, LibbyTagging, LibbyTagsClass
from .utils import PluginColors, PluginImages, obfuscate_date, obfuscate_name
from re import sub, IGNORECASE
from .tools.CustomLogger import CustomLogger, Redactor
from .tools.decorators import enforce_types


from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .tools.lint_helper import load_translations
    from calibre.utils.localization import _


load_translations()


def get_media_title(
    loan: Dict, for_sorting: bool = False, include_subtitle: bool = False
) -> str:
    """
    Formats the title for a loan

    :param loan:
    :param for_sorting: If True, uses the sort attributes instead
    :param include_subtitle: If True, include subtitle
    :return:
    """
    title: str = (
        loan["sortTitle"] if for_sorting and loan.get("sortTitle") else loan["title"]
    )
    if (
        include_subtitle
        and loan.get("subtitle")
        and not title.endswith(loan["subtitle"])
    ):
        # sortTitle contains subtitle?
        title = f'{title}: {loan["subtitle"]}'
    if OverDriveClient.extract_type(loan) == LibbyMediaTypes.Magazine and loan.get(
        "edition", ""
    ):
        if not for_sorting:
            title = f'{title} - {loan.get("edition", "")}'
        else:
            title = f'{title}|{loan["id"]}'

    return title

class StaticCounter:
    counter = 0  # Static counter (class variable)

    @classmethod
    def increment(cls):
        cls.counter += 1
        return cls.counter


@enforce_types
def get_series(book:Dict , truncate:bool) -> str:
    try :
        return unsafe_get_series(book, truncate)
    except Exception as err:
        CustomLogger.logger.warning(f"Error getting series {err}")
    return "" 
    
@enforce_types
def unsafe_get_series(book:Dict , truncate:bool) -> str:
    StaticCounter.increment()  

    ds = book.get("detailedSeries")
    if (ds is None) :
        return "" 
    
    seriesName = ds.get("seriesName").strip()
    if truncate :
        seriesName = truncate_for_display(seriesName, obfuscate=False)
    
    seriesNo = ds.get("readingOrder")
    if seriesNo is None or seriesNo == "" :
        return seriesName 

    if not seriesNo[0].isdigit() :
        seriesNo = sub(r'Book |Volume ', '', seriesNo, flags=IGNORECASE)
        
        if seriesNo[0] == '.' and seriesNo[1].isdigit() :
            seriesNo = "0" + seriesNo

    first_integer = ""
    rest = ""
    pad1 = 0
       
    for i, char in enumerate(seriesNo):
        if char.isdigit():
            first_integer += char
            pad1 = 3
        else:
            rest = seriesNo[i:]
            break
 

    return ( seriesName + " " + (first_integer.rjust(pad1) + rest).ljust(6, ' ')  )

 

NEVER_AVAILABLE = 999999


@enforce_types
def get_waitdays_integer(title:str , key:str , dict:Dict) -> int:
    availabilityType = dict.get("AvailabilityType" , "")
    isAvailable      = dict.get("isAvailable", False)
    isOwned          = dict.get("isOwned", None)
    available_copies = dict.get("AvailableCopies", 0)
#   holds_count      = dict.get("holdsCount",0)
    owned_copies     = dict.get("ownedCopies", 0) 
    wait_days        = dict.get("estimatedWaitDays", 0) 
    lucky_day_copies = dict.get("luckyDayAvailableCopies", 0)

    if not isinstance(title, str):
       CustomLogger.logger.warning(f"Calling get_waitdays_integer Expected title to be a string but {title} is {type(title)} ")
    if not isinstance(key, str):
       CustomLogger.logger.warning(f"Calling get_waitdays_integer Expected key to be a string but {key} is {type(key)} ")
    if not isinstance(title, str):
       CustomLogger.logger.warning(f"Calling get_waitdays_integer Expected title to be a string but {title} is {type(title)} ")


    # Note. 
    # Available Copies is zero for always available books, but isAvailable looks to be accurate
    # Owned Copies is quite often zero even if isOwned is true , but in this case isOwned is probably wrong ,
    #    so we ignore isOwned and assume the book is not available


 
    if CALIBRE_DEBUG :
        dbg = ""

        # Test assumptions
        
        # Note, the basic search does not seem to return isOwned, so ignore this check is isOwned is none

        if isOwned is not None and (not isOwned) and (owned_copies > 0 ) :
            dbg = dbg  + " >>> Warning Check isOwned vs owned_copies "    
            CustomLogger.log_and_format(dict , "Warning Check isOwned vs owned_copies")

        if (wait_days <= 0) and (not isAvailable) and (owned_copies > 0) :
            dbg = dbg  + " >>> Warning Check Not Available but wait days <= 0 "    
            CustomLogger.log_and_format(dict , "Warning Check Not Available but wait days <= 0 ")

        # from .tools.guiMode import GuiMode
        # if GuiMode.IsAvailable :
        #    CustomLogger.log_simple_string(f"{dbg}{key} {title:<30} : Available= {isAvailable!s:<5} {availabilityType} {available_copies:>3} available Owned= {isOwned!s:<5} {owned_copies:>2} owned {holds_count:>3} held & wait time ≈ {wait_days:3} days : lucky_day_copies = {lucky_day_copies:>2}"  )


    if (available_copies > 0 or isAvailable or availabilityType == "always" or lucky_day_copies > 0)  :
        return 0
    
    if (owned_copies > 0 and wait_days > 0 ) :
        return wait_days  

    return NEVER_AVAILABLE

def get_tag_names_for_display(title_id, holds: List[Dict], loans: List[Dict], exclude_tag_uuid: Optional[str] = None) -> str:
    """
    Comma separated names of the tags a book has. The holds are treated as if they were a tag called "On Hold"
    and the loans as if they were a tag called "On Loan".
    """
    names = LibbyTagsClass.get_tag_names_for_title(title_id, exclude_tag_uuid)
    extra = []
    if any(str(hold.get("id")) == str(title_id) for hold in holds):
        extra.append(_("On Hold"))
    if any(str(loan.get("id")) == str(title_id) for loan in loans):
        extra.append(_("On Loan"))
    if extra:
        names = sorted([*names, *extra], key=str.casefold)
    return ", ".join(names)


@enforce_types
def get_waitdays_description(media:Dict, for_sorting=False) -> str:
    try :
        sites = media.get("siteAvailabilities", {}) 

        if not sites :
           return str(NEVER_AVAILABLE) if for_sorting else "n/a"

        title = media["title"]

        smallestWaitDays = NEVER_AVAILABLE 
        
        for key, site in sites.items():
            wait_days = get_waitdays_integer(title, key , site)

            # If any site has a copy available then we can return immediately (no need to check other site)
            if wait_days == 0:
                return "" 

            smallestWaitDays = min(smallestWaitDays, wait_days)
                    
        if (smallestWaitDays == NEVER_AVAILABLE) :
            return str(NEVER_AVAILABLE) if for_sorting else "n/a"
       
        return  f"{smallestWaitDays:06d}" if for_sorting else str(smallestWaitDays)

    except Exception as err:
        CustomLogger.logger.exception(f"Error calculating waitdays {err}")
    return "" 


def is_valid_type(media: Dict, include_provisional=False) -> bool:
    is_downloadable_ebook = LibbyClient.is_downloadable_ebook_loan(media) or (
        # this is for search which may return upcoming books that aren't fully setup
        include_provisional
        and LibbyClient.has_format(media, LibbyFormats.EBookOverdriveProvisional)
    )
    is_downloadable_magazine = (
        False
        if is_downloadable_ebook
        else LibbyClient.is_downloadable_magazine_loan(media)
    )
    if not (
        (is_downloadable_ebook and not PREFS[PreferenceKeys.HIDE_EBOOKS])
        or (is_downloadable_magazine and not PREFS[PreferenceKeys.HIDE_MAGAZINES])
        or (
            PREFS[PreferenceKeys.INCL_NONDOWNLOADABLE_TITLES]
            and not (is_downloadable_ebook or is_downloadable_magazine)
        )
    ):
        return False

    return True


def truncate_for_display(text: str, text_length: int = 30, width: int = 0, font=None, obfuscate: bool = True):
    if not width:
        width = text_length * 7
    if not max(0, width or 0):
        width = 200
    txt = elided_text(text, font=font, width=width, pos="right")
    # obfuscate=False is for text that is fine to show in demo mode, eg series and tags
    return txt if not (DEMO_MODE and obfuscate) else obfuscate_name(txt)


LOAN_TYPE_TRANSLATION = {
    LibbyMediaTypes.EBook: _("Book"),
    LibbyMediaTypes.Magazine: _("Magazine"),
    LibbyMediaTypes.Audiobook: _("Audiobook"),
}
LOAN_FORMAT_TRANSLATION = {
    "ebook-overdrive": _("Libby Book"),
    "ebook-overdrive-provisional": _("Libby Book (Provisional)"),
    "audiobook-overdrive": _("Libby Audiobook"),
    "audiobook-mp3": _("MP3 Audiobook"),
    "magazine-overdrive": _("Libby Magazine"),
    "video-overdrive": _("Libby Video"),
    "video-streaming": _("Streaming Video"),
    "ebook-kindle": _("Kindle"),
    "ebook-media-do": _("Media Do"),
    "ebook-epub-open": _("EPUB"),
    "ebook-epub-adobe": _("EPUB (DRM)"),
    "ebook-pdf-open": _("PDF"),
    "ebook-pdf-adobe": _("PDF (DRM)"),
    "ebook-kobo": _("Kobo"),
}
CREATOR_ROLE_TRANSLATION = {
    "Cast Member": _("Cast Member"),
    "Contributor": _("Contributor"),
    "Editor": _("Editor"),
    "Illustrator": _("Illustrator"),
    "Narrator": _("Narrator"),
    "Performer": _("Performer"),
    "Photographer": _("Photographer"),
    "Translator": _("Translator"),
}


class LibbyModel(QAbstractTableModel):
    column_headers: ClassVar[List[str]] = []
    DisplaySortRole = Qt.UserRole + 1000

    def __init__(self, parent, synced_state=None, db=None):
        super().__init__(parent)
        self.db = db
        self._cards = []
        self._libraries = []
        self._rows = []
        # self._currentTag = None
        # self._currentTagEntries = [] 

    def headerData(self, section, orientation, role):
        if role != Qt.DisplayRole:
            return None
        if orientation == Qt.Vertical:
            return section + 1
        if section >= len(self.column_headers):
            return None
        return self.column_headers[section]

    def columnCount(self, parent=None):
        return len(self.column_headers)

    def rowCount(self, parent=None):
        return len(self._rows)

    def removeRows(self, row, count, _):
        self.beginRemoveRows(QModelIndex(), row, row + count - 1)
        self._rows = self._rows[:row] + self._rows[row + count :]
        self.endRemoveRows()
        return True

    def library_keys(self) -> List[str]:
        return list(set([c["advantageKey"] for c in self._cards]))

    def limited_library_keys(self) -> List[str]:
        all_library_keys = self.library_keys()
        library_keys = [
            lib
            for lib in all_library_keys
            if lib in PREFS[PreferenceKeys.SEARCH_LIBRARIES]
        ]
        if not library_keys:
            library_keys = all_library_keys

        return library_keys[:MAX_SEARCH_LIBRARIES]

    def sync(self, synced_state: Optional[Dict] = None):
        if not synced_state:
            synced_state = {}
        self._cards = synced_state.get("cards", [])
        self._libraries = synced_state.get("__libraries", [])

    def get_card(self, card_id) -> Dict:
        card = next(
            iter([c for c in self._cards if c["cardId"] == card_id]),
            None,
        )
        if not card:
            # _redact_sensitive_data's declared return type is wider than what a
            # str input can actually produce, so narrow explicitly rather than
            # risk "%s" on bytes rendering as "b'...'".
            redacted_id = Redactor._redact_sensitive_data(str(card_id), "")
            if not isinstance(redacted_id, str):
                redacted_id = str(redacted_id)
            raise ValueError(f"Card is unknown: id={redacted_id}")
        return card

    def get_website_id(self, card) -> int:
        if not card.get("library"):
            raise ValueError(
                "Card does not have library details: id=%s, advantageKey=%s"
                % (card.get("cardId"), card.get("advantageKey"))
            )
        return int(card.get("library", {}).get("websiteId", "0"))

    @enforce_types
    def get_library_for_tagged_book(self, tagged_book : LibbyTagging) -> str:
        # Use the cardId if available to determine the library, otherwise use the websiteId

        if tagged_book and tagged_book.cardId :
            card = self.get_card(tagged_book.cardId) 
            if card and card["advantageKey"] :               
                return card["advantageKey"]                    
            
        if tagged_book and tagged_book.websiteId :
            lib = self.get_library(tagged_book.websiteId)
            if lib and lib["preferredKey"] :
                return lib["preferredKey"]                            
                        
        return "" 

    @enforce_types
    def get_card_for_library(self, website_id : int) -> Optional[Dict] :
        return next( iter([c for c in self._cards if self.get_website_id(c) == website_id]), None, )


    @enforce_types
    def get_library(self, website_id: int) -> Dict:
        if not isinstance(website_id, int):
            CustomLogger.print_stack_trace(f"Warning Website Id is passed as a {type(website_id)} {website_id}" )
            website_id = int(website_id)            

        library = next(
            iter([lib for lib in self._libraries if lib["websiteId"] == website_id]),
            None,
        )
        if not library:
            
            all_ids = [lib["websiteId"] for lib in self._libraries]
            CustomLogger.log_and_format(all_ids, "Library not found. Available IDs are:")
            CustomLogger.log_and_format(self._libraries, f"can not find library {website_id} {type(website_id)}")
            CustomLogger.print_stack_trace( f"can not find library {website_id} {type(website_id)}")
            raise ValueError("Library is unknown: websiteId=%s" % website_id)
        return library

    def has_media(self, title_id: str, card_id: str, medias: List[Dict]):
        return bool(
            [m for m in medias if m["id"] == title_id and m["cardId"] == card_id]
        )

    def remove_media(self, title_id: str, card_id: str, medias: List[Dict]):
        return [
            m for m in medias if not (m["id"] == title_id and m["cardId"] == card_id)
        ]
   
class LibbySortFilterModel(QSortFilterProxyModel):
    filter_text_set = pyqtSignal()

    def __init__(self, parent, model=None, db=None):
        super().__init__(parent)
        self.setFilterCaseSensitivity(Qt.CaseInsensitive)
        self.setFilterKeyColumn(-1)
        self.setSortRole(LibbyModel.DisplaySortRole)
        self.filter_text = ""
        self.db = db
        if model:
            self.setSourceModel(model)

    def headerData(self, section, orientation, role):
        # if display role of vertical headers (row numbers)
        if orientation == Qt.Vertical and role == Qt.DisplayRole:
            return section + 1
        return super().headerData(section, orientation, role)

    def set_filter_text(self, filter_text_value: str):
        self.filter_text = icu_lower(str(filter_text_value).strip())
        self.invalidateFilter()
        self.filter_text_set.emit()


LoanMatchCondition = namedtuple(
    "LoanMatchCondition", ["title1", "title2", "isbn", "asin"]
)


class LibbyLoansModel(LibbyModel):
    """
    Underlying data model for the Loans table view
    """

    column_headers: ClassVar[List[str]] = [
        _c("Title"),
        _c("Author"),
        _("Expire Date"),
        _("Library"),
        _c("Format"),
    ]
    filter_hide_books_already_in_library = False

    def __init__(self, parent, synced_state=None, db=None, resources=None):
        super().__init__(parent, synced_state, db)
        self.resources = resources
        self.all_book_ids_titles = self.db.fields["title"].table.book_col_map
        self.all_book_ids_formats = self.db.fields["formats"].table.book_col_map
        self.all_book_ids_identifiers = self.db.fields["identifiers"].table.book_col_map
        self.filter_hide_books_already_in_library = PREFS[
            PreferenceKeys.HIDE_BOOKS_ALREADY_IN_LIB
        ]
        self._holds = []
        self.sync(synced_state)

    def sync(self, synced_state: Optional[Dict] = None):
        super().sync(synced_state)
        if not synced_state:
            synced_state = {}
        self._rows = synced_state.get("loans", [])
        self._holds = synced_state.get("holds", [])
        self.sort_rows()

    def has_hold(self, loan: Dict) -> bool:
        # used to check that we don't offer to create a new hold for
        # an expiring loan when a hold already exists
        return self.has_media(loan["id"], loan["cardId"], self._holds)

    def add_loan(self, loan: Dict):
        self._rows.append(loan)
        self.sort_rows()

    def remove_loan(self, loan: Dict):
        self._rows = self.remove_media(loan["id"], loan["cardId"], self._rows)
        self.sort_rows()

    def add_hold(self, hold: Dict):
        self._holds.append(hold)

    def remove_hold(self, hold: Dict):
        self._holds = self.remove_media(hold["id"], hold["cardId"], self._holds)

    def sort_rows(self):
        self.beginResetModel()
        self._rows = sorted(self._rows, key=lambda ln: ln["checkoutDate"], reverse=True)
        self.endResetModel()

    def set_filter_hide_books_already_in_library(self, value: bool):
        if value != self.filter_hide_books_already_in_library:
            self.filter_hide_books_already_in_library = value
            self.sort_rows()

    def setData(self, index, loan, role=Qt.EditRole):
        if role == Qt.EditRole:
            self._rows[index.row()] = loan
            self.dataChanged.emit(index, index)
            return True

    def data(self, index, role):
        row, col = index.row(), index.column()
        if row >= self.rowCount() or col >= self.columnCount():
            return None
        loan: Dict = self._rows[row]
        # UserRole
        if role == Qt.UserRole:
            return loan
        # DecorationRole
        if role == Qt.DecorationRole:
            if col == 2 and loan.get("isLuckyDayCheckout"):
                return self.resources[PluginImages.Clover]
            if (
                col == 4
                and loan.get("type", {}).get("id", "") == LibbyMediaTypes.EBook
                and LibbyClient.has_format(loan, LibbyFormats.EBookKindle)
                and not LibbyClient.get_locked_in_format(loan)
            ):
                return self.resources[PluginImages.Unlock]
        # TextAlignmentRole
        if role == Qt.TextAlignmentRole and col >= 2:
            return Qt.AlignCenter
        # ForegroundRole
        if role == Qt.ForegroundRole and col == 2 and LibbyClient.is_renewable(loan):
            return QColor_fromString(PluginColors.Red)
        card = self.get_card(loan["cardId"])
        # ToolTipRole
        if role == Qt.ToolTipRole:
            if col == 0:
                return get_media_title(loan, include_subtitle=True)
            if col == 2 and loan.get("isLuckyDayCheckout"):
                return _("A skip-the-line loan")
            if col == 3:
                library = self.get_library(self.get_website_id(card))
                return library["name"]
            if col == 4:
                locked_in_format = LibbyClient.get_locked_in_format(loan)
                tooltip_text = (
                    _("This loan is not format-locked.")
                    if not locked_in_format
                    else _("This loan is format-locked.")
                )
                if LibbyClient.is_downloadable_magazine_loan(loan):
                    is_empty_book = False
                elif LibbyClient.is_downloadable_audiobook_loan(loan):
                    is_empty_book = True
                else:
                    try:
                        LibbyClient.get_loan_format(
                            loan,
                            prefer_open_format=PREFS[
                                PreferenceKeys.PREFER_OPEN_FORMATS
                            ],
                        )
                        is_empty_book = False
                    except ValueError:
                        # kindle
                        is_empty_book = True
                if is_empty_book:
                    tooltip_text += "<br/>"
                    tooltip_text += _("This loan will be downloaded as an empty book.")

                return f"<p>{tooltip_text}</p>"

        # DisplayRole, DisplaySortRole
        if role not in (Qt.DisplayRole, LibbyModel.DisplaySortRole):
            return None
        if col == 0:
            if role == LibbyModel.DisplaySortRole:
                return get_media_title(loan, for_sorting=True)
            return get_media_title(loan)
        if col == 1:
            creator_name = loan.get("firstCreatorName", "")
            if role == LibbyModel.DisplaySortRole:
                return loan.get("firstCreatorSortName", "") or creator_name
            return creator_name
        if col == 2:
            dt_value = dt_as_local(LibbyClient.parse_datetime(loan["expireDate"]))
            if role == LibbyModel.DisplaySortRole:
                return dt_value.isoformat()
            if DEMO_MODE:
                return format_date(
                    obfuscate_date(dt_value, day=31, month=12),
                    tweaks["gui_timestamp_display_format"],
                )
            return format_date(dt_value, tweaks["gui_timestamp_display_format"])
        if col == 3:
            if DEMO_MODE:
                return obfuscate_name(card["advantageKey"])
            return card["advantageKey"]
        if col == 4:
            loan_format = LibbyClient.get_loan_format(
                loan,
                PREFS[PreferenceKeys.PREFER_OPEN_FORMATS],
                raise_if_not_downloadable=False,
            )
            if role == LibbyModel.DisplaySortRole:
                return str(loan_format)
            return _(LOAN_FORMAT_TRANSLATION.get(loan_format, loan_format))
        return None


class LibbyLoansSortFilterModel(LibbySortFilterModel):
    def __init__(self, parent, model=None, db=None):
        super().__init__(parent, model, db)
        self.all_book_ids_titles = self.db.fields["title"].table.book_col_map
        self.all_book_ids_formats = self.db.fields["formats"].table.book_col_map
        self.all_book_ids_identifiers = self.db.fields["identifiers"].table.book_col_map
        self.filter_hide_books_already_in_library = PREFS[
            PreferenceKeys.HIDE_BOOKS_ALREADY_IN_LIB
        ]
        self.temporarily_hidden: List[Dict] = []

    def temporarily_hide(self, loan: Dict):
        if not self.is_temporarily_hidden(loan):
            self.temporarily_hidden.append(loan)
            self.invalidateFilter()

    def unhide(self, loan: Dict):
        self.temporarily_hidden = [
            h
            for h in self.temporarily_hidden
            if not (h["id"] == loan["id"] and h["cardId"] == loan["cardId"])
        ]
        self.invalidateFilter()

    def is_temporarily_hidden(self, loan: Dict) -> bool:
        return bool(
            [
                h
                for h in self.temporarily_hidden
                if h["id"] == loan["id"] and h["cardId"] == loan["cardId"]
            ]
        )

    def set_filter_hide_books_already_in_library(self, value: bool):
        if value != self.filter_hide_books_already_in_library:
            self.filter_hide_books_already_in_library = value
            self.invalidateFilter()

    def filterAcceptsRow(self, sourceRow, sourceParent):
        model: LibbyModel = self.sourceModel()
        index = model.index(sourceRow, 0, sourceParent)
        loan = model.data(index, Qt.UserRole)

        if not is_valid_type(loan):
            return False

        try:
            loan_format = LibbyClient.get_loan_format(
                loan,
                PREFS[PreferenceKeys.PREFER_OPEN_FORMATS],
                raise_if_not_downloadable=not PREFS[
                    PreferenceKeys.INCL_NONDOWNLOADABLE_TITLES
                ],
            )
        except ValueError:
            return False

        if not (self.filter_text or self.filter_hide_books_already_in_library):
            # return early if no filters
            return True

        loan_title1 = icu_lower(get_media_title(loan).strip())
        if self.filter_hide_books_already_in_library:
            # hide lib books filter is enabled
            if self.is_temporarily_hidden(loan):
                return False

            book_in_library = False
            loan_title2 = icu_lower(
                get_media_title(loan, include_subtitle=True).strip()
            )
            loan_isbn = OverDriveClient.extract_isbn(
                loan.get("formats", []), [loan_format] if loan_format else []
            )
            loan_asin = OverDriveClient.extract_asin(loan.get("formats", []))
            for book_id, title in iter(self.all_book_ids_titles.items()):
                book_identifiers = self.all_book_ids_identifiers.get(book_id) or {}
                book_in_library = (
                    icu_lower(title) in (loan_title1, loan_title2)
                    or (loan_isbn and loan_isbn == book_identifiers.get("isbn", ""))
                    or (loan_asin and loan_asin == book_identifiers.get("amazon", ""))
                    or (loan_asin and loan_asin == book_identifiers.get("asin", ""))
                )
                if book_in_library:
                    if PREFS[
                        PreferenceKeys.EXCLUDE_EMPTY_BOOKS
                    ] and not self.all_book_ids_formats.get(book_id):
                        book_in_library = False
                    break  # check only first matching book

            if book_in_library:
                return False

        if not self.filter_text:
            return True

        card = model.get_card(loan["cardId"])
        creator_name = icu_lower(loan.get("firstCreatorName", ""))
        library = icu_lower(card["advantageKey"])
        return (
            self.filter_text in loan_title1
            or self.filter_text in creator_name
            or self.filter_text in library
        )


class LibbyHoldsModel(LibbyModel):
    """
    Underlying data model for the Holds table view
    """

    column_headers: ClassVar[List[str]] = [
        _c("Title"),
        _c("Author"),
        _("Hold/Expire Date"),
        _("Library"),
        _c("Format"),
        _("Available"),
    ]
    filter_hide_unavailable_holds = True

    def __init__(self, parent, synced_state=None, db=None):
        super().__init__(parent, synced_state, db)
        self.filter_hide_unavailable_holds = PREFS[
            PreferenceKeys.HIDE_HOLDS_UNAVAILABLE
        ]
        self.sync(synced_state)

    def sync(self, synced_state: Optional[Dict] = None):
        super().sync(synced_state)

        if not synced_state:
            synced_state = {}
        self._rows = synced_state.get("holds", [])
        CustomLogger.log_and_format(self._rows, "Holds")
        self.sort_rows()


    def add_hold(self, hold: Dict):
        self._rows.append(hold)
        self.sort_rows()

    def remove_hold(self, hold: Dict):
        self._rows = self.remove_media(hold["id"], hold["cardId"], self._rows)
        self.sort_rows()

    def sort_rows(self):
        self.beginResetModel()
        self._rows = sorted(
            self._rows,
            key=lambda h: (
                h["isAvailable"],
                -h.get("estimatedWaitDays", 9999),
                h["placedDate"],
            ),
            reverse=True,
        )
        self.endResetModel()

    def setData(self, index, hold, role=Qt.EditRole):
        if role == Qt.EditRole:
            self._rows[index.row()] = hold
            self.dataChanged.emit(index, index)
            return True

    def data(self, index, role):
        row, col = index.row(), index.column()
        if row >= self.rowCount() or col >= self.columnCount():
            return None
        hold: Dict = self._rows[row]
        is_suspended = bool(
            hold.get("suspensionFlag") and hold.get("suspensionEnd")
        ) and not hold.get("isAvailable")
        # UserRole
        if role == Qt.UserRole:
            return hold
        # TextAlignmentRole
        if role == Qt.TextAlignmentRole and col >= 2:
            return Qt.AlignCenter
        hold_available = hold.get("isAvailable", False)
        # ForegroundRole
        if role == Qt.ForegroundRole and col == 2 and hold_available:
            return QColor_fromString(PluginColors.Red)
        # FontRole
        if role == Qt.FontRole and col == 5 and hold_available:
            font = QFont()
            font.setBold(True)
            return font
        # ToolTipRole
        card = self.get_card(hold["cardId"])
        placed_or_expire_dt = dt_as_local(
            LibbyClient.parse_datetime(hold.get("expireDate") or hold["placedDate"])
        )
        if role == Qt.ToolTipRole:
            if col == 0:
                return get_media_title(hold, include_subtitle=True)
            if col == 2:
                if hold.get("expireDate"):
                    return _("Expires {dt}").format(
                        dt=format_date(
                            placed_or_expire_dt, tweaks["gui_timestamp_display_format"]
                        )
                    )
                return _("Placed on {dt}").format(
                    dt=format_date(
                        placed_or_expire_dt, tweaks["gui_timestamp_display_format"]
                    )
                )
            if col == 3:
                library = self.get_library(self.get_website_id(card))
                return library["name"]
            if col == 5 and is_suspended:
                suspended_till = dt_as_local(
                    LibbyClient.parse_datetime(hold["suspensionEnd"])
                )
                if (
                    hold.get("redeliveriesRequestedCount", 0) > 0
                    or hold.get("redeliveriesAutomatedCount", 0) > 0
                ):
                    return _("Deliver after {dt}").format(
                        dt=format_date(
                            suspended_till, tweaks["gui_timestamp_display_format"]
                        )
                    )
                else:
                    return _("Suspended till {dt}").format(
                        dt=format_date(
                            suspended_till, tweaks["gui_timestamp_display_format"]
                        )
                    )
        # DisplayRole, DisplaySortRole
        if role not in (Qt.DisplayRole, LibbyModel.DisplaySortRole):
            return None
        
        if col == 0:
            if role == LibbyModel.DisplaySortRole:
                return get_media_title(hold, for_sorting=True)
            return get_media_title(hold)
        if col == 1:
            creator_name = hold.get("firstCreatorName", "")
            if role == LibbyModel.DisplaySortRole:
                return hold.get("firstCreatorSortName", "") or creator_name
            return creator_name
        if col == 2:
            if role == LibbyModel.DisplaySortRole:
                return placed_or_expire_dt.isoformat()
            if DEMO_MODE:
                return format_date(
                    obfuscate_date(placed_or_expire_dt, month=1, day=1),
                    tweaks["gui_timestamp_display_format"],
                )
            return format_date(
                placed_or_expire_dt, tweaks["gui_timestamp_display_format"]
            )
        if col == 3:
            if DEMO_MODE:
                return obfuscate_name(card["advantageKey"])
            return card["advantageKey"]
        if col == 4:
            hold_format = LibbyClient.get_loan_format(
                hold,
                PREFS[PreferenceKeys.PREFER_OPEN_FORMATS],
                raise_if_not_downloadable=False,
            )
            if role == LibbyModel.DisplaySortRole:
                return str(hold_format)
            return _(LOAN_FORMAT_TRANSLATION.get(hold_format, hold_format))
        if col == 5:
            wait_days = get_waitdays_integer(hold["title"], "hold", hold)
            if role == LibbyModel.DisplaySortRole:
                return wait_days

            if is_suspended:
                if (
                    hold.get("redeliveriesRequestedCount", 0) > 0
                    or hold.get("redeliveriesAutomatedCount", 0) > 0
                ):
                    return _("Delivering Later")
                return _("Suspended Hold")
            if hold.get("isAvailable", False) :
                return _c("Yes") 
            
            if (wait_days == NEVER_AVAILABLE) :
                return _c("Never")
            
            return str(wait_days) + " " + _c("days") 

        return None


class LibbyHoldsSortFilterModel(LibbySortFilterModel):
    def __init__(self, parent, model=None, db=None):
        super().__init__(parent, model, db)
        self.filter_hide_unavailable_holds = PREFS[
            PreferenceKeys.HIDE_HOLDS_UNAVAILABLE
        ]

    def set_filter_hide_unavailable_holds(self, value: bool):
        if value != self.filter_hide_unavailable_holds:
            self.filter_hide_unavailable_holds = value
            self.invalidateFilter()

    def filterAcceptsRow(self, sourceRow, sourceParent):
        model: LibbyModel = self.sourceModel()
        index = model.index(sourceRow, 0, sourceParent)
        hold = model.data(index, Qt.UserRole)

        if not is_valid_type(hold):
            return False

        if not (self.filter_hide_unavailable_holds or self.filter_text):
            # return early if no filters
            return True

        if self.filter_hide_unavailable_holds and not hold.get("isAvailable", False):
            return False

        if not self.filter_text:
            return True

        index = self.sourceModel().index(sourceRow, 0, sourceParent)
        hold = self.sourceModel().data(index, Qt.UserRole)
        card = self.sourceModel().get_card(hold["cardId"])
        title = icu_lower(get_media_title(hold))
        creator_name = icu_lower(hold.get("firstCreatorName", ""))
        library = icu_lower(card["advantageKey"])
        return (
            self.filter_text in title
            or self.filter_text in creator_name
            or self.filter_text in library
        )


class LibbyCardsModel(LibbyModel):
    """
    Underlying data model for the Library Cards combobox
    """

    column_headers: ClassVar[List[str]] = ["Card"]

    def __init__(self, parent, synced_state=None, db=None):
        super().__init__(parent, synced_state, db)
        self.sync(synced_state)

    def sync(self, synced_state: Optional[Dict] = None):
        super().sync(synced_state)
        self._rows = self._cards
        self.sort_rows()

    def sort_rows(self):
        self.beginResetModel()
        self._rows = sorted(self._rows, key=lambda c: c["advantageKey"])
        self.endResetModel()

    def data(self, index, role):
        row, col = index.row(), index.column()
        if row >= self.rowCount() or col >= self.columnCount():
            return None
        card: Dict = self._rows[row]
        if role == Qt.UserRole:
            return card
        if role != Qt.DisplayRole:
            return None
        if col == 0:
            return truncate_for_display(
                f'{card["advantageKey"]}: {card.get("cardName") or ""}'
            )   
        return None


class LibbyCardsSortFilterModel(LibbySortFilterModel):
    def filterAcceptsRow(self, sourceRow, sourceParent):
        if not self.filter_text:
            return True
        model = self.sourceModel()
        index = model.index(sourceRow, 0, sourceParent)
        card = model.data(index, Qt.UserRole)
        library = model.get_library(model.get_website_id(card))
        return (
            self.filter_text in icu_lower(card.get("advantageKey", ""))
            or self.filter_text in icu_lower(card.get("cardName", "") or "")
            or self.filter_text in icu_lower(library["name"] or "")
        )


class LibbyMagazinesModel(LibbyModel):
    """
    Underlying data model for the Magazines table view
    """

    column_headers: ClassVar[List[str]] = [_c("Title"), _("Release Date"), _("Library Card"), _("Borrowed")]
    filter_hide_magazines_already_in_library = False
    is_borrowed_key = "__is_borrowed"

    def __init__(self, parent, synced_state=None, db=None):
        super().__init__(parent, synced_state, db)
        self._loans: List[Dict] = []
        self.sync(synced_state)

    def sync(self, synced_state: Optional[Dict] = None):
        super().sync(synced_state)
        if not synced_state:
            synced_state = {}
        self._loans = synced_state.get("loans", [])
        self._rows = synced_state.get("__subscriptions", [])
        self.fill_and_sort_rows()

    def sync_subscriptions(self, subscriptions: List[Dict]):
        self._rows = subscriptions
        self.fill_and_sort_rows()

    def add_loan(self, loan: Dict):
        self._loans.append(loan)
        self.fill_and_sort_rows()

    def remove_loan(self, loan: Dict):
        self._loans = self.remove_media(loan["id"], loan["cardId"], self._loans)
        self.fill_and_sort_rows()

    def fill_and_sort_rows(self):
        self.beginResetModel()
        self._rows = sorted(
            self._rows, key=lambda t: t["estimatedReleaseDate"], reverse=True
        )
        for r in self._rows:
            r[self.is_borrowed_key] = bool(
                [loan for loan in self._loans if loan["id"] == r["id"]]
            )
        self.endResetModel()

    def data(self, index, role):
        row, col = index.row(), index.column()
        if row >= self.rowCount() or col >= self.columnCount():
            return None
        subscription: Dict = self._rows[row]
        # UserRole
        if role == Qt.UserRole:
            return subscription
        # TextAlignmentRole
        if role == Qt.TextAlignmentRole and col >= 1:
            return Qt.AlignCenter
        # ToolTipRole
        if role == Qt.ToolTipRole:
            if col == 0:
                return get_media_title(subscription, include_subtitle=True)
            if col == 2:
                card = self.get_card(subscription["cardId"])
                if not card:
                    return "Invalid card setup"
                return f'{card["advantageKey"]}: {card.get("cardName") or ""}'
        # DisplayRole, DisplaySortRole
        if role not in (Qt.DisplayRole, LibbyModel.DisplaySortRole):
            return None
        if col == 0:
            return get_media_title(subscription)
        if col == 1:
            dt_value = LibbyClient.parse_datetime(subscription["estimatedReleaseDate"])
            if role == LibbyModel.DisplaySortRole:
                return dt_value.isoformat()
            return format_date(dt_value, tweaks["gui_timestamp_display_format"])
        if col == 2:
            card = self.get_card(subscription["cardId"])
            if not card:
                return "Invalid card setup"
            return truncate_for_display(
                f'{card["advantageKey"]}: {card.get("cardName") or ""}'
            )
        if col == 3:
            is_borrowed = subscription.get(self.is_borrowed_key)
            if role == LibbyModel.DisplaySortRole:
                return int(is_borrowed)
            return _c("Yes") if is_borrowed else _c("No")
        return None


class LibbyMagazinesSortFilterModel(LibbySortFilterModel):
    def __init__(self, parent, model=None, db=None):
        super().__init__(parent, model, db)
        self.all_book_ids_titles = self.db.fields["title"].table.book_col_map
        self.all_book_ids_formats = self.db.fields["formats"].table.book_col_map
        self.filter_hide_magazines_already_in_library = PREFS[
            PreferenceKeys.HIDE_BOOKS_ALREADY_IN_LIB
        ]

    def set_filter_hide_magazines_already_in_library(self, value: bool):
        if value != self.filter_hide_magazines_already_in_library:
            self.filter_hide_magazines_already_in_library = value
            self.invalidateFilter()

    def filterAcceptsRow(self, sourceRow, sourceParent):

        if not (self.filter_hide_magazines_already_in_library or self.filter_text):
            return True

        model: LibbyModel = self.sourceModel()
        index = model.index(sourceRow, 0, sourceParent)
        subscription = model.data(index, Qt.UserRole)

        if self.filter_hide_magazines_already_in_library:
            # hide lib books filter is enabled
            book_in_library = False
            q1 = icu_lower(get_media_title(subscription).strip())
            q2 = icu_lower(get_media_title(subscription, include_subtitle=True).strip())
            for book_id, title in iter(self.all_book_ids_titles.items()):
                if icu_lower(title) not in (q1, q2):
                    continue
                if (
                    not PREFS[PreferenceKeys.EXCLUDE_EMPTY_BOOKS]
                ) or self.all_book_ids_formats.get(book_id):
                    book_in_library = True
                break  # check only first matching book title
            if book_in_library:
                return False

        if not self.filter_text:
            return True

        card = self.sourceModel().get_card(subscription["cardId"])
        title = icu_lower(get_media_title(subscription))
        library = icu_lower(card["advantageKey"])
        return self.filter_text in title or self.filter_text in library


class LibbySearchModel(LibbyModel):
    """
    Underlying data model for the Search table view
    """

    column_headers: ClassVar[List[str]] = [
        _c("Title"),
        _c("Author"),
        _c("Published"),
        _c("Publisher"),
        _c("Format"),
        _("Library"),
        _("Series"),
        _("Wait"),

    ]
    filter_hide_magazines_already_in_library = False

    def __init__(self, parent, synced_state=None, db=None):
        super().__init__(parent, synced_state, db)
        self._search_results: List[Dict] = []
        # An extra Tags column, after those in column_headers, if tags are enabled
        self._show_tags_column = bool(PREFS[PreferenceKeys.ENABLE_LIBBY_TAGS])
        self.sync(synced_state)
        self._holds = []
        self._loans = []

    def columnCount(self, parent=None):
        return super().columnCount(parent) + (1 if self._show_tags_column else 0)

    def headerData(self, section, orientation, role):
        if self._show_tags_column and orientation == Qt.Horizontal and section == len(self.column_headers):
            return _("Tags") if role == Qt.DisplayRole else None
        return super().headerData(section, orientation, role)

    def get_tags_text(self, media: Dict) -> str:
        return get_tag_names_for_display(media.get("id", ""), self._holds, self._loans)

    def notify_tags_column_changed(self):
        if self._show_tags_column and self.rowCount() > 0:
            tags_col = len(self.column_headers)
            self.dataChanged.emit(self.index(0, tags_col), self.index(self.rowCount() - 1, tags_col))

    def has_loan(self, title_id: str, card_id: str):
        return self.has_media(title_id, card_id, self._loans)

    def has_hold(self, title_id: str, card_id: str):
        return self.has_media(title_id, card_id, self._holds)

    def library_keys(self) -> List[str]:
        return list(set([c["advantageKey"] for c in self._cards]))

    def get_cards_for_library_key(self, key):
        cards = [c for c in self._cards if c["advantageKey"] == key]
        if not cards:
            # use websiteId
            website_ids = [
                str(s["websiteId"]) for s in self._libraries if s["preferredKey"] == key
            ]
            cards = [c for c in self._cards if c["websiteId"] in website_ids]
        return sorted(cards, key=lambda c: c.get("counts", {}).get("loan", 0))

    def sync(self, synced_state: Optional[Dict] = None, clearOldResults = True):
        if not synced_state:
            synced_state = {}
        if "cards" in synced_state and "__libraries" in synced_state:
            super().sync(synced_state)
            self._holds = synced_state.get("holds", [])
            self._loans = synced_state.get("loans", [])

        if "search_results" not in synced_state:
            return
        self.beginResetModel()
        if (self._rows is None) or clearOldResults :
            self._rows = []
        for r in synced_state["search_results"]:
            try:
                if is_valid_type(r, include_provisional=True):
                    # Patch missing formats: Sometimes search returns no "formats"
                    # even if siteAvailabilities does contain formats. Maybe a setup problem.
                    # We'll manually patch these cases here. These "patched" formats are not
                    # full formats, just a dict("id, "name"), no ISBN etc.
                    if r.get("siteAvailabilities") and not r.get("formats"):
                        formats: List[Dict] = []
                        for sa in r["siteAvailabilities"].values():
                            for site_format in sa.get("formats", []):
                                if [
                                    f
                                    for f in formats
                                    if f.get("id", "") == site_format.get("id", "")
                                ]:
                                    continue
                                formats.append(site_format)
                        if formats:
                            r["formats"] = formats
                    self._rows.append(r)
            except ValueError:
                pass
        self.endResetModel()

    def add_hold(self, hold: Dict):
        self._holds.append(hold)
        self.notify_tags_column_changed()

    def remove_hold(self, hold: Dict):
        self._holds = self.remove_media(hold["id"], hold["cardId"], self._holds)
        self.notify_tags_column_changed()

    def add_loan(self, loan: Dict):
        self._loans.append(loan)
        self.notify_tags_column_changed()

    def remove_loan(self, loan: Dict):
        self._loans = self.remove_media(loan["id"], loan["cardId"], self._loans)
        self.notify_tags_column_changed()

    def data(self, index, role):
        row, col = index.row(), index.column()
        if row >= self.rowCount() or col >= self.columnCount():
            return None
        media: Dict = self._rows[row]
        # UserRole
        if role == Qt.UserRole:
            return media
        # TextAlignmentRole
        if role == Qt.TextAlignmentRole and col >= 2:
            return Qt.AlignCenter
        # ToolTipRole
        available_sites = []
        for k, v in media.get("siteAvailabilities", {}).items():
            v["advantageKey"] = k
            available_sites.append(v)
        available_sites = sorted(
            available_sites,
            key=cmp_to_key(OverDriveClient.sort_availabilities),
            reverse=True,
        )
        if role == Qt.ToolTipRole:
            if col == 0:
                return get_media_title(media, include_subtitle=True)
            if col == 1:
                return media.get("firstCreatorName", "")
            if col == 3:
                return media.get("publisher", {}).get("name")
            if col == 5:
                return ", ".join([s["advantageKey"] for s in available_sites])
            if col == 6:
                return get_series(media, truncate=False)
            if col == 8 and self._show_tags_column:
                return self.get_tags_text(media)
        # DisplayRole, DisplaySortRole
        if role not in (Qt.DisplayRole, LibbyModel.DisplaySortRole):
            return None
        if col == 0:
            if role == LibbyModel.DisplaySortRole:
                return get_media_title(media, for_sorting=True)
            return get_media_title(media)
        if col == 1:
            creator_name = media.get("firstCreatorName", "")
            if role == LibbyModel.DisplaySortRole:
                return media.get("firstCreatorSortName", "") or creator_name
            if DEMO_MODE:
                return creator_name
            return truncate_for_display(creator_name, text_length=20)
        if col == 2:
            publish_date = media.get("publishDate") or media.get("estimatedReleaseDate")
            if publish_date:
                dt_value = LibbyClient.parse_datetime(publish_date)
                if role == LibbyModel.DisplaySortRole:
                    return dt_value.isoformat()
                return dt_value.year
        if col == 3:
            if DEMO_MODE:
                return media.get("publisher", {}).get("name", "")
            return truncate_for_display(
                media.get("publisher", {}).get("name", ""), text_length=20
            )
        if col == 4:
            try:
                media_format = LibbyClient.get_loan_format(
                    media,
                    PREFS[PreferenceKeys.PREFER_OPEN_FORMATS],
                    raise_if_not_downloadable=False,
                )
                if role == LibbyModel.DisplaySortRole:
                    return str(media_format)
                return _(LOAN_FORMAT_TRANSLATION.get(media_format, str(media_format)))
            except ValueError:
                return ", ".join(
                    [
                        _(
                            LOAN_FORMAT_TRANSLATION.get(
                                media_format["id"], str(media_format["id"])
                            )
                        )
                        for media_format in media.get("formats", [])
                    ]
                )
        if col == 5:    
            sites = ", ".join([s["advantageKey"] for s in available_sites] )
            if role == LibbyModel.DisplaySortRole :
                return f"{1000-len(available_sites):03d} " + sites
            else :
                return truncate_for_display(sites, text_length=15 )
        if col == 6:
            return get_series(media, truncate = role != LibbyModel.DisplaySortRole )
        if col == 7:
            return get_waitdays_description(media , for_sorting= role == LibbyModel.DisplaySortRole)
        if col == 8 and self._show_tags_column:
            tags_text = self.get_tags_text(media)
            if role == LibbyModel.DisplaySortRole:
                return tags_text.casefold()
            return truncate_for_display(tags_text, text_length=25, obfuscate=False)

        return None


class LibbySearchSortFilterModel(LibbySortFilterModel):
    def __init__(self, parent, model=None, db=None):
        super().__init__(parent, model, db)

class LibbyTaggedBooksModel(LibbyModel):
    """
    Underlying data model for the Tags table view
    """

    column_headers: ClassVar[List[str]] = [    
        _c("Title"),
        _c("Author"),
        _("Added"),
        _c("Format"),
        _("Library"),
        _("Series"),
        _("Wait days"),
        _("Other Tags"),
    ]    # the last five are in the same order as the Search tab
    # filter_hide_unavailable_holds = True

    def __init__(self, parent, synced_state=None, db=None):
        super().__init__(parent, synced_state, db)
        self.current_tag_uuid: Optional[str] = None  # the tag being displayed, which is left out of "Other Tags"
        self._holds: List[Dict] = []  # shown as a tag called "On Hold"
        self._loans: List[Dict] = []  # shown as a tag called "On Loan"
        # self.filter_hide_unavailable_holds = PREFS[
        #     PreferenceKeys.HIDE_HOLDS_UNAVAILABLE
        # ]
        self.sync(synced_state)

    def sync(self, synced_state: Optional[Dict] = None):
        super().sync(synced_state)
        self._holds = (synced_state or {}).get("holds", [])
        self._loans = (synced_state or {}).get("loans", [])
        # Row population (which tag's taggings to show) is driven entirely by the
        # combobox selection - see TagsDialogMixin.get_selected_tag()/tags_cbbox_change().
        # This only needs to refresh _cards/_libraries (via super().sync above) so
        # get_card()/get_library() lookups in data() stay current.


    def add_hold(self, hold: Dict):
        self._holds.append(hold)
        self.notify_other_tags_changed()

    def remove_hold(self, hold: Dict):
        self._holds = self.remove_media(hold["id"], hold["cardId"], self._holds)
        self.notify_other_tags_changed()

    def add_loan(self, loan: Dict):
        self._loans.append(loan)
        self.notify_other_tags_changed()

    def remove_loan(self, loan: Dict):
        self._loans = self.remove_media(loan["id"], loan["cardId"], self._loans)
        self.notify_other_tags_changed()

    def notify_other_tags_changed(self):
        if self.rowCount() > 0:
            self.dataChanged.emit(self.index(0, 7), self.index(self.rowCount() - 1, 7))

    def sort_rows(self):
        self.beginResetModel()
        # self._rows = sorted(
        #     self._rows,
        #     key=lambda h: (
        #         h["createTime"],
        #     ),
        #     reverse=True,
        # )
        self.endResetModel()

    def setData(self, index, hold, role=Qt.EditRole):
        if role == Qt.EditRole:
            self._rows[index.row()] = hold
            self.dataChanged.emit(index, index)
            return True

    def data(self, index, role):
        try :
            row, col = index.row(), index.column()
            if row >= self.rowCount() or col >= self.columnCount():
                return None
            tagged_book : LibbyTagging = self._rows[row]
            # is_suspended = bool(
            #     hold.get("suspensionFlag") and hold.get("suspensionEnd")
            # ) and not hold.get("isAvailable")
            # UserRole
            if role == Qt.UserRole:
                return tagged_book
            
            # TextAlignmentRole
            if role == Qt.TextAlignmentRole and col in (3, 6, 7):
                return Qt.AlignCenter
            
            # hold_available = book.get("isAvailable", False)
            # ForegroundRole
            # if role == Qt.ForegroundRole and col == 2 and hold_available:
            #     return QColor_fromString(PluginColors.Red)
            # FontRole
            # if role == Qt.FontRole and col == 5 and hold_available:
            #     font = QFont()
            #     font.setBold(True)
            #     return font
            # ToolTipRole
            # card = self.get_card(book["cardId"])
            

            created = None
            try :
                ms : int = tagged_book.createTime

                dt_object = datetime.fromtimestamp(ms / 1000.0)

                created  = dt_as_local(dt_object)
            except Exception as err1 :
                CustomLogger.logger.exception(err1)
                
            # DisplayRole, DisplaySortRole
            if role not in (Qt.DisplayRole, LibbyModel.DisplaySortRole):
                return None
            
            if col == 0:
                return tagged_book.sortTitle
            if col == 1:
                return tagged_book.sortAuthor
            if col == 2:
                if created :
                    if role == LibbyModel.DisplaySortRole:
                        return created.isoformat()
            
                    return format_date(created, tweaks["gui_timestamp_display_format"])
                else :
                    return "" 
            if col == 3:
                return tagged_book.titleFormat
            if col == 4:
                if self._cards and self._libraries :  
                    lib = self.get_library_for_tagged_book(tagged_book)
                    if lib :
                        return lib                
                return tagged_book.cardId or tagged_book.websiteId  or "" 
            
            if col == 5:
                # filled in by a background thread, so blank until then
                # not truncated: the column sizes itself to its contents
                return tagged_book.series or ""
            if col == 6:
                wait_days = tagged_book.waitDays
                if wait_days is None :
                    return f"{NEVER_AVAILABLE + 1:06d}" if role == LibbyModel.DisplaySortRole else ""   # unknown sorts last
                if role == LibbyModel.DisplaySortRole:
                    return f"{wait_days:06d}"
                if wait_days == 0 :
                    return ""
                return "n/a" if wait_days == NEVER_AVAILABLE else str(wait_days)
            if col == 7:
                return get_tag_names_for_display(tagged_book.titleId, self._holds, self._loans, self.current_tag_uuid)
        except Exception as err :
            CustomLogger.logger.exception(err)
            
        return None


class LibbyTaggedBooksSortFilterModel(LibbySortFilterModel):
    def filterAcceptsRow(self, sourceRow, sourceParent):
        if not self.filter_text:
            return True
        model = self.sourceModel()
        index = model.index(sourceRow, 0, sourceParent)
        tagged_book : LibbyTagging = model.data(index, Qt.UserRole)

        library = model.get_library_for_tagged_book(tagged_book)

        filter : str = self.filter_text

        return (
                filter in icu_lower(tagged_book.sortTitle)
            or  filter in icu_lower(tagged_book.sortAuthor)
            or  filter in icu_lower(tagged_book.titleFormat)
            or  filter in icu_lower(library)
            or  filter in icu_lower(tagged_book.series or "")
        )



class LibbyTagNamesModel(LibbyModel):
    """
    Underlying data model for the Tags combobox
    """

    column_headers: ClassVar[List[str]] = ["Name" , "Description"]

    def __init__(self, parent, synced_state=None, db=None):
        super().__init__(parent, synced_state, db)
        self.sync(synced_state)

    def sync(self, synced_state: Optional[Dict] = None):
        super().sync(synced_state)

        if synced_state :
            CustomLogger.log_simple_string("Sync on LibbyTagNamesModel")

            LibbyTagsClass.validate()
            current_tags = LibbyTagsClass.get_libby_tags(True)
            if current_tags :
                self._rows = current_tags
                self.sort_rows()
            else :
                CustomLogger.log_simple_string("LibbyTagsClass is not set")
                    
            LibbyTagsClass.validate()

      
    def sort_rows(self):
        if self._rows :
            CustomLogger.log_simple_string(f"Sorting rows {type(self._rows)}")
            first = self._rows[0]
            if first :
                CustomLogger.log_simple_string(f"First item is of type  {type(first)}")

                self.beginResetModel()
                # self._rows.sort(key=lambda tag: tag.name)
                # self._rows = sorted(self._rows, key=lambda c: c.name)
                CustomLogger.log_simple_string(f"Sorted rows {type(self._rows)}")
            self.endResetModel()

    def notify_tag_changed(self, tag: LibbyTag) -> None:
        # dataChanged (unlike beginResetModel/endResetModel) tells the view only
        # this row's values changed - the row count/order is unaffected - so a
        # QComboBox using this model as its source keeps its current selection.
        # Identity (is), not equality, since LibbyTag's auto-generated __eq__
        # would deep-compare every field including the (possibly large) taggings
        # list - we want "the same object", not "an equal-looking one".
        row = next((i for i, t in enumerate(self._rows) if t is tag), None)
        if row is None:
            return
        top_left = self.index(row, 0)
        bottom_right = self.index(row, self.columnCount() - 1)
        self.dataChanged.emit(top_left, bottom_right)

    def add_tag(self, tag: LibbyTag) -> int:
        # Appends a newly created tag and returns its row. beginInsertRows (rather
        # than a model reset) lets the combobox keep its current selection.
        if self._rows is None:
            self._rows = []
        row = len(self._rows)
        self.beginInsertRows(QModelIndex(), row, row)
        self._rows.append(tag)
        self.endInsertRows()
        return row

    def data(self, index, role):
        try :

            row, col = index.row(), index.column()
            if row >= self.rowCount() or col >= self.columnCount():
                return None
            if not self._rows :
                return None 
            
            libby_tag: LibbyTag = self._rows[row]
            if not libby_tag :
                return None
            
            if role == Qt.UserRole:
                return libby_tag

            if role == Qt.ToolTipRole:
                return libby_tag.show_details()
            
            if role != Qt.DisplayRole:
                return None
            
            if col == 0:
                return libby_tag.name
            if col == 1:
                return libby_tag.description
        except Exception as err :
            CustomLogger.logger.exception(err)
        return None

