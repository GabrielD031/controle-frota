"""Testes das telas (Flask test client). Rode com:  python test_web.py

Cada teste usa um banco temporário e uma data fixa: nunca toca no seu frota.db.
"""

import os
import re
import tempfile
from datetime import date

import app as aplicacao
import dados_demo
import db

HOJE = date(2026, 12, 3)


def cliente(com_demo=True):
    pasta = tempfile.mkdtemp()
    caminho = os.path.join(pasta, "teste.db")
    app = aplicacao.criar_app(caminho, HOJE)
    if com_demo:
        c = db.conectar(caminho)
        dados_demo.carregar(c, HOJE)
        c.close()
    return app.test_client(), caminho


def token(cl, url="/veiculos/novo"):
    html = cl.get(url).get_data(as_text=True)
    return re.search(r'name="csrf" value="([0-9a-f]+)"', html).group(1)


def contar(caminho, tabela):
    c = db.conectar(caminho)
    n = c.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()[0]
    c.close()
    return n


def novo_form(csrf, **extra):
    form = {"csrf": csrf, "placa": "JKL4M56", "chassi": "9BD27801AM7654321",
            "renavam": "98765432101", "marca": "Ford", "modelo": "Ka", "ano": "2020",
            "data_compra": "2025-06-01", "km_compra": "1.000", "plano_0": "1"}
    form.update(extra)
    return form


def testa_paginas_principais_abrem():
    cl, _ = cliente()
    for url in ("/", "/veiculos/1", "/veiculos/novo"):
        assert cl.get(url).status_code == 200, url
    assert cl.get("/veiculos/9999").status_code == 404


def testa_painel_mostra_status_em_texto():
    cl, _ = cliente()
    html = cl.get("/").get_data(as_text=True)
    assert "ABC1D23" in html and ("VENCIDO" in html or "ATENÇÃO" in html)


def testa_post_sem_token_e_recusado():
    cl, caminho = cliente()
    r = cl.post("/veiculos/novo", data=novo_form(""))
    assert r.status_code == 400
    assert contar(caminho, "veiculos") == 3


def testa_cadastro_completo():
    cl, caminho = cliente()
    r = cl.post("/veiculos/novo", data=novo_form(token(cl)), follow_redirects=True)
    assert r.status_code == 200 and "JKL4M56" in r.get_data(as_text=True)
    assert contar(caminho, "veiculos") == 4 and contar(caminho, "planos") >= 1


def testa_cadastro_invalido_mostra_erros_e_nao_salva():
    cl, caminho = cliente()
    r = cl.post("/veiculos/novo", data=novo_form(token(cl), placa="XX", km_compra="abc"))
    html = r.get_data(as_text=True)
    assert r.status_code == 400 and "Placa inválida" in html and "Km na compra" in html
    assert 'value="XX"' in html            # o que foi digitado volta preenchido
    assert contar(caminho, "veiculos") == 3


def testa_placa_repetida_e_recusada():
    cl, caminho = cliente()
    r = cl.post("/veiculos/novo", data=novo_form(token(cl), placa="ABC1D23"))
    assert r.status_code == 400 and "Já existe" in r.get_data(as_text=True)
    assert contar(caminho, "veiculos") == 3


def testa_html_digitado_e_escapado():
    cl, _ = cliente()
    ataque = "<script>alert(1)</script>"
    r = cl.post("/veiculos/novo", data=novo_form(token(cl), marca=ataque, placa="XX"))
    html = r.get_data(as_text=True)
    assert ataque not in html and "&lt;script&gt;" in html


def testa_registrar_revisao_e_km_sobe():
    cl, caminho = cliente()
    c = db.conectar(caminho)
    antes = db.buscar_veiculo_por_id(c, 1)["km_atual"]
    plano = db.listar_planos(c, 1)[0]["id"]
    c.close()
    r = cl.post("/veiculos/1/revisao", data={
        "csrf": token(cl, "/veiculos/1"), "planos": str(plano), "data": "2026-12-01",
        "km": str(antes + 500), "local": "Oficina Teste", "custo": "350,00"},
        follow_redirects=True)
    assert "Revisão registrada" in r.get_data(as_text=True)
    c = db.conectar(caminho)
    assert db.buscar_veiculo_por_id(c, 1)["km_atual"] == antes + 500
    c.close()


def testa_revisao_com_plano_de_outro_veiculo_e_recusada():
    cl, caminho = cliente()
    c = db.conectar(caminho)
    plano_alheio = db.listar_planos(c, 2)[0]["id"]
    c.close()
    antes = contar(caminho, "revisoes")
    r = cl.post("/veiculos/1/revisao", data={
        "csrf": token(cl, "/veiculos/1"), "planos": str(plano_alheio), "data": "2026-12-01",
        "km": "50000", "local": "X", "custo": "0"})
    assert r.status_code == 400 and contar(caminho, "revisoes") == antes


def testa_km_nao_pode_diminuir():
    cl, caminho = cliente()
    r = cl.post("/veiculos/1/km", data={"csrf": token(cl, "/veiculos/1"), "km_novo": "1"})
    assert r.status_code == 400 and "não pode diminuir" in r.get_data(as_text=True)


def testa_renovar_documento():
    cl, caminho = cliente()
    r = cl.post("/veiculos/1/documento", data={
        "csrf": token(cl, "/veiculos/1"), "tipo": "IPVA", "vencimento": "2030-01-31"},
        follow_redirects=True)
    assert "31/01/2030" in r.get_data(as_text=True)


def testa_tipo_de_documento_inventado_e_recusado():
    cl, _ = cliente()
    r = cl.post("/veiculos/1/documento", data={
        "csrf": token(cl, "/veiculos/1"), "tipo": "Outro", "vencimento": "2030-01-31"})
    assert r.status_code == 400


def testa_pagina_de_custos():
    cl, _ = cliente()
    r = cl.get("/custos")
    html = r.get_data(as_text=True)
    assert r.status_code == 200 and "ABC1D23" in html and "R$" in html


if __name__ == "__main__":
    testes = [f for nome, f in sorted(globals().items()) if nome.startswith("testa_")]
    for teste in testes:
        teste()
        print(f"ok  {teste.__name__}")
    print(f"\n{len(testes)} testes passaram.")
