# 📝 Todo

- [ ] Check that the invite link's permissions cover every AluBot feature. The list lives in `invite_link` in `src/core/bot.py` and has to match the Guild Install permissions in the Developer Portal (Installation page). Example: `guild.edit(invites_disabled=True)` failed with 403 Missing Permissions because the link doesn't request Manage Server.
- [ ] Read code from repositories in D:/CODE/_YOINK and simply try to learn the best ideas.
- [ ] **~March 2027:** check which Steam endpoint lists Dota 2 news first. `src/ext/community/dota_news.py` polls three of them every minute and saves when each one first listed each post in the `dota_news` table. It also saves when SteamDB's post arrived (`dota_news_steamdb`) and when Steam's own push reached Dota2Bot (`dota_news_steam_client`, forwarded with `NOTIFY`). Both are measure-only: nothing is sent from them. Compare the delays, then keep the fastest endpoint (and maybe a second one as a backup) and drop the rest:

  ```sql
  SELECT n.title, n.sent_from,
         n.events_api_seen_at - n.posted_at AS events_api,
         n.rss_seen_at - n.posted_at AS rss,
         n.news_api_seen_at - n.posted_at AS news_api,
         s.seen_at - n.posted_at AS steamdb,
         c.seen_at - n.posted_at AS steam_client
  FROM alubot.dota_news n
  LEFT JOIN alubot.dota_news_steamdb s USING (announcement_gid)
  LEFT JOIN alubot.dota_news_steam_client c USING (announcement_gid)
  ORDER BY n.posted_at DESC;
  ```

  A NULL means that endpoint never listed the post, or it was failing at the time (look for "polling ... failed" warnings in the logs). SteamDB rows with a NULL `announcement_gid` had a link the regex couldn't read: check their `content` and fix `ANNOUNCEMENT_URL_REGEX`. SteamDB gets a head start of up to a minute, since it's timed to the second while the polls run once a minute. If it's ahead by more than that, it knows a trick worth looking into. An all-NULL `steam_client` column means the push never came: check Dota2Bot's startup log for "isn't in the Dota 2 group". If the push turns out to be fastest, make it a sender too, not just a timer.

## 📥 From Super Productivity (outdated, probably prune me, please)

- [ ] AluBot: help - is there any point, pagination - yoink check

### 🔥🔥🔥NEW

- [ ] Cache
- [ ] Table of Content in role messages - bring it to the bottom since this is where the channel opens
- [ ] Mimic: Manage Mic Message with buttons on message ?

### 🗄️ OLD

- [ ] 🟦Pagination Redesign
  - [ ] search pagination in d.py server - Soheab gist: maybe rework your paginator a bit so we don't have to do double subclass every time we want something with a weird `self.menu.something` for second subclass
- [ ] Complete error handlers
- [ ] check where member on ban triggers
- [ ] rename ctx_ntr into destination there with Messageable | Interaction type hint
- [ ] Check out pillow memory leak
- [ ] TooManyArguments
- [ ] maybe like restyle our discord bot in a way that cogs are separated by the fact that we use this or that pulsefire client so we dont have these ridiculous initialize functions
- [ ] reformat reminder message itself (/remind set) - idk use fields, it looks unorganized now. Also footer doesn't have a quote
- [ ] change exc_manager mention thing to channel_id and maybe remove extra stuff just as in if self.bot.test
  - [ ] check register_error everywhere now that I plain cut self.bot.test out
- [ ] maybe edit with opendota and what's available when stratz fails ? their unparsed info is at least something
- [ ] Logging in community - give actions avatars like edit: crayon emoji
- [ ] add icons to champ abilities (keep the letter)
- [ ] Decide if we use Me / Owner / Dev / Irene / Aluerie to denote variables and ids about me
- [ ] maybe projects command so we can start twitch bot too via slash commands
- [ ] we might need to think colouring of excep[tions, maybe thumbnails images, maybe idk channels - it's kinda not super obvious where the exception comes from with just one look (from where as in what bot - twitch or discord)
- [ ] Pillow learning
  - [ ] <https://discord.com/channels/336642139381301249/1313831598696697909/1313962714229506148>
- [ ] make a command that would tell you the time in specific city/timezone
- [ ] Unify all on error garbage please
  - [ ] Task?
- [ ] Reduce Ephemeral=True - it's very inconvenient for what it wants
- [ ] bot counters
- [ ] we need to inherit the git pull strategies so things like mimic messages don't reset
- [ ] <https://discord.com/channels/336642139381301249/1413389261083906149/1413389261083906149>
- [ ] 🐴Switch /schedule to Liquipedia API
  - [ ] (new updated link) <https://liquipedia.net/api#api-site-contact> send them a request for api data after we tidy up the repository
  - [ ] <https://docs.google.com/forms/d/e/1FAIpQLSfXaJMw7mvKfTyCTQPIf2cQ3Rn-Zum9Vn-b86PiyCjkunUSFQ/viewform>
  - [ ] in their server rules channel
  - [ ] pins in their API server
  - [ ] <https://liquipedia.net/api-terms-of-use>
  - [ ] <https://liquipedia.net/commons/Liquipedia:API_Usage_Guidelines>
  - [ ] <https://www.mediawiki.org/wiki/API:Get_the_contents_of_a_page>
  - [ ] ⚠️Before submitting make sure your README page is all cool and updated
  - [ ] update dota 2 fpc picture
  - [ ] update league fpc picture
  - [ ] feature list
  - [ ] remove invite link and all the shields garbage
  - [ ] make sure all files/folder have a nice emoted commit
  - [ ] Sort out issues/project
  - [ ] maybe library aoiwiki is good for liquipedia api ? Idk how it works
- [ ] Tag soheab paginator v2
- [ ] ⭐Starboard so we can kick Carl-bot
  - [ ] maybe just restrict using it any channels
- [ ] Work on reminders
  > - [x] Timer manager
  > - [x] Add timezones version
  >   Either wait for 3.9 or try yourself
  > - [x] Solve warnings in `reminders.py`
  > - [ ] Redesign view and semantics idk
  > - [ ] Make as much docs as possible
  > - [x] Check how new Error Handler gonna interact with it
  > - [ ] `$remind me` if we are taking the route of having both text and slash commands
  > - [ ] autocomplete for id in remove or something
  > - [x] I guess we should try using tasks() so we have error decorator bcs why not (idk where exactly)
  > - [ ] Quick snooze Button so we dont have to use modal
  >
  > Turn old cogs into same thing
  > - [ ] twitch name check dota/lol
  > - [ ] Birthdays
  > - [ ] Timers
  >   - delete unused constants from `.utils.vars` when you are done with it.
  >   - do not forget its relation with rules as well but that's not a big deal
  > - [x] Try events solution for our good old Dota problem "on_events"
  > - [ ] maybe self mute ?
  > - [ ] Periodic reminders ?! Every 1 hour. Maybe it should be more like timers functionality but idk, the point is to make it available for plebs. However it can be spammed if it's remind me every second. Idk
  >
  > Extra
  > - [ ] Think o some "exclusive" features so we dont look too weird yoinking the code :D but the code s real good tho
  - [ ] Can we check list of listeners ? in our check if it's loaded thing
- [ ] Research uvloop usage in here <https://github.com/AbstractUmbra/Mipha/blob/main/bot.py> and overall in the whole project
- [ ] fix material icon folders
- [ ] Cogs to work on
  - [ ] Community.logger
  - [ ] Community.moderation - remove mute command (?) and just leave warn command I guess. Convert them to slash commands
  - [ ] StatsVoiceChannels - idk maybe merge with emote stats or something
  - [ ] suggestions - add counters table i guess
  - [ ] twitch notifications - isn't Asyncio,Event a solution to our problems
  - [ ] welcome - pause command
  - [ ] code_run - remove because we have jsk ? not sure how to give it mentions thing without much copypaste.
  - [ ] reload - combine it with control ? also make reload into a slash command
- [ ] Try to experiment with /reminder set output
  - [ ] Clean text (no embed)
  - [ ] LayoutView thing
  - [ ] Embed
  - [ ] Try to play with font size in embed
  - [ ] change tooltip for "when" argument in remind set
- [ ] ⌚Timers potential issues/desires
  - [ ] If timer is fired without cog loaded = nothing will happen
  - [ ] if there is an error in the event = the timer just gonna disappear
  - [ ] I feel like there is more convenient way for periodic timers instead of just create new timer, but there are a lot of problems with all ideas
  - [ ] maybe make timers be related to cogs so if cog isn't loaded - it doesn't fire
  - [ ] RELOAD NEEDS RESCHEDULE IN CYURRENT SKIP IDS SOLUTION
- [ ] 🦢 AluBot
  - [ ] Add the reputation points on reply
  - [ ] find a better name for either utils bases or base in root
  - [x] bring back patch checkers but make some concurrency comparing so only the earliest news post gets posted
  - [ ] it didnt error out when i used $valve devs or just $valve
  - [ ] also fix help command as in valve sodifj doesnt show anything
  - [ ] reminders maybe dont embed initial mesage
  - [ ] on_audit_log_entry_create\
  - [x] remove feedparser in favour of xml i guess
- [ ] 🐬AluBot:  Lazy Code
  - [ ] check if all session.get have condition `if response.ok`. Add it if it's missing, possibly with errors.ResponseNotOK
  - [ ] Delete unused database tables like completely
- [ ] /profile picture ; / profile banner commands as png jpg webp too
- [ ] message count should be separate var because we clean up the database from users
- [ ] /colour should accept members/roles to show their colour info
- [ ] rename timedelta human and div one to something better like fmt_timedelta_div _precise and also add full words for the latter (like we have at irenesbot)
- [ ] 🪵Logging via webhook decisions
  - [ ] If we do some eloquent decision about how logs should be written - then make etiquette.md in /docs explaining it
  - [ ] I don't like that Dota 2 FPC logs use markdown-flavoured text in logs, but idk how to solve it and have normal text in alubot.log and markdown for discord webhook
  - [ ] ^^^ maybe like create a second webhook in the channel;
  - [ ] filter out edit_dota_log from logger via webhook
  - [ ] make a function that sends both log and message via webhook
  - [ ] another option is to make regex add the stratz.com markdown to edit logs

### ⏰⏰⏰ NEW LATER

- [ ] Create feature where the bot does NQN thing with my 7TV emotes (it should add them to discord bot emotes - there are 2k slots)

## 🎡 TASKS FOR ALL MY BOTS (ALUBOT IREBOT LALABOT DOTA2BOT SHARED)

- [ ] Better logging
- [ ] Double check if we can improve Exception handling (look in D:\CODe\Yoink)
- [ ] Docs: dev-docs folder maybe with some GitHub pages that explain how everything works (for 4 bots and shared utils)
- [ ] Docs: rst-docs with user facing docs (for 4 bots and shared utils)
- [ ] Review everything and file by file
- [ ] Docstrings
- [ ] Emoji double check
- [ ] Maybe write Claude.md ? Would it be useful ?
- [ ] Is DevContainer worth it?
- [ ] A little bit less load on git-actions - I'm afraid my free accounts can hit limits if we keep adding actions - maybe reduce frequency
