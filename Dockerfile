# syntax=docker/dockerfile:1
# AluBot's image. GitHub Actions builds it for the VPS (.github/workflows/deploy.yml); in dev, `make docker`.
# Both pass the `shared` build context, a checkout of Shared-Bot-Utilities next to this repository, which plain
# `docker build` needs too: `--build-context shared=../Shared-Bot-Utilities`.

ARG PYTHON_IMAGE=python:3.15-slim-trixie

# --- builder: installs the dependencies into a virtual environment ----------------------------------------------------
FROM ${PYTHON_IMAGE} AS builder

# uv itself, copied from its official image (pinned, so a new uv can't change a build by surprise)
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/uv

# steamio and jishaku are installed from git repositories, so the build needs git;
# some packages (e.g. lru-dict, aiohttp) have no wheels for Python 3.15 yet and are compiled from C, so it needs gcc too.
# Both stay in this stage: the final image only gets the finished venv.
RUN apt-get update \
    && apt-get install --no-install-recommends --yes git build-essential \
    && rm -rf /var/lib/apt/lists/*

# compile to .pyc now, so the bot doesn't do it on every start; copy files out of uv's cache (it's a mount, see below)
# instead of linking to them; use the image's Python, never download one
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=0

# The same layout as on disk: uv.lock finds shared at `../Shared-Bot-Utilities`.
WORKDIR /app/AluBot

# 1) The third-party dependencies, which rarely change. Only pyproject.toml and uv.lock are mounted (not copied),
#    so this layer is rebuilt only when they change; the cache mount keeps downloaded wheels between builds.
#    `--frozen`: installs from uv.lock without checking it against shared's pyproject.toml, which isn't here yet.
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    uv sync --frozen --no-dev --no-install-project --no-install-package shared-bot-utilities

# 2) shared, which changes often. `--no-editable` installs it into the venv as a regular package,
#    so the final image needs only the venv, not shared's sources. `--locked` fails if uv.lock is out of date.
COPY --from=shared pyproject.toml README.md LICENSE /app/Shared-Bot-Utilities/
COPY --from=shared src /app/Shared-Bot-Utilities/src
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    uv sync --locked --no-dev --no-install-project --no-editable

# --- commits: the latest commits, for `shared.gh` (the "is up" post to #spam) -----------------------------------------
# The image has no .git, so the commits go into a text file: the `origin` URL, then the last 10 commits as
# hash, time and title, separated by \x1f. .git is only mounted here, never copied into the image.
FROM builder AS commits
RUN --mount=type=bind,source=.git,target=/tmp/repo/.git \
    { git -c safe.directory='*' -C /tmp/repo remote get-url origin \
    && git -c safe.directory='*' -C /tmp/repo log -10 --format='%H%x1f%cI%x1f%s'; } > /commits.txt

# --- runtime: the venv and the bot's code, no uv, git or build leftovers ----------------------------------------------
FROM ${PYTHON_IMAGE}

# links the image on ghcr.io to this repository (its page, README and permissions)
LABEL org.opencontainers.image.source=https://github.com/Aluerie/AluBot

WORKDIR /app/AluBot
# the venv's `python` links to /usr/local/bin/python3.15, which this image has too, since both stages use the same base
COPY --from=builder /app/AluBot/.venv .venv
COPY assets assets
COPY migrations migrations
COPY src src

# the venv first on PATH, so `python` below is the venv's (not `uv run`: the bot is the container's main process);
# unbuffered output, so log lines reach `docker logs`/journald right away;
# a traceback in the log when the process dies of a fatal error (a segfault in a C extension), not only exit code 139;
# the health file that `shared.runtime` touches every 10 s once the bot is ready
ENV PATH=/app/AluBot/.venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONFAULTHANDLER=1 \
    BOT_HEALTH_FILE=/tmp/healthy

# Not root. On the VPS, compose runs it as `ubuntu` (1001) instead, for PostgreSQL's peer authentication.
USER 1000:1000

# Healthy while the health file is fresh. The bot gets ready in about 40 s (Discord, Steam); 3 minutes of grace
# (`start-period`); a frozen event loop stops the touches, and the bot then exits by itself (exit code 70).
HEALTHCHECK --interval=30s --timeout=5s --start-period=180s --start-interval=5s --retries=3 \
    CMD test $(( $(date +%s) - $(stat -c %Y /tmp/healthy) )) -lt 60

CMD ["python", "src/main.py"]

# What changes with every commit, last, so it doesn't rebuild the layers above: the latest commits (see the `commits`
# stage), and the commit the image was built from as a label, for LalaBot's /versions (the deploy passes it).
# Every commit makes a new image, so the deploy restarts the bot on every push, docs-only ones too.
COPY --from=commits /commits.txt commits.txt
ARG GIT_COMMIT=unknown
LABEL org.opencontainers.image.revision=$GIT_COMMIT
