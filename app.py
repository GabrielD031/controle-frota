"""Interface web (Flask) do controle de frota.

Rodar:   python app.py            (usa o seu frota.db)
         python app.py --demo     (carrega 3 veículos fictícios se o banco estiver vazio)
Abrir:   http://127.0.0.1:5000

Fica só no seu computador (127.0.0.1): não há login, então NÃO exponha na internet.
"""

import argparse
import os
import secrets
import sqlite3
from datetime import date

from werkzeug.datastructures import MultiDict
from flask import (Flask, abort, flash, g, redirect, render_template, request,
                   session, url_for)

import db
import regras
import servicos


def criar_app(caminho_banco=None, hoje=None):
    """'Fábrica' do app: os testes criam um app com banco temporário e data fixa."""
    app = Flask(__name__)
    app.config["CAMINHO_BANCO"] = str(caminho_banco or db.CAMINHO_BANCO)
    app.config["HOJE"] = hoje
    # chave que assina o cookie de sessão: vem do ambiente ou é sorteada a cada execução
    # (nunca escreva a chave dentro do código: ele vai para o GitHub)
    app.secret_key = os.environ.get("FROTA_SECRET_KEY") or secrets.token_hex(16)

    inicial = db.conectar(app.config["CAMINHO_BANCO"])
    db.criar_tabelas(inicial)
    inicial.close()

    # ------------------------------------------------------------ infraestrutura
    def agora():
        return app.config["HOJE"] or date.today()

    def conexao():
        """Uma conexão por requisição, guardada em 'g' e fechada no fim."""
        if "conexao" not in g:
            g.conexao = db.conectar(app.config["CAMINHO_BANCO"])
        return g.conexao

    @app.teardown_appcontext
    def fechar(_erro):
        c = g.pop("conexao", None)
        if c is not None:
            c.close()

    @app.before_request
    def checar_csrf():
        """Todo POST precisa carregar o token da sessão (impede que OUTRO site
        faça o seu navegador enviar formulários para cá)."""
        if request.method == "POST":
            esperado = session.get("csrf")
            enviado = request.form.get("csrf", "")
            if not esperado or not secrets.compare_digest(esperado, enviado):
                abort(400, "Formulário expirado. Volte e tente de novo.")

    @app.context_processor
    def contexto():
        if "csrf" not in session:
            session["csrf"] = secrets.token_hex(16)
        return {"csrf": session["csrf"], "hoje": agora(), "regras": regras,
                "TIPOS_DOCUMENTO": regras.TIPOS_DOCUMENTO,
                "PLANOS_SUGERIDOS": regras.PLANOS_SUGERIDOS}

    app.jinja_env.filters["data_br"] = regras.formatar_data
    app.jinja_env.filters["milhar"] = regras.formatar_numero
    app.jinja_env.filters["reais"] = regras.formatar_reais
    app.jinja_env.filters["data_campo"] = lambda iso: regras.formatar_data(iso) if iso else ""

    def veiculo_ou_404(veiculo_id):
        veiculo = db.buscar_veiculo_por_id(conexao(), veiculo_id)
        if veiculo is None or not veiculo["ativo"]:
            abort(404)
        return veiculo

    # ------------------------------------------------------------------- rotas
    @app.get("/")
    def painel():
        return render_template("painel.html", painel=servicos.montar_painel(conexao(), agora()))

    @app.route("/veiculos/novo", methods=["GET", "POST"])
    def novo_veiculo():
        if request.method == "GET":
            return render_template("novo.html", form=MultiDict(), erros=[])
        dados, documentos, planos, erros = servicos.validar_novo_veiculo(request.form, agora())
        if not erros:
            try:
                veiculo_id = db.cadastrar_veiculo(conexao(), dados, documentos, planos)
            except sqlite3.IntegrityError:
                erros.append("Já existe um veículo com essa placa, chassi ou Renavam.")
            else:
                flash("Veículo cadastrado.", "ok")
                return redirect(url_for("detalhe", veiculo_id=veiculo_id))
        return render_template("novo.html", form=request.form, erros=erros), 400

    @app.get("/veiculos/<int:veiculo_id>")
    def detalhe(veiculo_id):
        veiculo = veiculo_ou_404(veiculo_id)
        return render_template("veiculo.html", v=servicos.avaliar_veiculo(conexao(), veiculo, agora()),
                               form=MultiDict(), erros=[])

    def mostrar_com_erros(veiculo, erros, form):
        v = servicos.avaliar_veiculo(conexao(), veiculo, agora())
        return render_template("veiculo.html", v=v, form=form, erros=erros), 400

    @app.post("/veiculos/<int:veiculo_id>/km")
    def atualizar_km(veiculo_id):
        veiculo = veiculo_ou_404(veiculo_id)
        erros = []
        try:
            km = regras.ler_inteiro(request.form.get("km_novo", ""), "Km atual")
            if km < veiculo["km_atual"]:
                erros.append("O km não pode diminuir.")
        except ValueError as erro:
            erros.append(str(erro))
        if erros:
            return mostrar_com_erros(veiculo, erros, request.form)
        db.atualizar_km(conexao(), veiculo_id, km)
        flash("Quilometragem atualizada.", "ok")
        return redirect(url_for("detalhe", veiculo_id=veiculo_id))

    @app.post("/veiculos/<int:veiculo_id>/documento")
    def salvar_documento(veiculo_id):
        veiculo = veiculo_ou_404(veiculo_id)
        erros = []
        tipo = request.form.get("tipo", "")
        if tipo not in regras.TIPOS_DOCUMENTO:
            erros.append("Tipo de documento inválido.")
        try:
            data = regras.ler_data(request.form.get("vencimento", ""))
        except ValueError as erro:
            erros.append(str(erro))
        if erros:
            return mostrar_com_erros(veiculo, erros, request.form)
        db.salvar_documento(conexao(), veiculo_id, tipo, data.isoformat())
        flash(f"{tipo}: vencimento salvo.", "ok")
        return redirect(url_for("detalhe", veiculo_id=veiculo_id))

    @app.post("/veiculos/<int:veiculo_id>/revisao")
    def registrar_revisao(veiculo_id):
        veiculo = veiculo_ou_404(veiculo_id)
        planos = db.listar_planos(conexao(), veiculo_id)
        dados, erros = servicos.validar_revisao(request.form, veiculo, planos, agora())
        if not erros:
            try:
                db.registrar_revisao(conexao(), veiculo_id, **dados)
            except sqlite3.Error:
                erros.append("Não foi possível registrar. Nada foi salvo.")
        if erros:
            return mostrar_com_erros(veiculo, erros, request.form)
        flash("Revisão registrada.", "ok")
        return redirect(url_for("detalhe", veiculo_id=veiculo_id))

    @app.get("/custos")
    def custos():
        return render_template("custos.html", r=servicos.montar_relatorio_custos(conexao()))

    @app.errorhandler(404)
    def nao_encontrado(_e):
        return render_template("404.html"), 404

    @app.errorhandler(400)
    def pedido_ruim(e):
        return render_template("404.html", mensagem=e.description), 400

    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Controle de frota (web)")
    parser.add_argument("--demo", action="store_true", help="carrega veículos fictícios")
    parser.add_argument("--porta", type=int, default=5000)
    args = parser.parse_args()

    aplicativo = criar_app()
    if args.demo:
        import dados_demo
        c = db.conectar(aplicativo.config["CAMINHO_BANCO"])
        dados_demo.carregar(c, date.today())
        c.close()
    # host 127.0.0.1 = só este computador acessa; debug desligado (o modo debug
    # permite executar código pelo navegador, nunca deixe ligado em produção)
    aplicativo.run(host="127.0.0.1", port=args.porta, debug=False)
