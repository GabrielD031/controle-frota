"""Controle de Frota: tela de menu no terminal.

Rodar:           python main.py
Com dados demo:  python main.py --demo
"""

import sqlite3
import sys
from datetime import date

import db
import regras as r


# ---------------------------------------------------------------- perguntas
def pedir(mensagem, converter=str.strip, padrao=None):
    """Pergunta até o usuário responder algo válido.

    converter: função que valida/transforma o texto (levanta ValueError se estiver ruim)
    padrao:    valor usado se o usuário só apertar Enter (None = obrigatório)
    """
    while True:
        if isinstance(padrao, date):
            dica = f" [{padrao.strftime('%d/%m/%Y')}]"
        elif padrao in (None, ""):
            dica = ""
        else:
            dica = f" [{padrao}]"
        texto = input(f"{mensagem}{dica}: ").strip()
        if not texto and padrao is not None:
            return padrao
        try:
            return converter(texto)
        except ValueError as erro:
            print(f"  {erro}")


def texto_obrigatorio(texto):
    if not texto:
        raise ValueError("Campo obrigatório.")
    return texto


def inteiro(texto):
    try:
        numero = int(texto.replace(".", ""))
    except ValueError:
        raise ValueError("Digite um número inteiro, por exemplo 45000.")
    if numero < 0:
        raise ValueError("O número não pode ser negativo.")
    return numero


def valor_em_reais(texto):
    try:
        return float(texto.replace(",", "."))
    except ValueError:
        raise ValueError("Digite um valor, por exemplo 350,90.")


def escolher_veiculo(conexao):
    """Pede a placa e devolve o veículo (ou None se não existir)."""
    placa = pedir("Placa do veículo", r.normalizar_placa)
    veiculo = db.buscar_veiculo_por_placa(conexao, placa)
    if veiculo is None:
        print(f"  Nenhum veículo com a placa {placa}.")
    return veiculo


# ----------------------------------------------------------- mostrar na tela
def texto_prazo(avaliacao):
    """Monta algo como: 'faltam 20 dias · vence 21/12/2026'."""
    partes = []
    if avaliacao["dias_restantes"] is not None:
        d = avaliacao["dias_restantes"]
        partes.append(f"{abs(d)} dias de atraso" if d < 0 else f"faltam {d} dias")
        partes.append(f"data: {avaliacao['data_prevista'].strftime('%d/%m/%Y')}")
    if avaliacao["km_restantes"] is not None:
        k = avaliacao["km_restantes"]
        partes.append(f"{r.formatar_numero(abs(k))} km de atraso" if k < 0
                      else f"faltam {r.formatar_numero(k)} km")
        partes.append(f"km: {r.formatar_numero(avaliacao['km_previsto'])}")
    return " | ".join(partes)


def mostrar_veiculo(conexao, veiculo, hoje):
    print(f"\n=== {veiculo['placa']} · {veiculo['marca']} {veiculo['modelo']} ({veiculo['ano']}) ===")
    print(f"Chassi: {veiculo['chassi']}   Renavam: {veiculo['renavam']}")
    print(f"Comprado em {r.formatar_data(veiculo['data_compra'])}"
          f" · km atual: {r.formatar_numero(veiculo['km_atual'])}")

    print("\nDocumentos:")
    documentos = db.listar_documentos(conexao, veiculo["id"])
    if not documentos:
        print("  (nenhum cadastrado)")
    for doc in documentos:
        av = r.avaliar_documento(doc["vencimento"], hoje)
        print(f"  [{av['status']:<8}] {doc['tipo']}: vence {r.formatar_data(doc['vencimento'])}"
              f" ({av['dias_restantes']} dias)")

    print("\nPlano de manutenção:")
    planos = db.listar_planos(conexao, veiculo["id"])
    if not planos:
        print("  (nenhum cadastrado)")
    for plano in planos:
        ultima = db.ultima_revisao_do_plano(conexao, plano["id"])
        av = r.avaliar_plano(plano, veiculo, ultima, hoje)
        print(f"  [{av['status']:<8}] {plano['descricao']}  (contando desde a {av['origem']})")
        print(f"             {texto_prazo(av)}")

    print("\nÚltimas revisões:")
    revisoes = db.listar_revisoes(conexao, veiculo["id"])
    if not revisoes:
        print("  (nenhuma registrada)")
    for rev in revisoes:
        nome = rev["plano"] or "Revisão avulsa"
        print(f"  {r.formatar_data(rev['data'])} · {r.formatar_numero(rev['km'])} km · {nome}"
              f" · {rev['local']} · {r.formatar_reais(rev['custo'])}")


def coletar_alertas(conexao, hoje):
    """Junta tudo que está vencido ou perto de vencer, de todos os veículos."""
    alertas = []
    for veiculo in db.listar_veiculos(conexao):
        for doc in db.listar_documentos(conexao, veiculo["id"]):
            av = r.avaliar_documento(doc["vencimento"], hoje)
            if av["status"] != r.EM_DIA:
                detalhe = f"vence {r.formatar_data(doc['vencimento'])}"
                alertas.append((av["status"], veiculo["placa"], doc["tipo"], detalhe))
        for plano in db.listar_planos(conexao, veiculo["id"]):
            ultima = db.ultima_revisao_do_plano(conexao, plano["id"])
            av = r.avaliar_plano(plano, veiculo, ultima, hoje)
            if av["status"] != r.EM_DIA:
                alertas.append((av["status"], veiculo["placa"], plano["descricao"], texto_prazo(av)))
    # mais graves primeiro
    alertas.sort(key=lambda a: (-r.GRAVIDADE[a[0]], a[1]))
    return alertas


# --------------------------------------------------------------- ações do menu
def acao_cadastrar(conexao, hoje):
    print("\n--- Cadastrar veículo ---")
    dados = {
        "placa": pedir("Placa", r.normalizar_placa),
        "chassi": pedir("Chassi (17 caracteres)", r.normalizar_chassi),
        "renavam": pedir("Renavam", r.normalizar_renavam),
        "marca": pedir("Marca", texto_obrigatorio),
        "modelo": pedir("Modelo", texto_obrigatorio),
        "ano": pedir("Ano de fabricação", inteiro),
        "data_compra": pedir("Data da compra (DD/MM/AAAA)", r.ler_data).isoformat(),
        "km_compra": pedir("Km na hora da compra", inteiro, padrao=0),
    }
    dados["km_atual"] = pedir("Km atual do veículo", inteiro, padrao=dados["km_compra"])
    try:
        veiculo_id = db.inserir_veiculo(conexao, dados)
    except sqlite3.IntegrityError:
        print("  Já existe um veículo com essa placa, chassi ou renavam.")
        return

    print("\nVencimento dos documentos (Enter para pular):")
    for tipo in r.TIPOS_DOCUMENTO:
        data = pedir(f"  {tipo} (DD/MM/AAAA)", r.ler_data, padrao="")
        if data:
            db.salvar_documento(conexao, veiculo_id, tipo, data.isoformat())

    # O plano pedido por você: 1 ano OU 10.000 km (o que chegar primeiro)
    db.inserir_plano(conexao, veiculo_id, *_dados_plano(r.PLANOS_SUGERIDOS[0]))
    resposta = pedir("\nAdicionar também os outros planos sugeridos (pneus, freios, bateria,"
                     " correia)? (s/n)", str.lower, padrao="s")
    if resposta == "s":
        for sugerido in r.PLANOS_SUGERIDOS[1:]:
            db.inserir_plano(conexao, veiculo_id, *_dados_plano(sugerido))
    print(f"\nVeículo {dados['placa']} cadastrado.")


def _dados_plano(sugerido):
    descricao, meses, km = sugerido
    return descricao, meses, km


def acao_listar(conexao, hoje):
    veiculos = db.listar_veiculos(conexao)
    if not veiculos:
        print("\nNenhum veículo cadastrado ainda.")
        return
    print(f"\n{'Placa':<9}{'Veículo':<28}{'Km atual':>10}   Situação")
    for v in veiculos:
        pior = r.EM_DIA
        for doc in db.listar_documentos(conexao, v["id"]):
            pior = r.pior_status(pior, r.avaliar_documento(doc["vencimento"], hoje)["status"])
        for plano in db.listar_planos(conexao, v["id"]):
            ultima = db.ultima_revisao_do_plano(conexao, plano["id"])
            pior = r.pior_status(pior, r.avaliar_plano(plano, v, ultima, hoje)["status"])
        nome = f"{v['marca']} {v['modelo']}"
        km = r.formatar_numero(v["km_atual"])
        print(f"{v['placa']:<9}{nome:<28}{km:>10}   {pior}")


def acao_ver(conexao, hoje):
    veiculo = escolher_veiculo(conexao)
    if veiculo:
        mostrar_veiculo(conexao, veiculo, hoje)


def acao_revisao(conexao, hoje):
    veiculo = escolher_veiculo(conexao)
    if veiculo is None:
        return
    planos = db.listar_planos(conexao, veiculo["id"])
    print("\nQuais planos foram feitos nesta revisão?")
    for i, plano in enumerate(planos, start=1):
        print(f"  {i}. {plano['descricao']}")
    texto = input("Números separados por vírgula (Enter = revisão avulsa): ").strip()
    escolhidos = []
    if texto:
        try:
            numeros = [int(n) for n in texto.replace(" ", "").split(",")]
            escolhidos = [planos[n - 1] for n in numeros if 1 <= n <= len(planos)]
        except ValueError:
            print("  Não entendi os números; vou registrar como revisão avulsa.")

    data = pedir("Data da revisão (Enter = hoje)", r.ler_data, padrao=hoje)
    km = pedir("Km do veículo na revisão", inteiro, padrao=veiculo["km_atual"])
    local = pedir("Onde foi feita (oficina/concessionária)", texto_obrigatorio)
    custo = pedir("Custo total em R$", valor_em_reais, padrao=0.0)
    obs = pedir("Observações (Enter para pular)", padrao="")

    alvos = [p["id"] for p in escolhidos] or [None]
    for plano_id in alvos:
        db.inserir_revisao(conexao, veiculo["id"], plano_id, data.isoformat(), km, local,
                           custo if plano_id == alvos[0] else 0.0, obs)
    if km > veiculo["km_atual"]:
        db.atualizar_km(conexao, veiculo["id"], km)
    print("\nRevisão registrada.")


def acao_atualizar_km(conexao, hoje):
    veiculo = escolher_veiculo(conexao)
    if veiculo is None:
        return
    km = pedir(f"Km atual (hoje: {veiculo['km_atual']})", inteiro)
    if km < veiculo["km_atual"]:
        print("  O km novo é menor que o atual. Nada foi alterado.")
        return
    db.atualizar_km(conexao, veiculo["id"], km)
    print("  Km atualizado.")


def acao_renovar_documento(conexao, hoje):
    veiculo = escolher_veiculo(conexao)
    if veiculo is None:
        return
    for i, tipo in enumerate(r.TIPOS_DOCUMENTO, start=1):
        print(f"  {i}. {tipo}")
    numero = pedir("Qual documento", inteiro)
    if not 1 <= numero <= len(r.TIPOS_DOCUMENTO):
        print("  Opção inválida.")
        return
    data = pedir("Novo vencimento (DD/MM/AAAA)", r.ler_data)
    db.salvar_documento(conexao, veiculo["id"], r.TIPOS_DOCUMENTO[numero - 1], data.isoformat())
    print("  Documento atualizado.")


def acao_adicionar_plano(conexao, hoje):
    veiculo = escolher_veiculo(conexao)
    if veiculo is None:
        return
    ja_tem = {p["descricao"] for p in db.listar_planos(conexao, veiculo["id"])}
    disponiveis = [s for s in r.PLANOS_SUGERIDOS if s[0] not in ja_tem]
    print("\nPlanos sugeridos (confira o manual do fabricante):")
    for i, (descricao, meses, km) in enumerate(disponiveis, start=1):
        regra = " ou ".join(x for x in (f"{meses} meses" if meses else "",
                                        f"{r.formatar_numero(km)} km" if km else "") if x)
        print(f"  {i}. {descricao} (a cada {regra})")
    print("  0. Criar um plano personalizado")
    numero = pedir("Escolha", inteiro)
    if numero == 0:
        descricao = pedir("Descrição do plano", texto_obrigatorio)
        meses = pedir("A cada quantos meses (Enter = não conta por tempo)", inteiro, padrao=0) or None
        km = pedir("A cada quantos km (Enter = não conta por km)", inteiro, padrao=0) or None
        if meses is None and km is None:
            print("  O plano precisa de pelo menos meses ou km.")
            return
    elif 1 <= numero <= len(disponiveis):
        descricao, meses, km = disponiveis[numero - 1]
    else:
        print("  Opção inválida.")
        return
    db.inserir_plano(conexao, veiculo["id"], descricao, meses, km)
    print("  Plano adicionado.")


def acao_alertas(conexao, hoje):
    alertas = coletar_alertas(conexao, hoje)
    if not alertas:
        print("\nTudo em dia. Nenhum alerta.")
        return
    print(f"\n{len(alertas)} alerta(s):")
    for status, placa, assunto, detalhe in alertas:
        print(f"  [{status:<8}] {placa} · {assunto} · {detalhe}")


MENU = {
    "1": ("Cadastrar veículo", acao_cadastrar),
    "2": ("Listar frota", acao_listar),
    "3": ("Ver detalhes de um veículo", acao_ver),
    "4": ("Registrar revisão", acao_revisao),
    "5": ("Atualizar km", acao_atualizar_km),
    "6": ("Renovar documento", acao_renovar_documento),
    "7": ("Adicionar plano de manutenção", acao_adicionar_plano),
    "8": ("Ver alertas", acao_alertas),
    "0": ("Sair", None),
}


def main():
    conexao = db.conectar()
    db.criar_tabelas(conexao)

    if "--demo" in sys.argv:
        import dados_demo
        dados_demo.carregar(conexao, date.today())
        print("Dados de demonstração carregados.")

    hoje = date.today()
    resumo = coletar_alertas(conexao, hoje)
    vencidos = sum(1 for a in resumo if a[0] == r.VENCIDO)
    print(f"\nCONTROLE DE FROTA · {hoje.strftime('%d/%m/%Y')}")
    print(f"{len(db.listar_veiculos(conexao))} veículo(s) · {vencidos} vencido(s)"
          f" · {len(resumo) - vencidos} em atenção")

    while True:
        print("\n" + "-" * 34)
        for tecla, (nome, _) in MENU.items():
            print(f"  {tecla}. {nome}")
        try:
            escolha = input("Opção: ").strip()
        except EOFError:  # entrada acabou (útil para testes)
            break
        if escolha == "0":
            break
        if escolha not in MENU:
            print("Opção inválida.")
            continue
        MENU[escolha][1](conexao, date.today())
    conexao.close()
    print("Até logo!")


if __name__ == "__main__":
    main()
