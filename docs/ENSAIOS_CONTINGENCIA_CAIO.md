# Ensaios e contingência — QA/demo (Caio)

## Preparação do ambiente

Na raiz do projeto, crie o arquivo `.env` a partir do modelo e substitua as senhas de exemplo:

```bash
cp .env.example .env
```

Suba o Compose padrão (backend, PostgreSQL, frontend, Prometheus e Grafana):

```bash
docker compose up --build -d
docker compose ps
```

O cAdvisor é opcional e não é necessário para o dashboard principal.

Verifique a API e os serviços:

```bash
curl -i http://localhost:8080/api/health
curl -i http://localhost:5000/metrics
```

Abra o Grafana em `http://localhost:3000` e o Prometheus em `http://localhost:9090`.

## Ensaio completo — 07/12/2026

- [ ] Cronometrar o ensaio do início ao fim.
- [ ] Confirmar `docker compose ps` sem serviços essenciais parados.
- [ ] Confirmar `/api/health` respondendo HTTP 200 com `{"status":"ok","db":"ok"}`.
- [ ] Executar o fluxo válido de commit/PR e verificar CI e DevSecOps.
- [ ] Abrir o PR da branch `demo/dependencia-vulneravel` e verificar o check reprovado, sem fazer merge.
- [ ] Executar o gerador de tráfego:

```bash
python scripts/gerar_trafego.py --base-url http://localhost:8080/api --duracao 90 --rps 5 --erros 0.20
```

- [ ] Confirmar no Grafana requisições, latência e respostas 4xx.
- [ ] Registrar o tempo total e qualquer falha observada.

Resultado do ensaio de 07/12:

- Duração total: ____________________
- CI/DevSecOps: ____________________
- Grafana: ____________________
- Pendências encontradas: ____________________

## Ensaio completo — 08/12/2026

- [ ] Repetir o ciclo completo e cronometrar novamente.
- [ ] Repetir o gerador de tráfego e conferir o dashboard.
- [ ] Confirmar que o PR vulnerável continua aberto e sem merge.
- [ ] Testar o plano alternativo caso o cAdvisor não funcione no Docker Desktop/Windows.
- [ ] Salvar os prints do dashboard e confirmar que o vídeo gravado está acessível localmente.

Resultado do ensaio de 08/12:

- Duração total: ____________________
- CI/DevSecOps: ____________________
- Grafana: ____________________
- Pendências encontradas: ____________________

## Plano B

1. **Vídeo gravado:** manter localmente um vídeo do ciclo completo, incluindo commit/PR, pipelines, build/deploy e dashboard.
2. **Prints do dashboard:** salvar capturas com tráfego, latência e taxa de erro visíveis.
3. **Docker Compose:** deixar o Compose iniciado antes da demonstração e validar com `docker compose ps`.
4. **Falha do cAdvisor:** não ativar o perfil opcional `cadvisor`; usar as métricas `process_*` expostas pelo backend, que alimentam os painéis de processo mesmo sem métricas por container.
5. **Falha de rede:** utilizar o vídeo e os prints locais para demonstrar o resultado sem depender de acesso externo naquele momento.
