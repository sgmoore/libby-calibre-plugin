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

from dataclasses import asdict
import json
import math
import os
from threading import Lock
from timeit import default_timer as timer
import time
from typing import Any, Callable, ClassVar, Dict, List, Optional, Tuple

from . import PLUGIN_NAME, PLUGIN_DIR
from calibre import browser
from qt.core import QObject, pyqtSignal

from .config import PREFS, PreferenceKeys, developer_mode
from .libby import LibbyClient, LibbyFormats
from .overdrive import OverDriveClient, LibraryMediaSearchParams
from .utils import SimpleCache
from .tools.CustomLogger import CustomLogger, Redactor
from .tools.debug_panel import DebugPanel

from .data.from_dict import from_dict
from .data.tags_classes import LibbyTag, LibbyTagging, LibbyTagsClass

class OverDriveMediaSearchWorker(QObject):
    """
    Search media
    """

    finished = pyqtSignal(list)
    errored = pyqtSignal(Exception)

    def setup(
        self,
        overdrive_client: OverDriveClient,
        query: str,
        library_keys: List[str],
        formats: List[LibbyFormats],
        max_items: int = 20,
    ):
        self.client = overdrive_client
        self.query = query
        self.library_keys = library_keys
        self.formats = formats
        self.max_items = max_items

    def run(self):
        total_start = timer()
        try:
            results = self.client.media_search(
                self.library_keys,
                self.query,
                maxItems=self.max_items,
                format=self.formats,
            )
            CustomLogger.logger.info("OverDrive Media Search took %f seconds", timer() - total_start)
            self.finished.emit(results)
        except Exception as err:
            CustomLogger.logger.info(
                "OverDrive Media Search failed after %f seconds",
                timer() - total_start,
            )
            self.errored.emit(err)


class OverDriveLibraryMediaSearchWorker(QObject):
    """
    Search library media
    """

    finished = pyqtSignal(str, dict)
    errored = pyqtSignal(str, Exception)

    def setup(
        self,
        overdrive_client: OverDriveClient,
        library_key: str,
        query: LibraryMediaSearchParams,
    ):
        self.client = overdrive_client
        self.library_key = library_key
        self.query = query

    def run(self):
        total_start = timer()
        try:
            results = self.client.library_medias(self.library_key, self.query)
            CustomLogger.logger.info(
                "OverDrive Library Media Search (%s) took %f seconds",
                self.library_key,
                timer() - total_start,
            )            
            self.finished.emit(self.library_key, results)
        except Exception as err:
            CustomLogger.logger.info(
                "OverDrive Library Media Search (%s) failed after %f seconds",
                self.library_key,
                timer() - total_start,
            )
            self.errored.emit(self.library_key, err)


class OverDriveMediaWorker(QObject):
    """
    Fetches a media detail (for preview)
    """

    finished = pyqtSignal(dict)
    errored = pyqtSignal(Exception)
    cover_data_key = "_cover_data"

    def setup(
        self, overdrive_client: OverDriveClient, title_id: str, media_cache: SimpleCache
    ):
        self.client = overdrive_client
        self.title_id = title_id
        self.media_cache = media_cache

    def run(self):
        total_start = timer()
        try:
            media = self.media_cache.get(self.title_id) or self.client.media(
                self.title_id
            )
            if not media.get(self.cover_data_key):
                try:
                    cover_url = OverDriveClient.get_best_cover_url(
                        media, rank=0 if PREFS[PreferenceKeys.USE_BEST_COVER] else -1
                    )
                    if cover_url:
                        CustomLogger.logger.debug("Downloading cover: %s", cover_url)
                        br = browser()
                        cover_res = br.open_novisit(
                            cover_url, timeout=self.client.timeout
                        )
                        media[self.cover_data_key] = cover_res.read()
                except Exception as cover_err:
                    CustomLogger.logger.warning("Error loading cover: %s", cover_err)
            self.media_cache.put(self.title_id, media)
            CustomLogger.logger.info("OverDrive Media Fetch took %f seconds", timer() - total_start)
            self.finished.emit(media)
        except Exception as err:
            CustomLogger.logger.info(
                "OverDrive Media Fetch failed after %f seconds", timer() - total_start
            )
            self.errored.emit(err)


class OverDriveLibraryMediaWorker(QObject):
    """
    Fetches a library's media detail (for Magazines tab)
    """

    finished = pyqtSignal(dict)
    errored = pyqtSignal(Exception)

    def setup(self, overdrive_client: OverDriveClient, card: Dict, title_id: str):
        self.client = overdrive_client
        self.card = card
        self.title_id = title_id

    def run(self):
        total_start = timer()
        try:
            media = self.client.library_media(self.card["advantageKey"], self.title_id)
            CustomLogger.logger.info(
                "Total OverDrive Library Media Fetch took %f seconds",
                timer() - total_start,
            )
            self.finished.emit(media)
        except Exception as err:
            CustomLogger.logger.info(
                "OverDrive Library Media Fetch failed after %f seconds",
                timer() - total_start,
            )
            self.errored.emit(err)


class LibbyAuthFormWorker(QObject):
    """
    Fetches the auth form details for a library
    """

    finished = pyqtSignal(dict)
    errored = pyqtSignal(Exception)

    def setup(self, libby_client: LibbyClient, card: Dict):
        self.client = libby_client
        self.card = card

    def run(self):
        total_start = timer()
        try:
            ils_name = self.card["ilsName"]
            res = self.client.auth_form(self.card["library"]["websiteId"])
            form: Dict = next(
                iter(
                    [
                        f
                        for f in res.get("forms", [])
                        if f["ilsName"] == ils_name and f["type"] == "Local"
                    ]
                ),
                {},
            )
            CustomLogger.logger.info(
                "Total Libby Auth Form Fetch took %f seconds", timer() - total_start
            )
            self.finished.emit(form)
        except Exception as err:
            CustomLogger.logger.info(
                "Libby Auth Form Fetch failed after %f seconds", timer() - total_start
            )
            self.errored.emit(err)


class LibbyVerifyCardWorker(QObject):
    """
    Verifies a card
    """

    finished = pyqtSignal(dict)
    errored = pyqtSignal(Exception)

    def setup(
        self, libby_client: LibbyClient, card: Dict, username: str, password: str
    ):
        self.client = libby_client
        self.card = card
        self.username = username
        self.password = password

    def run(self):
        total_start = timer()
        try:
            ils_name = self.card["ilsName"]
            res = self.client.verify_card(
                self.card["library"]["websiteId"],
                ils_name,
                self.username,
                self.password,
            )
            updated_card: Dict = next(
                iter(
                    [
                        card
                        for card in res.get("cards", [])
                        if card["cardId"] == self.card["cardId"]
                    ]
                ),
                {},
            )
            CustomLogger.logger.info(
                "Total Libby Verify Card took %f seconds", timer() - total_start
            )
            self.finished.emit(updated_card)
        except Exception as err:
            CustomLogger.logger.info(
                "Libby Verify Card failed after %f seconds", timer() - total_start
            )
            self.errored.emit(err)


class LibbyRenameCardWorker(QObject):
    """
    Renames a card
    """

    finished = pyqtSignal(dict)
    errored = pyqtSignal(Exception)

    def setup(self, libby_client: LibbyClient, card: Dict, new_name: str):
        self.client = libby_client
        self.card = card
        self.new_name = new_name

    def run(self):
        total_start = timer()
        try:
            res = self.client.update_card_name(self.card["cardId"], self.new_name)
            self.card["cardName"] = res.get("message") or ""
            CustomLogger.logger.info(
                "Total Libby Rename Card took %f seconds", timer() - total_start
            )
            self.finished.emit(self.card)
        except Exception as err:

            CustomLogger.logger.info(
                "Libby Rename Card failed after %f seconds", timer() - total_start
            )
            self.errored.emit(err)


class LibbyFulfillLoanWorker(QObject):
    """
    Fetches loan fulfilment detail for a Kindle loan
    """

    finished = pyqtSignal(dict)
    errored = pyqtSignal(Exception)

    def setup(self, libby_client: LibbyClient, loan: Dict, format_id: str):
        self.client = libby_client
        self.loan = loan
        self.format_id = format_id

    def run(self):
        total_start = timer()
        try:
            fulfilment_details = self.client.fulfill_loan_file(
                self.loan["id"], self.loan["cardId"], self.format_id
            )
          
            CustomLogger.logger.info(
                "Total Libby Fulfilment Details Fetch took %f seconds",
                timer() - total_start,
            )
            self.finished.emit(fulfilment_details)
        except Exception as err:
         
            CustomLogger.logger.info(
                "Libby Fulfilment Details Fetch failed after %f seconds",
                timer() - total_start,
            )
            self.errored.emit(err)


def extract_cached_items(
    object_ids: List[str], cache: SimpleCache
) -> Tuple[List[str], List[Dict]]:
    """
    Helper method to extract uncached IDs and cached objects
    for a list of object IDs.

    :param object_ids:
    :param cache:
    :return:
    """
    uncached_object_ids: List[str] = []
    cached_objects: List[Dict] = []
    for object_id in object_ids:
        cached_obj = cache.get(object_id)
        if cached_obj:
            cached_objects.append(cached_obj)
        else:
            uncached_object_ids.append(object_id)

    return uncached_object_ids, cached_objects


class MagazinesWorker(QObject):
    """
    Fetches the latest issue of each subscribed magazine. This is separate from SyncDataWorker so that the
    OverDrive calls are only made once the Magazines tab is shown.
    """

    finished = pyqtSignal(list)
    errored = pyqtSignal(Exception)

    def setup(self, od_client: OverDriveClient, media_cache: SimpleCache, subscriptions: List[Dict]):
        self.od_client = od_client
        self.media_cache = media_cache
        self.subscriptions = subscriptions

    def run(self):
        try:
            self.finished.emit(self.fetch())
        except Exception as err:
            CustomLogger.logger.exception(err)
            self.errored.emit(err)

    def fetch(self) -> List[Dict]:
        subscriptions = self.subscriptions
        subbed_magazines: List[Dict] = []
        if not subscriptions:
            return subbed_magazines

        CustomLogger.logger.info("Checking %d magazines", len(subscriptions))
        # Fetch magazine details from OD
        start = timer()
        all_parent_magazine_ids = [s["parent_magazine_id"] for s in subscriptions]
        total_pages = math.ceil(len(all_parent_magazine_ids) / OverDriveClient.MAX_PER_PAGE)
        for page in range(1, 1 + total_pages):
            # don't cache parent magazine IDs, only the latest issues
            # to make sure that we'll always have the correct latest issue
            parent_magazine_ids = all_parent_magazine_ids[
                (page - 1) * OverDriveClient.MAX_PER_PAGE : page * OverDriveClient.MAX_PER_PAGE
            ]
            parent_magazines = self.od_client.media_bulk(title_ids=parent_magazine_ids)
            # we re-query with the new title IDs because querying with the parent magazine ID
            # returns an old estimatedReleaseDate, so if we want to sort by estimatedReleaseDate
            # we need to re-query
            latest_magazine_ids = [
                # sometimes t["id"] is not the latest issue (due to misconfig?)
                # so use t["recentIssues"] instead
                t["recentIssues"][0]["id"] if t.get("recentIssues") else t["id"]
                for t in parent_magazines
            ]
            uncached_latest_magazine_ids, titles = extract_cached_items(latest_magazine_ids, self.media_cache)
            CustomLogger.logger.debug("Reusing %d cached media", len(titles))
            CustomLogger.logger.debug("Fetching %d new media", len(uncached_latest_magazine_ids))
            if uncached_latest_magazine_ids:
                found = self.od_client.media_bulk(title_ids=uncached_latest_magazine_ids)
                for m in found:
                    self.media_cache.put(m["id"], m)
                titles.extend(found)
            for t in titles:
                t["cardId"] = next(
                    iter(
                        [
                            s["card_id"]
                            for s in subscriptions
                            if s["parent_magazine_id"] == t["parentMagazineTitleId"]
                        ]
                    ),
                    None,
                )
            subbed_magazines.extend(titles)
        CustomLogger.logger.info("OverDrive Magazines requests took %f seconds", timer() - start)
        return subbed_magazines


class SyncDataWorker(QObject):
    """
    Main sync worker
    """

    finished = pyqtSignal(dict)
    errored = pyqtSignal(Exception)

    def __int__(self):
        super().__init__()

    def setup(self, libraries_cache: SimpleCache, media_cache: SimpleCache , refresh: bool):
        self.libraries_cache = libraries_cache
        self.media_cache = media_cache
        self.refresh = refresh

    def run(self):
        libby_token: str = PREFS[PreferenceKeys.LIBBY_TOKEN]
        if not libby_token:
            self.finished.emit({})
            return

        total_start = timer()
        try:
            # Fetch libby sync state
            start = timer()
            libby_client = LibbyClient(
                identity_token=libby_token,
                max_retries=PREFS[PreferenceKeys.NETWORK_RETRY],
                timeout=PREFS[PreferenceKeys.NETWORK_TIMEOUT],
            )

            cached_synced_state = None
            synced_state_cache = None
            if developer_mode() and not self.refresh :
                # Use cache To avoid syncing too often when in developer_mode
                synced_state_cache = SimpleCache(persist_to_path=PLUGIN_DIR.joinpath(f"{PLUGIN_NAME}.synced_state.json"), cache_age_days=1 )
            
                if synced_state_cache :
                    cached_synced_state = synced_state_cache.get('synced_state_cache') 

            if cached_synced_state :
                synced_state = cached_synced_state
                CustomLogger.logger.info("Using cached Libby Sync state took %f seconds", timer() - start)
            else :
                synced_state = libby_client.sync()
                CustomLogger.logger.info("Libby Sync request took %f seconds", timer() - start)


            # Fetch libraries details from OD and patch it onto synced state
            start = timer()
            cards = synced_state.get("cards", [])
            if cards :
                for card in cards :
                    card_id  = card.get("cardId")
                    if card_id and not card_id in Redactor.card_ids :
                        Redactor.card_ids.append(card_id)

            all_website_ids = [str(c["library"]["websiteId"]) for c in cards]
            uncached_website_ids, libraries = extract_cached_items(
                all_website_ids, self.libraries_cache
            )
            CustomLogger.logger.info("Reusing %d cached libraries", len(libraries))
            CustomLogger.logger.info("Fetching %d new libraries", len(uncached_website_ids))
            od_client = OverDriveClient(
                max_retries=PREFS[PreferenceKeys.NETWORK_RETRY],
                timeout=PREFS[PreferenceKeys.NETWORK_TIMEOUT],
            )
            if len(uncached_website_ids) > 0 :
                max_per_page = 24
                total_pages = math.ceil(len(uncached_website_ids) / max_per_page)
                for page in range(1, 1 + total_pages):
                    website_ids = uncached_website_ids[
                        (page - 1) * max_per_page : page * max_per_page
                    ]
                    results = od_client.libraries(
                        website_ids=website_ids, per_page=max_per_page
                    )
                    found = results.get("items", [])
                    for library in found:
                        self.libraries_cache.put(str(library["websiteId"]), library)
                    libraries.extend(found)
                    
                CustomLogger.logger.info("OverDrive Libraries requests took %f seconds", timer() - start)
            synced_state["__libraries"] = libraries

            # The magazines are fetched separately, on demand, when the Magazines tab is shown (see MagazinesWorker)

            enable_libby_tags = PREFS[PreferenceKeys.ENABLE_LIBBY_TAGS]  
            if enable_libby_tags :
                TagsWorker.sync_tags(libby_client, synced_state.get("loans", []), cards)

            CustomLogger.logger.info("Total Sync Time took %f seconds", timer() - total_start)

            # If we are in developer mode and cached_synced_state is not used, the 
            # save the synced_state_cache back to the cache
            if developer_mode() and synced_state_cache :  # and not cached_synced_state :
                synced_state_cache.put('synced_state_cache', synced_state)
                synced_state_cache.save()
            self.finished.emit(synced_state)

        except Exception as err:
            CustomLogger.logger.error("Sync failed after %f seconds %s", timer() - total_start, str(err))

            self.errored.emit(err)

class WaitDaysWorker(QObject):
    """
    Background worker that fills in the wait days of tagged books (see TagsWorker.update_wait_days)
    """

    finished = pyqtSignal()
    series_updated = pyqtSignal()       # the series of the displayed tag are known, the rest are still being fetched

    def setup(self, od_client: OverDriveClient, library_key_for, tags: List[LibbyTag], media_cache: Optional[SimpleCache] = None,
              priority_tag: Optional[LibbyTag] = None):
        self.od_client = od_client
        self.library_key_for = library_key_for
        self.tags = tags
        self.media_cache = media_cache
        self.priority_tag = priority_tag

    def run(self):
        try:
            TagsWorker.update_wait_days(self.od_client, self.library_key_for, self.tags)
        except Exception as err:
            CustomLogger.logger.exception(err)
        try:
            TagsWorker.update_series(self.od_client, self.media_cache, self.tags, self.priority_tag, self.series_updated.emit)
        except Exception as err:
            CustomLogger.logger.exception(err)
        finally:
            self.finished.emit()


class TagsWorker :
    """
    Get tags 

    Note, this is not a standard worker, but is called by SyncDataWorker

    """

    cache : SimpleCache

    # How many on-loan books have been found missing from each tag (by tag uuid) since the plugin started, see add_missing_loans
    missing_loan_counts : ClassVar[Dict[str, int]] = {}

    series_cache : ClassVar[Optional[Dict[str, str]]] = None    # title id -> series, kept on disk as a book's series rarely changes
    series_cache_lock : ClassVar[Lock] = Lock()

    @classmethod
    def _series_cache_path(cls) -> Any :
        return PLUGIN_DIR.joinpath(f"{PLUGIN_NAME}.series.json")

    @classmethod
    def _get_series_cache(cls) -> Dict[str, str] :
        with cls.series_cache_lock :
            if cls.series_cache is None :
                cls.series_cache = {}
                try :
                    path = cls._series_cache_path()
                    if path.exists() :
                        with open(path, "r", encoding="utf-8") as file :
                            loaded = json.load(file)
                        if isinstance(loaded, dict) :
                            cls.series_cache = {str(k): v for k, v in loaded.items() if isinstance(v, str)}
                except Exception as err :
                    CustomLogger.logger.warning("Unable to read the series cache : %s", err)
            return cls.series_cache

    @classmethod
    def _save_series_cache(cls) -> None :
        with cls.series_cache_lock :
            if cls.series_cache is None :
                return
            try :
                path = cls._series_cache_path()
                temp = path.with_name(path.name + ".tmp")
                with open(temp, "w", encoding="utf-8") as file :
                    json.dump(cls.series_cache, file)
                os.replace(temp, path)
            except Exception as err :
                CustomLogger.logger.warning("Unable to save the series cache : %s", err)

    @classmethod
    def clear_series_cache(cls) -> None :
        with cls.series_cache_lock :
            cls.series_cache = {}
        try :
            cls._series_cache_path().unlink()
        except FileNotFoundError :
            pass
        except Exception as err :
            CustomLogger.logger.warning("Unable to delete the series cache : %s", err)

    @classmethod
    def update_series(cls, od_client : OverDriveClient, media_cache : Optional[SimpleCache], tags : List[LibbyTag],
                      priority_tag : Optional[LibbyTag] = None, progress : Optional[Callable[[], None]] = None) -> None :
        """
        Fills in LibbyTagging.series for every tagged book in the given tags that doesn't have it yet.
        The tags api doesn't return the series, so it comes from (in order) the series cache on disk, the media
        cache, or the OverDrive media details, which are fetched in bulk.

        The books of priority_tag (the tag being displayed) are done first, then progress() is called so that the
        GUI can show them while the other tags are still being fetched.

        Timings are reported on the Debug tab, so that it can be decided if this is worth the cost.
        """
        from .models import get_series      # imported here as models.py imports from the data classes

        start = timer()
        priority_uuid = priority_tag.uuid if priority_tag else None
        priority_ids : Dict[str, None] = {}     # dicts, rather than sets, to keep the order
        other_ids : Dict[str, None] = {}
        by_title : Dict[str, List[LibbyTagging]] = {}
        for tag in tags :
            if not tag or not tag.taggings :
                continue
            for tagging in list(tag.taggings) :     # a copy, as the GUI thread may replace the taggings while we run
                if tagging.series is None :
                    title_id = str(tagging.titleId)
                    by_title.setdefault(title_id, []).append(tagging)
                    (priority_ids if tag.uuid == priority_uuid else other_ids)[title_id] = None
        for title_id in priority_ids :
            other_ids.pop(title_id, None)

        if not by_title :
            return

        disk_cache = cls._get_series_cache()
        max_per_call = OverDriveClient.MAX_PER_PAGE

        def set_series(title_id : str, series : str) -> None :
            for tagging in by_title.get(title_id, []) :
                tagging.series = series

        def process(title_ids : List[str], description : str) -> None :
            group_start = timer()
            disk_hits = 0
            media_hits = 0
            to_fetch : List[str] = []
            for title_id in title_ids :
                if title_id in disk_cache :
                    disk_hits += 1
                    set_series(title_id, disk_cache[title_id])
                    continue
                media = media_cache.get(title_id) if media_cache is not None else None
                if media :
                    media_hits += 1
                    series = get_series(media, truncate=False)
                    disk_cache[title_id] = series
                    set_series(title_id, series)
                else :
                    to_fetch.append(title_id)

            calls = 0
            failed = 0
            fetch_start = timer()
            for i in range(0, len(to_fetch), max_per_call) :
                chunk = to_fetch[i : i + max_per_call]
                try :
                    calls += 1
                    result = od_client.media_bulk(chunk)
                except Exception as err :
                    failed += len(chunk)
                    CustomLogger.logger.exception(err)
                    continue
                for media in result or [] :
                    if isinstance(media, dict) and media.get("id") is not None :
                        title_id = str(media["id"])
                        series = get_series(media, truncate=False)
                        disk_cache[title_id] = series
                        set_series(title_id, series)
            fetch_time = timer() - fetch_start

            if to_fetch :
                cls._save_series_cache()    # so that an interrupted run keeps what it has done
            LibbyTagsClass.save_timing_info(
                "update_series %s took %f seconds : %d titles, %d from series cache, %d from media cache, %d fetched in %d media_bulk calls (%f seconds), %d failed",
                description, timer() - group_start, len(title_ids), disk_hits, media_hits, len(to_fetch) - failed, calls, fetch_time, failed)

        if priority_ids :
            process(list(priority_ids), "for the displayed tag")
            if progress :
                progress()
        if other_ids :
            process(list(other_ids), "for the other tags")
        LibbyTagsClass.save_timing_info("update_series total %f seconds", timer() - start)

    @classmethod
    def update_wait_days(cls, od_client : OverDriveClient, library_key_for, tags : List[LibbyTag]) -> None :
        """
        Fills in LibbyTagging.waitDays for every tagged book in the given tags, using the availability
        of each title at the library it is tagged against. Tags are skipped if they are the 'Borrowed' tag,
        where the wait days are of no interest.

        This takes several seconds, so it is run in a background thread (see WaitDaysWorker) when the Tags tab is
        shown or a tag is refreshed, rather than as part of the sync.
        """
        # imported here as models.py imports from the data classes and we don't want a circular import
        from .models import get_waitdays_integer

        start = timer()
        by_library : Dict[str, Dict[str, List[LibbyTagging]]] = {}
        for tag in tags :
            if not tag or not tag.taggings or tag.is_borrowed_tag() :
                continue
            for tagging in list(tag.taggings) :     # a copy, as the GUI thread may replace the taggings while we run
                try :
                    library_key = library_key_for(tagging)
                except Exception :  # e.g. a card that is no longer on the account
                    library_key = ""
                if library_key :
                    by_library.setdefault(library_key, {}).setdefault(str(tagging.titleId), []).append(tagging)

        total_titles = sum(len(titles) for titles in by_library.values())
        calls = 0
        updated = 0
        max_per_call = OverDriveClient.MAX_PER_PAGE
        for library_key, titles in by_library.items() :
            title_ids = list(titles.keys())
            for i in range(0, len(title_ids), max_per_call) :
                chunk = title_ids[i : i + max_per_call]
                try :
                    calls += 1
                    result = od_client.library_media_availability_bulk(library_key, chunk)
                except Exception as err :
                    CustomLogger.logger.exception(err)
                    LibbyTagsClass.save_timing_info("library_media_availability_bulk failed for %s : %s", library_key, str(err))
                    continue

                # The shape of the response isn't documented, so cope with either a plain list or a dict wrapping one
                items : Any = result
                if isinstance(result, dict) :
                    items = next((v for v in result.values() if isinstance(v, list)), [])
                if calls == 1 :
                    CustomLogger.log_and_format(result, "library_media_availability_bulk first response")

                for item in items :
                    if not isinstance(item, dict) :
                        continue
                    title_id = str(item.get("id") or item.get("titleId") or "")
                    for tagging in titles.get(title_id, []) :
                        tagging.waitDays = get_waitdays_integer(tagging.sortTitle, library_key, item)
                        updated += 1

        LibbyTagsClass.save_timing_info(
            "update_wait_days took %f seconds : %d calls, %d libraries, %d titles, %d taggings updated",
            timer() - start, calls, len(by_library), total_titles, updated)

    @classmethod
    def add_missing_loans(cls, tag : LibbyTag, loans : List[Dict], cards : List[Dict], libby_client : Optional[LibbyClient] = None) -> List[LibbyTagging] :
        """
        Libby's own apps add a book to the 'Borrowed' tag when they borrow it, but nothing does that for books borrowed
        by this plugin. So if any of the loans are missing from the tag, add them here (to Libby if there is a client,
        and to the tag we hold) and say so on the Debug tab.
        Does nothing if the tag is not the 'Borrowed' tag. Returns the taggings that were added.
        """
        added : List[LibbyTagging] = []
        if not tag or not loans or not tag.is_borrowed_tag() :
            return added

        tagged_ids = {t.titleId for t in (tag.taggings or [])}
        website_ids = {str(c.get("cardId")) : (c.get("library") or {}).get("websiteId") for c in cards}
        for loan in loans :
            try :
                title_id = int(loan["id"])
                if title_id in tagged_ids :
                    continue
                card_id = str(loan.get("cardId", ""))
                type_id = (loan.get("type") or {}).get("id", "")
                tagging = LibbyTagging(
                    titleId = title_id,
                    websiteId = int(website_ids.get(card_id) or loan.get("websiteId") or 0),
                    cardId = card_id,
                    createTime = int(time.time() * 1000),
                    titleFormat = "audiobook" if type_id == "audiobook" else "magazine" if type_id == "magazine" else "book",
                    sortTitle = loan.get("sortTitle", ""),
                    sortAuthor = loan.get("firstCreatorSortName", ""),
                )
                if libby_client :
                    try :
                        libby_client.add_title_tag_by_id(tag.uuid, tag.name, str(title_id), str(tagging.websiteId), card_id)
                    except Exception as err :
                        # Still show it locally, but say that Libby wasn't updated
                        CustomLogger.logger.exception(err)
                        DebugPanel.add(f"Could not add {tagging.sortTitle} ({title_id}) to the '{tag.name}' tag on Libby : {err}")
                tag.add_tagging(tagging)
                tagged_ids.add(title_id)
                added.append(tagging)
            except Exception as err :
                CustomLogger.logger.exception(err)

        if added :
            cls.missing_loan_counts[tag.uuid] = cls.missing_loan_counts.get(tag.uuid, 0) + len(added)
            message =(f"The '{tag.name}' tag was missing {len(added)} book(s) that are on loan, so they have been added"
                       + (" to Libby" if libby_client else "") + " : "
                       + ", ".join(f"{t.sortTitle} ({t.titleId})" for t in added))
            CustomLogger.logger.info(message)
            DebugPanel.add(message)
        return added

    @classmethod
    def sync_tags(cls, libby_client : LibbyClient, loans : Optional[List[Dict]] = None, cards : Optional[List[Dict]] = None) :

        start = timer()
        LibbyTagsClass.save_timing_info("\r\n")
        LibbyTagsClass.save_timing_info("TagsWorker.sync_tags")
        try:
            CustomLogger.logger.info("Attempting to get libby tags")
            cls.cache = SimpleCache(persist_to_path=PLUGIN_DIR.joinpath(f"{PLUGIN_NAME}.tags.json"), cache_age_days=9999)    
            LibbyTagsClass.save_timing_info("Loaded cache from file")
            raw_cached_tags = cls.cache.get('tags')
            if developer_mode() and raw_cached_tags :
                LibbyTagsClass.set_root_from_dict(raw_cached_tags)
                LibbyTagsClass.save_timing_info("LibbyTagsClass.set_root_from_dict from cache")
                LibbyTagsClass.initialised = True
                CustomLogger.log_simple_string("Using cache")

            else :
                raw_libby_tags = libby_client.raw_libby_tags()
                LibbyTagsClass.save_timing_info("libby_client.raw_libby_tags()")
                CustomLogger.logger.info("Libby tags returned")
                CustomLogger.log_and_format(raw_libby_tags)

                LibbyTagsClass.set_root_from_dict(raw_libby_tags)
                LibbyTagsClass.save_timing_info("LibbyTagsClass.set_root_from_dict from raw_libby_tags")
       
            # If we have just performed a new call to libby to get the new tags, then it will have returned all the tags,
            # but only some of the tagged books aka taggings. If we have a cache of the full tags and taggings, then we
            # should try to merge in the missing taggings.

            if raw_cached_tags and not developer_mode() :

                cached_tags_by_uuid = {t.get('uuid'): t for t in raw_cached_tags.get('tags', [])}
                libby_tags = LibbyTagsClass.libby_tags_root.tags
                for libby_tag in libby_tags :
                    if libby_tag.is_fully_loaded() :    # if we are already fully loaded, then we don't need the cache
                        continue

                    cached_tag = cached_tags_by_uuid.get(libby_tag.uuid)
                    raw_cached_taggings = cached_tag.get('taggings') if cached_tag else None
                    if raw_cached_taggings and libby_tag.taggings :
                        existing_title_ids = {t.titleId for t in libby_tag.taggings}
                        cached_taggings = (from_dict(LibbyTagging, raw_tagging) for raw_tagging in raw_cached_taggings)
                        new_taggings = [t for t in cached_taggings if t.titleId not in existing_title_ids]
                        if new_taggings :
                            libby_tag.taggings.extend(new_taggings)
                            CustomLogger.log_simple_string(f"After Merging from cache {libby_tag.show_details()} ")
                            LibbyTagsClass.save_timing_info("merged tags" + libby_tag.name)

            LibbyTagsClass.save_timing_info("Before log_and_format 2")
            
            CustomLogger.log_and_format(LibbyTagsClass.libby_tags_root.tags )
            LibbyTagsClass.save_timing_info("After log_and_format 2")
            LibbyTagsClass.validate()
            LibbyTagsClass.save_timing_info("After validate")
            
            for tag in LibbyTagsClass.libby_tags_root.tags :
                if tag and tag.taggings :
                    for taggedbook in tag.taggings :
                        if taggedbook and taggedbook.cardId :
                            if '*' in taggedbook.cardId :
                                CustomLogger.log_simple_string(f"{taggedbook.cardId} should not be redacted" )

            LibbyTagsClass.save_timing_info("Syncing tags took %f seconds" , timer() - start)

            for tag in LibbyTagsClass.libby_tags_root.tags :
                if tag :
                    CustomLogger.log_simple_string(f"Checking if tag is fully loaded for {tag.show_details()}")
                    if not tag.is_fully_loaded() :
                        TagsWorker.full_refresh_of_libby_tag(libby_client, tag, saveToCache=False)
                        CustomLogger.log_simple_string(f"After refresh : {tag.show_details()}")

            for tag in LibbyTagsClass.libby_tags_root.tags :
                cls.add_missing_loans(tag, loans or [], cards or [], libby_client)

        except Exception as err2:
            CustomLogger.log_simple_string("Could not get/parse tags")
            CustomLogger.logger.exception(err2)

            LibbyTagsClass.save_timing_info("Syncing tags errored %s", str(err2))
            LibbyTagsClass.save_timing_info("Syncing tags errored after %f seconds" , timer() - start)
            raise 

        LibbyTagsClass.initialised = True
        cls.update_cache()


    @classmethod
    def update_cache(cls) -> None :
        if cls.cache :
            cls.cache.put('tags' , asdict(LibbyTagsClass.libby_tags_root))
            cls.cache.save()
            CustomLogger.log_simple_string('Updated Tags cache')
        else :
            CustomLogger.log_simple_string('Tags cache has not been initialised')

    @classmethod
    def full_refresh_of_libby_tag(cls, libby_client : LibbyClient , libby_tag : LibbyTag , saveToCache : bool) -> None :
        if libby_tag :
            timer_start = timer()
            CustomLogger.log_simple_string(f'Refresh {libby_tag.name}')
            # Refresh tag and pull down all the tagged books. Note we don't use totalTaggings as that is the number of books that
            # we know have been tagged, but it is possible this is out-of-date, so we look for a higher number.
            dict = libby_client.tag(libby_tag.uuid, libby_tag.name, (0, libby_tag.totalTaggings + 1000))

            updated_tag : LibbyTag = from_dict(LibbyTag , dict['tag'])
            CustomLogger.log_and_format(updated_tag, "Updated tagged books")
            if not updated_tag.taggings :
                updated_tag.taggings = []
            
            libby_tag.replace_taggings(updated_tag.taggings, updated_tag.totalTaggings)
            
            timer_total = timer()
            LibbyTagsClass.save_timing_info("Refresh total took %f seconds for %d tagged books", timer_total - timer_start , len(updated_tag.taggings))

            LibbyTagsClass.validate()

            if saveToCache :
               cls.update_cache()
                
            