# CyberFlow 🛡️

![CI](https://github.com/Danilo-vf/CyberFlow/actions/workflows/ci.yml/badge.svg)
![DevSecOps](https://github.com/Danilo-vf/CyberFlow/actions/workflows/devsecops.yml/badge.svg)

Plataforma de Gestão de Incidentes de Cibersegurança — projeto da disciplina de **Integração DevOps** (Ciência da Computação, UniCEUB).

O CyberFlow apoia o registro, a classificação, o acompanhamento e o encerramento de incidentes de segurança da informação (ex.: suspeita de vazamento de dados, máquina infectada, tentativa de acesso indevido).

## Sumário

- [Sobre o projeto](#sobre-o-projeto)
- [Arquitetura](#arquitetura)
- [Pipeline CI/CD e DevSecOps](#pipeline-cicd-e-devsecops)
- [Como rodar localmente](#como-rodar-localmente)
- [API](#api)
- [Variáveis de ambiente](#variáveis-de-ambiente)
- [Observabilidade](#observabilidade)
- [DevSecOps](#devsecops)
- [Testes](#testes)
- [Versionamento e rollback](#versionamento-e-rollback)
- [Análise de riscos e post-mortem](#análise-de-riscos-e-post-mortem)
- [Fluxo de contribuição](#fluxo-de-contribuição)
- [Estrutura do repositório](#estrutura-do-repositório)
- [Equipe](#equipe)

## Sobre o projeto

O projeto evoluiu em três entregas:

| Entrega | O que foi feito |
|---|---|
| **A1 – Marco 1** | MVP com API, banco, interface e testes; pipeline de CI no GitHub Actions |
| **A2** | Docker (backend, PostgreSQL e frontend com nginx), Docker Compose, CD com publicação no Docker Hub, versionamento semântico, rollback e o padrão de projeto **Prototype** |
| **A3 – Final** | Pipeline DevSecOps (SAST, dependências e imagem), observabilidade com Prometheus e Grafana, logs estruturados, validação de entrada, correção de XSS, interface executiva e documentação completa (versão **v1.1.0**) |

Fluxo coberto pela aplicação:

1. **Registro do incidente**: título, categoria, descrição e data/hora.
2. **Modelos de incidente**: criação a partir de protótipos prontos (phishing, ransomware, malware, DDoS, vazamento de dados, acesso indevido), com o padrão Prototype. Veja [docs/PATTERN_PROTOTYPE.md](docs/PATTERN_PROTOTYPE.md).
3. **Acompanhamento de status**: `Aberto`, `Em Análise` e `Resolvido`.
4. **Listagem** de todos os incidentes, do mais recente para o mais antigo.

### Tecnologias

| Camada | Tecnologia |
|---|---|
| Backend | Python 3.11, Flask, gunicorn |
| Banco de dados | PostgreSQL 16 (Docker) e SQLite (desenvolvimento e testes) |
| Frontend | HTML, CSS e JavaScript puro, servidos pelo nginx |
| Testes | Pytest |
| CI/CD | GitHub Actions e Docker Hub |
| DevSecOps | Bandit, pip-audit e Trivy |
| Observabilidade | prometheus_client, Prometheus, Grafana (e cAdvisor, opcional) |

## Arquitetura

```mermaid
flowchart LR
    U["Usuário<br/>navegador"] -->|":8080"| F["frontend<br/>nginx"]
    F -->|"/api/ → :5000"| B["backend<br/>Flask + gunicorn"]
    B --> D[("PostgreSQL")]
    P["Prometheus<br/>:9090"] -->|"lê /metrics a cada 5 s"| B
    G["Grafana<br/>:3000"] -->|"consulta"| P
    C["cAdvisor<br/>:8081 (opcional)"] -.->|"métricas dos containers"| P
```

- O **nginx** serve a tela e repassa as chamadas `/api/...` para o backend (o prefixo `/api` é removido).
- O **backend** expõe a API, o `GET /health` e o `GET /metrics`, e escreve logs JSON no `stdout`.
- O **Prometheus** coleta as métricas e o **Grafana** exibe o dashboard "CyberFlow – Observabilidade", já provisionado.

## Interface

A interface é um app de página única (HTML, CSS e JavaScript puro) servido pelo nginx, com visual de vidro escuro. Todo conteúdo vindo da API entra na tela como texto (`textContent`), o que impede XSS.

| Tela | O que faz |
|---|---|
| **Incidentes** (`#incidentes`) | KPIs por status que funcionam como filtro, busca, lista, detalhe do incidente e botões de andamento (`Aberto`, `Em Análise`, `Resolvido`) |
| **Novo incidente** (`#novo`) | Cria a partir de um dos 6 modelos (padrão Prototype, via `/modelos-incidente` e `/incidentes/modelos/<modelo>/clonar`) ou em branco |
| **Saúde do sistema** (`#saude`) | Estado da API e do banco vindo de `/health`, atualizado a cada 15 s, com atalho para o Grafana |

O cabeçalho mostra se a API está online, a versão e o link do Grafana. A interface se adapta a telas de celular.

## Pipeline CI/CD e DevSecOps

```mermaid
flowchart LR
    A["Commit ou<br/>Pull Request"] --> CI
    A --> DS
    subgraph CI["CI (ci.yml)"]
        T["Testes<br/>pytest"] --> BI["Build da<br/>imagem Docker"] --> ST["App inicia<br/>na imagem"]
    end
    subgraph DS["DevSecOps (devsecops.yml)"]
        SA["SAST<br/>Bandit"]
        DP["Dependências<br/>pip-audit"]
        TI["Imagem<br/>Trivy"]
        TF["Repositório<br/>Trivy fs"]
    end
    CI --> M{"Merge<br/>na main"}
    DS --> M
    M --> CD
    subgraph CD["CD (cd.yml)"]
        PB["Publica a imagem<br/>no Docker Hub"] --> DE["Deploy e<br/>health check"]
    end
    CD --> O["Observabilidade<br/>Prometheus e Grafana"]
    CD -.-> RB["Rollback manual<br/>por versão"]
```

| Workflow | Quando roda | O que faz |
|---|---|---|
| `ci.yml` | push e PR para a `main` | instala as dependências de desenvolvimento, roda o `pytest` com **cobertura mínima de 90%**, constrói a imagem Docker e confere que o app inicia nela |
| `devsecops.yml` | push e PR para a `main` | SAST (Bandit), auditoria de dependências (pip-audit), scan da imagem e do repositório (Trivy); falha em vulnerabilidades **HIGH/CRITICAL** |
| `cd.yml` | push na `main` e tags `vX.Y.Z` | publica a imagem no Docker Hub, sobe o container e verifica a API |
| `rollback.yml` | manual (Actions) | volta para uma versão anterior da imagem (veja [docs/ROLLBACK.md](docs/ROLLBACK.md)) |

A `main` é protegida: só recebe mudanças por Pull Request, com 1 aprovação e o check `CI / build-and-test` verde.

## Como rodar localmente

### Opção 1 – Docker Compose (recomendada)

Sobe tudo: banco, backend, frontend, Prometheus e Grafana.

**Pré-requisitos:** [Git](https://git-scm.com/) e [Docker Desktop](https://www.docker.com/products/docker-desktop/) em execução.

```bash
git clone https://github.com/Danilo-vf/CyberFlow.git
cd CyberFlow
cp .env.example .env
```

Edite o `.env` e troque as senhas (`POSTGRES_PASSWORD` e `GRAFANA_ADMIN_PASSWORD`). O `.env` **não** vai para o Git. Depois:

```bash
docker compose up --build
```

| Serviço | Endereço |
|---|---|
| Aplicação (frontend) | http://localhost:8080 |
| API (backend) | http://localhost:5000 |
| Grafana | http://localhost:3000 (abre direto no dashboard, só leitura; para editar, usuário `admin` e a senha do `.env`) |
| Prometheus | http://localhost:9090 (em *Status → Targets*, o `cyberflow-backend` deve estar **UP**) |

Para parar: `Ctrl + C` e `docker compose down`. Para apagar também os dados do banco: `docker compose down -v`.

**Opcional – métricas por container (cAdvisor):** `docker compose --profile cadvisor up`. Pode não funcionar no Docker Desktop do Windows; sem ele o dashboard continua completo para o backend.

### Opção 2 – Só o backend, sem Docker (desenvolvimento)

Usa SQLite. Serve para testar a API e rodar os testes; a tela precisa do nginx do Compose.

```bash
python -m venv venv
source venv/Scripts/activate      # Git Bash no Windows (Linux/Mac: source venv/bin/activate)
pip install -r requirements-dev.txt
python app.py
```

A API sobe em http://127.0.0.1:5000 e cria o `cyberflow.db` na primeira execução. Teste com:

```bash
curl http://127.0.0.1:5000/health
```

## API

Todas as respostas de erro seguem o formato `{"erro": "mensagem"}`.

| Método e rota | Descrição | Respostas |
|---|---|---|
| `POST /incidentes` | Cria um incidente | `201`; `400` entrada inválida; `413` corpo grande demais |
| `GET /incidentes` | Lista os incidentes (mais recentes primeiro) | `200` |
| `PATCH /incidentes/<id>/status` | Altera o status (`Aberto`, `Em Análise`, `Resolvido`) | `200`; `400` status inválido; `404` não encontrado |
| `GET /modelos-incidente` | Lista os modelos (protótipos) disponíveis | `200` |
| `POST /incidentes/modelos/<modelo>/clonar` | Cria um incidente a partir de um modelo (`phishing`, `ransomware`, `malware`, `ddos`, `vazamento-dados`, `acesso-indevido`) | `201`; `400`; `404` modelo não encontrado |
| `GET /health` | Saúde do app e do banco | `200` `{"status":"ok","db":"ok"}`; `503` se o banco falhar |
| `GET /metrics` | Métricas no formato Prometheus | `200` |

Exemplo:

```bash
curl -X POST http://localhost:8080/api/incidentes \
  -H "Content-Type: application/json" \
  -d '{"titulo":"E-mail suspeito","categoria":"Phishing","descricao":"Link estranho recebido pelo RH"}'
```

Regras de validação em `POST /incidentes`:

- `titulo` e `categoria` são obrigatórios, devem ser texto e não podem ficar em branco (espaços nas pontas são removidos).
- Limites: `titulo` até 200 caracteres, `categoria` até 50 e `descricao` até 2000. O corpo da requisição tem no máximo 64 KB.
- `data_hora` é opcional; se enviada, deve estar em ISO 8601 (ex.: `2026-12-09T14:00:00`). Sem ela, usa o momento atual.

## Variáveis de ambiente

| Variável | Descrição | Padrão |
|---|---|---|
| `DB_HOST` | Se definida, usa PostgreSQL (é o caso do Docker Compose) | vazia (usa SQLite) |
| `DB_PORT` | Porta do PostgreSQL | `5432` |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | Banco, usuário e senha (obrigatórias com `DB_HOST`) | — |
| `SQLITE_PATH` | Arquivo SQLite usado sem `DB_HOST` | `cyberflow.db` |
| `CORS_ORIGINS` | Origens permitidas, separadas por vírgula | `http://localhost:8080,http://127.0.0.1:8080` |
| `HOST` e `PORT` | Endereço e porta ao rodar `python app.py` | `127.0.0.1` e `5000` |
| `FLASK_DEBUG` | `1` liga o modo debug | desligado |
| `GRAFANA_ADMIN_PASSWORD` | Senha do usuário `admin` do Grafana (Compose) | — |

Nenhuma credencial fica no código: tudo vem do `.env` (modelo em `.env.example`) ou dos Secrets do GitHub.

## Observabilidade

O backend envia **logs** e **métricas**; o Prometheus coleta e o Grafana exibe.

**Métricas** (`GET /metrics`):

- `cyberflow_http_requests_total{method,route,status}`: total de requisições.
- `cyberflow_http_request_duration_seconds{method,route}`: histograma de latência.
- `process_*`: CPU e memória do processo. `/health` e `/metrics` não entram na contagem de tráfego.

**Logs**: uma linha JSON por requisição no `stdout` (`docker compose logs backend`):

```json
{"ts": "2026-12-05T18:31:44.725Z", "level": "INFO", "msg": "requisicao", "method": "POST", "route": "/incidentes", "status": 201, "duration_ms": 1.79}
```

**Dashboard "CyberFlow – Observabilidade"** (Grafana, http://localhost:3000):

| Painel | O que mostra |
|---|---|
| API | online ou offline |
| Requisições por segundo e Tráfego por rota | volume de uso |
| Taxa de erro | % de respostas 5xx (falha do servidor) e 4xx (requisição inválida) |
| Latência p50 / p95 / p99 | tempo de resposta |
| CPU e memória do backend | consumo de recursos |
| Containers (opcional) | CPU, memória e rede por container, via cAdvisor |

Detalhes e instruções para a demonstração em [monitoring/README.md](monitoring/README.md).

**Tráfego para a demonstração:** o script `scripts/gerar_trafego.py` (só biblioteca padrão do Python) gera requisições normais e erros 4xx de propósito, para os painéis terem dados:

```bash
python scripts/gerar_trafego.py --duracao 90 --rps 5 --erros 0.2
```

## DevSecOps

A pipeline `devsecops.yml` roda quatro verificações a cada push e Pull Request:

| Verificação | Ferramenta | O que procura |
|---|---|---|
| SAST | Bandit | falhas de segurança no código Python |
| Dependências | pip-audit | vulnerabilidades conhecidas em `requirements.txt` |
| Imagem Docker | Trivy | vulnerabilidades HIGH/CRITICAL no sistema e nos pacotes da imagem |
| Repositório | Trivy fs | vulnerabilidades e segredos nos arquivos do projeto |

Boas práticas aplicadas na imagem: gunicorn no lugar do servidor de desenvolvimento do Flask, usuário não-root, `HEALTHCHECK` em `/health`, `.dockerignore` e dependências com versão fixa (`requirements.txt` para produção e `requirements-dev.txt` para desenvolvimento).

Para rodar as mesmas verificações localmente:

```bash
pip install bandit pip-audit
bandit -r app.py patterns
pip-audit -r requirements.txt
```

## Testes

```bash
pip install -r requirements-dev.txt
pytest
```

São 67 testes, com cerca de 97% de cobertura de `app.py`. Eles usam um banco SQLite temporário e cobrem criação, validação de entrada, listagem, atualização de status, o padrão Prototype, `/health`, `/metrics`, os erros em JSON, o contrato da API e o caminho PostgreSQL (com mock). A CI reprova se a cobertura ficar abaixo de 90%. Para ver a cobertura: `pytest --cov=app --cov-report=term-missing`.

## Versionamento e rollback

As imagens Docker usam versionamento semântico (tags `vX.Y.Z`) e são publicadas no Docker Hub pelo pipeline de CD como `<usuário>/cyberflow-backend`. Pushes na `main` publicam também `latest` e `sha-<commit>`.

A versão atual é a **v1.1.0**. Para lançar uma versão: `git tag -a vX.Y.Z -m "descrição"` e `git push origin vX.Y.Z`.

Para voltar a uma versão anterior, use o workflow **Rollback** na aba Actions. Passo a passo em [docs/ROLLBACK.md](docs/ROLLBACK.md).

## Análise de riscos e post-mortem

A análise completa, com responsáveis e a situação verificada na `main`, está em [docs/ANALISE_RISCOS_POST_MORTEM_CAIO.md](docs/ANALISE_RISCOS_POST_MORTEM_CAIO.md). Abaixo, o resumo.

### Riscos identificados

| Risco | Impacto | Mitigação | Status |
|---|---|---|---|
| Dependências com vulnerabilidades conhecidas (Flask 3.0.3 e flask-cors 4.0.1) | Exposição a falhas já públicas | Atualização para Flask 3.1.3 e flask-cors 6.0.0; pip-audit e Trivy na pipeline | ✅ Corrigido |
| Entrada inválida na API gerava erro 500 e aceitava textos gigantes | Instabilidade e abuso da API | Validação de tipos e tamanhos, limite de corpo e erros em JSON | ✅ Corrigido |
| Ausência de health check e de métricas | Falhas só percebidas pelo usuário | `/health`, `/metrics`, logs JSON e dashboard no Grafana | ✅ Corrigido |
| XSS armazenado: o frontend montava a tabela com `innerHTML` sem escapar | Execução de script no navegador de quem lista os incidentes | Dados externos entram na tela como texto (`textContent`), sem `innerHTML` | ✅ Corrigido (PR #30) |
| CORS aberto a qualquer origem (`*`) | Chamadas à API de sites não autorizados | Padrão restrito ao frontend local; configurável por `CORS_ORIGINS` | ✅ Corrigido |
| Container rodando como root com servidor de desenvolvimento | Maior superfície de ataque | gunicorn, usuário não-root e HEALTHCHECK | ✅ Corrigido |
| Segredos no repositório | Vazamento de credenciais | Tudo em `.env` (ignorado pelo Git) e Secrets; Trivy fs verifica segredos | ✅ Controlado |
| cAdvisor pode não funcionar no Docker Desktop do Windows | Falta de métricas por container | Dashboard usa as métricas `process_*` do próprio backend | ✅ Plano B pronto |
| Falha de rede ou de Docker durante a demonstração | Demonstração interrompida | Plano de contingência (ver abaixo) | ✅ Plano definido |

### Post-mortem simplificado: revisão de 02/12/2026

- **O que aconteceu:** a revisão do repositório antes da A3 encontrou dependências vulneráveis, entrada sem validação, XSS armazenado, ausência de health check e métricas, e o workflow DevSecOps vermelho na `main` após o PR #26.
- **Impacto:** nenhum dado real foi afetado (ambiente acadêmico), mas a pipeline DevSecOps reprovava todas as execuções e a API respondia erro 500 a entradas malformadas.
- **Causa raiz:** as dependências foram fixadas na A1 e nunca reavaliadas; a validação cobria só os campos obrigatórios; segurança e observabilidade não faziam parte da pipeline até a A3.
- **Correção:** PRs #27 (dependências), #28 (validação, `/health`, `/metrics` e logs), #29 (Prometheus e Grafana), #30 (correção do XSS), #31 (rodapé com versão e status), #33 (testes de QA) e #34 (interface executiva).
- **Lições aprendidas:** automatizar a auditoria de dependências evita surpresas; validar toda entrada externa; observabilidade deve existir desde o início para detectar problemas antes do usuário.

### Plano de contingência da demonstração

Os ensaios completos foram planejados para 07 e 08/12 (roteiro e folha de registro em [docs/ENSAIOS_CONTINGENCIA_CAIO.md](docs/ENSAIOS_CONTINGENCIA_CAIO.md)). Plano B se algo falhar na hora:

1. **Vídeo gravado** do ciclo completo (commit, pipelines, build/deploy e dashboard), guardado localmente.
2. **Prints do dashboard** com tráfego, latência e taxa de erro visíveis.
3. **`docker compose` já no ar** e conferido com `docker compose ps` antes da apresentação.
4. **Sem cAdvisor:** não ativar o perfil `cadvisor`; os painéis usam as métricas `process_*` do backend.
5. **Sem rede:** demonstrar com o vídeo e os prints locais.

### Demonstração do bloqueio por dependência vulnerável

Para mostrar a pipeline barrando uma mudança insegura, usa-se uma branch separada que reintroduz `flask-cors==4.0.1` (CVE-2024-6221). O `pip-audit` e o Trivy reprovam o Pull Request, que não deve ser mergeado. Passo a passo em [docs/DEMO_DEPENDENCIA_VULNERAVEL.md](docs/DEMO_DEPENDENCIA_VULNERAVEL.md).

## Fluxo de contribuição

O projeto segue a estratégia **Trunk-Based**:

- Toda mudança nasce numa branch curta a partir da `main` atualizada (`feat/nome-da-funcionalidade`, `fix/nome-do-problema`).
- Commits seguem o padrão `feat:`, `fix:`, `docs:`, `test:`, `chore:` (ex.: `feat: adicionar rota de atualização de status`).
- Mudanças vão para a `main` apenas via Pull Request, com aprovação de outro membro do grupo e checks passando (CI e DevSecOps).
- Branches são apagadas após o merge.

Mais detalhes em [`CONTRIBUTING.md`](./CONTRIBUTING.md).

## Estrutura do repositório

```
CyberFlow/
├── .github/workflows/      # ci.yml, devsecops.yml, cd.yml, rollback.yml
├── docs/                   # Prototype, rollback, riscos e post-mortem, demo e ensaios
├── scripts/                # gerar_trafego.py (tráfego para a demonstração)
├── monitoring/             # Prometheus, provisioning do Grafana e dashboard
├── patterns/               # Padrão Prototype (modelos de incidente)
├── tests/                  # API, Prototype, observabilidade, contrato e PostgreSQL (mock)
├── app.py                  # Backend Flask (API, /health, /metrics, logs)
├── index.html, app.js, style.css   # Frontend
├── nginx.conf              # Proxy /api/ → backend
├── Dockerfile              # Imagem do backend (gunicorn, não-root)
├── docker-compose.yml      # db, backend, frontend, prometheus, grafana, cadvisor
├── requirements.txt        # Dependências de produção
├── requirements-dev.txt    # + pytest e pytest-cov
├── .env.example            # Modelo do .env
├── CONTRIBUTING.md
└── README.md
```

## Equipe

| Nome | Responsabilidade |
|---|---|
| Danilo Vilela | Infraestrutura e DevSecOps: repositório, proteção da `main`, CI/CD, Docker e pipeline de segurança |
| Guilherme Borges | Backend e observabilidade: API, banco, métricas, logs e dashboard |
| Filipe Portela | Frontend e documentação |
| Caio de Almeida Perez | Qualidade (QA), testes e demonstração ao vivo |
