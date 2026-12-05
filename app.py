import json
import logging
import os
import sqlite3
import sys
import time
import unicodedata
from datetime import datetime, timezone

from flask import Flask, Response, g, jsonify, request
from flask_cors import CORS
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from werkzeug.exceptions import HTTPException

from patterns.prototype import catalogo_prototipos

app = Flask(__name__)
# ---------------------------------------------------------------------------
# Configuração: tudo vem de variáveis de ambiente, nada de credencial no código.
#
#   DB_HOST            -> se definido, usa PostgreSQL (ambiente Docker/deploy)
#   DB_PORT            -> porta do Postgres (padrão 5432)
#   POSTGRES_DB        -> nome do banco        (obrigatória com DB_HOST)
#   POSTGRES_USER      -> usuário do banco     (obrigatória com DB_HOST)
#   POSTGRES_PASSWORD  -> senha do banco       (obrigatória com DB_HOST)
#   SQLITE_PATH        -> arquivo SQLite usado SEM DB_HOST (dev local e testes)
#   CORS_ORIGINS       -> origens permitidas, separadas por vírgula
#                         (padrão: http://localhost:8080 e http://127.0.0.1:8080;
#                          use "*" só se for de propósito, em desenvolvimento)
#   HOST / PORT        -> endereço e porta do servidor (padrão 127.0.0.1:5000)
#   FLASK_DEBUG        -> "1" liga o modo debug (padrão desligado)
# ---------------------------------------------------------------------------
CORS_ORIGINS_PADRAO = "http://localhost:8080,http://127.0.0.1:8080"
CORS(
    app,
    origins=[
        origem.strip()
        for origem in os.environ.get("CORS_ORIGINS", CORS_ORIGINS_PADRAO).split(",")
        if origem.strip()
    ],
)
DB_NAME = os.environ.get("SQLITE_PATH", "cyberflow.db")
STATUS_VALIDOS = ["Aberto", "Em Análise", "Resolvido"]

# Limites de entrada (evitam títulos gigantes e abuso da API)
LIMITE_TITULO = 200
LIMITE_CATEGORIA = 50
LIMITE_DESCRICAO = 2000
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024  # 64 KB por requisição

# ---------------------------------------------------------------------------
# Observabilidade: logs em JSON (stdout) e métricas no formato Prometheus.
# ---------------------------------------------------------------------------
logger = logging.getLogger("cyberflow")


class FormatadorJSON(logging.Formatter):
    """Uma linha JSON por log: ts, level, msg e, nas requisições, method, route,
    status e duration_ms."""

    CAMPOS_REQUISICAO = ("method", "route", "status", "duration_ms")

    def format(self, record):
        entrada = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "level": record.levelname,
            "msg": record.getMessage(),
        }
        for campo in self.CAMPOS_REQUISICAO:
            if hasattr(record, campo):
                entrada[campo] = getattr(record, campo)
        if record.exc_info:
            entrada["exc"] = self.formatException(record.exc_info)
        return json.dumps(entrada, ensure_ascii=False)


def configurar_logs():
    if logger.handlers:
        return
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(FormatadorJSON())
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


configurar_logs()

REQUISICOES = Counter(
    "cyberflow_http_requests_total",
    "Total de requisições HTTP",
    ["method", "route", "status"],
)
DURACAO = Histogram(
    "cyberflow_http_request_duration_seconds",
    "Duração das requisições HTTP em segundos",
    ["method", "route"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
)
# Não entram nas métricas nem nos logs de requisição (são chamadas de infraestrutura).
ROTAS_IGNORADAS = {"/health", "/metrics"}


class ErroValidacao(Exception):
    """Entrada inválida: vira uma resposta 400 em JSON."""


def usar_postgres():
    return bool(os.environ.get("DB_HOST"))


def _config_postgres():
    obrigatorias = ("POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD")
    faltando = [v for v in obrigatorias if not os.environ.get(v)]
    if faltando:
        raise RuntimeError(
            "Variáveis de ambiente ausentes: " + ", ".join(faltando)
        )
    return {
        "host": os.environ["DB_HOST"],
        "port": int(os.environ.get("DB_PORT", "5432")),
        "dbname": os.environ["POSTGRES_DB"],
        "user": os.environ["POSTGRES_USER"],
        "password": os.environ["POSTGRES_PASSWORD"],
        "connect_timeout": 5,
    }


def get_db_connection():
    if usar_postgres():
        import psycopg2
        from psycopg2.extras import RealDictCursor

        return psycopg2.connect(cursor_factory=RealDictCursor, **_config_postgres())

    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def executar(conn, sql, params=()):
    """Executa SQL escrito com '?' tanto no SQLite quanto no PostgreSQL."""
    if usar_postgres():
        cursor = conn.cursor()
        cursor.execute(sql.replace("?", "%s"), params)
        return cursor
    return conn.execute(sql, params)


def conectar_com_retry(tentativas=10, espera=2):
    """No Docker o Postgres pode demorar a ficar pronto; tenta de novo."""
    if not usar_postgres():
        return get_db_connection()

    import psycopg2
    for tentativa in range(1, tentativas + 1):
        try:
            return get_db_connection()
        except psycopg2.OperationalError:
            if tentativa == tentativas:
                raise
            time.sleep(espera)


def init_db():
    chave_primaria = (
        "SERIAL PRIMARY KEY" if usar_postgres() else "INTEGER PRIMARY KEY AUTOINCREMENT"
    )
    conn = conectar_com_retry()
    executar(conn, f"""
        CREATE TABLE IF NOT EXISTS incidentes (
            id {chave_primaria},
            titulo TEXT NOT NULL,
            categoria TEXT NOT NULL,
            descricao TEXT,
            data_hora TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Aberto'
        )
    """)
    conn.commit()
    conn.close()


def _texto_obrigatorio(dados, campo, limite):
    valor = dados.get(campo)
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        raise ErroValidacao("Campos 'titulo' e 'categoria' são obrigatórios")
    if not isinstance(valor, str):
        raise ErroValidacao(f"O campo '{campo}' deve ser um texto")
    valor = valor.strip()
    if len(valor) > limite:
        raise ErroValidacao(f"O campo '{campo}' deve ter no máximo {limite} caracteres")
    return valor


def _texto_opcional(dados, campo, limite):
    valor = dados.get(campo)
    if valor is None:
        return ""
    if not isinstance(valor, str):
        raise ErroValidacao(f"O campo '{campo}' deve ser um texto")
    if len(valor) > limite:
        raise ErroValidacao(f"O campo '{campo}' deve ter no máximo {limite} caracteres")
    return valor


def _data_hora(dados):
    """Usa a data_hora enviada (se for ISO 8601 válida) ou o momento atual."""
    valor = dados.get("data_hora")
    if valor is None:
        return datetime.now().isoformat(timespec="seconds")
    if not isinstance(valor, str):
        raise ErroValidacao("O campo 'data_hora' deve ser um texto no formato ISO 8601")
    try:
        datetime.fromisoformat(valor)
    except ValueError:
        raise ErroValidacao(
            "O campo 'data_hora' deve estar no formato ISO 8601 (ex.: 2026-12-09T14:00:00)"
        )
    return valor


@app.before_request
def _iniciar_cronometro():
    g.inicio = time.perf_counter()


@app.after_request
def _registrar_requisicao(resposta):
    rota = request.url_rule.rule if request.url_rule else "desconhecida"
    if rota in ROTAS_IGNORADAS:
        return resposta

    duracao = time.perf_counter() - g.get("inicio", time.perf_counter())
    REQUISICOES.labels(request.method, rota, str(resposta.status_code)).inc()
    DURACAO.labels(request.method, rota).observe(duracao)

    if resposta.status_code >= 500:
        nivel = logging.ERROR
    elif resposta.status_code >= 400:
        nivel = logging.WARNING
    else:
        nivel = logging.INFO
    logger.log(
        nivel,
        "requisicao",
        extra={
            "method": request.method,
            "route": rota,
            "status": resposta.status_code,
            "duration_ms": round(duracao * 1000, 2),
        },
    )
    return resposta


MENSAGENS_HTTP = {
    400: "Requisição inválida",
    404: "Rota não encontrada",
    405: "Método não permitido",
    413: "Corpo da requisição grande demais",
}


@app.errorhandler(ErroValidacao)
def _tratar_erro_validacao(erro):
    return jsonify({"erro": str(erro)}), 400


@app.errorhandler(HTTPException)
def _tratar_erro_http(erro):
    codigo = erro.code or 500
    resposta = jsonify({"erro": MENSAGENS_HTTP.get(codigo, erro.name)})
    resposta.status_code = codigo
    if getattr(erro, "valid_methods", None):  # 405: informa os métodos aceitos
        resposta.headers["Allow"] = ", ".join(erro.valid_methods)
    return resposta


@app.errorhandler(Exception)
def _tratar_erro_interno(erro):
    logger.error("erro interno", exc_info=erro)
    return jsonify({"erro": "Erro interno do servidor"}), 500


@app.route("/health", methods=["GET"])
def health():
    """Usado pelo HEALTHCHECK do Docker e pelo deploy: confere app e banco."""
    try:
        conn = get_db_connection()
        try:
            executar(conn, "SELECT 1").fetchone()
        finally:
            conn.close()
    except Exception as erro:
        logger.error("health check falhou", exc_info=erro)
        return jsonify({"status": "erro", "db": "erro"}), 503
    return jsonify({"status": "ok", "db": "ok"}), 200


@app.route("/metrics", methods=["GET"])
def metrics():
    """Métricas no formato Prometheus (o Prometheus faz o scrape aqui)."""
    return Response(generate_latest(), content_type=CONTENT_TYPE_LATEST)


@app.route("/incidentes", methods=["POST"])
def criar_incidente():
    dados = request.get_json(silent=True)

    if dados is None:
        raise ErroValidacao("Campos 'titulo' e 'categoria' são obrigatórios")
    if not isinstance(dados, dict):
        raise ErroValidacao("O corpo da requisição deve ser um objeto JSON")

    titulo = _texto_obrigatorio(dados, "titulo", LIMITE_TITULO)
    categoria = _texto_obrigatorio(dados, "categoria", LIMITE_CATEGORIA)
    descricao = _texto_opcional(dados, "descricao", LIMITE_DESCRICAO)
    data_hora = _data_hora(dados)

    conn = get_db_connection()
    cursor = executar(
        conn,
        "INSERT INTO incidentes (titulo, categoria, descricao, data_hora, status) "
        "VALUES (?, ?, ?, ?, ?) RETURNING id",
        (titulo, categoria, descricao, data_hora, "Aberto"),
    )
    novo_id = cursor.fetchone()["id"]
    conn.commit()
    conn.close()
    return jsonify({
        "id": novo_id,
        "titulo": titulo,
        "categoria": categoria,
        "descricao": descricao,
        "data_hora": data_hora,
        "status": "Aberto",
    }), 201


@app.route("/incidentes", methods=["GET"])
def listar_incidentes():
    conn = get_db_connection()
    incidentes = executar(conn, "SELECT * FROM incidentes ORDER BY id DESC").fetchall()
    conn.close()
    return jsonify([dict(i) for i in incidentes]), 200


@app.route("/modelos-incidente", methods=["GET"])
def listar_modelos_incidente():
    """Retorna os protótipos disponíveis para clonagem."""
    return jsonify(catalogo_prototipos.listar()), 200


@app.route("/incidentes/modelos/<string:modelo_id>/clonar", methods=["POST"])
def clonar_modelo_incidente(modelo_id):
    """Clona um modelo e salva o novo incidente no banco de dados."""
    dados = request.get_json(silent=True)
    if dados is None:
        dados = {}
    if not isinstance(dados, dict):
        return jsonify({"erro": "O corpo da requisição deve ser um objeto JSON"}), 400

    titulo = dados.get("titulo")
    descricao = dados.get("descricao")

    if titulo is not None and (not isinstance(titulo, str) or not titulo.strip()):
        return jsonify({"erro": "O título personalizado não pode ficar vazio"}), 400
    if descricao is not None and not isinstance(descricao, str):
        return jsonify({"erro": "A descrição personalizada deve ser um texto"}), 400
    if titulo is not None and len(titulo) > LIMITE_TITULO:
        raise ErroValidacao(f"O campo 'titulo' deve ter no máximo {LIMITE_TITULO} caracteres")
    if descricao is not None and len(descricao) > LIMITE_DESCRICAO:
        raise ErroValidacao(f"O campo 'descricao' deve ter no máximo {LIMITE_DESCRICAO} caracteres")

    try:
        incidente = catalogo_prototipos.clonar(
            modelo_id,
            titulo=titulo,
            descricao=descricao,
        )
    except KeyError:
        return jsonify({"erro": "Modelo de incidente não encontrado"}), 404

    data_hora = _data_hora(dados)
    conn = get_db_connection()
    cursor = executar(
        conn,
        "INSERT INTO incidentes (titulo, categoria, descricao, data_hora, status) "
        "VALUES (?, ?, ?, ?, ?) RETURNING id",
        (
            incidente.titulo,
            incidente.categoria,
            incidente.descricao,
            data_hora,
            "Aberto",
        ),
    )
    novo_id = cursor.fetchone()["id"]
    conn.commit()
    conn.close()

    return jsonify({
        "id": novo_id,
        "titulo": incidente.titulo,
        "categoria": incidente.categoria,
        "descricao": incidente.descricao,
        "data_hora": data_hora,
        "status": "Aberto",
    }), 201


@app.route("/incidentes/<int:id>/status", methods=["PATCH"])
def atualizar_status(id):
    dados = request.get_json(silent=True)
    if dados is not None and not isinstance(dados, dict):
        raise ErroValidacao("O corpo da requisição deve ser um objeto JSON")
    novo_status = dados.get("status") if dados else None

    if isinstance(novo_status, str):
        novo_status = unicodedata.normalize("NFC", novo_status)
    else:
        novo_status = None

    if not novo_status or novo_status not in STATUS_VALIDOS:
        return jsonify({
            "erro": f"Status inválido. Use um dos: {', '.join(STATUS_VALIDOS)}"
        }), 400
    conn = get_db_connection()
    incidente = executar(conn, "SELECT * FROM incidentes WHERE id = ?", (id,)).fetchone()

    if incidente is None:
        conn.close()
        return jsonify({"erro": "Incidente não encontrado"}), 404

    executar(conn, "UPDATE incidentes SET status = ? WHERE id = ?", (novo_status, id))
    conn.commit()
    conn.close()

    return jsonify({"id": id, "status": novo_status}), 200


if __name__ == "__main__":
    init_db()
    app.run(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "5000")),
        debug=os.environ.get("FLASK_DEBUG") == "1",
    )
