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

        self.sendPhotoMessage(artpath, 'test')
        
        #json_data = {
        #    'artist': artist,
        #    'album': album_name,
        #    'genre': genre,
        #    'artpath': artpath,
        #    'year': year
        #}
        #host = self.config['host'].get()
        #port = self.config['port'].get()
        #req = urllib2.Request(host + ':' + str(port))
        #req.add_header('Content-Type', 'application/json')
        
        #try:
        #    response = urllib2.urlopen(req, json.dumps(json_data)) 
        #    if 200 == response.getcode():
        #        print 'Telegram notified'
        #except Exception as e:
        #    print str(type(e)) + ': ' + str(e)


    def get_resized_art(self, file_path):
        if not self.validate_art_size(file_path):
            tmp_file = tempfile.TemporaryFile().name
            
            copyfile(file_path, tmp_file)
            tmp_file = ArtResizer.shared.resize(self.ART_SIZE, tmp_file)
            return tmp_file
        return file_path

    def validate_art_size(self, file_path):
        size = ArtResizer.shared.get_size(file_path)
        short_edge = min(size)
        
        return short_edge <= self.ART_SIZE

    def sendPhotoMessage(self, img_path, msg):
        print 'Sending message to Telegram'
        bot_token = self.config('t_bot_token').get();
        chat_id = self.config('t_chat_id').get();

        req_url = API_BASE_URL + '/' + bot_token + '/' + sendPhoto

        img = open(img_path)

        form_data = {
            'chat_id': chat_id,
            'parse_mode': 'markdown',
            'caption': msg,
            'photo': img
        }

        response = requests.post(req_url, form_data)
        img.close()
        print response