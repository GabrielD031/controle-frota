"""Testes do banco de dados. Rode com:  python test_db.py

Usam um banco "na memória" (':memory:'): nasce vazio a cada teste e some no fim,
então nunca encostam no seu frota.db de verdade.
"""

import sqlite3

import db


def banco_com_um_veiculo():
    conexao = db.conectar(":memory:")
    db.criar_tabelas(conexao)
    veiculo_id = db.inserir_veiculo(conexao, {
        "placa": "ABC1D23", "chassi": "9BD27801AM1234567", "renavam": "12345678901",
        "marca": "Fiat", "modelo": "Fiorino", "ano": 2021,
        "data_compra": "2024-01-10", "km_compra": 0, "km_atual": 50000,
    })
    plano_a = db.inserir_plano(conexao, veiculo_id, "Revisão geral", 12, 10000)
    plano_b = db.inserir_plano(conexao, veiculo_id, "Pneus", 6, 10000)
    return conexao, veiculo_id, plano_a, plano_b


def km_do_veiculo(conexao, veiculo_id):
    return conexao.execute("SELECT km_atual FROM veiculos WHERE id = ?", (veiculo_id,)).fetchone()[0]


def total_de_revisoes(conexao):
    return conexao.execute("SELECT COUNT(*) FROM revisoes").fetchone()[0]


def testa_registrar_revisao_grava_tudo():
    conexao, vid, plano_a, plano_b = banco_com_um_veiculo()
    db.registrar_revisao(conexao, vid, [plano_a, plano_b], "2026-12-01", 52000,
                         "Oficina Silva", 500.0, "")
    assert total_de_revisoes(conexao) == 2
    assert km_do_veiculo(conexao, vid) == 52000
    # o custo entra só na primeira linha, para não ser somado duas vezes
    total = conexao.execute("SELECT SUM(custo) FROM revisoes").fetchone()[0]
    assert total == 500.0


def testa_revisao_avulsa_nao_precisa_de_plano():
    conexao, vid, _, _ = banco_com_um_veiculo()
    db.registrar_revisao(conexao, vid, [], "2026-12-01", 51000, "Auto Elétrica", 85.0, "Lâmpada")
    linha = conexao.execute("SELECT plano_id FROM revisoes").fetchone()
    assert linha["plano_id"] is None


def testa_km_nunca_desce():
    conexao, vid, plano_a, _ = banco_com_um_veiculo()
    db.registrar_revisao(conexao, vid, [plano_a], "2025-01-01", 40000, "Oficina", 0.0, "")
    assert km_do_veiculo(conexao, vid) == 50000  # uma revisão antiga não faz o km voltar


def testa_se_um_passo_falha_nada_e_salvo():
    """O ponto principal: tudo ou nada (a 'A' de atomicidade do ACID)."""
    conexao, vid, plano_a, _ = banco_com_um_veiculo()
    plano_que_nao_existe = 999
    try:
        # o 1º plano é válido, o 2º não existe: o banco recusa e desfaz o 1º também
        db.registrar_revisao(conexao, vid, [plano_a, plano_que_nao_existe], "2026-12-01",
                             52000, "Oficina", 500.0, "")
        assert False, "deveria ter dado erro"
    except sqlite3.IntegrityError:
        pass
    assert total_de_revisoes(conexao) == 0        # nenhuma revisão ficou pela metade
    assert km_do_veiculo(conexao, vid) == 50000   # e o km não mudou


if __name__ == "__main__":
    testes = [f for nome, f in sorted(globals().items()) if nome.startswith("testa_")]
    for teste in testes:
        teste()
        print(f"ok  {teste.__name__}")
    print(f"\n{len(testes)} testes passaram.")
