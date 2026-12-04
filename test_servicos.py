"""Testes da camada de serviços. Rode com:  python test_servicos.py"""

from datetime import date

import db
import regras
import servicos

HOJE = date(2026, 12, 3)


class Formulario(dict):
    """Imita o request.form do Flask (dict com getlist)."""
    def getlist(self, nome):
        valor = self.get(nome, [])
        return valor if isinstance(valor, list) else [valor]


def banco():
    conexao = db.conectar(":memory:")
    db.criar_tabelas(conexao)
    return conexao


def veiculo_basico(conexao, km_atual=50000, data_compra="2025-12-03"):
    vid = db.inserir_veiculo(conexao, {
        "placa": "ABC1D23", "chassi": "9BD27801AM1234567", "renavam": "12345678901",
        "marca": "Fiat", "modelo": "Fiorino", "ano": 2021,
        "data_compra": data_compra, "km_compra": 40000, "km_atual": km_atual})
    return vid


def testa_descrever_prazo():
    assert servicos.descrever_prazo(0) == "vence hoje"
    assert servicos.descrever_prazo(1) == "vence em 1 dia"
    assert servicos.descrever_prazo(12) == "vence em 12 dias"
    assert servicos.descrever_prazo(-1) == "venceu há 1 dia"
    assert servicos.descrever_prazo(-5) == "venceu há 5 dias"


def testa_descrever_regra():
    assert servicos.descrever_regra({"intervalo_meses": 12, "intervalo_km": 10000}) == \
        "a cada 12 meses ou 10.000 km (o que vier primeiro)"
    assert servicos.descrever_regra({"intervalo_meses": 24, "intervalo_km": None}) == "a cada 24 meses"


def testa_painel_ordena_pior_primeiro_e_conta():
    con = banco()
    vid = veiculo_basico(con, km_atual=50500)           # plano de 10.000 km vence em 50.000
    db.inserir_plano(con, vid, "Revisão geral", 12, 10000)  # passou do km -> VENCIDO
    db.salvar_documento(con, vid, "IPVA", "2027-06-01")
    painel = servicos.montar_painel(con, HOJE)
    assert painel["contagem"][regras.VENCIDO] == 1
    assert painel["total_alertas"] == 1
    assert painel["alertas"][0]["item"] == "Revisão geral"
    assert painel["veiculos"][0]["status"] == regras.VENCIDO


def testa_progresso_das_barras():
    con = banco()
    vid = veiculo_basico(con, km_atual=45000, data_compra="2026-06-03")           # andou 5.000 de 10.000
    db.inserir_plano(con, vid, "Revisão geral", 12, 10000)
    v = servicos.avaliar_veiculo(con, db.buscar_veiculo_por_id(con, vid), HOJE)
    plano = v["planos"][0]
    assert plano["progresso_km"] == 50
    assert plano["status"] == regras.EM_DIA
    assert plano["origem"] == "compra"


def testa_barra_nunca_passa_de_100():
    con = banco()
    vid = veiculo_basico(con, km_atual=90000)
    db.inserir_plano(con, vid, "Revisão geral", None, 10000)
    v = servicos.avaliar_veiculo(con, db.buscar_veiculo_por_id(con, vid), HOJE)
    assert v["planos"][0]["progresso_km"] == 100
    assert v["status"] == regras.VENCIDO


def formulario_valido(**extra):
    base = {"placa": "abc-1d23", "chassi": "9BD27801AM1234567", "renavam": "12345678901",
            "marca": "Fiat", "modelo": "Fiorino", "ano": "2021",
            "data_compra": "2025-12-01", "km_compra": "40.000", "doc_1": "2027-01-31",
            "plano_0": "1"}
    base.update(extra)
    return Formulario(base)


def testa_novo_veiculo_valido():
    dados, docs, planos, erros = servicos.validar_novo_veiculo(formulario_valido(), HOJE)
    assert erros == []
    assert dados["placa"] == "ABC1D23" and dados["km_compra"] == 40000 and dados["km_atual"] == 40000
    assert docs == [("IPVA", "2027-01-31")]
    assert planos == [("Revisão geral", 12, 10000)]


def testa_novo_veiculo_junta_todos_os_erros():
    _, _, _, erros = servicos.validar_novo_veiculo(
        formulario_valido(placa="123", chassi="x", data_compra="31/02/2026"), HOJE)
    assert len(erros) == 3


def testa_novo_veiculo_rejeita_data_futura_e_km_menor():
    _, _, _, erros = servicos.validar_novo_veiculo(
        formulario_valido(data_compra="2027-01-01", km_atual="100"), HOJE)
    assert any("futuro" in e for e in erros) and any("menor" in e for e in erros)


def testa_revisao_rejeita_plano_de_outro_veiculo():
    con = banco()
    vid = veiculo_basico(con)
    meu_plano = db.inserir_plano(con, vid, "Revisão geral", 12, 10000)
    form = Formulario({"planos": [str(meu_plano), "999"], "data": "2026-12-01", "km": "50.100",
                       "local": "Oficina", "custo": "1.234,50"})
    _, erros = servicos.validar_revisao(form, db.buscar_veiculo_por_id(con, vid),
                                        db.listar_planos(con, vid), HOJE)
    assert any("Plano inválido" in e for e in erros)


def testa_revisao_valida_converte_custo():
    con = banco()
    vid = veiculo_basico(con)
    plano = db.inserir_plano(con, vid, "Revisão geral", 12, 10000)
    form = Formulario({"planos": [str(plano)], "data": "2026-12-01", "km": "50.100",
                       "local": "Oficina", "custo": "1.234,50"})
    dados, erros = servicos.validar_revisao(form, db.buscar_veiculo_por_id(con, vid),
                                            db.listar_planos(con, vid), HOJE)
    assert erros == [] and dados["custo"] == 1234.5 and dados["km"] == 50100


def testa_leitores_de_regras():
    assert regras.ler_reais("85,5", "x") == 85.5
    assert regras.ler_reais("", "x") == 0.0
    assert regras.ler_inteiro("45.000", "x") == 45000
    assert regras.ler_data("2026-12-25") == date(2026, 12, 25)
    for ruim in ("-5", "abc", "nan", "inf"):
        try:
            regras.ler_reais(ruim, "Custo")
            assert False, ruim
        except ValueError:
            pass


def testa_cadastrar_veiculo_e_tudo_ou_nada():
    con = banco()
    v = {"placa": "ABC1D23", "chassi": "9BD27801AM1234567", "renavam": "12345678901",
         "marca": "Fiat", "modelo": "Fiorino", "ano": 2021, "data_compra": "2025-12-01",
         "km_compra": 0}
    try:
        # tipo de documento repetido viola o UNIQUE -> o veículo também não pode ficar
        db.cadastrar_veiculo(con, v, [("IPVA", "2027-01-01"), ("IPVA", "2027-02-01")], [])
        assert False
    except Exception:
        pass
    assert con.execute("SELECT COUNT(*) FROM veiculos").fetchone()[0] == 0


def testa_custos_group_by_e_veiculo_sem_revisao():
    con = banco()
    vid = veiculo_basico(con)
    p1 = db.inserir_plano(con, vid, "Revisão geral", 12, 10000)
    p2 = db.inserir_plano(con, vid, "Pneus", 6, 10000)
    db.registrar_revisao(con, vid, [p1, p2], "2026-11-10", 51000, "Oficina", 500.0, "")  # 1 ida, 2 linhas
    db.registrar_revisao(con, vid, [], "2026-12-01", 51500, "Elétrica", 100.0, "")
    outro = db.inserir_veiculo(con, {"placa": "DEF2G34", "chassi": "9BD27801AM7654321",
        "renavam": "98765432101", "marca": "VW", "modelo": "Gol", "ano": 2020,
        "data_compra": "2025-01-01", "km_compra": 0})
    r = servicos.montar_relatorio_custos(con)
    primeiro, segundo = r["veiculos"]
    assert primeiro["placa"] == "ABC1D23" and primeiro["total"] == 600.0 and primeiro["idas"] == 2
    assert segundo["total"] == 0 and segundo["por_km"] is None   # aparece mesmo sem revisão
    assert [m["mes"] for m in r["meses"]] == ["11/2026", "12/2026"]
    assert r["total_geral"] == 600.0


if __name__ == "__main__":
    testes = [f for nome, f in sorted(globals().items()) if nome.startswith("testa_")]
    for teste in testes:
        teste()
        print(f"ok  {teste.__name__}")
    print(f"\n{len(testes)} testes passaram.")
