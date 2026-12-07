#!/usr/bin/env python3
"""Gera tráfego sintético para o CyberFlow, para alimentar o dashboard do Grafana na demo.

Só usa a biblioteca padrão do Python (nada para instalar).

Exemplos:
    python scripts/gerar_trafego.py                      # 60 s contra http://localhost:8080/api
    python scripts/gerar_trafego.py --duracao 120        # 2 minutos
    python scripts/gerar_trafego.py --erros 0.3          # 30% das requisições com erro 4xx
    python scripts/gerar_trafego.py --base-url http://localhost:5000   # direto no backend

O que gera:
    - tráfego normal: GET /incidentes, GET /modelos-incidente, POST /incidentes,
      POST /incidentes/modelos/<modelo>/clonar e PATCH /incidentes/<id>/status;
    - erros 4xx de propósito (corpo inválido, rota inexistente, incidente inexistente,
      status inválido), para o painel "Taxa de erro" mostrar atividade.

Atenção: cria incidentes de verdade no banco (títulos começam com "[demo]").
Use `docker compose down -v` depois, se quiser limpar os dados.
"""
import argparse
import json
import random
import time
import urllib.error
import urllib.request
from collections import Counter

MODELOS = ["phishing", "ransomware", "malware", "ddos", "vazamento-dados", "acesso-indevido"]
CATEGORIAS = ["Phishing", "Malware", "Ransomware", "DDoS", "Vazamento de dados", "Acesso indevido"]
STATUS = ["Aberto", "Em Análise", "Resolvido"]


def chamar(base, metodo, caminho, corpo=None, bruto=None):
    """Faz a requisição e devolve (status, json_ou_None). Nunca levanta erro HTTP."""
    dados = bruto if bruto is not None else (json.dumps(corpo).encode() if corpo is not None else None)
    req = urllib.request.Request(base + caminho, data=dados, method=metodo)
    if dados is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            texto = resp.read().decode() or "null"
            return resp.status, json.loads(texto)
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode() or "null")
        except ValueError:
            return e.code, None


def novo_incidente(n):
    return {
        "titulo": f"[demo] Incidente {n}",
        "categoria": random.choice(CATEGORIAS),
        "descricao": "Gerado pelo script de tráfego da demonstração.",
    }


def acao_normal(base, ids):
    sorteio = random.random()
    if sorteio < 0.35:
        return chamar(base, "GET", "/incidentes")
    if sorteio < 0.45:
        return chamar(base, "GET", "/modelos-incidente")
    if sorteio < 0.70:
        st, corpo = chamar(base, "POST", "/incidentes", novo_incidente(random.randint(1, 9999)))
        if st == 201 and isinstance(corpo, dict) and "id" in corpo:
            ids.append(corpo["id"])
        return st, corpo
    if sorteio < 0.85:
        st, corpo = chamar(base, "POST", f"/incidentes/modelos/{random.choice(MODELOS)}/clonar", {})
        if st == 201 and isinstance(corpo, dict) and "id" in corpo:
            ids.append(corpo["id"])
        return st, corpo
    if ids:
        return chamar(base, "PATCH", f"/incidentes/{random.choice(ids)}/status", {"status": random.choice(STATUS)})
    return chamar(base, "GET", "/incidentes")


def acao_erro(base):
    tipo = random.choice(["sem_titulo", "json_quebrado", "rota", "id", "status", "modelo"])
    if tipo == "sem_titulo":  # 400
        return chamar(base, "POST", "/incidentes", {"categoria": "Phishing"})
    if tipo == "json_quebrado":  # 400
        return chamar(base, "POST", "/incidentes", bruto=b"{isto nao e json")
    if tipo == "rota":  # 404
        return chamar(base, "GET", "/rota-que-nao-existe")
    if tipo == "id":  # 404
        return chamar(base, "PATCH", "/incidentes/999999/status", {"status": "Resolvido"})
    if tipo == "status":  # 400 (ou 404 se o id não existir)
        return chamar(base, "PATCH", "/incidentes/1/status", {"status": "Invalido"})
    return chamar(base, "POST", "/incidentes/modelos/modelo-inexistente/clonar", {})  # 404


def main():
    p = argparse.ArgumentParser(description="Gera tráfego para o dashboard do CyberFlow.")
    p.add_argument("--base-url", default="http://localhost:8080/api",
                   help="URL base da API (padrão: http://localhost:8080/api, via nginx)")
    p.add_argument("--duracao", type=int, default=60, help="duração em segundos (padrão: 60)")
    p.add_argument("--rps", type=float, default=5, help="requisições por segundo (padrão: 5)")
    p.add_argument("--erros", type=float, default=0.15,
                   help="fração de requisições com erro 4xx proposital, de 0 a 1 (padrão: 0.15)")
    a = p.parse_args()
    base = a.base_url.rstrip("/")

    try:
        st, _ = chamar(base, "GET", "/incidentes")
    except (urllib.error.URLError, OSError) as e:
        raise SystemExit(f"Não consegui falar com {base}: {e}\nO app está no ar? (docker compose up)")
    if st != 200:
        raise SystemExit(f"{base}/incidentes respondeu {st}; confira a URL base.")

    print(f"Gerando tráfego em {base} por {a.duracao}s (~{a.rps}/s, {a.erros:.0%} de erros). Ctrl+C para parar.")
    ids, contagem = [], Counter()
    fim = time.time() + a.duracao
    intervalo = 1.0 / max(a.rps, 0.1)
    try:
        while time.time() < fim:
            inicio = time.time()
            try:
                st, _ = acao_erro(base) if random.random() < a.erros else acao_normal(base, ids)
                contagem[st] += 1
            except (urllib.error.URLError, OSError):
                contagem["falha de rede"] += 1
            time.sleep(max(0.0, intervalo - (time.time() - inicio)))
    except KeyboardInterrupt:
        print("\nInterrompido.")
    total = sum(contagem.values())
    print(f"Pronto: {total} requisições.")
    for codigo, n in sorted(contagem.items(), key=lambda x: str(x[0])):
        print(f"  {codigo}: {n}")


if __name__ == "__main__":
    main()
