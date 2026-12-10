/* ---------------------------------------------------------------------------------------------------------------------
Dota 2 News: Valve's Steam announcements, polled from three Steam endpoints instead of reposted from SteamDB.

* `dota_news`: one row per announcement, keyed by its post time, the one value all three endpoints share
  (their ids differ). Each `*_seen_at` is when that endpoint first listed the post, to find out which one is fastest.
* `bot_variables.dota_news_since`: posts published before this are ignored, so the first poll doesn't resend
  the whole feed. The column default fills it with the time this migration runs.
--------------------------------------------------------------------------------------------------------------------- */

CREATE TABLE alubot.dota_news (
    posted_at TIMESTAMPTZ PRIMARY KEY, -- Steam's post time
    title TEXT NOT NULL,
    sent_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    sent_from TEXT NOT NULL, -- the endpoint whose link went into the message
    events_api_seen_at TIMESTAMPTZ,
    rss_seen_at TIMESTAMPTZ,
    news_api_seen_at TIMESTAMPTZ
);

ALTER TABLE alubot.bot_variables ADD COLUMN dota_news_since TIMESTAMPTZ NOT NULL DEFAULT NOW();
