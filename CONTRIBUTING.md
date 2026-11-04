# Contributing to GS Crawler

## Local Development Setup

### Prerequisites

- Docker Desktop (with Docker Compose v2)
- Python 3.13+ (for running tests without Docker)
- Git

### Quick Start

```bash
# 1. Clone the repository
git clone https://github.com/MachMitGoslar/gs_crawler.git
cd gs_crawler

# 2. .env from the template, with your UID/GID (id -u / id -g), a Postgres password and the secrets
cp .env.example .env

# 3. First-time setup (output folders, base image of 068)
./scripts/dev.sh setup

# 4. Start the Temporal stack (workers, Temporal, UI) and 068
./scripts/dev.sh up

# 5. View logs, or open the Temporal UI at http://localhost:8080
./scripts/dev.sh logs
```

### Development Commands

| Command | Description |
|---------|-------------|
| `./scripts/dev.sh setup` | First-time setup - output folders, base image of 068 |
| `./scripts/dev.sh up` | Start the Temporal stack and 068 |
| `./scripts/dev.sh down` | Stop all containers |
| `./scripts/dev.sh logs` | Follow all logs |
| `./scripts/dev.sh logs <service>` | Follow logs for specific service |
| `./scripts/dev.sh build` | Rebuild all containers |
| `./scripts/dev.sh ps` | Show running containers |
| `./scripts/dev.sh test` | Run scraper tests (no Docker needed) |
| `./scripts/dev.sh shell <service>` | Open shell in container |
| `./scripts/dev.sh restart` | Restart all containers |

### Testing Without Docker

For faster iteration on scraper configs, you can test without Docker:

```bash
# Test a single config
./scripts/test-scraper-local.sh 002_gz

# Test all configs
./scripts/test-all-configs.sh
```

This runs the Python scraper directly and outputs to `test_output/`.

Custom crawlers run through the same activity as in the worker (same environment, secrets, output check):

```bash
python3 scripts/test-crawler.py 027_erster_freitag   # one crawler
python3 scripts/test-crawler.py --custom             # all custom crawlers
./scripts/temporal-smoke-test.sh                     # fresh stack, first run of every crawler
```

### Adding a New Crawler

#### Option 1: Config-Driven (Recommended for simple scrapers)

```bash
# Interactive wizard
./scripts/add-crawler.sh

# Or manually create a YAML config in crawler_configs/simple/
```

See [crawler_configs/schema.md](crawler_configs/schema.md) for config format.

#### Option 2: Custom Script (For complex scrapers)

1. Create directory `docker_instances/XXX_name/` with a `script.py` (plus templates/assets it needs)
2. Write output to `os.environ["OUTPUT_DIR"]` (the crawler's own folder, public at `/crawler/<id>/`); secrets come
   from the environment, `requests`/`bs4`/`lxml` are available (`media` workers also have Pillow/imageio)
3. Add the crawler to `crawlers.yaml` with `schedule`, `expected_files` as `<id>/<file>`, `runtime: temporal` and a
   `worker` group that fits its risk (see [docs/HARDENING.md](docs/HARDENING.md#temporal))
4. Register it in `SCRIPT_CRAWLERS` in `temporal/scraper/crawlers/__init__.py` (options: script name, assets,
   extra env, secrets by name)
5. Run `./scripts/generate-all.sh` and `python3 scripts/test-crawler.py <id>`

### Project Structure

```
gs_crawler/
├── temporal/
│   ├── scraper/              # Worker code (workflows, activities, schedules, health check) + Dockerfile
│   └── compose.template.yaml # Infrastructure part of compose.temporal.yaml
├── base_images/
│   ├── generic_scraper/      # Config-driven scraper engine (copied into the worker image)
│   ├── python_basic_crawler/ # UI kit and helpers.py for custom scripts (copied into the worker image)
│   └── flask_monitor/        # Base image of 068_altstadtfest
├── crawler_configs/          # YAML configs for the generic scraper
│   ├── simple/               # Simple BeautifulSoup scrapers
│   └── tschuessschule/       # Nested structure scrapers
├── docker_instances/         # Custom crawler scripts (run in the workers); 068 still a container
├── scripts/                  # Development scripts
├── httpdocs/crawler/         # Output directory (gitignored)
├── compose.temporal.yaml     # Temporal stack: workers per group, Temporal, UI (generated)
├── compose.dev.yaml          # Local build of the remaining container (generated)
└── compose.yaml              # Production, remaining container (generated)
```

### Ports

| Port | Service |
|------|---------|
| 8080 | Temporal UI |
| 7233 | Temporal API |
| 5016 | Altstadtfest API |

### Output Files

Crawler output is written to `httpdocs/crawler/<id>/` (create the folders with `./scripts/init-output-dirs.sh`, `dev.sh` does it for you). This directory is:
- Mounted per crawler into the worker of its group
- Gitignored (not committed)
- Checked hourly for freshness by the `health-check` schedule (Temporal UI)

### Troubleshooting

#### "Base images not found"
Run `./scripts/dev.sh setup` to build base images locally.

#### A crawler run is red
Open the run in the Temporal UI (http://localhost:8080) or check `./scripts/dev.sh logs crawler_worker_<group>`

#### Changes not reflected
Scripts and worker code are baked into the worker image; schedules and times are read when a worker starts:
```bash
docker compose -f compose.temporal.yaml up -d --build crawler_worker_<group>
```

### Code Style

- Python: Follow existing patterns in the codebase
- YAML configs: Use 2-space indentation
- Commit messages: Use conventional commits (feat:, fix:, chore:, etc.)

### Pull Request Process

1. Create a feature branch from `main`
2. Make your changes
3. Test locally with `./scripts/dev.sh test`
4. Push and create a PR
5. CI will run automated tests
