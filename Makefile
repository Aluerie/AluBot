include .env

# Recipes are PowerShell, on every OS.
ifeq ($(OS),Windows_NT)
    SHELL := pwsh.exe
else
    SHELL := pwsh
endif
.SHELLFLAGS := -NoProfile -Command

# Removes `make[1]: Entering directory 'D:/CODE/AluBot' messages` https://stackoverflow.com/a/71371359/19217368
# Allowing for nested makes without annoyance of that message.
MAKEFLAGS += --no-print-directory
# SSH destination of the VPS: a `Host` alias from ~/.ssh/config or user@host.
# Override it per command, e.g. make logs VPS=ubuntu@1.2.3.4, or with a VPS environment variable.
VPS ?= vps

.PHONY: run
.SILENT: run
run:  # ▶️ Run the bot in the subset-mode, with test account
	uv run src/main.py --subset-mode --test-account


.PHONY: ride
.SILENT: ride
ride:  # 🏇 Run the bot fully, with test account
	uv run src/main.py --test-account


.PHONY: docker
.SILENT: docker
docker:  # 🐳 Build and run the bot in Docker on the dev machine, against the dev-db (Ctrl+C stops it)
	docker compose -f compose.yml -f compose.dev.yml up --build


.PHONY: sync
.SILENT: sync
sync:  # 📦 Install dependencies
	uv sync --all-extras


.PHONY: update
.SILENT: update
update:  # ⬆️ Update dependencies
	uv lock --upgrade
	make sync
	prek autoupdate


.PHONY: ruff
.SILENT: ruff
ruff:  # 🧹 Run the Ruff's linter
	uv run ruff check $(sources)
	uv run ruff format --check $(sources)


.PHONY: ty
.SILENT: ty
ty:  # 🏷️ Run typechecker (ty)
	uv run ty check .

.PHONY: scp
.SILENT: scp
scp:  # 📤 Copy .env to the VPS
	scp .env $(VPS):~/AluBot/.env
# 	scp -i "${SSH_PRIVATE_KEY}" .env ${SSH_USERNAME}@${SSH_HOST}:~/AluBot/.env


.PHONY: logs
.SILENT: logs
logs:  # 📜 Follow the bot's log on the VPS live (Ctrl+C to stop)
	ssh -t $(VPS) journalctl -t alubot -f


.PHONY: status
.SILENT: status
status:  # 🩺 Show whether the bot's container is running and healthy on the VPS
	ssh $(VPS) docker ps --all --filter name=^alubot$$


.PHONY: restart
.SILENT: restart
restart:  # 🔄 Restart the bot's container on the VPS
	ssh $(VPS) docker restart alubot
