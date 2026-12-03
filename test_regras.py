"""Testes simples das regras. Rode com:  python test_regras.py

Cada 'assert' afirma que algo é verdade; se for falso, o teste quebra e mostra onde.
"""

from datetime import date

import regras as r

HOJE = date(2026, 12, 1)


def testa_placa():
    assert r.normalizar_placa("abc-1234") == "ABC1234"
    assert r.normalizar_placa("abc1d23") == "ABC1D23"
    try:
        r.normalizar_placa("12345")
        assert False, "deveria recusar placa inválida"
    except ValueError:
        pass


def testa_chassi_e_renavam():
    assert r.normalizar_chassi("9bwzzz377vt004251") == "9BWZZZ377VT004251"
    assert r.normalizar_renavam("1234567890") == "01234567890"
    for ruim in ("123", "ABCDEFGHIJKLMNOPQ"):  # curto demais / usa I, O, Q
        try:
            r.normalizar_chassi(ruim)
            assert False, "deveria recusar chassi inválido"
        except ValueError:
            pass


def testa_somar_meses():
    assert r.somar_meses(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert r.somar_meses(date(2026, 3, 15), 12) == date(2027, 3, 15)
    assert r.somar_meses(date(2026, 11, 30), 3) == date(2027, 2, 28)


def testa_documento():
    assert r.avaliar_documento("2026-11-25", HOJE)["status"] == r.VENCIDO
    assert r.avaliar_documento("2026-12-20", HOJE)["status"] == r.ATENCAO
    assert r.avaliar_documento("2027-03-01", HOJE)["status"] == r.EM_DIA


def testa_plano_o_que_vier_primeiro():
    plano = {"intervalo_meses": 12, "intervalo_km": 10000}
    veiculo = {"data_compra": "2025-01-01", "km_compra": 0, "km_atual": 9500}
    revisao = {"data": "2026-06-01", "km": 0}
    # Pela data ainda faltam meses, mas pelo km faltam só 500: ATENÇÃO
    resultado = r.avaliar_plano(plano, veiculo, revisao, HOJE)
    assert resultado["km_restantes"] == 500
    assert resultado["status"] == r.ATENCAO

    veiculo["km_atual"] = 10001  # passou do km: VENCIDO
    assert r.avaliar_plano(plano, veiculo, revisao, HOJE)["status"] == r.VENCIDO


def testa_plano_sem_revisao_usa_a_compra():
    plano = {"intervalo_meses": 12, "intervalo_km": None}
    veiculo = {"data_compra": "2025-06-01", "km_compra": 0, "km_atual": 100}
    resultado = r.avaliar_plano(plano, veiculo, None, HOJE)
    assert resultado["origem"] == "compra"
    assert resultado["data_prevista"] == date(2026, 6, 1)
    assert resultado["status"] == r.VENCIDO


def testa_formatacao_brasileira():
    assert r.formatar_numero(45000) == "45.000"
    assert r.formatar_reais(1234.5) == "R$ 1.234,50"
    assert r.formatar_reais(0) == "R$ 0,00"
    assert r.formatar_data("2026-12-25") == "25/12/2026"


if __name__ == "__main__":
    testes = [f for nome, f in sorted(globals().items()) if nome.startswith("testa_")]
    for teste in testes:
        teste()
        print(f"ok  {teste.__name__}")
    print(f"\n{len(testes)} testes passaram.")
