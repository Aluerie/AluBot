# Copyright (C) 2020-present, Irene Adler 💜 (@Aluerie).
# Licensed under MPL-2.0, see the LICENSE file for details.
"""Dota 2 News: Valve's Steam announcements for Dota 2, posted to #dota-news as soon as possible.

Several sources race, the first one to bring a post gets it sent, and `dota_news` saves when each source got each post,
to find out later which ones are worth keeping (see `Todo.md`):

1-3. Steam's web endpoints (events API, RSS, GetNewsForApp), polled every minute. Their caching differs, so one may
     list a new post sooner than the others.
4.   Steam's push: Dota2Bot is logged into Steam, gets new Dota 2 announcements pushed to it and forwards them with
     Postgres `NOTIFY` on the `dota_news` channel.
5.   SteamDB's Discord announcements (followed into a channel in my hideout server), as a nudge only: when one comes,
     the events API is checked every few seconds until it lists the post, which is then sent from Steam's data.
     Nothing of SteamDB's is reposted. Their arrival times go into `dota_news_steamdb`.

The sources give the same post different ids, so posts are matched by their post time, which all of them but
SteamDB share. SteamDB's posts are matched by the announcement id in their steamcommunity link.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import email.utils
import re
import xml.etree.ElementTree as ET  # ruff: ignore[suspicious-xml-etree-import]  # Steam's own feed
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final, override

import aiohttp
import asyncpg
import discord
from discord.ext import commands
from loguru import logger

from config import env
from core import Cog
from shared import clock
from shared.concepts import loop
from shared.models import api_model, parse_json
from utils import const

if TYPE_CHECKING:
    from collections.abc import Callable, Coroutine

    from core import Bot

DOTA2_APP_ID = 570
NEWS_COUNT = 10
"""How many of the latest posts to ask each endpoint for."""
REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=20)
FAILURES_BEFORE_NOTIFYING = 30
"""Consecutive failed polls of one endpoint (one a minute) before the developers get an error notification."""
NUDGE_INTERVAL = 5
"""Seconds between the events API checks after SteamDB announced a post."""
NUDGE_TRIES = 24
"""How many times to check the events API after SteamDB announced a post: two minutes, then the regular polls."""
ANNOUNCEMENT_URL = "https://steamcommunity.com/games/dota2/announcements/detail/{gid}"
NOTIFY_CHANNEL = "dota_news"
"""The Postgres channel Dota2Bot forwards Steam's announcement pushes on."""
ANNOUNCEMENT_URL_REGEX = re.compile(r"steamcommunity\.com/(?:games|ogg)/[^/\s]+/announcements/detail/(\d+)")
"""A steamcommunity announcement link; the group is the announcement id, the one the events API calls `gid`."""


@dataclass(frozen=True, slots=True)
class Post:
    """A Steam announcement as one endpoint lists it."""

    posted_at: dt.datetime
    title: str
    url: str
    announcement_gid: str | None = None
    """Only the events API gives it; it's what SteamDB's posts get matched by."""


# --- Events API -------------------------------------------------------------------------------------------------------


@api_model
class AnnouncementBody:
    """The Steam announcement attached to an event."""

    gid: str
    headline: str
    posttime: int  # unix time


@api_model
class PartnerEvent:
    """A Steam event; Valve's posts come as events with an announcement attached."""

    published: int
    hidden: int
    announcement_body: AnnouncementBody | None = None


@api_model
class PartnerEventsResponse:
    """The events API response."""

    events: list[PartnerEvent]


def parse_events_api(body: bytes) -> list[Post]:
    """Parse the Steam events API, which dota2.com/news and the Steam store's news page load their posts from."""
    return [
        Post(
            posted_at=dt.datetime.fromtimestamp(announcement.posttime, dt.UTC),
            title=announcement.headline,
            url=ANNOUNCEMENT_URL.format(gid=announcement.gid),
            announcement_gid=announcement.gid,
        )
        for event in parse_json(PartnerEventsResponse, body).events
        if event.published and not event.hidden and (announcement := event.announcement_body) is not None
    ]


# --- RSS --------------------------------------------------------------------------------------------------------------


def parse_rss(body: bytes) -> list[Post]:
    """Parse the Steam news RSS feed."""
    root = ET.fromstring(body)  # ruff: ignore[suspicious-xml-element-tree-usage]
    return [
        Post(
            posted_at=email.utils.parsedate_to_datetime(item.findtext("pubDate", "")).astimezone(dt.UTC),
            title=item.findtext("title", ""),
            url=item.findtext("link", "").strip(),
        )
        for item in root.iter("item")
    ]


# --- ISteamNews/GetNewsForApp -----------------------------------------------------------------------------------------


@api_model
class NewsItem:
    """A news item of GetNewsForApp."""

    title: str
    url: str
    date: int  # unix time


@api_model
class AppNews:
    """The news list of GetNewsForApp."""

    newsitems: list[NewsItem]


@api_model
class NewsForAppResponse:
    """The GetNewsForApp response."""

    appnews: AppNews


def parse_news_api(body: bytes) -> list[Post]:
    """Parse ISteamNews/GetNewsForApp, the only one of the three that Valve documents."""
    return [
        Post(posted_at=dt.datetime.fromtimestamp(item.date, dt.UTC), title=item.title, url=item.url)
        for item in parse_json(NewsForAppResponse, body).appnews.newsitems
    ]


# --- Steam's push, forwarded by Dota2Bot -----------------------------------------------------------------------------


@api_model
class SteamPush:
    """A new announcement that Steam pushed to Dota2Bot, as it forwards it."""

    announcement_gid: str
    title: str
    posted_at: dt.datetime


@dataclass(frozen=True, slots=True)
class Source:
    """One of the Steam endpoints that list Dota 2 announcements."""

    name: str
    url: str
    parse: Callable[[bytes], list[Post]]


# Ordered by whose link to prefer when several list a new post in the same poll.
SOURCES: tuple[Source, ...] = (
    Source(
        "events_api",
        "https://store.steampowered.com/events/ajaxgetpartnereventspageable/"
        f"?clan_accountid=0&appid={DOTA2_APP_ID}&offset=0&count={NEWS_COUNT}&l=english",
        parse_events_api,
    ),
    Source("rss", f"https://store.steampowered.com/feeds/news/app/{DOTA2_APP_ID}/", parse_rss),
    Source(
        "news_api",
        "https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/"
        f"?appid={DOTA2_APP_ID}&count={NEWS_COUNT}&maxlength=1&feeds=steam_community_announcements",
        parse_news_api,
    ),
)

SEEN_AT_COLUMNS = (*(source.name for source in SOURCES), "steam_client")
"""Source names, in the order of `dota_news`'s `*_seen_at` columns in the queries."""


class DotaNews(Cog):
    """Dota 2 News.

    Get new Dota 2 announcements from Steam as soon as possible and post them to #dota-news.

    Attributes
    ----------
    failures
        Consecutive failed polls per source name.
    notify_connection
        The connection that listens to Dota2Bot's `NOTIFY`s; not from the pool, since it's never given back.
    send_lock
        Taken around "is this post new? then send and save it", so two sources finding a post at once don't both send.
    """

    HIDEOUT_STEAM_DB_CHANNEL_ID: Final = const.ChannelId(873430376033452053)

    @override
    async def cog_load(self) -> None:
        self.failures: dict[str, int] = dict.fromkeys((source.name for source in SOURCES), 0)
        self.notify_connection: asyncpg.Connection | None = None
        self.send_lock = asyncio.Lock()
        self._background_tasks: set[asyncio.Task[None]] = set()
        self._nudged_gids: set[str] = set()
        # Discord hiccups: retry the iteration instead of stopping the task. The post isn't saved before it's sent,
        # so the next try sends it again. Endpoint errors don't get here at all, see `_poll`.
        self.news_worker.add_exception_type(discord.HTTPException)
        self.news_worker.start()

    @override
    async def cog_unload(self) -> None:
        self.news_worker.stop()
        for task in self._background_tasks:
            task.cancel()
        if self.notify_connection is not None:
            await self.notify_connection.close()

    @discord.utils.cached_property
    def news_webhook(self) -> discord.Webhook:
        """Webhook to send Dota 2 News to."""
        return self.bot.webhook_from_url_or_test(env.WEBHOOK_DOTANEWS)

    def _run_in_background(self, coro: Coroutine[Any, Any, None]) -> None:
        """Run a coroutine as a task that is kept referenced until it's done and cancelled on unload."""
        task = asyncio.create_task(coro)
        self._background_tasks.add(task)
        task.add_done_callback(self._background_tasks.discard)

    # --- Sending ------------------------------------------------------------------------------------------------------

    async def _process(
        self, posts_by_source: dict[str, list[Post]], seen_at: dt.datetime, *, nudged_by: str | None = None
    ) -> None:
        """Send the posts that are new and save when each source first listed each post.

        Parameters
        ----------
        posts_by_source
            Posts by source name (a column prefix in `dota_news`), in the order of whose link to prefer.
        seen_at
            When the sources listed these posts.
        nudged_by
            The source that made this check happen early, to save as `sent_from` instead of the one that listed it.
        """
        since = await self.bot.pool.fetchval_as(dt.datetime, "SELECT dota_news_since FROM bot_variables")
        # posted_at -> {source name: post}, in `posts_by_source` order
        seen: dict[dt.datetime, dict[str, Post]] = {}
        for name, posts in posts_by_source.items():
            for post in posts:
                if since is not None and post.posted_at >= since:
                    seen.setdefault(post.posted_at, {})[name] = post
        if not seen:
            return

        async with self.send_lock:
            query = "SELECT posted_at FROM dota_news WHERE posted_at = ANY($1::timestamptz[])"
            known = set(await self.bot.pool.fetchcol_as(dt.datetime, query, list(seen)))

            for posted_at in sorted(seen):
                by_source = seen[posted_at]
                times = [seen_at if name in by_source else None for name in SEEN_AT_COLUMNS]
                gid = next(
                    (post.announcement_gid for post in by_source.values() if post.announcement_gid is not None), None
                )
                if posted_at in known:
                    query = """
                        UPDATE dota_news
                        SET events_api_seen_at = COALESCE(events_api_seen_at, $2),
                            rss_seen_at = COALESCE(rss_seen_at, $3),
                            news_api_seen_at = COALESCE(news_api_seen_at, $4),
                            steam_client_seen_at = COALESCE(steam_client_seen_at, $5),
                            announcement_gid = COALESCE(announcement_gid, $6)
                        WHERE posted_at = $1
                    """
                    await self.bot.pool.execute(query, posted_at, *times, gid)
                    continue

                listed_by, post = next(iter(by_source.items()))
                await self._send(post)
                query = """
                    INSERT INTO dota_news (
                        posted_at, title, sent_from,
                        events_api_seen_at, rss_seen_at, news_api_seen_at, steam_client_seen_at, announcement_gid
                    )
                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
                """
                await self.bot.pool.execute(query, posted_at, post.title, nudged_by or listed_by, *times, gid)
                logger.info("Dota 2 News: sent {!r} from {}", post.title, nudged_by or listed_by)

    async def _resolve_redirect(self, url: str) -> str:
        """Follow redirects to the final link: GetNewsForApp links are Akamai redirects to the steamcommunity post."""
        try:
            async with self.bot.session.head(url, allow_redirects=True, timeout=REQUEST_TIMEOUT) as response:
                return str(response.url)
        except (aiohttp.ClientError, TimeoutError) as error:
            logger.warning("Dota 2 News: couldn't resolve {}: {!r}", url, error)
            return url

    async def _send(self, post: Post) -> None:
        """Send the post to the news channel as a heading that links to it; Discord's link preview shows the rest."""
        url = post.url if "steamstore-a.akamaihd.net" not in post.url else await self._resolve_redirect(post.url)
        # brackets in the title would end the masked link's text early
        title = post.title.replace("[", "\\[").replace("]", "\\]")
        message = await self.news_webhook.send(content=f"# [{title}]({url})", wait=True)
        await message.publish()

    # --- Sources 1-3: polling Steam's web endpoints -------------------------------------------------------------------

    @loop(minutes=1, wait_for_ready=True)
    async def news_worker(self) -> None:
        """Poll Steam's web endpoints (and make sure Dota2Bot's pushes are listened to)."""
        await self._ensure_listening()
        now = clock.utcnow()
        results = await asyncio.gather(*(self._poll(source) for source in SOURCES))
        await self._process({source.name: posts for source, posts in zip(SOURCES, results, strict=True)}, now)

    async def _poll(self, source: Source) -> list[Post]:
        """Get the latest posts from one source; an empty list if it failed, so the other sources still work."""
        try:
            async with self.bot.session.get(source.url, timeout=REQUEST_TIMEOUT) as response:
                response.raise_for_status()
                body = await response.read()
            posts = source.parse(body)
        except Exception as error:  # ruff: ignore[catch-exception-or-base-exception]
            self.failures[source.name] += 1
            logger.warning(
                "Dota 2 News: polling {} failed ({} in a row): {!r}", source.name, self.failures[source.name], error
            )
            if self.failures[source.name] == FAILURES_BEFORE_NOTIFYING:
                embed = discord.Embed(
                    color=0x1A7A8A,
                    title=f"Dota 2 News: `{source.name}` keeps failing",
                    description=f"{FAILURES_BEFORE_NOTIFYING} failed polls in a row. The other sources still work.",
                )
                await self.bot.error_notification_manager.register(error, embed)
            return []
        self.failures[source.name] = 0
        return posts

    # --- Source 4: Steam's push, forwarded by Dota2Bot ----------------------------------------------------------------

    async def _ensure_listening(self) -> None:
        """Open the connection that listens to Dota2Bot's pushes if it isn't open, e.g. after the database restarted.

        Pushes sent while it was closed are lost, but the polls still catch those posts.
        """
        if self.notify_connection is not None and not self.notify_connection.is_closed():
            return
        try:
            self.notify_connection = await asyncpg.connect(env.DATABASE_URL)
            await self.notify_connection.add_listener(NOTIFY_CHANNEL, self._on_notify)
        except (OSError, asyncpg.PostgresError) as error:
            logger.warning("Dota 2 News: couldn't listen to Dota2Bot's pushes, will retry: {!r}", error)
            return
        logger.info("Dota 2 News: listening to Dota2Bot's pushes")

    def _on_notify(self, _connection: object, _pid: int, _channel: str, payload: object) -> None:
        """Handle a push from Dota2Bot (asyncpg calls this synchronously, so the handling runs in a task)."""
        self._run_in_background(self._handle_push(str(payload), clock.utcnow()))

    async def _handle_push(self, payload: str, seen_at: dt.datetime) -> None:
        """Send the announcement Steam pushed, unless a poll already did. If this fails, the polls still send it."""
        try:
            push = parse_json(SteamPush, payload)
            post = Post(
                posted_at=push.posted_at,
                title=push.title,
                url=ANNOUNCEMENT_URL.format(gid=push.announcement_gid),
                announcement_gid=push.announcement_gid,
            )
            await self._process({"steam_client": [post]}, seen_at)
        except Exception as error:  # ruff: ignore[catch-exception-or-base-exception]
            embed = discord.Embed(
                color=0x1A7A8A, title="Dota 2 News: couldn't handle Steam's push", description=payload
            )
            await self.bot.error_notification_manager.register(error, embed)

    # --- Source 5: SteamDB, as a nudge --------------------------------------------------------------------------------

    @commands.Cog.listener("on_message")
    async def on_steam_db_post(self, message: discord.Message) -> None:
        """Save when SteamDB announced a Steam post, and check the events API for it right away.

        Nothing of SteamDB's is reposted: their message only makes the bot look early, and the post is sent from
        the events API's data, like after a regular poll. Messages without a readable announcement id are saved too
        (with NULL), to match them by hand.
        """
        if message.channel.id != self.HIDEOUT_STEAM_DB_CHANNEL_ID or "steamcommunity.com" not in message.content:
            return
        match = ANNOUNCEMENT_URL_REGEX.search(message.content)
        gid = match.group(1) if match else None
        query = """
            INSERT INTO dota_news_steamdb (message_id, announcement_gid, content, seen_at)
            VALUES ($1, $2, $3, $4)
            ON CONFLICT (message_id) DO NOTHING
        """
        await self.bot.pool.execute(query, message.id, gid, message.content, message.created_at)
        if gid is not None and gid not in self._nudged_gids:
            self._nudged_gids.add(gid)
            self._run_in_background(self._nudge(gid))

    async def _nudge(self, gid: str) -> None:
        """Poll the events API every few seconds until it lists the post SteamDB announced, or a source sent it."""
        events_api = SOURCES[0]
        try:
            for _ in range(NUDGE_TRIES):
                query = "SELECT EXISTS(SELECT 1 FROM dota_news WHERE announcement_gid = $1)"
                if await self.bot.pool.fetchval_as(bool, query, gid) is True:
                    return
                now = clock.utcnow()
                posts = await self._poll(events_api)
                if any(post.announcement_gid == gid for post in posts):
                    await self._process({events_api.name: posts}, now, nudged_by="steamdb")
                    return
                await asyncio.sleep(NUDGE_INTERVAL)
            logger.warning("Dota 2 News: SteamDB announced {}, but the events API didn't list it in time", gid)
        except Exception as error:  # ruff: ignore[catch-exception-or-base-exception]
            embed = discord.Embed(color=0x1A7A8A, title="Dota 2 News: SteamDB nudge failed", description=gid)
            await self.bot.error_notification_manager.register(error, embed)


async def setup(bot: Bot) -> None:
    """Load the extension (discord.py entry point)."""
    await bot.add_cog(DotaNews(bot))
