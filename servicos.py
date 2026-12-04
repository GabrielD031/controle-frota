"""Camada de serviços: junta o banco (db.py) com as regras (regras.py).

Devolve dados PRONTOS para mostrar (dicionários e listas simples), sem HTML e sem print.
Assim a mesma informação serve para o terminal, para o site e para os testes.
"""

import db
import regras


# ------------------------------------------------------------------- textos
def descrever_prazo(dias):
    """12 -> 'vence em 12 dias'; -3 -> 'venceu há 3 dias'."""
    if dias == 0:
        return "vence hoje"
    if dias > 0:
        return f"vence em {dias} dia" + ("" if dias == 1 else "s")
    return f"venceu há {-dias} dia" + ("" if dias == -1 else "s")


def descrever_km(km):
    """2500 -> 'faltam 2.500 km'; -300 -> 'passou 300 km'."""
    if km >= 0:
        return f"faltam {regras.formatar_numero(km)} km"
    return f"passou {regras.formatar_numero(-km)} km"


def descrever_regra(plano):
    """'a cada 12 meses ou 10.000 km (o que vier primeiro)'."""
    partes = []
    if plano["intervalo_meses"]:
        partes.append(f"{plano['intervalo_meses']} meses")
    if plano["intervalo_km"]:
        partes.append(f"{regras.formatar_numero(plano['intervalo_km'])} km")
    if not partes:
        return "sem intervalo definido"
    if len(partes) == 2:
        return f"a cada {partes[0]} ou {partes[1]} (o que vier primeiro)"
    return f"a cada {partes[0]}"


def _percentual(usado, total):
    """Quanto da barra está preenchida, de 0 a 100."""
    if not total or total <= 0:
        return 100
    return max(0, min(100, round(usado / total * 100)))


# ----------------------------------------------------------------- avaliação
def avaliar_veiculo(conexao, veiculo, hoje):
    """Tudo o que a tela precisa saber de um veículo: documentos, planos e status geral."""
    documentos = []
    for doc in db.listar_documentos(conexao, veiculo["id"]):
        a = regras.avaliar_documento(doc["vencimento"], hoje)
        documentos.append({
            "tipo": doc["tipo"], "vencimento": doc["vencimento"],
            "dias_restantes": a["dias_restantes"], "status": a["status"],
            "texto": descrever_prazo(a["dias_restantes"]),
        })

    planos = []
    for plano in db.listar_planos(conexao, veiculo["id"]):
        ultima = db.ultima_revisao_do_plano(conexao, plano["id"])
        a = regras.avaliar_plano(plano, veiculo, ultima, hoje)

        status_dias = status_km = None
        progresso_dias = progresso_km = None
        if a["data_prevista"] is not None:
            status_dias = regras.status_por_valor(a["dias_restantes"], regras.DIAS_DE_AVISO)
            total = (a["data_prevista"] - a["data_base"]).days
            progresso_dias = _percentual((hoje - a["data_base"]).days, total)
        if a["km_previsto"] is not None:
            status_km = regras.status_por_valor(a["km_restantes"], regras.KM_DE_AVISO)
            progresso_km = _percentual(veiculo["km_atual"] - a["km_base"], plano["intervalo_km"])

        # o texto de "o que vem primeiro" fica com a pior das duas contas
        textos = []
        if a["dias_restantes"] is not None:
            textos.append(descrever_prazo(a["dias_restantes"]))
        if a["km_restantes"] is not None:
            textos.append(descrever_km(a["km_restantes"]))

        planos.append({
            "id": plano["id"], "descricao": plano["descricao"],
            "regra": descrever_regra(plano), "origem": a["origem"],
            "data_prevista": a["data_prevista"].isoformat() if a["data_prevista"] else None,
            "dias_restantes": a["dias_restantes"],
            "km_previsto": a["km_previsto"], "km_restantes": a["km_restantes"],
            "status": a["status"], "status_dias": status_dias, "status_km": status_km,
            "progresso_dias": progresso_dias, "progresso_km": progresso_km,
            "texto": " · ".join(textos),
        })

    todos = [d["status"] for d in documentos] + [p["status"] for p in planos]
    return {
        "id": veiculo["id"], "placa": veiculo["placa"], "chassi": veiculo["chassi"],
        "renavam": veiculo["renavam"], "marca": veiculo["marca"], "modelo": veiculo["modelo"],
        "ano": veiculo["ano"], "data_compra": veiculo["data_compra"],
        "km_compra": veiculo["km_compra"], "km_atual": veiculo["km_atual"],
        "documentos": documentos, "planos": planos,
        "status": regras.pior_status(regras.EM_DIA, *todos),
        "revisoes": [dict(r) for r in db.listar_revisoes(conexao, veiculo["id"], limite=8)],
    }


def montar_painel(conexao, hoje):
    """Painel geral: veículos (os piores primeiro), contagem por status e lista de alertas."""
    veiculos = [avaliar_veiculo(conexao, v, hoje) for v in db.listar_veiculos(conexao)]
    veiculos.sort(key=lambda v: (-regras.GRAVIDADE[v["status"]], v["placa"]))

    contagem = {regras.EM_DIA: 0, regras.ATENCAO: 0, regras.VENCIDO: 0}
    alertas = []
    for v in veiculos:
        contagem[v["status"]] += 1
        for item in v["documentos"] + v["planos"]:
            if item["status"] != regras.EM_DIA:
                alertas.append({
                    "veiculo_id": v["id"], "placa": v["placa"],
                    "modelo": f"{v['marca']} {v['modelo']}",
                    "item": item.get("tipo") or item["descricao"],
                    "status": item["status"],
                    "texto": item["texto"],
                })
    alertas.sort(key=lambda a: (-regras.GRAVIDADE[a["status"]], a["placa"]))
    return {"veiculos": veiculos, "contagem": contagem, "alertas": alertas,
            "total_alertas": len(alertas)}


# ---------------------------------------------------------------- validações
def _texto(form, nome, rotulo, erros, obrigatorio=True, maximo=80):
    valor = (form.get(nome) or "").strip()
    if obrigatorio and not valor:
        erros.append(f"{rotulo}: campo obrigatório.")
    if len(valor) > maximo:
        erros.append(f"{rotulo}: máximo de {maximo} caracteres.")
    return valor


def _tentar(funcao, erros, *args, **kwargs):
    """Roda uma validação; se der erro, guarda a mensagem e devolve None."""
    try:
        return funcao(*args, **kwargs)
    except ValueError as erro:
        erros.append(str(erro))
        return None


def validar_novo_veiculo(form, hoje):
    """Devolve (dados, documentos, planos, erros). Se erros não estiver vazio, não grave."""
    erros = []
    marca = _texto(form, "marca", "Marca", erros, maximo=40)
    modelo = _texto(form, "modelo", "Modelo", erros, maximo=40)
    placa = _tentar(regras.normalizar_placa, erros, form.get("placa", ""))
    chassi = _tentar(regras.normalizar_chassi, erros, form.get("chassi", ""))
    renavam = _tentar(regras.normalizar_renavam, erros, form.get("renavam", ""))

    ano = None
    if (form.get("ano") or "").strip():
        ano = _tentar(regras.ler_inteiro, erros, form["ano"], "Ano", minimo=1950)
        if ano is not None and ano > hoje.year + 1:
            erros.append("Ano: não pode ser no futuro.")

    data_compra = _tentar(regras.ler_data, erros, form.get("data_compra", ""))
    if data_compra is not None and data_compra > hoje:
        erros.append("Data da compra: não pode ser no futuro.")
    km_compra = _tentar(regras.ler_inteiro, erros, form.get("km_compra", ""), "Km na compra")
    km_atual = km_compra
    if (form.get("km_atual") or "").strip():
        km_atual = _tentar(regras.ler_inteiro, erros, form["km_atual"], "Km atual")
        if km_atual is not None and km_compra is not None and km_atual < km_compra:
            erros.append("Km atual não pode ser menor que o km da compra.")

    documentos = []
    for i, tipo in enumerate(regras.TIPOS_DOCUMENTO):
        texto = (form.get(f"doc_{i}") or "").strip()
        if texto:
            data = _tentar(regras.ler_data, erros, texto)
            if data is not None:
                documentos.append((tipo, data.isoformat()))

    planos = []
    for i, (descricao, meses, km) in enumerate(regras.PLANOS_SUGERIDOS):
        if form.get(f"plano_{i}"):
            planos.append((descricao, meses, km))
    extra = (form.get("extra_descricao") or "").strip()
    if extra:
        meses = km = None
        if (form.get("extra_meses") or "").strip():
            meses = _tentar(regras.ler_inteiro, erros, form["extra_meses"], "Plano extra (meses)", minimo=1)
        if (form.get("extra_km") or "").strip():
            km = _tentar(regras.ler_inteiro, erros, form["extra_km"], "Plano extra (km)", minimo=1)
        if not (form.get("extra_meses") or "").strip() and not (form.get("extra_km") or "").strip():
            erros.append("Plano extra: informe os meses, o km ou os dois.")
        if len(extra) > 80:
            erros.append("Plano extra: descrição com no máximo 80 caracteres.")
        planos.append((extra, meses, km))

    dados = {
        "placa": placa, "chassi": chassi, "renavam": renavam, "marca": marca,
        "modelo": modelo, "ano": ano,
        "data_compra": data_compra.isoformat() if data_compra else None,
        "km_compra": km_compra, "km_atual": km_atual,
    }
    return dados, documentos, planos, erros


def validar_revisao(form, veiculo, planos_do_veiculo, hoje):
    """Devolve (dados, erros). Só aceita planos que pertencem a ESTE veículo."""
    erros = []
    validos = {str(p["id"]) for p in planos_do_veiculo}
    escolhidos = []
    for valor in form.getlist("planos"):
        if valor not in validos:
            erros.append("Plano inválido para este veículo.")
            break
        escolhidos.append(int(valor))

    data = _tentar(regras.ler_data, erros, form.get("data", ""))
    if data is not None and data > hoje:
        erros.append("Data da revisão: não pode ser no futuro.")
    km = _tentar(regras.ler_inteiro, erros, form.get("km", ""), "Km da revisão")
    local = _texto(form, "local", "Local", erros, maximo=80)
    custo = _tentar(regras.ler_reais, erros, form.get("custo", ""), "Custo")
    obs = _texto(form, "observacao", "Observação", erros, obrigatorio=False, maximo=200)

    dados = {"planos_ids": escolhidos, "data_iso": data.isoformat() if data else None,
             "km": km, "local": local, "custo": custo, "observacao": obs}
    return dados, erros


# ---------------------------------------------------------------- relatórios
def montar_relatorio_custos(conexao):
    """Custos por veículo (com custo por km rodado) e por mês, já prontos para mostrar."""
    linhas = db.custos_por_veiculo(conexao)
    maior = max((l["total"] for l in linhas), default=0)
    veiculos = []
    for l in linhas:
        rodados = l["km_atual"] - l["km_compra"]
        veiculos.append({
            "id": l["id"], "placa": l["placa"], "modelo": f"{l['marca']} {l['modelo']}",
            "idas": l["idas"], "total": l["total"],
            "por_km": l["total"] / rodados if rodados > 0 and l["total"] else None,
            "percentual": _percentual(l["total"], maior) if maior else 0,
        })
    meses = [{"mes": f"{m['mes'][5:]}/{m['mes'][:4]}", "total": m["total"]}
             for m in db.custos_por_mes(conexao)]
    return {"veiculos": veiculos, "meses": meses,
            "total_geral": sum(l["total"] for l in linhas)}
