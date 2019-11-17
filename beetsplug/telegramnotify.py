from beets.plugins import BeetsPlugin
from beets.util.artresizer import ArtResizer

import json
import urllib2
import tempfile
from shutil import copyfile
import requests

class TelegramNotify(BeetsPlugin):
    # Wanted art size, image will be downscaled if it's larger
    ART_SIZE = 200

    # Telegram bot API URL
    API_BASE_URL = 'https://api.telegram.org/bot'

    def __init__(self):
        super(TelegramNotify, self).__init__()
        self.register_listener('album_imported', self.album_imported)
    
    def album_imported(self, lib, album):
        if not album.artpath:
            print 'Missing album art'
            return
        else:
            print 'Original artpath: ' + album.artpath

        artpath = self.get_resized_art(album.artpath)
        print 'Resized art path: ' + artpath

        artist = album.albumartist
        album_name = album.album
        genre = album.genre.replace(';', ' /')
        year = album.year

        msg = "Album imported\n"
        msg += '*%s - %s* (%s) (%s)' % (artist, album_name, year, genre)

        if self.sendPhotoMessage(artpath, msg):
            print 'Telegram notified'
        else:
            print 'Failed to notify telegram'

    def get_resized_art(self, file_path):
        """Resize art if the size is too large"""
        if not self.validate_art_size(file_path):
            tmp_file = tempfile.TemporaryFile().name
            
            copyfile(file_path, tmp_file)
            tmp_file = ArtResizer.shared.resize(self.ART_SIZE, tmp_file)
            return tmp_file
        return file_path

    def validate_art_size(self, file_path):
        """Check if image size exceeds allowed limit"""
        size = ArtResizer.shared.get_size(file_path)
        short_edge = min(size)
        
        return short_edge <= self.ART_SIZE

    def sendPhotoMessage(self, img_path, msg):
        """Send image with caption to telegram chat
        Returns True if successful, False if error is returned
        """
        result = True

        print 'Sending message to Telegram'
        bot_token = self.config['bot_token'].get();
        chat_id = self.config['chat_id'].get();

        req_url = self.API_BASE_URL + bot_token + '/sendPhoto'

        img = open(img_path, 'rb')

        data = {
            'chat_id': chat_id,
            'parse_mode': 'Markdown',
            'caption': msg
        }

        files = {
            'photo': img
        }

        try:
            response = requests.post(req_url, data=data, files=files)
            json_data = response.json()

            if 'error_code' in json_data:
                error = json_data['description']
                print "Error code %s returned: %s" % (json_data['error_code'], error)
                result = False
        except e:
            print str(e)
            result = False

        img.close()
        return result
