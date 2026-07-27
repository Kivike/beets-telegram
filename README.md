# Beets Telegram integration

A plugin for [beets](https://beets.readthedocs.io) that sends a message to a Telegram chat when an album is imported.

## Usage

Running the bot
-----
1. Add `telegramnotify` to `plugins:` in config.yaml of beets.
2. Add config section for `telegramnotify`:

```yaml
telegramnotify:
    bot_token: "<YOUR_TELEGRAM_BOT_TOKEN>"
    chat_id: "<YOUR_TELEGRAM_CHAT_ID>"
```
