# 💜 AluBot

Aluerie's personal multipurpose Discord bot, built on discord.py. Code is in `src/`: the bot class in `src/core/`,
extensions in `src/ext/<category>/` (`community`, `dev`, `public`), SQL migrations in `migrations/`
(the `alubot` schema). User-facing docs are in the GitHub wiki (`AluBot.wiki/`).
It installs `Shared-Bot-Utilities` from the sibling folder `../Shared-Bot-Utilities` (the `shared` package).

## 🛠️ Commands

- `make ruff` runs the linter and format check, `make ty` the type checker, `uv run pytest` the tests.
  Run all three before committing: the deploy runs them and stops on any failure.
- `tests/test_sql.py` prepares every SQL query against a database built from the migrations. It only runs when
  `SQL_CHECK_POSTGRES` is set; in dev, LalaBot's `dev-db` works (`postgresql://postgres:<password>@localhost:5433/postgres`).
- `make run` starts the bot with the test account and only the extensions listed in `src/subset.py`
  (copy `src/subset.example.py`); `make ride` loads every extension.
- `make help` lists the rest (Docker in dev, VPS status and logs).

## 🚀 Deploy

A push to `main` deploys (`.github/workflows/deploy.yml`): lint, types, an import of every extension and the tests,
then an arm64 image to `ghcr.io/aluerie/alubot`, then `docker compose up` on the VPS. A broken commit never deploys,
but a passing one goes live right away. CI clones `Shared-Bot-Utilities` from GitHub's `main`,
so push a change there before the bot change that needs it.

## 📐 Conventions

- Commits use [gitmoji](https://gitmoji.dev/): a Unicode emoji, then a short imperative summary,
  e.g. `✨ Add birthday reminders`, `🐛 Fix the timezone autocomplete`.
- Slash commands, groups and context menus: the description starts with a fitting emoji
  (`"""⏰ Set a reminder: I'll ping you when the time comes."""`), within Discord's 100-character limit.
- Replies that show someone's own data (their reminders, the result of editing them, their errors) are ephemeral.
  Anything others need to see or click stays public. Say "only you see it", not "private".
- Logging is loguru with `{}` placeholders, not `%s`. Exceptions and their policy live in `shared.errors`.
- Silence a ruff rule by name, not by code: `# ruff: ignore[blind-except]`, not `# noqa: BLE001`.
- Where the bot runs is "dev" (the dev machine) or "prod" (the VPS, `BOT_ENV=prod`). Don't write "at home".
