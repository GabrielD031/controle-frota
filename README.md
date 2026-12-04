# Controle de Frota

Sistema simples, feito em Python, para controlar os veículos de uma empresa:
documentos que vencem, planos de manutenção (o que chegar primeiro: tempo **ou** km)
e histórico de revisões.

## O que ele faz

- Cadastra veículos: placa, chassi, renavam, marca, modelo, ano, data e km da compra, km atual.
- Controla o vencimento de **Licenciamento (CRLV)**, **IPVA** e **Seguro**.
- Plano de manutenção por veículo. O padrão é **Revisão geral: 12 meses ou 10.000 km**,
  e ainda sugere pneus, freios, bateria e correia dentada. Dá para criar planos próprios.
- Registra cada revisão: data, km, **onde foi feita**, custo e observações.
- Painel de **alertas** com tudo que está vencido ou perto de vencer
  (30 dias ou 1.000 km de antecedência).

## Como rodar

Precisa do Python 3.10 ou mais novo (o banco SQLite já vem junto).

**Versão web (painel colorido)** — instale o Flask uma vez:

```
pip install -r requirements.txt
python app.py --demo      # abre em http://127.0.0.1:5000 (3 veículos de exemplo)
python app.py             # usa o seu frota.db
```

> O site roda só no seu computador (127.0.0.1) e não tem login: não exponha na internet.

**Versão terminal** (não precisa instalar nada):

```
python main.py            # sistema com banco vazio
python main.py --demo     # já carrega 3 veículos de exemplo
```

**Testes:**

```
python test_regras.py
python test_db.py
python test_servicos.py
python test_web.py
```

O menu **Custos** do site mostra o gasto por veículo (com R$/km) e por mês.

![Painel](docs/painel-desktop.png)

## Como o código está organizado

| Arquivo | Responsabilidade |
|---|---|
| `app.py` + `templates/` + `static/` | Site (Flask): rotas, páginas HTML e CSS |
| `main.py` | Menu e perguntas no terminal |
| `servicos.py` | Junta banco + regras e entrega dados prontos para qualquer tela |
| `regras.py` | Validações e cálculo de vencimentos (sem banco, sem print) |
| `db.py` | Tabelas e consultas no SQLite |
| `dados_demo.py` | Dados fictícios para testar |
| `test_*.py` | Testes automáticos de cada camada |

Separar em camadas permitiu trocar o terminal por um site sem mexer nas regras.

## Próximos passos (ideias)

- Multas e condutor responsável por veículo
- Gráficos no relatório de custos
- Aviso por e-mail ou WhatsApp quando algo estiver para vencer
- Importar a frota de uma planilha Excel
