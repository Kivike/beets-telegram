var PlexApi = require('plex-api');
var client = new PlexApi('192.168.1.53');

client.query('/', then(function (result) {
    console.log("%s running Plex Media Server v%s",
        result.friendlyName,
        result.version);

}, function (err) {

}));