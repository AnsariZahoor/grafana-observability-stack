# Grafana Observability Stack

A local observability stack using Grafana, Prometheus, Loki, and OpenTelemetry — with a demo FastAPI app that generates structured logs.

## Architecture

```
FastAPI App ──OTLP gRPC──▶ OTel Collector ──▶ Prometheus (metrics)
                                           ──▶ Loki (logs)

Grafana ◀── queries ── Prometheus
        ◀── queries ── Loki
```

## Services

| Service | Port | Description |
|---------|------|-------------|
| FastAPI App | `8080` | Demo app generating structured JSON logs |
| OTel Collector | `4317` (gRPC), `4318` (HTTP), `8889` (metrics) | Receives OTLP, exports to Prometheus & Loki |
| Prometheus | `9090` | Metrics storage & querying |
| Loki | `3100` | Log aggregation |
| Grafana | `3000` | Dashboards & visualization |

## Quick Start

```bash
docker compose up -d --build
```

Wait for all containers to be healthy, then open:

- **Grafana**: http://localhost:3000 (admin / admin)
- **Prometheus**: http://localhost:9090
- **FastAPI App**: http://localhost:8080

## Generate Traffic

Single requests:

```bash
curl http://localhost:8080/order
curl http://localhost:8080/checkout
curl http://localhost:8080/login
curl http://localhost:8080/logout
curl http://localhost:8080/error
```

Burst traffic using the included script:

```bash
# Default: 10 rounds, 0.5s delay
./burst.sh

# Custom: 50 rounds, 0.2s delay
./burst.sh http://localhost:8080 50 0.2

# Heavy burst
./burst.sh http://localhost:8080 200 0.1
```

Or trigger a batch of random actions in a single call:

```bash
curl http://localhost:8080/simulate
```

## API Endpoints

| Endpoint | What it does |
|----------|-------------|
| `GET /` | Health check with uptime |
| `GET /order` | Simulates order placement (10% failure rate) |
| `GET /checkout` | Simulates checkout flow (5% abandonment) |
| `GET /login` | Simulates user authentication with MFA, IP, roles |
| `GET /logout` | Simulates logout with session stats |
| `GET /error` | Triggers a simulated unhandled exception |
| `GET /simulate` | Generates 5-15 random actions in one call |

## Querying Logs in Grafana

Go to **Explore → Loki** and use:

```logql
{service_name="fastapi-app"}
```

Filter by event:

```logql
{service_name="fastapi-app"} |= "order_completed"
```

Filter errors:

```logql
{service_name="fastapi-app"} |= "error"
```

Parse JSON fields:

```logql
{service_name="fastapi-app"} | json | event="order_completed"
```

## Project Structure

```
.
├── docker-compose.yml
├── burst.sh                          # Traffic generation script
├── app/
│   ├── Dockerfile
│   ├── requirements.txt
│   └── main.py                       # FastAPI app with structured logging
└── grafana/
    ├── prometheus.yml                # Prometheus scrape config
    ├── loki-config.yml               # Loki storage & retention config
    ├── otel-collector-config.yml     # OTel Collector pipelines
    ├── tempo.yml                     # Tempo config (commented out)
    └── provisioning/
        └── datasources/
            └── prometheus.yml        # Auto-provisioned datasources


```

## Optional Services

Tempo (distributed tracing) and Jaeger are included in `docker-compose.yml` but commented out. Uncomment them and their corresponding OTel Collector exporters/pipelines to enable tracing.

## Teardown

```bash
docker compose down -v
```
