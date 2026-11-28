# Financeiro dos Relatórios: o que já tem e ideias para evoluir

Documento de apoio para decidir o que entra nas próximas versões da tela **Relatórios** (parte financeira, só administrador).

## O que já está pronto (v1.8 a v2.0)

| Função | Para que serve |
|---|---|
| Ganhos recentes (15 dias, 30 dias, 12 meses) | Ver quanto entrou, com comparação ao período anterior |
| A receber | Prever o que ainda deve entrar (agendados e confirmados) |
| Receita, ticket médio, perdido em cancelamentos | Saúde do faturamento do período |
| Gráfico de ganhos, receita por serviço, melhores tutores | Entender de onde vem o dinheiro |
| **Gastos** (lançamento avulso por categoria) | Registrar o que o pet shop gastou |
| **Lucro e margem** | Receita menos gastos do período |
| **Gastos por categoria** | Ver onde o dinheiro vai (aluguel, energia, funcionários...) |
| **Gastos fixos mensais já preenchidos** | Aluguel, água, energia, internet, funcionários, produtos, manutenção, marketing e contador já vêm criados sozinhos (valores de referência editáveis, sem botão), além dos que o administrador acrescentar; e **lançar o mês** com um clique (sem duplicar) |
| **Ponto de equilíbrio** | Quantos atendimentos por mês cobrem os gastos fixos |
| Exportar CSV (ganhos) | Levar os atendimentos concluídos para o Excel / contador |

### Valores de referência dos gastos fixos (R$ por mês)

São uma **estimativa** para um pet shop pequeno de banho e tosa, só para a pessoa não começar do zero: a API cria esses gastos sozinha, uma única vez, no primeiro acesso do administrador (sem botão; o que ele apagar depois não volta). Cada valor é editável na tela. Não são dados oficiais de mercado: o valor real depende da cidade, do ponto e do tamanho do negócio.

| Gasto | Categoria | Padrão | Vence dia |
|---|---|---|---|
| Aluguel do ponto | Aluguel | 2.500,00 | 5 |
| Água e esgoto | Água | 250,00 | 10 |
| Energia elétrica | Energia | 600,00 | 10 |
| Internet e telefone | Internet e telefone | 150,00 | 10 |
| Salários e encargos | Funcionários | nº de funcionários ativos (mínimo 1) x R$ 1.800 + 30% de encargos (R$ 2.340 por funcionário) | 5 |
| Produtos de banho e tosa | Produtos | 900,00 | 15 |
| Manutenção de equipamentos | Manutenção | 200,00 | 20 |
| Marketing e divulgação | Marketing | 300,00 | 15 |
| Contador | Outros | 350,00 | 10 |

Os valores ficam em `backend/app/financeiro.py` (`FIXOS_PADRAO`, `SALARIO_BASE_FUNCIONARIO`, `ENCARGOS_FUNCIONARIO`) caso queira mudar o padrão para todas as contas novas.

## Ideias para acrescentar (com a minha sugestão de prioridade)

Esforço: **B** baixo (só tela/rota, dados que já existem), **M** médio, **A** alto. "Banco" = precisa de coluna ou tabela nova.

| # | Ideia | O que resolve | Esforço | Banco | Sugestão |
|---|---|---|---|---|---|
| 1 | **Meta mensal de faturamento** com barra de progresso | Saber se o mês está no caminho | B | tabela de metas (ou uma configuração) | Fazer logo |
| 2 | **Comparativo mês a mês** (12 meses: receita x gastos x lucro) | Ver tendência e sazonalidade | B | não | Fazer logo |
| 3 | **Serviços mais lucrativos** (receita por minuto de atendimento) | Decidir quais serviços divulgar ou reajustar | B | não | Fazer logo |
| 4 | **Contas a pagar**: alerta de vencimentos próximos/atrasados e status pago/pendente nos fixos | Não esquecer contas | M | coluna `pago` nos gastos | Fazer em seguida |
| 5 | **Preço cobrado guardado no agendamento** | O histórico não muda quando o preço do serviço muda (hoje muda) | M | coluna nova em `agendamentos` | Importante antes de usar para valer |
| 6 | **Forma de pagamento** (Pix, cartão, dinheiro) ao concluir | Receita por forma e taxa de maquininha | M | coluna nova | Depois |
| 7 | **Comissão por funcionário** (% por atendimento) | Calcular o pagamento variável da equipe | A | registrar quem atendeu | Só se houver comissão |
| 8 | **Impostos estimados** (% da receita, ex.: Simples Nacional) como gasto automático | Lucro mais realista | B | configuração do percentual | Combinar com o contador |
| 9 | **Fluxo de caixa projetado** (a receber x fixos dos próximos 30 dias) | Antecipar mês apertado | M | não | Depois |
| 10 | **Melhores dias e horários** (receita por dia da semana/hora) | Planejar equipe e promoções | B | não | Opcional |
| 11 | **Clientes sumidos** (tutores sem agendar há 60 dias) | Reativar clientes (marketing) | B | não | Opcional |
| 12 | **Exportação completa** (gastos e lucro no CSV ou PDF) | Entregar ao contador | B | não | Fazer logo |
| 13 | **Pacotes e mensalidade** (clube de banhos) | Receita recorrente | A | tabelas novas | Só no futuro |
| 14 | **Estoque simples** de produtos (alerta de reposição) | Ligar o gasto com produtos ao uso | A | tabelas novas | Só no futuro |

### Minha opinião

Para um pet shop pequeno, **o que já existe cobre o essencial**: quanto entrou, quanto saiu, quanto sobrou e quantos atendimentos são necessários para fechar as contas. Eu acrescentaria apenas, na próxima versão, os itens **1, 2, 3 e 12** (baixo esforço, sem mexer no banco além de uma tabela de meta) e, **antes de usar os números para decisões reais, o item 5** (guardar o preço cobrado), porque hoje reajustar o preço de um serviço altera o histórico dos relatórios. O resto pode esperar até a necessidade aparecer.
