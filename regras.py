"""Regras do sistema: validações e cálculo de vencimentos.

Aqui NÃO existe banco de dados nem print/input: só lógica pura.
Isso deixa o código fácil de testar (veja test_regras.py).
"""

import calendar
import re
from datetime import date, datetime

# ---------------------------------------------------------------- constantes
EM_DIA = "EM DIA"
ATENCAO = "ATENÇÃO"
VENCIDO = "VENCIDO"
GRAVIDADE = {EM_DIA: 0, ATENCAO: 1, VENCIDO: 2}

DIAS_DE_AVISO = 30   # avisa quando faltam 30 dias ou menos
KM_DE_AVISO = 1000   # avisa quando faltam 1.000 km ou menos

TIPOS_DOCUMENTO = ["Licenciamento (CRLV)", "IPVA", "Seguro"]

# (descrição, a cada X meses, a cada Y km). None = não se aplica.
# São valores de partida: confira sempre o manual de cada veículo.
PLANOS_SUGERIDOS = [
    ("Revisão geral", 12, 10000),
    ("Rodízio e alinhamento de pneus", 6, 10000),
    ("Freios (pastilhas e fluido)", 12, 20000),
    ("Bateria", 24, None),
    ("Correia dentada", 60, 60000),
]


# ---------------------------------------------------------------- validações
def normalizar_placa(texto):
    """Aceita ABC1D23 (Mercosul) ou ABC-1234 (antiga). Devolve sem hífen."""
    placa = texto.upper().replace("-", "").replace(" ", "")
    if not re.fullmatch(r"[A-Z]{3}\d[A-Z0-9]\d{2}", placa):
        raise ValueError("Placa inválida. Exemplos: ABC1D23 ou ABC-1234.")
    return placa


def normalizar_chassi(texto):
    """O chassi (VIN) tem 17 caracteres e nunca usa as letras I, O e Q."""
    chassi = texto.upper().replace(" ", "")
    if not re.fullmatch(r"[A-HJ-NPR-Z0-9]{17}", chassi):
        raise ValueError("Chassi inválido: precisa ter 17 caracteres (sem I, O, Q).")
    return chassi


def normalizar_renavam(texto):
    """O Renavam tem até 11 dígitos; completamos com zeros à esquerda."""
    numeros = texto.replace(".", "").replace("-", "").replace(" ", "")
    if not numeros.isdigit() or not 9 <= len(numeros) <= 11:
        raise ValueError("Renavam inválido: use de 9 a 11 números.")
    return numeros.zfill(11)


def ler_data(texto):
    """Converte 'DD/MM/AAAA' (ou 'AAAA-MM-DD', que é o que o campo de data do
    navegador envia) em um objeto date."""
    texto = (texto or "").strip()
    for formato in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(texto, formato).date()
        except ValueError:
            continue
    raise ValueError("Data inválida. Use DD/MM/AAAA, por exemplo 25/12/2026.")


def ler_inteiro(texto, campo, minimo=0):
    """Lê um número inteiro, aceitando '45.000'. Erro com o nome do campo."""
    limpo = (texto or "").strip().replace(".", "").replace(" ", "")
    if not limpo.isdigit() or int(limpo) < minimo:
        raise ValueError(f"{campo}: informe um número inteiro (a partir de {minimo}).")
    return int(limpo)


def ler_reais(texto, campo):
    """Lê um valor em reais: '1.234,50', '85,5' ou '85.5'. Não aceita negativo."""
    limpo = (texto or "").strip().replace("R$", "").replace(" ", "")
    if "," in limpo:                       # formato brasileiro: ponto = milhar
        limpo = limpo.replace(".", "").replace(",", ".")
    try:
        valor = float(limpo or "0")
    except ValueError:
        raise ValueError(f"{campo}: valor inválido. Exemplo: 1.234,50")
    if valor < 0 or valor != valor or valor == float("inf"):
        raise ValueError(f"{campo}: valor inválido. Exemplo: 1.234,50")
    return round(valor, 2)


def formatar_data(iso):
    """Converte '2026-12-25' em '25/12/2026'. Devolve '-' se estiver vazio."""
    if not iso:
        return "-"
    return date.fromisoformat(iso).strftime("%d/%m/%Y")


def formatar_numero(numero):
    """45000 -> '45.000' (ponto como separador de milhar, como no Brasil)."""
    return f"{numero:,}".replace(",", ".")


def formatar_reais(valor):
    """1234.5 -> 'R$ 1.234,50'."""
    texto = f"{valor:,.2f}"  # '1,234.50' (formato americano)
    return "R$ " + texto.replace(",", "X").replace(".", ",").replace("X", ".")


# ------------------------------------------------------------------- cálculo
def somar_meses(data, meses):
    """Soma meses a uma data (31/01 + 1 mês = 28/02, sem estourar o dia)."""
    indice = data.month - 1 + meses
    ano = data.year + indice // 12
    mes = indice % 12 + 1
    dia = min(data.day, calendar.monthrange(ano, mes)[1])
    return date(ano, mes, dia)


def status_por_valor(restante, limite_aviso):
    """Negativo = vencido; até o limite = atenção; acima = em dia."""
    if restante < 0:
        return VENCIDO
    if restante <= limite_aviso:
        return ATENCAO
    return EM_DIA


def pior_status(*status):
    """Entre vários status, devolve o mais grave."""
    return max(status, key=lambda s: GRAVIDADE[s])


def avaliar_documento(vencimento_iso, hoje):
    dias = (date.fromisoformat(vencimento_iso) - hoje).days
    return {"dias_restantes": dias, "status": status_por_valor(dias, DIAS_DE_AVISO)}


def avaliar_plano(plano, veiculo, ultima_revisao, hoje):
    """Calcula quando o plano vence: o que chegar primeiro, data ou km.

    A contagem começa na última revisão daquele plano. Se nunca foi feita,
    começa na data e no km da compra do veículo.
    """
    if ultima_revisao is not None:
        data_base = date.fromisoformat(ultima_revisao["data"])
        km_base = ultima_revisao["km"]
        origem = "última revisão"
    else:
        data_base = date.fromisoformat(veiculo["data_compra"])
        km_base = veiculo["km_compra"]
        origem = "compra"

    resultado = {
        "origem": origem, "data_base": data_base, "km_base": km_base,
        "data_prevista": None, "dias_restantes": None,
        "km_previsto": None, "km_restantes": None,
    }
    status = EM_DIA

    if plano["intervalo_meses"]:
        prevista = somar_meses(data_base, plano["intervalo_meses"])
        dias = (prevista - hoje).days
        resultado["data_prevista"] = prevista
        resultado["dias_restantes"] = dias
        status = pior_status(status, status_por_valor(dias, DIAS_DE_AVISO))

    if plano["intervalo_km"]:
        km_previsto = km_base + plano["intervalo_km"]
        faltam = km_previsto - veiculo["km_atual"]
        resultado["km_previsto"] = km_previsto
        resultado["km_restantes"] = faltam
        status = pior_status(status, status_por_valor(faltam, KM_DE_AVISO))

    resultado["status"] = status
    return resultado
