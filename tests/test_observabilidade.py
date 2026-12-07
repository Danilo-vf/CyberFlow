import json
import logging
import sys

import pytest

import app


@pytest.fixture
def client(tmp_path):
    """Banco SQLite temporário para cada teste."""
    app.DB_NAME = str(tmp_path / "test_observabilidade.db")
    app.init_db()
    app.app.config["TESTING"] = True

    with app.app.test_client() as client:
        yield client


# --- /health ---------------------------------------------------------------

def test_health_ok(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.get_json() == {"status": "ok", "db": "ok"}


def test_health_retorna_503_quando_banco_indisponivel(client, tmp_path):
    app.DB_NAME = str(tmp_path / "pasta-que-nao-existe" / "x.db")

    response = client.get("/health")
    assert response.status_code == 503
    assert response.get_json() == {"status": "erro", "db": "erro"}


# --- /metrics --------------------------------------------------------------

def test_metrics_expoe_metricas_do_cyberflow(client):
    client.get("/incidentes")

    response = client.get("/metrics")
    body = response.get_data(as_text=True)
    assert response.status_code == 200
    assert response.content_type.startswith("text/plain")
    assert 'cyberflow_http_requests_total{method="GET",route="/incidentes",status="200"}' in body
    assert "cyberflow_http_request_duration_seconds_bucket" in body

    # O prometheus_client expõe métricas padrão de processo somente no Linux.
    # No Windows (ambiente local de desenvolvimento), essa métrica não existe.
    # A asserção permanece ativa no Linux, inclusive na CI e no container Docker.
    if sys.platform.startswith("linux"):
        assert "process_resident_memory_bytes" in body


def test_health_e_metrics_nao_contam_como_trafego(client):
    client.get("/health")
    client.get("/metrics")

    body = client.get("/metrics").get_data(as_text=True)
    assert 'route="/health"' not in body
    assert 'route="/metrics"' not in body


# --- erros sempre em JSON --------------------------------------------------

def test_rota_inexistente_retorna_404_em_json(client):
    response = client.get("/nao-existe")

    assert response.status_code == 404
    assert response.get_json() == {"erro": "Rota não encontrada"}


def test_metodo_nao_permitido_retorna_405_em_json(client):
    response = client.delete("/incidentes")
    assert response.status_code == 405
    assert response.get_json() == {"erro": "Método não permitido"}
    assert "GET" in response.headers["Allow"]


def test_corpo_grande_demais_retorna_413_em_json(client):
    payload = {"titulo": "A" * 100_000, "categoria": "Phishing"}

    response = client.post("/incidentes", json=payload)

    assert response.status_code == 413
    assert "erro" in response.get_json()


def test_erro_inesperado_retorna_500_em_json(client, monkeypatch):
    def quebrar():
        raise RuntimeError("falha simulada")

    monkeypatch.setattr(app, "get_db_connection", quebrar)
    app.app.config["PROPAGATE_EXCEPTIONS"] = False

    response = client.get("/incidentes")

    assert response.status_code == 500
    assert response.get_json() == {"erro": "Erro interno do servidor"}


# --- validação de entrada --------------------------------------------------

@pytest.mark.parametrize(
    "payload",
    [
        {"titulo": {"a": 1}, "categoria": "Phishing"},
        {"titulo": 123, "categoria": "Phishing"},
        {"titulo": "   ", "categoria": "Phishing"},
        {"titulo": "A" * 201, "categoria": "Phishing"},
        {"titulo": "Teste", "categoria": ["x"]},
        {"titulo": "Teste", "categoria": "C" * 51},
        {"titulo": "Teste", "categoria": "Phishing", "descricao": {"a": 1}},
        {"titulo": "Teste", "categoria": "Phishing", "descricao": "D" * 2001},
        {"titulo": "Teste", "categoria": "Phishing", "data_hora": "ontem??"},
        {"titulo": "Teste", "categoria": "Phishing", "data_hora": 5},
        [1],
        "abc",
    ],
)
def test_criar_incidente_com_entrada_invalida_retorna_400(client, payload):
    response = client.post("/incidentes", json=payload)
    assert response.status_code == 400
    assert response.get_json()["erro"]
    assert client.get("/incidentes").get_json() == []


def test_criar_incidente_remove_espacos_do_titulo_e_da_categoria(client):
    response = client.post(
        "/incidentes", json={"titulo": "  Teste  ", "categoria": " Phishing "}
    )

    assert response.status_code == 201
    assert response.get_json()["titulo"] == "Teste"
    assert response.get_json()["categoria"] == "Phishing"


@pytest.mark.parametrize("corpo", [["Resolvido"], "Resolvido"])
def test_atualizar_status_com_corpo_que_nao_e_objeto_retorna_400(client, corpo):
    response = client.patch("/incidentes/1/status", json=corpo)

    assert response.status_code == 400
    assert response.get_json()["erro"]


def test_atualizar_status_que_nao_e_texto_retorna_400(client):
    response = client.patch("/incidentes/1/status", json={"status": 5})
    assert response.status_code == 400
    assert "Status inválido" in response.get_json()["erro"]


def test_clonar_modelo_com_data_hora_invalida_retorna_400(client):
    response = client.post(
        "/incidentes/modelos/phishing/clonar", json={"data_hora": "ontem??"}
    )

    assert response.status_code == 400
    assert "data_hora" in response.get_json()["erro"]


# --- logs JSON -------------------------------------------------------------

def test_formatador_json_gera_uma_linha_com_os_campos_de_requisicao():
    registro = logging.LogRecord(
        "cyberflow", logging.INFO, __file__, 1, "requisicao", None, None
    )
    registro.method = "GET"
    registro.route = "/incidentes"
    registro.status = 200
    registro.duration_ms = 1.23

    linha = app.FormatadorJSON().format(registro)
    dados = json.loads(linha)
    assert "\n" not in linha
    assert dados["level"] == "INFO"
    assert dados["method"] == "GET"
    assert dados["route"] == "/incidentes"
    assert dados["status"] == 200
    assert dados["duration_ms"] == 1.23
    assert dados["ts"].endswith("Z")
