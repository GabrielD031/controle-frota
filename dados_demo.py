"""Dados de exemplo para testar o sistema (placas, chassis e renavams FICTÍCIOS).

As datas são calculadas a partir de 'hoje', então sempre aparece um pouco de tudo:
documento vencido, documento perto de vencer, revisão atrasada e veículo em dia.
"""

from datetime import timedelta

import db
import regras as r


def carregar(conexao, hoje):
    if db.listar_veiculos(conexao):
        print("O banco já tem veículos; dados demo não foram adicionados.")
        return

    def em(dias):
        return hoje + timedelta(days=dias)

    frota = [
        # Revisão geral atrasada (data e km), seguro vencido, CRLV perto de vencer
        {
            "placa": "ABC1D23", "chassi": "9BD27801AM1234567", "renavam": "12345678901",
            "marca": "Fiat", "modelo": "Fiorino", "ano": 2021,
            "compra": -1400, "km_compra": 0, "km_atual": 58300,
            "docs": {"Licenciamento (CRLV)": 20, "IPVA": 150, "Seguro": -5},
            "revisoes": [("Revisão geral", -400, 47000, "Concessionária Fiat Centro", 890.0),
                         ("Rodízio e alinhamento de pneus", -100, 55000, "Pneus Rápido", 220.0)],
        },
        # Tudo em dia
        {
            "placa": "DEF2G34", "chassi": "9BHBG51CAMP123456", "renavam": "98765432100",
            "marca": "Hyundai", "modelo": "HB20", "ano": 2023,
            "compra": -300, "km_compra": 0, "km_atual": 12000,
            "docs": {"Licenciamento (CRLV)": 200, "IPVA": 200, "Seguro": 90},
            "revisoes": [("Revisão geral", -150, 6000, "Autorizada Hyundai Norte", 650.0),
                         ("Rodízio e alinhamento de pneus", -150, 6000, "Autorizada Hyundai Norte", 0.0)],
        },
        # Revisão geral perto de vencer por km (faltam 600 km)
        {
            "placa": "GHI3J45", "chassi": "9BWKB45U9PP123456", "renavam": "11223344556",
            "marca": "Volkswagen", "modelo": "Saveiro", "ano": 2022,
            "compra": -700, "km_compra": 500, "km_atual": 49400,
            "docs": {"Licenciamento (CRLV)": 10, "IPVA": 60, "Seguro": 120},
            "revisoes": [("Revisão geral", -200, 40000, "Oficina Silva Auto Center", 780.0)],
        },
    ]

    for item in frota:
        veiculo_id = db.inserir_veiculo(conexao, {
            "placa": item["placa"], "chassi": item["chassi"], "renavam": item["renavam"],
            "marca": item["marca"], "modelo": item["modelo"], "ano": item["ano"],
            "data_compra": em(item["compra"]).isoformat(), "km_compra": item["km_compra"],
        })
        db.atualizar_km(conexao, veiculo_id, item["km_atual"])

        for tipo, dias in item["docs"].items():
            db.salvar_documento(conexao, veiculo_id, tipo, em(dias).isoformat())

        planos = {}
        for descricao, meses, km in r.PLANOS_SUGERIDOS:
            planos[descricao] = db.inserir_plano(conexao, veiculo_id, descricao, meses, km)

        for descricao, dias, km, local, custo in item["revisoes"]:
            db.inserir_revisao(conexao, veiculo_id, planos[descricao],
                               em(dias).isoformat(), km, local, custo, "")
