"""Testa o caminho PostgreSQL de app.py com psycopg2 simulado (sem serviço externo)."""

import sys
import types
from unittest.mock import Mock

import pytest

import app


@pytest.fixture
def postgres_env(monkeypatch):
    monkeypatch.setenv("DB_HOST", "postgres-teste")
    monkeypatch.setenv("DB_PORT", "5433")
    monkeypatch.setenv("POSTGRES_DB", "cyberflow_test")
    monkeypatch.setenv("POSTGRES_USER", "qa_user")
    monkeypatch.setenv("POSTGRES_PASSWORD", "senha-de-teste")


class FakeCursor:
    def __init__(self):
        self.executions = []

    def execute(self, sql, params=()):
        self.executions.append((sql, params))

    def fetchone(self):
        return {"id": 42}

    def fetchall(self):
        return []


class FakeConnection:
    def __init__(self):
        self.fake_cursor = FakeCursor()
        self.commits = 0
        self.closes = 0

    def cursor(self):
        return self.fake_cursor

    def commit(self):
        self.commits += 1

    def close(self):
        self.closes += 1


def instalar_psycopg2_falso(monkeypatch, conexao=None):
    """Injeta psycopg2 e psycopg2.extras falsos em sys.modules."""
    modulo = types.ModuleType("psycopg2")
    modulo.__path__ = []

    class OperationalError(Exception):
        pass

    class RealDictCursor:
        pass

    extras = types.ModuleType("psycopg2.extras")
    extras.RealDictCursor = RealDictCursor
    modulo.OperationalError = OperationalError
    modulo.connect = Mock(return_value=conexao or FakeConnection())

    monkeypatch.setitem(sys.modules, "psycopg2", modulo)
    monkeypatch.setitem(sys.modules, "psycopg2.extras", extras)
    return modulo, OperationalError, RealDictCursor


def test_config_postgres_le_variaveis_de_ambiente(postgres_env):
    configuracao = app._config_postgres()

    assert configuracao == {
        "host": "postgres-teste",
        "port": 5433,
        "dbname": "cyberflow_test",
        "user": "qa_user",
        "password": "senha-de-teste",
        "connect_timeout": 5,
    }


def test_config_postgres_rejeita_variavel_obrigatoria_ausente(monkeypatch):
    monkeypatch.setenv("DB_HOST", "postgres-teste")
    monkeypatch.setenv("POSTGRES_DB", "cyberflow_test")
    monkeypatch.setenv("POSTGRES_USER", "qa_user")
    monkeypatch.delenv("POSTGRES_PASSWORD", raising=False)

    with pytest.raises(RuntimeError, match="POSTGRES_PASSWORD"):
        app._config_postgres()


def test_get_db_connection_chama_psycopg2_com_real_dict_cursor(
    postgres_env, monkeypatch
):
    conexao_esperada = FakeConnection()
    modulo, _, real_dict_cursor = instalar_psycopg2_falso(
        monkeypatch, conexao=conexao_esperada
    )

    conexao = app.get_db_connection()

    assert conexao is conexao_esperada
    argumentos = modulo.connect.call_args.kwargs
    assert argumentos["cursor_factory"] is real_dict_cursor
    assert argumentos["host"] == "postgres-teste"
    assert argumentos["port"] == 5433
    assert argumentos["dbname"] == "cyberflow_test"
    assert argumentos["user"] == "qa_user"
    assert argumentos["password"] == "senha-de-teste"


def test_executar_converte_placeholders_para_postgres(postgres_env):
    conexao = FakeConnection()

    cursor = app.executar(
        conexao,
        "SELECT * FROM incidentes WHERE id = ? AND status = ?",
        (7, "Aberto"),
    )

    assert cursor is conexao.fake_cursor
    assert conexao.fake_cursor.executions == [
        (
            "SELECT * FROM incidentes WHERE id = %s AND status = %s",
            (7, "Aberto"),
        )
    ]


def test_conectar_com_retry_tenta_novamente_apos_operational_error(
    postgres_env, monkeypatch
):
    _, operational_error, _ = instalar_psycopg2_falso(monkeypatch)
    conexao_esperada = FakeConnection()
    obter_conexao = Mock(
        side_effect=[operational_error("Postgres ainda iniciando"), conexao_esperada]
    )
    monkeypatch.setattr(app, "get_db_connection", obter_conexao)
    pausa = Mock()
    monkeypatch.setattr(app.time, "sleep", pausa)

    conexao = app.conectar_com_retry(tentativas=3, espera=0)

    assert conexao is conexao_esperada
    assert obter_conexao.call_count == 2
    pausa.assert_called_once_with(0)


def test_conectar_com_retry_propaga_erro_na_ultima_tentativa(
    postgres_env, monkeypatch
):
    _, operational_error, _ = instalar_psycopg2_falso(monkeypatch)
    obter_conexao = Mock(side_effect=operational_error("Postgres indisponível"))
    monkeypatch.setattr(app, "get_db_connection", obter_conexao)
    monkeypatch.setattr(app.time, "sleep", Mock())

    with pytest.raises(operational_error):
        app.conectar_com_retry(tentativas=2, espera=0)

    assert obter_conexao.call_count == 2


def test_init_db_usa_serial_primary_key_no_postgres(postgres_env, monkeypatch):
    conexao = FakeConnection()
    instalar_psycopg2_falso(monkeypatch, conexao=conexao)

    app.init_db()

    sql, parametros = conexao.fake_cursor.executions[0]
    assert "SERIAL PRIMARY KEY" in sql
    assert parametros == ()
    assert conexao.commits == 1
    assert conexao.closes == 1


def test_post_incidentes_executa_insert_pelo_caminho_postgres(
    postgres_env, monkeypatch
):
    conexao = FakeConnection()
    modulo, _, _ = instalar_psycopg2_falso(monkeypatch, conexao=conexao)
    monkeypatch.setitem(app.app.config, "TESTING", True)

    response = app.app.test_client().post(
        "/incidentes",
        json={"titulo": "Teste PostgreSQL", "categoria": "Phishing"},
    )

    assert response.status_code == 201
    assert response.get_json()["id"] == 42
    assert modulo.connect.called
    sql, parametros = conexao.fake_cursor.executions[0]
    assert "INSERT INTO incidentes" in sql
    assert "%s" in sql
    assert parametros[0] == "Teste PostgreSQL"
    assert conexao.commits == 1
    assert conexao.closes == 1
