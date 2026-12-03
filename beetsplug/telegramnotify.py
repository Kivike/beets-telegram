import json

from beets.library import Library
from beets.plugins import BeetsPlugin
from beets.util.artresizer import ArtResizer
from beets.library.models import Album
import requests

REQ_TIMEOUT_SEC = 30

# Wanted art size, image will be downscaled if it's larger
ART_MAX_SIZE = 200

# Telegram bot API URL
API_BASE_URL = "https://api.telegram.org/bot"

ENCODING = "utf-8"

class TelegramNotify(BeetsPlugin):
    def __init__(self) -> None:
        super().__init__()
        self.register_listener("album_imported", self.album_imported)

    def album_imported(self, lib: Library, album: Album):
        try:
            if self._is_already_existing(lib, album):
                self._log.info("Album already in library - skipping Telegram notification")
                return

            if not album.artpath:
                self._log.info("Missing album art - skipping Telegram notification")
                return
            self._log.info(f"Original artpath: {album.artpath.decode(ENCODING)}")
            artpath = self._get_resized_art(album.artpath)
            msg = self._format_caption(album)

            nd_link = self._get_nd_link(album)
            print("ND LINK: ", nd_link)
            self._send_photo_message(artpath, msg)
            self._log.info(
                f"Sent Telegram message for {album.albumartist} - {album.album}"
            )
        except Exception as e:
            self._log.error(f"Telegram Notify error: {e}")

    def _get_nd_link(self, album: Album) -> str:
        nd_url_int = self.config["navidrome_internal_url"].get()
        nd_url_ext = self.config["navidrome_external_url"].get()
        nd_api_key = self.config["navidrome_api_key"].get()
        mb_id = album.musicbrainz_albumid
        if not mb_id:
            self._log.warning(
                f"Album {album.albumartist} - {album.album} has no MusicBrainz ID, cannot generate Navidrome link"
            )
            return ""

        args = "&".join([
             f"apiKey={nd_api_key}",
            "v=1.16.1",
            "c=beets-import",
            "f=json",
            f"query={mb_id}",
            "artistCount=0"
        ])
        album_query_url = f"{nd_url_int}/api/v1/album/{album.id}?{args}"
        resp = requests.post(album_query_url)
        resp_json = json.loads(resp.text)
        nd_album = resp_json["subsonic-response"]["searchResult3"]["album"][0]
        nd_album_id = nd_album["id"]
        nd_album_link = f"{nd_url_ext}/app/#/album/{nd_album_id}/show"
        return nd_album_link


    def _is_already_existing(self, lib: Library, album: Album) -> bool:
        """Returns True if album was already in the library before it was re-imported"""
        existing_query = (
            (Album.albumartist == album.albumartist)
            & (Album.album == album.album)
        )
        existing = lib.albums(existing_query)
        return any(existing)

    def _format_caption(self, album: Album) -> str:
        artist = album.albumartist
        album_name = album.album
        genres = f"({' / '.join(album.genres)})" if album.genres else ""
        year = album.year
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
            self._log.info("Sent message to Telegram")
            json_data = response.json()
            if "error_code" in json_data:
                self._log.error(f"Telegram error response: {json_data}")
