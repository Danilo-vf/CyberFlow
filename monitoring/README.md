# Monitoramento (Prometheus + Grafana)

O backend expõe `GET /metrics`; o **Prometheus** lê essas métricas a cada 5 s e o **Grafana** mostra o dashboard **CyberFlow – Observabilidade**.

## Como subir

1. No `.env` (copie de `.env.example`), defina `GRAFANA_ADMIN_PASSWORD`.
2. `docker compose up --build`
3. Abra:
   - Grafana: http://localhost:3000 (abre direto no dashboard, sem login; para editar, usuário `admin` e a senha do `.env`)
   - Prometheus: http://localhost:9090 (aba *Status → Targets*: `cyberflow-backend` deve estar **UP**)
   - App: http://localhost:8080

Opcional (CPU/memória/rede de cada container): `docker compose --profile cadvisor up`. Pode não funcionar no Docker Desktop do Windows; sem ele o dashboard continua completo para o backend.

## O que o dashboard mostra

| Painel | Métrica |
|---|---|
| API (online/offline) | `up{job="cyberflow-backend"}` |
| Requisições por segundo / Tráfego por rota | `cyberflow_http_requests_total` |
| Taxa de erro (5xx e 4xx) | `cyberflow_http_requests_total` filtrado por `status` |
| Latência p50 / p95 / p99 | `cyberflow_http_request_duration_seconds` (histograma) |
| CPU e memória do backend | `process_cpu_seconds_total`, `process_resident_memory_bytes` |
| Containers (linha recolhida) | cAdvisor (`container_*`) |

`/health` e `/metrics` não entram na contagem de tráfego.

## Para a demo

Para ver os gráficos se mexerem, gere tráfego (cadastre incidentes no app ou use `curl` em loop contra http://localhost:8080/api/incidentes). Um erro 404 (`/api/nao-existe`) e um 400 (POST sem título) aparecem na taxa de erro 4xx.
