# Controle de Frota

Aplicação de linha de comando em Python para acompanhar a frota de uma empresa:
**documentos que vencem**, **manutenção preventiva** e **histórico de revisões**.

O sistema responde a três perguntas do dia a dia:

- O que está vencido ou perto de vencer?
- Qual é a próxima revisão de cada veículo — por tempo **ou** por quilometragem?
- O que já foi feito, onde, quando e quanto custou?

Sem dependências externas: só Python e SQLite (que já vem na biblioteca padrão).

## Funcionalidades

- **Cadastro de veículos** com validação de:
  - placa no padrão Mercosul (`ABC1D23`) ou antigo (`ABC-1234`);
  - chassi/VIN com 17 caracteres, recusando as letras `I`, `O` e `Q`;
  - Renavam com 9 a 11 dígitos (completado com zeros à esquerda).
- **Documentos**: Licenciamento (CRLV), IPVA e Seguro, com status
  `EM DIA`, `ATENÇÃO` ou `VENCIDO`.
- **Planos de manutenção** por veículo, contando **o que chegar primeiro**:
  tempo ou quilometragem. O padrão é Revisão geral a cada 12 meses ou 10.000 km,
  e o sistema também sugere pneus, freios, bateria e correia dentada. É possível
  criar planos personalizados.
- **Registro de revisões** com data, km, local, custo e observações —
  inclusive revisões avulsas, sem plano associado.
- **Painel de alertas** consolidado, ordenado do mais grave para o menos grave
  (30 dias ou 1.000 km de antecedência).
- **Atualização de quilometragem** com bloqueio de retrocesso.
- **Renovação de documento** sem duplicar registro (um por tipo e veículo).

## Como rodar

Requisito: **Python 3.10 ou superior**. Nenhum pacote para instalar.

```bash
python main.py            # sistema com banco vazio
python main.py --demo     # carrega 3 veículos fictícios de exemplo
python test_regras.py     # roda os testes das regras
```

Na primeira execução o arquivo `frota.db` é criado automaticamente ao lado do código.

## Exemplo de uso

Saída real de `python main.py --demo` (03/12/2026):

```text
CONTROLE DE FROTA · 03/12/2026
3 veículo(s) · 6 vencido(s) · 4 em atenção

Placa    Veículo                       Km atual   Situação
ABC1D23  Fiat Fiorino                    58.300   VENCIDO
DEF2G34  Hyundai HB20                    12.000   EM DIA
GHI3J45  Volkswagen Saveiro              49.400   VENCIDO

10 alerta(s):
  [VENCIDO ] ABC1D23 · Seguro · vence 28/11/2026
  [VENCIDO ] ABC1D23 · Revisão geral · 35 dias de atraso | data: 29/10/2026 | 1.300 km de atraso | km: 57.000
  [ATENÇÃO ] ABC1D23 · Licenciamento (CRLV) · vence 23/12/2026
  [ATENÇÃO ] GHI3J45 · Revisão geral · faltam 165 dias | data: 17/05/2027 | faltam 600 km | km: 50.000
  ... (mais 6)
```

O menu tem 8 operações: cadastrar, listar, ver detalhes, registrar revisão,
atualizar km, renovar documento, adicionar plano e ver alertas.

## Como o vencimento é calculado

Documentos têm apenas um relógio: a data de vencimento.

Planos têm **dois relógios** — meses e quilômetros — e vale **o que chegar primeiro**:

```text
Revisão geral: a cada 12 meses OU 10.000 km

data prevista = base + 12 meses
km previsto   = base + 10.000

se qualquer um dos dois passar → VENCIDO
se faltar até 30 dias ou 1.000 km → ATENÇÃO
caso contrário → EM DIA
```

A contagem começa na **última revisão daquele plano**. Se o plano nunca foi feito,
começa na **data e km da compra** do veículo.

| Situação | Regra |
|---|---|
| `EM DIA` | falta mais de 30 dias **e** mais de 1.000 km |
| `ATENÇÃO` | falta até 30 dias **ou** até 1.000 km |
| `VENCIDO` | a data **ou** a quilometragem já passou |

O status nunca é gravado no banco: ele é recalculado a cada consulta, a partir
da data de hoje. Isso evita o problema clássico de um campo `status` que fica
desatualizado quando o tempo passa.

## Modelo de dados

```mermaid
erDiagram
    VEICULOS ||--o{ DOCUMENTOS : possui
    VEICULOS ||--o{ PLANOS : define
    VEICULOS ||--o{ REVISOES : registra
    PLANOS   ||--o{ REVISOES : agrupa
```

| Tabela | Papel |
|---|---|
| `veiculos` | placa, chassi e Renavam únicos; marca, modelo, ano; compra e km atual |
| `documentos` | um registro por tipo e veículo (`UNIQUE` + upsert na renovação) |
| `planos` | descrição e intervalos em meses e/ou km (`NULL` = não se aplica) |
| `revisoes` | data, km, local, custo, observação e o plano (opcional) |

As chaves estrangeiras são habilitadas (`PRAGMA foreign_keys = ON`) e todas as
consultas usam parâmetros (`?`), o que evita SQL injection.

## Estrutura do projeto

| Arquivo | Responsabilidade |
|---|---|
| `main.py` | Menu, perguntas e formatação da tela (terminal) |
| `regras.py` | Validações e cálculo de vencimentos — lógica pura, sem banco e sem `print` |
| `db.py` | Conexão, criação das tabelas e consultas SQLite |
| `dados_demo.py` | Dados fictícios para demonstrar o sistema |
| `test_regras.py` | Testes automáticos das regras |

A separação em camadas permite trocar a interface (terminal por web, por exemplo)
sem mexer nas regras de negócio.

## Decisões de projeto

- **Regras puras e testáveis**: `regras.py` não conhece banco nem terminal, então
  pode ser testado com `assert` simples, sem mocks.
- **Status derivado, não armazenado**: reflete sempre a data atual.
- **Datas em ISO no banco** (`AAAA-MM-DD`) e **DD/MM/AAAA na tela**; a conversão
  fica em uma função só.
- **`somar_meses` trata fim de mês**: 31/01 + 1 mês vira 28/02 (ou 29/02 em ano bissexto).
- **SQL parametrizado** e `ON CONFLICT ... DO UPDATE` para renovar documento sem duplicar.
- **Validação na entrada**: placa, chassi, Renavam, datas e números são conferidos
  antes de chegar ao banco.

## Testes

```bash
python test_regras.py
```

Cobrem: normalização de placa, chassi e Renavam; soma de meses; cálculo de
documento e de plano; a regra do “que chegar primeiro”; e a formatação brasileira
de números e moeda.

## Dados e privacidade

O arquivo `frota.db` é criado na primeira execução e **não é versionado**
(está no `.gitignore`), porque guarda os dados digitados no sistema.
Os dados carregados por `python main.py --demo` são fictícios: placas, chassis
e RENAVAM não pertencem a veículos reais.

## Limitações atuais

- Interface apenas de terminal, para um usuário por vez.
- Não há remoção de veículos (a coluna `ativo` já existe e a listagem a respeita,
  mas falta a operação no menu).
- Não há autenticação, histórico de alterações nem backup automático.

## Próximos passos

- Interface web (Flask) reaproveitando `regras.py` e `db.py`
- Multas e condutor responsável por veículo
- Relatório de custos por veículo e por mês
- Aviso por e-mail ou WhatsApp quando algo estiver para vencer
- Importação da frota a partir de uma planilha Excel
- Remoção/arquivamento de veículos e testes de integração com banco temporário
