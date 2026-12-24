# Espace-Image

A FastAPI-based slideshow that serves a modern UI and a **Legacy UI** optimized for the iPad 2 (iOS 9.3.5). Ships as a containerized app with HTMX-powered interactions, calendar alarms, and weather widgets.

## ⚠️ Security Notice

**This application has NO built-in authentication.** It is designed for **internal-network-only deployment** on a trusted home or office network. See [SECURITY.md](SECURITY.md) for details and guidance on adding authentication if needed for LAN/internet exposure.

## Features

- **Photo Slideshow:** Rotates through user-uploaded images.
- **Legacy Mode:** Specialized frontend for iPad 2 (1024x768, no CSS Grid, resized images).
- **Calendar Alarms:** Integrates with iCloud Calendar and other ICS feeds to display pop-up alarms for events. All alarm logic is handled server-side using the [`icalevents`](https://icalevents.readthedocs.io/en/latest/) library for robust iCalendar parsing and recurrence support. The frontend displays rendered HTML fragments. See [ADR-2026-02-14-alarm-dataflow.md](docs/ADR/ADR-2026-02-14-alarm-dataflow.md) for architecture.
- **Weather:** Real-time weather widget.
- **Unified Index Refresh:** Weather and alarm UI updates are now driven by a single, configurable interval (default 5 minutes) via the `/components/index-refresh` endpoint. This interval is set in `app/main.py` and exposed to templates for both modern and legacy UIs.

## UI Update Mechanism

Weather and alarm widgets are refreshed together every 5 minutes (configurable) using a single HTMX poll to `/components/index-refresh`. This endpoint returns out-of-band fragments to update the relevant UI sections. The interval is set in `app/main.py` (`INDEX_UPDATE_INTERVAL_SECONDS`) and exposed to templates as `index_update_interval_seconds`.

Legacy and modern UIs both use this mechanism for consistent, reliable updates.

## Agentic Workflow

This project is also an experiment to explore agentic full stack development. We use vscode with copilot for code generation.

We adopted the ask (if necessary)/plan (GPT 4-1)/Implement (GPT 5-mini) loop.

The actual takeout is that GPT4.1 seems good for planing and explaining, but not so good for
coding. GPT-5-mini (with the [4.1 Beast Mode](https://raw.githubusercontent.com/github/awesome-copilot/main/agents/4.1-Beast.agent.md)) agent prompt is convincing.

### OpenCode CLI Setup

This repository is also configured for OpenCode/OpenCode CLI so it can reuse the same repo guidance authored for GitHub Copilot.

- Root discovery starts from `AGENTS.md`.
- Project configuration lives in `opencode.jsonc`.
- OpenCode loads the canonical repo guidance from `AGENTS.md`, `.github/AGENTS.md`, and `.github/copilot-instructions.md`.
- Repo-specific OpenCode agents live in `.opencode/agents/`.

Current OpenCode agents available in this repo:

- `beast-lite`
- `beast-mode-v3-1`
- `context-architect`
- `custom-agent-foundry-optimized`
- `jira-ticket-composer`
- `reviewer`
- `senior-cloud-architect`
- `task-planner`
- `task-researcher`

If you launch OpenCode from the repo root, it should pick up this configuration automatically.

## Calendar Parsing Migration

**Note:** As of 2026-02-10, all calendar event parsing and recurrence logic uses the [`icalevents`](https://icalevents.readthedocs.io/en/latest/) library. The previous `icalendar` dependency has been fully removed. See [TASK011](memory-bank/tasks/TASK011-migrate-icalendar-to-icalevents.md) for migration details.

**Recent Fixes (2026-02-17):**

- Fixed recurring event caching to preserve all occurrences (e.g., biweekly events now show all dates)
- Fixed all-day event timezone handling to display correct dates in negative UTC offset timezones
- See [ADR-2026-02-17](docs/ADR/ADR-2026-02-17-recurring-events-allday-timezone-fixes.md) for technical details

## Environment Variables

The application is configured via environment variables (see `.env.example` for all options). Key variables:

- `LOG_LEVEL`: Log verbosity (DEBUG, INFO, WARNING, ERROR, CRITICAL)
- `WEBAPP_DEBUG`: Enable debug mode (never enable in production)
- `TZ`: Timezone (IANA name, e.g., America/Toronto)
- `CALDAV_URL`: CalDAV server URL
- `CALDAV_USERNAME`: CalDAV username
- `CALDAV_PASSWORD`: CalDAV password
- `CALDAV_PROVIDER`: Optional provider hint (e.g., `icloud` for Apple-specific fixes)
- `CALDAV_CALENDAR`: Exact calendar URL/path to select
- `CALDAV_SYNC_ENABLED`: Enable/disable CalDAV sync (default: true)
- `CALDAV_DISABLE_HTTP3`: Attempt to disable HTTP/3 for CalDAV client (default: false)
- `CALDAV_CONNECT_TIMEOUT_SECONDS`: CalDAV connect timeout (default: 20)
- `CALDAV_READ_TIMEOUT_SECONDS`: CalDAV read timeout (default: 60)
- `CALDAV_MAX_RETRIES`: CalDAV fetch retry attempts (default: 5)
- `CALDAV_VERIFY_SSL`: Verify SSL for CalDAV (default: true)
- `BACKGROUND_SYNC_DELAY_MINUTES`: Delay between syncing calendar sources (default: 0)
- `BACKGROUND_SYNC_DEFAULT_MINUTES`: Default background sync delay (default: 120)

All variables can be set in a `.env` file or passed via Docker Compose.

## Quick Start (Local)

Requirements: Python 3.13+, [uv](https://docs.astral.sh/uv/) installed.

1) Install dependencies

```bash
uv sync --dev
```

1) Run the app

```bash
uv run uvicorn app.main:app --reload
```

## Testing

```bash
uv run pytest tests/ -v --cov=app --cov-report=xml
```

All current tests are unit/integration; no Docker build test is required.

## Espima CLI

The project provides an `espima` command for database and CalDAV workflows.

Initialize database tables and seed default rows:

```bash
uv run espima db init
```

Apply Alembic migrations:

```bash
uv run espima db migrate
```

List calendars from a CalDAV account:

```bash
uv run espima caldav list --url <caldav-url> --username <user> --password <pass>
```

Add a calendar source using one selector (`--guid`, `--index`, or `--name`):

```bash
uv run espima caldav add --index 1 --url <caldav-url> --username <user> --password <pass>
```

Run calendar sync:

```bash
uv run espima caldav sync
```

Find the important part of each photo, used to crop the slideshow. New uploads are analyzed
automatically, and the app analyzes older photos in the background at startup; `--force` redoes
every photo:

```bash
uv run espima media analyze [--force]
```

### Code Quality & Validation

Lint and validate HTML, CSS, and JavaScript:

```bash
# Run all validators (HTML, CSS, JS)
npm run lint

# Run individual validators
npm run lint:html  # Validate HTML structure and accessibility
npm run lint:css   # Validate CSS syntax and browser compatibility
npm run lint:js    # Validate JavaScript syntax and compatibility

# Auto-fix CSS and JavaScript issues
npm run lint:fix
```

Python code is linted with Ruff:

```bash
# Check Python code
uv run ruff check .

# Auto-format Python code
uv run ruff format .
```

## CI/CD Pipeline

The project uses GitHub Actions for continuous integration and deployment:

### Automated Checks

Every push and pull request triggers:

- **Python Linting**: Ruff checks code style and formatting
- **Frontend Validation**: HTML, CSS, and JavaScript linting
  - HTML structure and accessibility (WCAG 2.1)
  - CSS syntax and browser compatibility (iOS 9.3+)
  - JavaScript ES5/ES6 compliance and compatibility
- **Unit Tests**: pytest with coverage reporting
- **Security Scanning**: Trivy vulnerability scanner
- **Docker Build**: Validation of container build

### Manual Validation

Run the same checks locally before pushing:

```bash
# Python checks
uv run ruff check .
uv run ruff format . --check

# Frontend checks
npm run lint

# Run tests
uv run pytest tests/ -v --cov=app
```

All checks must pass before merging to `main`.


## Docker

### Try the app

In VS Code, run **Tasks: Run Task** → **docker: try the app**. It builds the image and serves the app on
<http://localhost:8080> (upload photos at <http://localhost:8080/admin>). The data lives in its own
`espace-image-try` volume, separate from `./data`, and is kept between runs.
`docker volume rm espace-image-try` resets it.

### Using Docker Compose

The recommended way to run Espace-Image in production is with Docker Compose. All environment variables from `.env` are automatically passed to the container. You can override any variable in the `docker-compose.yml` or your own `.env` file.

```bash
docker-compose up --build
```

### Using Docker CLI

Build the image:

```bash
docker build -t espace-image:latest .
```

Run the container (set env vars as needed):

```bash
docker run -d \
  --name espace-image \
  -p 8000:8000 \
  -v ./data:/app/data \
  --env-file .env \
  --restart unless-stopped \
  espace-image:latest
```

The app listens on `http://localhost:8000` and mounts `./data` for uploads.

### Using espima in Docker

Run the `espima` CLI against the project inside the container:

- One-off run (build image first if necessary):
```bash
docker compose run --rm web espima --help
# or run a specific command
docker compose run --rm web espima db migrate
```

- Against a running container (recommended when the service is up):
```bash
docker compose exec web espima db migrate
# or
docker exec -it espace-image espima caldav list
```

- Open an interactive shell in the container and run the CLI manually:
```bash
docker compose exec web sh
# then inside container:
espima --help
# or
python -m espima.cli db migrate
```

Notes: the Compose service is named `web` and the container name is `espace-image`.
If `espima` cannot locate `alembic.ini`, run the migrate command from the repository root inside the container or use the `python -m espima.cli` entry which locates the repo root.
