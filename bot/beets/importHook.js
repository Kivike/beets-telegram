const fs = require('fs')
const http = require('http')

function BeetsHook(bot, userConf) {
    this.bot = bot
    let self = this

    const chatId = userConf.telegramChatId
    const port = userConf.telegramHookPort

    startHook();

    function formatAlbumMessage(albumData) {
        let msg = `Album imported\n`;
        msg += `*${albumData.artist} - ${albumData.album}*`
            
        if (albumData.year) {
            msg += ` (${albumData.year})`
        }
        if (albumData.genre) {
            msg += ` (${albumData.genre})`
        }
        return msg
    }

    function sendAlbumMessage(albumData, cb) {
        let msg = formatAlbumMessage(albumData);
        let artFile = albumData.artpath

        self.bot.sendPhotoStreamMessage(chatId, artFile, msg, cb);
    }

    function startHook() {
        const requestHandler = (request, response) => {
            let body = [];    
            request.on('data', (chunk) => {
                body.push(chunk);
            }).on('end', () => {
                body = Buffer.concat(body).toString()
                
                albumData = JSON.parse(body)
                console.log(albumData);
                sendAlbumMessage(albumData, function (err, msg) {
                    if (err) {
                        response.statusCode = 500
                        console.log(err)
                    } else {
                        response.statusCode = 200
                    }
                    response.end();
                });
            })
        }


        const server = http.createServer(requestHandler)

        server.listen(port, (err) => {
            if (err) {
                return console.log('error', err)
            }

            console.log(`listening beets on ${port}`)
        })
   }
}

module.exports = BeetsHook;




