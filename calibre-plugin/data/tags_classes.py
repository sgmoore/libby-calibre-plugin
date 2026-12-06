# preferred in modern code: postponed annotations (Python 3.7+)
from __future__ import annotations

import json
from typing import ClassVar, Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from datetime import datetime


from .. import PLUGIN_DIR, PLUGIN_NAME  

from ..tools.CustomLogger import CustomLogger
from ..tools.decorators import enforce_types
from .from_dict import from_dict


 
 
@enforce_types
@dataclass
class WishListSync:
    type: str
    things: str
    coordinatedAt: Optional[int]


@enforce_types
@dataclass
class Borrowed:
    type: str
    importedFromActivities: Optional[List[Any]]

@enforce_types
@dataclass
class Behaviors:
    # A tag's behaviors only ever populates one of these at a time in practice.
    #
    # Optional[X] (not X | None) is used deliberately: get_type_hints() has to
    # actually evaluate this string annotation (from __future__ import annotations
    # above), and `X | None` union syntax only works as a runtime expression on
    # Python 3.10+, whereas typing.Optional/Union has always worked.
    borrowed: Optional[Borrowed] = None  # noqa: UP045
    # The JSON key uses a hyphen ("wish-list-sync"), which isn't a valid Python
    # identifier, hence the json_key alias instead of a matching field name.
    wish_list_sync: Optional[WishListSync] = field(default=None, metadata={"json_key": "wish-list-sync"})  # noqa: UP045
    # "sampled" and "notify-me" are the other two LibbyTagBehaviors values (see
    # libby/client.py), but their internal shape hasn't been confirmed against
    # real data the way Borrowed/WishListSync's have. Kept as a raw dict (rather
    # than guessing at field names) so the data isn't silently dropped by
    # from_dict() - only ever used to test presence, e.g. `is not None`.
    sampled: Optional[Dict[str, Any]] = None  # noqa: UP045
    notify_me: Optional[Dict[str, Any]] = field(default=None, metadata={"json_key": "notify-me"})  # noqa: UP045

    @enforce_types
    def show_details(self) -> str :
        parts = [
            label for label, present in (
                ("borrowed", self.borrowed),
                ("wish_list_sync", self.wish_list_sync),
                ("sampled", self.sampled),
                ("notify_me", self.notify_me),
            ) if present
        ]
        return f"Behaviour : {', '.join(parts) if parts else 'Regular'} "

# @enforce_types
# @dataclass
# class LibbyFacetCounts:
#     format : Optional[Dict[str,int]]
#             # "format":{
#             #     "audiobook":1,
#             #     "book":1,
#             #     "magazine":1
#             # }

@enforce_types
@dataclass
class LibbyTag:
    name: str
    uuid: str
    description: str
    behaviors: Behaviors
    createTime: int
    totalTaggings : int
    taggings : Optional[List[LibbyTagging]]
#   facetCounts : Optional[LibbyFacetCounts]


    @enforce_types
    def show_details(self) -> str :
        return f"Tag : {self.uuid} {self.name} {self.description} {self.behaviors.show_details()} {len(self.taggings) if self.taggings else None} or {self.totalTaggings} currently loaded"

    @enforce_types
    def validate(self)  :
        assert self.name and self.name != "" , "name should not empty"
        assert self.uuid and self.uuid != "" , "uuid should not empty"
        if self.taggings :
            for taggedbook in self.taggings :
                taggedbook.validate()

    @enforce_types  
    def is_autonomous_tag(self) -> bool :
        result = bool(self.behaviors) and bool(self.behaviors.borrowed or self.behaviors.sampled)
        CustomLogger.log_simple_string(f"Testing is_autonomous_tag on {self.name} and gets {result} from {self.behaviors.show_details()} ")
        return result 
    
    @enforce_types   
    def is_borrowed_tag(self) -> bool :
        CustomLogger.log_simple_string(f"Testing is_borrowed_tag on {self.name} and gets  {bool(self.behaviors.borrowed)} from {self.behaviors.show_details()} ")
        return bool(self.behaviors.borrowed)
    
    @enforce_types   
    def is_wishlist(self) -> bool :
        CustomLogger.log_simple_string(f"Testing is_wishlist on {self.name} and gets  {bool(self.behaviors.wish_list_sync)} from {self.behaviors.show_details()} ")
        return bool(self.behaviors.wish_list_sync)
    

    @enforce_types
    def is_fully_loaded(self) -> bool :
        return (len(self.taggings) if self.taggings else 0) == self.totalTaggings

    @enforce_types
    def add_tagging(self, tagging : LibbyTagging) -> None :
        if not self.taggings :
            self.taggings = [] 
        self.taggings.insert(0 , tagging)   # Insert it at the top
        self.totalTaggings += 1
      

    @enforce_types
    def replace_taggings(self, taggings : List[LibbyTagging], totalTaggings : int) -> None :
        # Mutates the existing list's contents in place (rather than rebinding
        # self.taggings to a new list object), so anything holding a reference to
        # this list - e.g. LibbyTaggedBooksModel._rows - picks up the change too.
        if not self.taggings :
            self.taggings = [] 
        self.taggings[:] = taggings
        self.totalTaggings = totalTaggings

@enforce_types
@dataclass
class LibbyTagging :
    titleId     : int       # Most other api's return a str called id
    websiteId	: int       # Returned as int most others places it is str
    cardId	    : Optional[str]
    createTime	: int       # epoch milliseconds, as returned by the API, but loans etc are returned as datestrings
    titleFormat	: str       # book/audiobook/magazine - differs from what most other api's return
    sortTitle	: str       # Most other places return unsorted title
    sortAuthor	: str       # Eg Christie, Agatha - Most other places return unsorted names , eg Agatha Christie
    # Not returned by the tags api. Filled in from library_media_availability_bulk (see TagsWorker.update_wait_days).
    # None = unknown, 0 = available now, NEVER_AVAILABLE (models.py) = not owned/never available, else estimated days
    waitDays    : Optional[int] = None
    # Not returned by the tags api. Filled in from the OverDrive media details (see TagsWorker.update_series).
    # None = not fetched yet, "" = fetched but the book is not in a series, else eg "Jack Reacher 1"
    series      : Optional[str] = None
    # properties
    # bisacCodes
    # audiences
    # "titleSubjects":[
    #     {
    #         "id":"1165",
    #         "name":"Culture & Literature"
    #     }
    # ],



    @enforce_types
    def show_details(self) -> str :
        return f"Tagged {self.titleFormat} :  {self.sortTitle} by {self.sortAuthor}  id = {self.titleId}"

    @enforce_types
    def validate(self)  :

        assert isinstance(self.titleId  , int) , f"titleId {self.titleId} should be an int got {type(self.titleId)}"
        assert isinstance(self.websiteId, int) , f"websiteId {self.websiteId} should be an int got {type(self.websiteId)}"
        assert isinstance(self.cardId   , str) , f"cardId {self.cardId} should be a string got {type(self.cardId)}"

        try :
            card_as_int = int(self.cardId)

            assert isinstance(card_as_int   , str) , f"card_as_int {card_as_int} should be an int got {type(card_as_int)}"
            assert card_as_int != 0                , f"card_as_int should not be zero {card_as_int} vs {self.cardId}"
        except Exception :
            assert False , f"cardId {self.cardId} should be a string but contain an integer value {type(self.cardId)}"


    @enforce_types
    def display_author(self) -> str :
        # sortAuthor is "Christie, Agatha", but everywhere else (eg firstCreatorName) it is "Agatha Christie"
        last, separator, first = self.sortAuthor.partition(",")
        return f"{first.strip()} {last.strip()}".strip() if separator else self.sortAuthor.strip()

    @enforce_types
    def to_search_media(self) -> Dict[str, Any] :
        # The minimum of a media dict that is needed to search for the book by title and author
        # (the sortTitle is the title without any leading article).
        return { "title" : self.sortTitle, "firstCreatorName" : self.display_author() }

    @enforce_types
    def is_audiobook(self) -> bool :
        return self.titleFormat == "audiobook"

    @enforce_types
    def is_downloadable(self) -> bool : 
        return self.titleFormat == "book"

    # def set_title_format(self, is_audiobook : bool) -> None :
    #     self.titleFormat = "audiobook" if is_audiobook else "book"
        

@enforce_types
@dataclass
class LibbyTagsRoot:
    tags: List[LibbyTag]
    totalTags: int
    totalTaggings: int
    cachedAt: Optional[int]

    @enforce_types
    def validate(self)  :
        if self.tags :
            for tag in self.tags :
                tag.validate()

class LibbyTagsClass :

    initialised : ClassVar[bool] = False
    libby_tags_root : ClassVar[LibbyTagsRoot] 

    @classmethod
    @enforce_types
    def validate(cls)  :
        if cls.initialised :
            assert cls.libby_tags_root , "If initialised  cls.libby_tags_root should not be None"
            cls.libby_tags_root.validate()

            
    @classmethod
    @enforce_types
    def parse_json(cls , json_str : str) -> LibbyTagsRoot :
        data = json.loads(json_str)
        return cls.set_root_from_dict(data)
      
    @classmethod
    @enforce_types
    def set_root_from_dict(cls, data : dict) -> LibbyTagsRoot :
        cls.libby_tags_root = from_dict(LibbyTagsRoot , data)
        # cls.initialised = True
        return cls.libby_tags_root

    @classmethod       
    @enforce_types
    def get_libby_tags_root(cls) -> Optional[LibbyTagsRoot] :
        if not cls.initialised :
            return None
        return cls.libby_tags_root

    @classmethod       
    @enforce_types
    def get_libby_tags(cls, include_autonomous_tags  : bool) -> Optional[List[LibbyTag]] :
        root = cls.get_libby_tags_root()
        if root :
            tags = root.tags
            if not include_autonomous_tags :
                tags = [ t for t in tags if not t.is_autonomous_tag() ]
            CustomLogger.log_simple_string(f"returning from get_libby_tags({include_autonomous_tags}) with {len(tags)} tags")
            return tags
        else :
            CustomLogger.log_simple_string("Calling get_libby_tags did not find root")
            return None

    # Lookup of titleId -> [(tag uuid, tag name)], so showing the tags of a book in a table doesn't have to scan every tag
    # for every cell. It is rebuilt whenever the signature of the tags changes, which is cheap to calculate.
    _title_index : ClassVar[Dict[int, List[Tuple[str, str]]]] = {}
    _title_index_signature : ClassVar[Optional[Tuple]] = None

    @classmethod
    def _get_title_index(cls) -> Dict[int, List[Tuple[str, str]]] :
        root = cls.get_libby_tags_root()
        if not root :
            return {}
        signature = tuple((t.uuid, t.name, id(t.taggings), len(t.taggings) if t.taggings else 0) for t in root.tags)
        if signature != cls._title_index_signature :
            index : Dict[int, List[Tuple[str, str]]] = {}
            for tag in root.tags :
                for tagging in (tag.taggings or []) :
                    index.setdefault(tagging.titleId, []).append((tag.uuid, tag.name))
            cls._title_index = index
            cls._title_index_signature = signature
        return cls._title_index

    @classmethod
    def get_tag_names_for_title(cls, title_id : int | str,exclude_tag_uuid : Optional[str] = None) -> List[str] :
        """
        Names of the tags (sorted) that the book is tagged with, optionally leaving out one tag (eg the one being displayed).
        Uses the tags already loaded, so makes no api calls. Returns an empty list if the tags are not loaded yet.
        """
        try :
            title_id = int(title_id)
        except (TypeError, ValueError) :
            return []
        names = [name for uuid, name in cls._get_title_index().get(title_id, []) if uuid != exclude_tag_uuid]
        return sorted(names, key=str.casefold)

    lastTiming : Optional[datetime] = None

    @classmethod
    @enforce_types
    def save_timing_info(cls, message : str, *args) -> None :  
        now = datetime.now() 
        if not cls.lastTiming :
            cls.lastTiming = now

        difference = now  - cls.lastTiming
        seconds = difference.total_seconds()

        filename = PLUGIN_DIR.joinpath(f"{PLUGIN_NAME}._timing.txt")
        with open(filename , 'a') as file:
            if message == "\r\n" :
                file.write(message)
                line = ""
            else :
                line = f"{now} : + {seconds:>9.4f} : " + (message % args)
                file.write(line + '\n')
        CustomLogger.logger.info(message % args)
        cls.lastTiming = now

        try :
            from ..tools.debug_panel import DebugPanel
            DebugPanel.add(line)
        except ImportError :  # no Qt available, e.g. when running the unit tests
            pass

 