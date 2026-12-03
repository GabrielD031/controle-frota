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

Precisa só do Python 3.10 ou mais novo (o banco SQLite já vem junto).

```
python main.py            # sistema com banco vazio
python main.py --demo     # já carrega 3 veículos de exemplo
python test_regras.py     # roda os testes das regras
```

## Como o código está organizado

| Arquivo | Responsabilidade |
|---|---|
| `main.py` | Menu e perguntas no terminal (a "tela") |
| `regras.py` | Validações e cálculo de vencimentos (sem banco, sem print) |
| `db.py` | Tabelas e consultas no SQLite |
| `dados_demo.py` | Dados fictícios para testar |
| `test_regras.py` | Testes automáticos das regras |

Separar em camadas deixa fácil trocar uma parte (por exemplo, trocar o terminal por um site)
sem mexer nas outras.

## Próximos passos (ideias)

- Interface web (Flask) no lugar do terminal
- Multas e condutor responsável por veículo
- Custos por veículo e por mês (relatório)
- Aviso por e-mail ou WhatsApp quando algo estiver para vencer
- Importar a frota de uma planilha Excel
