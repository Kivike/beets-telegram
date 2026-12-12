from pathlib import Path
import time

from beets.library import Library
from beets.plugins import BeetsPlugin
from beets.util.artresizer import ArtResizer
from beets.library.models import Album
import requests
from uuid import UUID

REQ_TIMEOUT_SEC = 30

# Wanted art size, image will be downscaled if it's larger
ART_MAX_SIZE = 300

# Telegram bot API URL
API_BASE_URL = "https://api.telegram.org/bot"

ENCODING = "utf-8"

ND_SCAN_TIMEOUT = 30
ND_SEARCH_TIMEOUT = 30

def is_valid_uuid(uuid_to_test, version=4) -> bool:
    """
    Check if uuid_to_test is a valid UUID.
    """
    try:
        uuid_obj = UUID(uuid_to_test, version=version)
    except ValueError:
        return False
    return str(uuid_obj) == uuid_to_test

class NavidromeClient:
    def __init__(self, log, internal_url: str, api_key: str) -> None:
        self._log = log
        self._internal_url = internal_url
        self._api_key = api_key

        self._query_args_base = [f"apiKey={self._api_key}", "v=1.16.1", "c=beets-import", "f=json"]

    def post(self, endpoint: str, query_args: list[str] = []) -> dict:
        query_args_str = "&".join(self._query_args_base + query_args)

        endpoint = endpoint.lstrip("/")
        url = f"{self._internal_url}/{endpoint}?{query_args_str}"

        self._log.debug("POST request to Navidrome: {}", url)
        resp = requests.post(url)
        self._log.debug("POST response ({}): {}", resp.status_code, resp.text)
        resp.raise_for_status()
        return resp.json()

    def start_scan(self, lib: Library, album: Album) -> None:
        album_path = album.path.decode(ENCODING)
        album_relative_path = Path(album_path).relative_to(lib.directory.decode(ENCODING))
        self._log.info("Triggering Navidrome scan for {}", album_relative_path)
        query_args = [
            f"target=1:{album_path}"
        ]
        # https://subsonic.org/pages/api.jsp#startScan
        resp_json = self.post("/rest/startScan.view", query_args)
        if resp_json["subsonic-response"]["scanStatus"]["scanning"] is not True:
            self._log.warning("Navidrome startScan failed: {}", resp_json)

    def get_scan_status(self) -> dict:
        resp_json = self.post("/rest/getScanStatus.view")
        return resp_json["subsonic-response"]["scanStatus"]

    def search_album(self, query_args: list[str]) -> dict:
        resp_json = self.post("/rest/search3.view", query_args)
        self._log.debug("Navidrome search3 response: {}", resp_json)
        return resp_json["subsonic-response"]["searchResult3"]

class TelegramNotify(BeetsPlugin):
    def __init__(self) -> None:
        super().__init__()
        self.register_listener("album_imported", self.album_imported)

        self._nd_client = NavidromeClient(
            self._log,
            self.config["navidrome_internal_url"].get(),
            self.config["navidrome_api_key"].get()
        )

    def album_imported(self, lib: Library, album: Album):
        try:
            self._log.info("Album path: {}", album.path.decode(ENCODING))
            # if self._is_already_existing(lib, album):
            #     self._log.info("Album already in library - skipping Telegram notification")
            #     return

            if not album.artpath:
                self._log.info("Missing album art - skipping Telegram notification")
                return
            self._log.info("Original artpath: {}", album.artpath.decode(ENCODING))
            artpath = self._get_resized_art(album.artpath)

            self._nd_scan(lib, album)

            try:
                nd_link = self._get_nd_link(album)
            except Exception as e:
                self._log.warning("Failed to get Navidrome link for {} - {}: {}", album.albumartist, album.album, str(e) or repr(e))
                nd_link = None

            msg = self._format_caption(album, nd_link)

            self._log.info("ND LINK: {}", nd_link)
            self._send_photo_message(artpath, msg)
            self._log.info(
                "Sent Telegram message for {}: {}", album.albumartist, album.album
            )
        except Exception as e:
            self._log.exception("Telegram Notify error: {}: {}", str(e) or repr(e))

    def _nd_scan(self, lib: Library, album: Album) -> None:
        self._nd_client.start_scan(lib, album)

        start_time = time.monotonic()

        while time.monotonic() - start_time < ND_SCAN_TIMEOUT:
            time.sleep(1)
            scan_status = self._nd_client.get_scan_status()
            if scan_status["scanning"] is True:
                self._log.info("Navidrome scan still in progress...")
                continue

            elapsed = scan_status["elapsedTime"]
            self._log.info("Navidrome scan completed after {:.2f} seconds", elapsed / 1000000000)
            return

        raise TimeoutError("Navidrome scan did not complete")

    def _get_nd_link(self, album: Album) -> str:
        query_args = [
            "artistCount=0"
        ]

        if musicbrainz_id := self._get_musicbrainz_id(album):
            self._log.info("Querying by MusicBrainz ID: {}", musicbrainz_id)
            query_args.append(f"query={musicbrainz_id}")
        else:
            self._log.info("Album {} - {} has no valid MusicBrainz ID, querying by artist and album name instead", album.albumartist, album.album)
            query_args.append(f"query={album.albumartist} {album.album}")

        nd_albums = []
        start_time = time.monotonic()

        while time.monotonic() - start_time < ND_SEARCH_TIMEOUT:
            search_result = self._nd_client.search_album(query_args)

            nd_albums = search_result.get("album", [])
            if nd_albums:
                break
            time.sleep(1)

        if not nd_albums:
            raise ValueError(f"Album {album.albumartist} - {album.album} not found in Navidrome search results (waited {ND_SEARCH_TIMEOUT}s)")

        nd_album_id = nd_albums[0]["id"]
        nd_url_ext = self.config["navidrome_external_url"].get()
        nd_album_link = f"{nd_url_ext}/app/#/album/{nd_album_id}/show"
        return nd_album_link

    def _get_musicbrainz_id(self, album: Album) -> str | None:
        try:
            mb_id = album.mb_albumid
        except AttributeError:
            mb_id = None

        if mb_id and is_valid_uuid(mb_id):
            return mb_id
        return None

    # def _is_already_existing(self, lib: Library, album: Album) -> bool:
    #     """Returns True if album was already in the library before it was re-imported"""
    #     existing_query = (
    #         (Album.albumartist == album.albumartist)
    #         & (Album.album == album.album)
    #     )
    #     existing = lib.albums(existing_query)
    #     return any(existing)

    def _format_caption(self, album: Album, nd_link: str | None) -> str:
        artist = album.albumartist
        album_name = album.album
        genres = f"({' / '.join(album.genres)})" if album.genres else ""
        year = album.year

        if nd_link:
            return f"Album imported\n*{artist} - {album_name}* ({year}) {genres}\n[Kuuntele Navidromessa]({nd_link})"
        else:
            return f"Album imported\n*{artist} - {album_name}* ({year}) {genres}"

    def _get_resized_art(self, art_file_path: bytes) -> bytes:
        """
        Resize art if the size is too large
        """
        size = ArtResizer.shared.get_size(art_file_path)

        if not size:
            raise Exception(f"Failed to get size for {art_file_path.decode(ENCODING)}")

        if min(size) > ART_MAX_SIZE:
            resized_file_path = ArtResizer.shared.resize(ART_MAX_SIZE, art_file_path)
            return resized_file_path
        return art_file_path

    def _send_photo_message(self, img_path: bytes, msg: str) -> None:
        """
        Send image with caption to telegram chat
        """
        bot_token = self.config["bot_token"].get()
        chat_id = self.config["chat_id"].get()
        req_url = f"{API_BASE_URL}{bot_token}/sendPhoto"
        with open(img_path, "rb") as img:
            data = {"chat_id": chat_id, "parse_mode": "Markdown", "caption": msg}
            files = {"photo": img}

            dry_run_conf = self.config["dry_run"]

            if dry_run_conf.exists() and dry_run_conf.get():
                self._log.info("Dry run, skip sending to Telegram")
                return
            response = requests.post(
                req_url, data=data, files=files, timeout=REQ_TIMEOUT_SEC
            )
            if response.ok:
                self._log.info("Sent message to Telegram")
            else:
                self._log.error("Telegram error response: {}", response.text)
