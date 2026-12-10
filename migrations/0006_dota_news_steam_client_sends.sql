/* ---------------------------------------------------------------------------------------------------------------------
Dota 2 News: Steam's push, forwarded by Dota2Bot, now sends posts too, so it's timed in `dota_news` like the polls.

`dota_news_steam_client` was only there to time it on the side; nothing used it yet, so it goes.
--------------------------------------------------------------------------------------------------------------------- */

ALTER TABLE alubot.dota_news ADD COLUMN steam_client_seen_at TIMESTAMPTZ;

DROP TABLE alubot.dota_news_steam_client;
