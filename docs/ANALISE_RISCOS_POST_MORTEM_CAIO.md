# Análise de riscos e post-mortem simplificado — QA (Caio)

## 1. Análise de riscos

| Risco identificado | Impacto | Mitigação | Responsável |
|---|---|---|---|
| Dependência vulnerável | Bibliotecas com CVEs conhecidos podem expor a aplicação a falhas de segurança. | Manter versões corrigidas no `requirements.txt`; executar `pip-audit` e Trivy em Pull Requests; não permitir merge quando os checks obrigatórios falharem. | Danilo (DevSecOps) e responsável pelas dependências. |
| XSS armazenado | Um título, categoria ou descrição malicioso pode ser executado no navegador de quem consulta os incidentes. | Inserir dados externos usando `textContent` e elementos DOM, sem interpolar conteúdo não confiável em `innerHTML`; testar entradas com HTML/JavaScript. A versão atual consultada de `app.js` já usa `textContent` para os campos da tabela. | Filipe (frontend). |
| HTTP 500 por entrada inválida | Requisições malformadas podem gerar exceções não tratadas e afetar a disponibilidade da API. | Validar tipo, presença e tamanho dos campos; responder `400` em JSON para entradas inválidas; manter testes automatizados cobrindo esses casos. | Guilherme (backend) e Caio (QA). |
| Falta de health check | O deploy pode não detectar que a API ou o banco está indisponível. | Manter `/health` verificando a conexão com o banco e utilizar o resultado no health check do container/deploy. | Guilherme (backend/observabilidade) e Danilo (infraestrutura). |
| Segredos no repositório | Credenciais publicadas podem permitir acesso indevido a banco, serviços ou ambientes. | Manter `.env` fora do Git; usar GitHub Secrets; executar Trivy filesystem; se uma credencial real aparecer no histórico, revogá-la e substituí-la. | Danilo e todos os integrantes que fazem commits. |
| cAdvisor no Windows | O cAdvisor pode não coletar métricas de containers no Docker Desktop/Windows. | Não depender dele como única fonte. Utilizar as métricas `process_*` expostas pelo backend como alternativa. O serviço cAdvisor é opcional no Compose. | Danilo (infraestrutura). |
| Falha de rede durante a demonstração | A indisponibilidade de rede pode impedir acesso à aplicação, ao GitHub ou ao Grafana. | Manter vídeo gravado do ciclo completo, prints do dashboard e Docker Compose iniciado e verificado antes da demonstração. | Caio (QA/demo) e Danilo (infraestrutura). |

### Situação verificada na `main` em 07/12/2026

- `requirements.txt` fixa Flask 3.1.3 e flask-cors 6.0.0; as versões vulneráveis encontradas na revisão foram atualizadas.
- `app.py` contém validação de corpo JSON, tipos e limites dos campos, respostas JSON para erros HTTP, `/health` e `/metrics`.
- `app.js` cria elementos da tabela e usa `textContent` para título, categoria, descrição e status. O uso de `innerHTML = ''` é apenas para limpar o conteúdo da tabela, sem inserir dados externos. Portanto, a mitigação de XSS está implementada no código consultado.
- O README ainda exibe o status do XSS como pendente de PR. Filipe deve alinhar essa linha do README com o estado atual do `app.js` após conferir o histórico do PR.
- `.gitignore` exclui `.env` e o workflow DevSecOps executa Trivy filesystem. Isso indica controles em vigor, mas não prova, por si só, que nenhum segredo tenha sido publicado no histórico. Se houver credencial real no histórico, ela deve ser revogada e substituída.
- O `docker-compose.yml` declara o cAdvisor como serviço opcional, ativado pelo perfil `cadvisor`; as métricas `process_*` do backend permanecem disponíveis sem ele.

## 2. Post-mortem simplificado — revisão de 02/12/2026

### O que aconteceu

Na revisão de 02/12/2026 foram identificadas dependências vulneráveis (Flask 3.0.3 e flask-cors 4.0.1), validação insuficiente de entradas que podia provocar HTTP 500, XSS armazenado no frontend, ausência de health check e métricas e falhas no workflow DevSecOps da `main` após o PR #26.

### Impacto

Conforme o registro do projeto, nenhum dado real foi afetado, pois se tratava de um ambiente acadêmico. Ainda assim, a pipeline DevSecOps reprovava as execuções e a API podia responder com erro 500 para entradas malformadas. O XSS representava risco de execução de conteúdo não confiável no navegador.

### Causa

As dependências haviam sido fixadas na primeira entrega e não eram reavaliadas regularmente; a validação da API cobria principalmente a presença dos campos obrigatórios; e segurança e observabilidade ainda não estavam incorporadas à pipeline e ao desenho inicial da aplicação.

### O que foi corrigido

- PR #27: atualização das dependências para Flask 3.1.3 e flask-cors 6.0.0.
- PR #28: validação de entradas, `/health`, `/metrics` e logs estruturados.
- PR de monitoramento: integração de Prometheus e Grafana.
- Frontend: a versão atual consultada de `app.js` insere os campos externos da tabela com `textContent`, evitando interpretá-los como HTML.
- Repositório/pipeline: `.env` é ignorado pelo Git, e a pipeline DevSecOps verifica dependências, imagem e filesystem.

### Lições aprendidas

1. Auditar dependências em todos os Pull Requests, e não apenas quando surge uma falha.
2. Validar tipo, conteúdo e tamanho de toda entrada recebida pela API.
3. Renderizar dados externos como texto, evitando inserção de conteúdo não confiável como HTML.
4. Incluir health check, métricas e logs estruturados na aplicação e no deploy.
5. Manter segredos fora do repositório e revogar imediatamente qualquer credencial exposta.
6. Ensaiar a demonstração com alternativas para cAdvisor, Docker e conectividade.
