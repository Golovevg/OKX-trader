# Docker deployment — v0.2.2 (Intel Mac mini)

Research and local paper simulation only. No exchange keys or real order API.
The Docker image contains Python 3.12 and the complete v0.2.0 baseline plus
container deployment files. The base image tag is not pinned to a digest.

## Mac setup

Install Docker Desktop for Intel on a supported macOS version and start it.
Docker Desktop licence: check that your use qualifies for the free tier.
For an older unsupported macOS version, select a compatible supported runtime
before proceeding. The Dockerfile targets Linux/amd64 through Compose.
Run from a clean checkout of the v0.2.2 release or its extracted archive:

```sh
docker version
docker compose version
mkdir -p workspace/{config,data,logs,paper_state}
export OKX_UID=$(id -u) OKX_GID=$(id -g)
docker compose config --quiet
docker compose build research
docker compose run --rm --workdir /app research -m unittest discover -v
```

The build executes the offline suite before completing. The application runs
as the host UID/GID in Compose, without extra capabilities; it writes only to
workspace and temporary storage. If bind mount permissions or locking fail,
stop and diagnose; do not start a second writer or make files world-writable.
The directory is not sent in the build context and is ignored by Git.

## Historical data — first connectivity test

```sh
docker compose run --rm research /app/batch_history.py \
  --start 2026-12-01 --end 2026-12-02 --directory data --assets BTC --markets SWAP
docker compose run --rm research /app/okx_reference.py instruments --type SWAP --out data/swap_specs.json
docker compose run --rm research /app/okx_reference.py funding \
  --instrument BTC-USDT-SWAP --start 2026-12-01 --end 2026-12-02 --out data/btc_funding.json
```

Inspect results and coverage before requesting all seven assets and both
markets. Repeat identical download arguments to resume. Real historical data,
calendar completeness, mark prices and historical specifications are not
certified. The REST API may not cover the full 2021–2026 interval.

```sh
cp research_manifest.example.json workspace/research_manifest.json
# Edit the manifest to reference the validated datasets and assumptions.
docker compose run --rm research /app/research_cli.py \
  --manifest research_manifest.json --out logs/research.json
docker compose run --rm research /app/analyst.py --result logs/research.json
```

## Optional local paper dashboard

This is not OKX Demo Trading. Generate a fresh configuration using public
specifications; do not manually assert verification. Existing configurations
are not overwritten by refresh. Review the resulting file before starting.

```sh
docker compose run --rm research /app/paper_dashboard.py \
  --config /app/paper_config.example.json --refresh-specs-out config/paper_config.json
docker compose run --rm research /app/paper_console.py \
  --config config/paper_config.json --validate
docker compose --profile paper up -d paper
docker compose --profile paper ps
docker compose --profile paper logs --tail=100 paper
```

Open http://127.0.0.1:8765 on the Mac. The service binds to all container
interfaces but publishes only to the Mac's loopback interface. Host header and
form-token checks remain enabled; this is a trusted-local-only interface, not
an authenticated remote service. Do not expose it on a LAN or the internet.
Entries start paused; polling uses public market data. Existing checkpoints
are restored fail-closed, and protective simulated exits may still occur on
valid quotes. The healthcheck measures HTTP liveness, not market connectivity.
Docker restart policy retries failures three times; it does not guarantee
startup after a host reboot. Do not run native paper processes against the same
state directory; the launcher lock guards only cooperating Docker launchers.

```sh
docker compose --profile paper stop paper
# Preserve workspace before replacing the application release.
docker compose --profile paper down
```

The image deliberately excludes PostgreSQL, optional Streamlit dependencies,
networked Telegram and LLM providers, and all secret credentials. The existing
paper dashboard uses the standard library and local state, not the PostgreSQL
admin interface. Those integrations require separate configuration and tests.
No unattended real trading, automatic trading-parameter change or production
readiness is claimed.
