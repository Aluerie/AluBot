/* ---------------------------------------------------------------------------------------------------------------------
Dota 2 News: SteamDB joins the race as a measure-only fourth source.

* `dota_news.announcement_gid`: the post's announcement id, from the events API. SteamDB's links carry it.
* `dota_news_steamdb`: when each SteamDB announcement arrived in the hideout channel that follows it.
  Join on `announcement_gid` to compare; `content` is kept for the messages whose id couldn't be read.
--------------------------------------------------------------------------------------------------------------------- */

ALTER TABLE alubot.dota_news ADD COLUMN announcement_gid TEXT;

CREATE TABLE alubot.dota_news_steamdb (
    message_id BIGINT PRIMARY KEY,
    announcement_gid TEXT, -- NULL: no steamcommunity announcement link found in the message
    content TEXT NOT NULL,
    seen_at TIMESTAMPTZ NOT NULL -- the message's creation time
);
