# Copyright (C) 2020-present, Irene Adler 💜 (@Aluerie).
# Licensed under MPL-2.0, see the LICENSE file for details.
"""Bot."""

from __future__ import annotations

import asyncio
import importlib
import io
import sys
from typing import TYPE_CHECKING, Any, Literal, override

import discord
from discord.ext import commands
from loguru import logger

import ext
from config import env
from shared import clock, errors, fmt, runtime
from shared.concepts import BotBase, LogNotifier
from shared.scheduler import Scheduler
from utils import const

from .timezones import TimezoneManager
from .tree import AppCommandTree

if TYPE_CHECKING:
    import datetime as dt

    import asyncpg
    from aiohttp import ClientSession
    from PIL import Image

    from shared.concepts.db import Pool
    from shared.scheduler import Job


__all__ = (
    "Bot",
    "Context",
)


type Context = commands.Context[Bot]


def load_subset() -> dict[str, list[str]]:
    """Load the extensions listed in the git-ignored `subset.py`, or none if that file doesn't exist."""
    try:
        # imported by name: the file exists only on machines that run subset mode (not in CI or on the VPS),
        # so a plain import would need a `ty: ignore` that is unused on one of them either way
        subset = importlib.import_module("subset")
    except ModuleNotFoundError:
        logger.warning("Subset mode without `subset.py`: only `ext.beta` will be loaded.")
        return {}
    return subset.SUBSET


class Bot(BotBase, commands.Bot):
    """AluBot.

    Extended subclass over discord.py's `commands.Bot`
    * Used to interact with the Discord WebSocket, API and more.
    * Includes discord.py's `ext.commands` extension to organize cogs/commands framework.
    """

    if TYPE_CHECKING:
        command_prefix: set[Literal["~", "$"]]  # ty: ignore[incompatible-mutable-override]
        listener_connection: asyncpg.Connection[asyncpg.Record]
        tree: AppCommandTree
        user: discord.ClientUser
        scheduler: Scheduler
        tz_manager: TimezoneManager

    def __init__(
        self,
        *,
        session: ClientSession,
        pool: Pool,
        is_subset_mode: bool,
        is_test_account: bool,
    ) -> None:
        """Initialize the AluBot.

        Parameters
        ----------
        session
            aiohttp.ClientSession to use within the bot.
        pool
            A connection pool to the database.
        is_subset_mode
            A boolean flag indicating whether we launch the whole bot (e.g. production)
            or just a subset of features (e.g. testing environment).
        is_test_account
            whether the bot is a testing version (YenBot) or main production bot (AluBot).
            I just like to use different discord bot token to debug issues, test new code, etc.
        """
        if is_test_account:
            # test account
            self.prefix = "~"
            ping_role_mention = env.PING_TEST_MENTION
        else:
            # production account
            self.prefix = "$"
            ping_role_mention = env.PING_PROD_MENTION

        # The bot never joins voice channels, so it doesn't install discord.py's `voice` extra (PyNaCl, davey):
        # no "voice will NOT be supported" warnings on every start. Set before discord.py's `Client.__init__`
        # (the `super(commands.Bot, self).__init__` call below), which logs them.
        discord.VoiceClient.warn_nacl = False
        discord.VoiceClient.warn_dave = False
        super(commands.Bot, self).__init__(
            command_prefix={self.prefix},
            activity=discord.Streaming(name="\N{HEAVY BLACK HEART}", url="https://twitch.tv/irene_adler__"),
            intents=discord.Intents(
                dm_messages=True,
                emojis_and_stickers=True,
                guild_messages=True,
                guilds=True,
                members=True,
                message_content=True,
                moderation=True,
                presences=True,
                voice_states=True,
            ),
            allowed_mentions=discord.AllowedMentions(everyone=False, users=True, roles=True, replied_user=False),
            tree_cls=AppCommandTree,
            strip_after_prefix=True,
            case_insensitive=True,
            # help_command=None,
        )
        super().__init__(
            session,
            test=is_test_account,
            dev_ping=ping_role_mention,
            error_webhook_url=env.WEBHOOK_ERRORS,
            spam_webhook_url=env.WEBHOOK_SPAM,
        )

        self.pool: Pool = pool
        self.session: ClientSession = session
        self.extensions_to_load: tuple[str, ...] = self.get_extensions(is_subset_mode=is_subset_mode)
        if not self.test:
            self.extensions_to_load += ("jishaku",)
        logger.info(
            "The list of extensions ({} total) to load: {}", len(self.extensions_to_load), self.extensions_to_load
        )

        # Stats / Info
        self.repository_url: str = "https://github.com/Aluerie/AluBot"
        self.bot_app_info: discord.AppInfo
        self.ready_flag: bool = False
        self.launch_time: dt.datetime = clock.utcnow()

    @discord.utils.cached_property
    def invite_link(self) -> str:
        """Get invite link for the bot.

        Note for developers
        -------------------
        Please, make sure `permissions` are the same as the ones checked in this page (Guild Install):
        https://discord.com/developers/applications/713124699663499274/installation
        """
        return discord.utils.oauth_url(
            client_id=self.user.id,
            permissions=discord.Permissions(
                add_reactions=True,
                attach_files=True,
                connect=True,
                embed_links=True,
                manage_messages=True,
                manage_roles=True,
                manage_webhooks=True,
                read_message_history=True,
                send_messages=True,
                send_messages_in_threads=True,
                speak=True,
                use_external_emojis=True,
                view_audit_log=True,
                view_channel=True,
            ),
            scopes=(
                "bot",
                "applications.commands",
            ),
        )

    # --- ERROR HANDLERS -----------------------------------------------------------------------------------------------
    # Handle errors raised in event listeners and ctx commands.
    # Remember that App command tree, UI elements and tasks have their own error handlers which are located in their
    # respective modules.

    @override
    async def on_error(self, event: str, /, *args: Any, **kwargs: Any) -> None:
        """Event error: called when an exception is raised in an event listener.

        Parameters
        ----------
        event
            The name of the event that raised the exception.
        args
            The positional arguments for the event that raised the exception.
        kwargs
            The keyword arguments for the event that raised the exception.
        """
        (_exception_type, exception, _traceback) = sys.exc_info()
        assert exception is not None, "Somehow `on_error` fired with exception being `None`."

        embed = discord.Embed(
            color=0xA32952,
            title=f"Event Error: `{event}`",
        )
        if args:
            fmt.add_args_field(embed, "Event Args", *args)
        if kwargs:
            fmt.add_mapping_field(embed, "Event Kwargs", kwargs)
        if isinstance(exception, errors.BotError) and exception.data:
            fmt.add_mapping_field(embed, "BotError Data", exception.data)
        await self.error_notification_manager.register(exception, embed)

    @override
    async def on_command_error(
        self,
        ctx: Context,
        error: commands.CommandError,
    ) -> None:
        """Command error: called when an error is raised while invoking a ctx command."""
        if isinstance(error, commands.CommandInvokeError | commands.HybridCommandError):
            # we aren't interested in the chain traceback.
            error: Exception = error.original

        match error:
            case commands.MissingRequiredArgument():
                await ctx.reply(f"Please, provide `{error.param.name}` argument")
            case commands.CommandNotFound():
                await ctx.reply("Command not found")
            case commands.UserInputError() | commands.CheckFailure():
                await ctx.reply(str(error))
            case _:
                if not await self.respond_per_policy(error, respond=ctx.reply):
                    return

                embed = (
                    discord
                    .Embed(
                        color=0x890620,
                        title=f"Ctx Command Error: `{ctx.clean_prefix}{ctx.command}`",
                        url=ctx.message.jump_url,
                        description=fmt.shorten(ctx.message.content, limit=1024),
                        timestamp=ctx.message.created_at,
                    )
                    .set_author(
                        name=f"@{ctx.author} in #{ctx.channel}",
                        icon_url=ctx.author.display_avatar,
                    )
                    .set_footer(
                        text=ctx.guild.name if ctx.guild else "DM Channel",
                        icon_url=ctx.guild.icon if ctx.guild else ctx.author.display_avatar,
                    )
                )
                fmt.add_args_field(embed, "Ctx Args", *ctx.args[2:])  # cut `self, ctx: Context`
                fmt.add_mapping_field(embed, "Ctx Kwargs", ctx.kwargs)
                fmt.add_mapping_field(
                    embed,
                    "Snowflake IDs",
                    {
                        "author": ctx.author.id,
                        "channel": ctx.channel.id,
                        "guild": ctx.guild.id if ctx.guild else None,
                        "message": ctx.message.id,
                    },
                )
                if isinstance(error, errors.BotError) and error.data:
                    fmt.add_mapping_field(embed, "BotError Data", error.data)
                await ctx.bot.error_notification_manager.register(error, embed)

    # --- STARTING THE BOT ---------------------------------------------------------------------------------------------

    @override
    def get_extensions(self, *, is_subset_mode: bool) -> tuple[str, ...]:  # ty: ignore[incompatible-method-override]
        """Get list of bot extensions to load: all of them, or in subset mode only those listed in `subset.py`."""
        return super().get_extensions(package=ext, subset=load_subset() if is_subset_mode else None)

    @override
    async def setup_hook(self) -> None:
        # warnings and logged errors to #bots
        self.log_notifier = LogNotifier(self)
        self.log_notifier.start()
        self.bot_app_info = await self.application_info()
        await const.load_emojis(self)

        # cogs use these (reminders, birthdays, timezone settings, etc.), so they have to exist before the extensions
        # are loaded. They can't be created in `__init__` because they need the event loop and a ready-event
        # of the client which only exist since the `setup_hook` is called.
        self.tz_manager = TimezoneManager(self)
        self.tz_manager.start()
        # Cogs register their job handlers when they are added (see `add_cog`). Jobs of kinds without a handler
        # just wait, and nothing runs before the bot is ready, so the cache is filled for the handlers.
        self.scheduler = Scheduler(self.pool, on_error=self.on_scheduler_error)
        await self.scheduler.start(wait_until=self.wait_until_ready)

        failed_to_load_extensions = False
        for extension in self.extensions_to_load:
            try:
                await self.load_extension(extension)
            except commands.ExtensionError as error:
                failed_to_load_extensions = True
                embed = discord.Embed(
                    color=0xDA9F93,
                    description=f"Failed to load extension `{extension}`.",
                ).set_footer(text=f'setup_hook: loading extension "{extension}"')
                await self.error_notification_manager.register(error, embed)

        if failed_to_load_extensions:
            # syncing a tree without the broken cogs' commands would remove them from Discord
            logger.info("Autosync: cancelled ❌ One or more cogs failed to load.")
        else:
            self._autosync_task = asyncio.create_task(self.autosync())

    async def autosync(self) -> None:
        """Once ready, sync the app commands with Discord, but only the ones that changed (Discord rate-limits syncs).

        * Production: the global commands, and the guild-only ones of every guild that has some
          (Hideout, the community server).
        * Test bot: the global commands are copied into Hideout instead, so changes show up there right away.

        ``$sync`` and ``/sync-dev`` (in ``ext.dev.dev``) still force a sync by hand.
        """
        await self.wait_until_ready()
        hideout = discord.Object(id=const.Guild.hideout)
        targets: list[discord.abc.Snowflake | None]
        if self.test:
            self.tree.copy_global_to(guild=hideout)
            targets = [hideout]
        else:
            guild_ids: set[int] = {int(const.Guild.hideout), int(const.Guild.community)}
            guild_ids |= {guild.id for guild in self.guilds if self.tree.get_commands(guild=guild)}
            targets = [None, *(discord.Object(id=guild_id) for guild_id in sorted(guild_ids))]

        for target in targets:
            where = "global" if target is None else f"guild {target.id}"
            try:
                changed = await self.tree.sync_if_changed(guild=target)
            except discord.HTTPException:
                logger.exception("Autosync: syncing {} commands failed ❌", where)
                continue
            if changed:
                logger.success("Autosync: synced {} commands, these changed: {}", where, ", ".join(changed))
            else:
                logger.info("Autosync: {} commands are up to date 🫰", where)

    async def on_ready(self) -> None:
        """Handle `ready` event."""
        if not self.ready_flag:
            self.launch_time = clock.utcnow()
            self.ready_flag = True
        logger.success("Logged in as `{}`", self.user)
        runtime.notify_ready()
        await self.announce_ready()

    @override
    async def start(self) -> None:  # ty: ignore[incompatible-method-override]
        token = env.DISCORD_TOKEN_YENBOT if self.test else env.DISCORD_TOKEN_ALUBOT
        await super().start(token, reconnect=True)

    # --- SCHEDULER ----------------------------------------------------------------------------------------------------

    @override
    async def add_cog(self, cog: commands.Cog, /, **kwargs: Any) -> None:
        """Add a cog and register its scheduler job handlers (methods marked with `@scheduler.handler`)."""
        await super().add_cog(cog, **kwargs)
        self.scheduler.register_handlers(cog)

    @override
    async def remove_cog(self, name: str, /, **kwargs: Any) -> commands.Cog | None:
        """Remove a cog and unregister its scheduler job handlers."""
        cog = await super().remove_cog(name, **kwargs)
        if cog is not None:
            self.scheduler.unregister_handlers(cog)
        return cog

    async def on_scheduler_error(self, error: BaseException, job: Job | None) -> None:
        """Notify developers about an error of a scheduled job's handler (or of the scheduler itself)."""
        if not isinstance(error, Exception):
            return
        if job is None:
            embed = discord.Embed(color=0xFF8243, title="Scheduler Error")
        else:
            embed = discord.Embed(
                color=0xFF8243,
                title=f"Scheduled Job Error: `{job.kind}` #{job.id}",
                description=f"Attempt {job.attempts + 1}, due {clock.discord(job.due_at, 'f', 'R')}.",
            )
            fmt.add_mapping_field(
                embed,
                name="Job",
                mapping={"key": job.key, "user_id": job.user_id, "when": job.when, "rule": job.rule, **job.data},
            )
        await self.error_notification_manager.register(error, embed)

    # --- MANAGEMENT ---------------------------------------------------------------------------------------------------

    @override
    async def close(self) -> None:
        """Close the connection to Discord while cleaning up other open sessions and clients."""
        logger.info("{} is closing.", self.__class__.__name__)
        # first: running job handlers still need the connection to Discord and the database
        if (scheduler := getattr(self, "scheduler", None)) is not None:
            await scheduler.close()
        if (tz_manager := getattr(self, "tz_manager", None)) is not None:
            tz_manager.close()
        await super().close()
        if (log_notifier := getattr(self, "log_notifier", None)) is not None:
            await log_notifier.stop()  # before the session closes: it sends with it
        await self.pool.close()
        await self.session.close()

    @override
    async def on_message(self, message: discord.Message) -> None:
        """Listen to discord messages.

        By default, this is used for processing text commands.

        However, this bot does not support public text commands: all public users should use slash commands.

        There are a few dev-only text commands that are only allowed in my private hideout server.
        This listener makes sure of it.

        Note that this listener doesn't change behavior of other "on_message" listeners (e.g. in cogs),
        they will still listen to messages from all the guilds.
        """
        if message.guild and message.guild.id == const.Guild.hideout and not message.author.bot:
            await self.process_commands(message)

    # --- SHORTCUTS ----------------------------------------------------------------------------------------------------

    @property
    def owner(self) -> discord.User:
        """Bot's owner."""
        return self.bot_app_info.owner

    @override
    def webhook_from_url(self, url: str) -> discord.Webhook:
        """Shortcut to discord.Webhook.from_url with some filled args.

        The override adds some specific to discord bots arguments.
        """
        return discord.Webhook.from_url(url=url, session=self.session, client=self, bot_token=self.http.token)

    @property
    def community(self) -> discord.Guild:
        """Shortcut to community guild."""
        return self.get_known_guild(const.Guild.community)

    @property
    def hideout(self) -> discord.Guild:
        """Shortcut to hideout guild."""
        return self.get_known_guild(const.Guild.hideout)

    # --- TYPE FRIENDLY LOOKUPS (Kinda unnecessary but hey) ------------------------------------------------------------

    def get_known_guild(self, guild_id: int) -> discord.Guild:
        """Get known guild."""
        guild = self.get_guild(guild_id)
        if guild is None:
            msg = f"Guild {guild_id} not found in cache"
            raise LookupError(msg)
        return guild

    def get_text_channel(self, channel_id: int) -> discord.TextChannel:
        """Return the cached text channel with the given ID.

        Parameters
        ----------
        channel_id
            The ID of the channel to look up.

        Returns
        -------
        discord.TextChannel
            The matching text channel.

        Raises
        ------
        LookupError
            If no channel with this ID is in the bot's cache.
        TypeError
            If the channel exists but is not a ``discord.TextChannel``.
        """
        channel = self.get_channel(channel_id)
        if channel is None:
            msg = f"Channel {channel_id} not found in cache"
            raise LookupError(msg)
        if not isinstance(channel, discord.TextChannel):
            msg = f"Channel {channel_id} is {type(channel).__name__}, expected TextChannel"
            raise TypeError(msg)
        return channel

    def get_text_channel_or_test(self, channel_id: int) -> discord.TextChannel:
        """Return the cached text channel, or the dedicated testing channel if this is the test bot account.

        Parameters
        ----------
        channel_id
            The ID of the channel to look up on the production bot account.
        """
        return self.get_text_channel(const.TEST_CHANNEL_ID if self.test else channel_id)

    def get_role(self, guild_id: int, role_id: int) -> discord.Role:
        """Return the cached role with the given ID.

        Parameters
        ----------
        guild_id
            The ID of the guild containing the role.
        role_id
            The ID of the role to look up.

        Returns
        -------
        discord.Role
            The matching role.

        Raises
        ------
        LookupError
            If the guild or role is not in the bot's cache.
        """
        guild = self.get_guild(guild_id)
        role = guild.get_role(role_id) if guild else None
        if role is None:
            msg = f"Role {role_id} not found in guild {guild_id}"
            raise LookupError(msg)
        return role

    # --- TRANSPOSE X TO Y (Mainly to transpose to/from ``discord.File``, but some other types too) --------------------

    @staticmethod
    def str_to_file(string: str, filename: str = "file.txt") -> discord.File:
        """Convert ``str`` to ``discord.File``."""
        return discord.File(io.BytesIO(string.encode("utf-8")), filename=filename)

    @staticmethod
    def image_to_file(image: Image.Image, filename: str = "fromAluBot.png", image_format: str = "PNG") -> discord.File:
        """Convert ``PIL.Image.Image`` to ``discord.File``."""
        image_binary = io.BytesIO()
        image.save(image_binary, image_format)
        image_binary.seek(0)
        return discord.File(fp=image_binary, filename=filename)
