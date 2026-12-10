/* ---------------------------------------------------------------------------------------------------------------------
Dota 2 News: Steam's own push of new announcements joins the race as a measure-only fifth source.

Dota2Bot is logged into Steam, gets the push for the Dota 2 group and forwards it with `NOTIFY dota_news`.
`seen_at` is when AluBot received that. Join with `dota_news` on `announcement_gid` to compare.
--------------------------------------------------------------------------------------------------------------------- */

CREATE TABLE alubot.dota_news_steam_client (
    announcement_gid TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    posted_at TIMESTAMPTZ NOT NULL, -- Steam's post time, as Dota2Bot got it
    seen_at TIMESTAMPTZ NOT NULL
);
