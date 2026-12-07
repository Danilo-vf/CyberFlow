"""Testes adicionais do contrato de API solicitados para QA (Caio)."""

import pytest

import app


@pytest.fixture
def qa_client(tmp_path, monkeypatch):
    """Usa um SQLite temporário para não alterar o banco do projeto."""
    monkeypatch.delenv("DB_HOST", raising=False)
    monkeypatch.setattr(app, "DB_NAME", str(tmp_path / "qa_contract.db"))
    monkeypatch.setitem(app.app.config, "TESTING", True)
    app.init_db()

    with app.app.test_client() as test_client:
        yield test_client


def assert_erro_json(response, status):
    assert response.status_code == status
    assert response.is_json
    corpo = response.get_json()
    assert isinstance(corpo, dict)
    assert isinstance(corpo.get("erro"), str)
    assert corpo["erro"].strip()


@pytest.mark.parametrize(
    "titulo",
    [
        pytest.param({"valor": "objeto"}, id="objeto"),
        pytest.param(123, id="numero"),
        pytest.param("", id="vazio"),
        pytest.param("   ", id="somente-espacos"),
    ],
)
def test_post_incidentes_rejeita_titulo_invalido(qa_client, titulo):
    response = qa_client.post(
        "/incidentes",
        json={"titulo": titulo, "categoria": "Phishing"},
    )
    assert_erro_json(response, 400)


@pytest.mark.parametrize(
    "corpo",
    [
        pytest.param(["item 1", "item 2"], id="lista-json"),
        pytest.param("texto simples", id="texto-json"),
    ],
)
def test_post_incidentes_rejeita_corpo_que_nao_seja_objeto(qa_client, corpo):
    response = qa_client.post("/incidentes", json=corpo)
    assert_erro_json(response, 400)


def test_post_incidentes_rejeita_corpo_em_texto_plano(qa_client):
    response = qa_client.post(
        "/incidentes",
        data="texto simples",
        content_type="text/plain",
    )
    assert_erro_json(response, 400)


def test_post_incidentes_rejeita_titulo_gigante(qa_client):
    response = qa_client.post(
        "/incidentes",
        json={"titulo": "T" * 201, "categoria": "Phishing"},
    )
    assert_erro_json(response, 400)


def test_patch_status_rejeita_corpo_em_lista(qa_client):
    response = qa_client.patch("/incidentes/1/status", json=["Resolvido"])
    assert_erro_json(response, 400)


@pytest.mark.parametrize(
    "status",
    [
        pytest.param(123, id="numero"),
        pytest.param(["Resolvido"], id="lista"),
        pytest.param({"valor": "Resolvido"}, id="objeto"),
    ],
)
def test_patch_status_rejeita_status_que_nao_seja_texto(qa_client, status):
    response = qa_client.patch(
        "/incidentes/1/status",
        json={"status": status},
    )
    assert_erro_json(response, 400)


def test_patch_status_retorna_404_para_id_inexistente(qa_client):
    response = qa_client.patch(
        "/incidentes/987654/status",
        json={"status": "Resolvido"},
    )
    assert_erro_json(response, 404)


def test_rota_inexistente_retorna_404_em_json(qa_client):
    response = qa_client.get("/rota-que-nao-existe")
    assert_erro_json(response, 404)


def test_metodo_errado_retorna_405_em_json(qa_client):
    response = qa_client.post("/health")
    assert_erro_json(response, 405)


def test_health_retorna_200_com_banco_ok(qa_client):
    response = qa_client.get("/health")

    assert response.status_code == 200
    assert response.get_json() == {"status": "ok", "db": "ok"}


def test_metrics_expoe_metricas_depois_de_uma_requisicao(qa_client):
    requisicao = qa_client.get("/incidentes")
    assert requisicao.status_code == 200

    response = qa_client.get("/metrics")
    metricas = response.get_data(as_text=True)

    assert response.status_code == 200
    assert response.content_type.startswith("text/plain")
    assert "cyberflow_http_requests_total" in metricas
    assert "cyberflow_http_request_duration_seconds" in metricas
