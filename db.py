"""Acesso ao banco de dados (SQLite).

SQLite guarda tudo em um único arquivo (frota.db), sem instalar nada.
Este arquivo só conversa com o banco: não tem regra de negócio nem input().
"""

import sqlite3
from pathlib import Path

CAMINHO_BANCO = Path(__file__).parent / "frota.db"


def conectar(caminho=CAMINHO_BANCO):
    conexao = sqlite3.connect(caminho)
    conexao.row_factory = sqlite3.Row            # acessar colunas pelo nome
    conexao.execute("PRAGMA foreign_keys = ON")  # respeitar as chaves estrangeiras
    return conexao


def criar_tabelas(conexao):
    with conexao:  # 'with' = salva (commit) se der certo, desfaz se der erro
        conexao.executescript("""
        CREATE TABLE IF NOT EXISTS veiculos (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            placa       TEXT NOT NULL UNIQUE,
            chassi      TEXT NOT NULL UNIQUE,
            renavam     TEXT NOT NULL UNIQUE,
            marca       TEXT NOT NULL,
            modelo      TEXT NOT NULL,
            ano         INTEGER,
            data_compra TEXT NOT NULL,           -- guardada como AAAA-MM-DD
            km_compra   INTEGER NOT NULL DEFAULT 0,
            km_atual    INTEGER NOT NULL DEFAULT 0,
            ativo       INTEGER NOT NULL DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS documentos (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            veiculo_id INTEGER NOT NULL REFERENCES veiculos(id),
            tipo       TEXT NOT NULL,
            vencimento TEXT NOT NULL,
            UNIQUE (veiculo_id, tipo)            -- um registro por tipo e veículo
        );

        CREATE TABLE IF NOT EXISTS planos (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            veiculo_id      INTEGER NOT NULL REFERENCES veiculos(id),
            descricao       TEXT NOT NULL,
            intervalo_meses INTEGER,             -- vazio = não conta por tempo
            intervalo_km    INTEGER              -- vazio = não conta por km
        );

        CREATE TABLE IF NOT EXISTS revisoes (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            veiculo_id INTEGER NOT NULL REFERENCES veiculos(id),
            plano_id   INTEGER REFERENCES planos(id),  -- vazio = revisão avulsa
            data       TEXT NOT NULL,
            km         INTEGER NOT NULL,
            local      TEXT NOT NULL,
            custo      REAL NOT NULL DEFAULT 0,
            observacao TEXT
        );
        """)


# ------------------------------------------------------------------ veículos
def inserir_veiculo(conexao, v):
    """Os '?' são preenchidos pelos valores da tupla: protege contra SQL injection."""
    with conexao:
        cursor = conexao.execute(
            """INSERT INTO veiculos
               (placa, chassi, renavam, marca, modelo, ano, data_compra, km_compra, km_atual)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (v["placa"], v["chassi"], v["renavam"], v["marca"], v["modelo"],
             v["ano"], v["data_compra"], v["km_compra"], v.get("km_atual", v["km_compra"])),
        )
    return cursor.lastrowid


def cadastrar_veiculo(conexao, v, documentos, planos):
    """Veículo + documentos + planos em UMA transação: se algo falhar, nada fica pela metade.

    documentos: lista de (tipo, vencimento_iso).
    planos: lista de (descricao, meses, km).
    """
    with conexao:
        cursor = conexao.execute(
            """INSERT INTO veiculos
               (placa, chassi, renavam, marca, modelo, ano, data_compra, km_compra, km_atual)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (v["placa"], v["chassi"], v["renavam"], v["marca"], v["modelo"],
             v["ano"], v["data_compra"], v["km_compra"], v.get("km_atual", v["km_compra"])),
        )
        veiculo_id = cursor.lastrowid
        for tipo, vencimento in documentos:
            conexao.execute(
                "INSERT INTO documentos (veiculo_id, tipo, vencimento) VALUES (?, ?, ?)",
                (veiculo_id, tipo, vencimento))
        for descricao, meses, km in planos:
            conexao.execute(
                """INSERT INTO planos (veiculo_id, descricao, intervalo_meses, intervalo_km)
                   VALUES (?, ?, ?, ?)""", (veiculo_id, descricao, meses, km))
    return veiculo_id


def buscar_veiculo_por_id(conexao, veiculo_id):
    return conexao.execute("SELECT * FROM veiculos WHERE id = ?", (veiculo_id,)).fetchone()


def buscar_veiculo_por_placa(conexao, placa):
    return conexao.execute("SELECT * FROM veiculos WHERE placa = ?", (placa,)).fetchone()


def listar_veiculos(conexao):
    return conexao.execute("SELECT * FROM veiculos WHERE ativo = 1 ORDER BY placa").fetchall()


def atualizar_km(conexao, veiculo_id, km):
    with conexao:
        conexao.execute("UPDATE veiculos SET km_atual = ? WHERE id = ?", (km, veiculo_id))


# --------------------------------------------------------------- documentos
def salvar_documento(conexao, veiculo_id, tipo, vencimento_iso):
    """Cria o documento ou, se já existir, só troca a data (renovação)."""
    with conexao:
        conexao.execute(
            """INSERT INTO documentos (veiculo_id, tipo, vencimento) VALUES (?, ?, ?)
               ON CONFLICT (veiculo_id, tipo) DO UPDATE SET vencimento = excluded.vencimento""",
            (veiculo_id, tipo, vencimento_iso),
        )


def listar_documentos(conexao, veiculo_id):
    return conexao.execute(
        "SELECT * FROM documentos WHERE veiculo_id = ? ORDER BY vencimento", (veiculo_id,)
    ).fetchall()


# ------------------------------------------------------------------- planos
def inserir_plano(conexao, veiculo_id, descricao, meses, km):
    with conexao:
        cursor = conexao.execute(
            """INSERT INTO planos (veiculo_id, descricao, intervalo_meses, intervalo_km)
               VALUES (?, ?, ?, ?)""",
            (veiculo_id, descricao, meses, km),
        )
    return cursor.lastrowid


def listar_planos(conexao, veiculo_id):
    return conexao.execute(
        "SELECT * FROM planos WHERE veiculo_id = ? ORDER BY id", (veiculo_id,)
    ).fetchall()


# ----------------------------------------------------------------- revisões
def inserir_revisao(conexao, veiculo_id, plano_id, data_iso, km, local, custo, observacao):
    with conexao:
        conexao.execute(
            """INSERT INTO revisoes (veiculo_id, plano_id, data, km, local, custo, observacao)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (veiculo_id, plano_id, data_iso, km, local, custo, observacao),
        )


def registrar_revisao(conexao, veiculo_id, planos_ids, data_iso, km, local, custo, observacao):
    """Registra a revisão e atualiza o km do veículo em UMA transação: tudo ou nada.

    planos_ids: os planos cumpridos nesta revisão (lista vazia = revisão avulsa).
    O custo é gravado só na primeira linha, para não ser somado duas vezes.
    """
    alvos = list(planos_ids) or [None]
    with conexao:  # um único 'with': se qualquer passo falhar, NADA é salvo
        for posicao, plano_id in enumerate(alvos):
            conexao.execute(
                """INSERT INTO revisoes (veiculo_id, plano_id, data, km, local, custo, observacao)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (veiculo_id, plano_id, data_iso, km, local,
                 custo if posicao == 0 else 0.0, observacao),
            )
        # MAX(a, b) devolve o maior dos dois: o km do veículo só sobe, nunca desce
        conexao.execute(
            "UPDATE veiculos SET km_atual = MAX(km_atual, ?) WHERE id = ?", (km, veiculo_id)
        )


def ultima_revisao_do_plano(conexao, plano_id):
    return conexao.execute(
        "SELECT * FROM revisoes WHERE plano_id = ? ORDER BY data DESC, id DESC LIMIT 1",
        (plano_id,),
    ).fetchone()


def listar_revisoes(conexao, veiculo_id, limite=5):
    """Últimas revisões do veículo, já com o nome do plano (LEFT JOIN)."""
    return conexao.execute(
        """SELECT r.*, p.descricao AS plano
           FROM revisoes r LEFT JOIN planos p ON p.id = r.plano_id
           WHERE r.veiculo_id = ?
           ORDER BY r.data DESC, r.id DESC LIMIT ?""",
        (veiculo_id, limite),
    ).fetchall()


# --------------------------------------------------------------- relatórios
def custos_por_veiculo(conexao):
    """Total gasto e nº de idas à oficina por veículo (GROUP BY).

    LEFT JOIN: veículo sem nenhuma revisão também aparece (com total 0).
    COALESCE troca o NULL (que o SUM devolve quando não há linhas) por 0.
    Uma "ida" = mesma data, km e local; uma ida com 3 planos tem 3 linhas.
    """
    return conexao.execute(
        """SELECT v.id, v.placa, v.marca, v.modelo, v.km_compra, v.km_atual,
                  COUNT(DISTINCT r.data || '|' || r.km || '|' || r.local) AS idas,
                  COALESCE(SUM(r.custo), 0) AS total
           FROM veiculos v LEFT JOIN revisoes r ON r.veiculo_id = v.id
           WHERE v.ativo = 1
           GROUP BY v.id
           ORDER BY total DESC, v.placa"""
    ).fetchall()


def custos_por_mes(conexao):
    """Total gasto em cada mês (strftime corta a data 'AAAA-MM-DD' em 'AAAA-MM')."""
    return conexao.execute(
        """SELECT strftime('%Y-%m', data) AS mes, SUM(custo) AS total
           FROM revisoes GROUP BY mes ORDER BY mes"""
    ).fetchall()
