"""Cálculos financeiros dos relatórios (só funções puras, sem banco), para ficarem fáceis de testar.

Regra de negócio: o dinheiro só "entra" quando o agendamento está CONCLUIDO. Agendados e confirmados
são valores a receber; cancelados são valores que deixaram de entrar. O valor de cada atendimento é o
preço ATUAL do serviço (o agendamento não guarda o preço da época).
"""
from collections import defaultdict
from calendar import monthrange
from datetime import date, timedelta
from math import ceil

# Janelas fixas do resumo de ganhos: (chave, rótulo, quantidade de dias). "ano" = últimos 365 dias.
JANELAS = [
    ('quinzena', 'Últimos 15 dias', 15),
    ('mes', 'Últimos 30 dias', 30),
    ('ano', 'Últimos 12 meses', 365),
]
# Até este tamanho o gráfico mostra um ponto por dia; acima disso, um por mês.
LIMITE_SERIE_DIARIA = 62


def dinheiro(valor: float) -> float:
    return round(float(valor or 0), 2)


def janelas_de_ganhos(hoje: date):
    """Para cada janela devolve (chave, rótulo, dias, inicio, fim, inicio_anterior, fim_anterior).

    A janela termina hoje (inclusive); a anterior tem o mesmo tamanho e termina na véspera do início.
    """
    saida = []
    for chave, rotulo, dias in JANELAS:
        inicio = hoje - timedelta(days=dias - 1)
        fim_anterior = inicio - timedelta(days=1)
        inicio_anterior = fim_anterior - timedelta(days=dias - 1)
        saida.append((chave, rotulo, dias, inicio, hoje, inicio_anterior, fim_anterior))
    return saida


def variacao_percentual(atual: float, anterior: float):
    """Quanto o valor atual cresceu (+) ou caiu (-) em relação ao anterior, em %. None se não há base."""
    if not anterior:
        return None
    return round((atual - anterior) / anterior * 100, 1)


def percentual(parte: float, total: float) -> float:
    return round(parte / total * 100, 1) if total else 0.0


def _meses_entre(inicio: date, fim: date):
    ano, mes = inicio.year, inicio.month
    while (ano, mes) <= (fim.year, fim.month):
        yield ano, mes
        mes += 1
        if mes == 13:
            ano, mes = ano + 1, 1


def montar_serie(concluidos, inicio: date, fim: date):
    """Série de ganhos para o gráfico, com zeros nos dias/meses sem atendimento.

    `concluidos` é uma lista de (data, valor). Devolve (agrupamento, pontos): 'dia' até 62 dias de período,
    'mes' acima disso. Cada ponto: {chave, rotulo, ganhos, atendimentos}.
    """
    por_dia = (fim - inicio).days + 1 <= LIMITE_SERIE_DIARIA
    ganhos, quantidade = defaultdict(float), defaultdict(int)
    for dia, valor in concluidos:
        chave = dia.isoformat() if por_dia else dia.strftime('%Y-%m')
        ganhos[chave] += valor
        quantidade[chave] += 1

    pontos = []
    if por_dia:
        for n in range((fim - inicio).days + 1):
            dia = inicio + timedelta(days=n)
            chave = dia.isoformat()
            pontos.append({'chave': chave, 'rotulo': dia.strftime('%d/%m'),
                           'ganhos': dinheiro(ganhos[chave]), 'atendimentos': quantidade[chave]})
    else:
        for ano, mes in _meses_entre(inicio, fim):
            chave = f'{ano:04d}-{mes:02d}'
            pontos.append({'chave': chave, 'rotulo': f'{mes:02d}/{ano}',
                           'ganhos': dinheiro(ganhos[chave]), 'atendimentos': quantidade[chave]})
    return ('dia' if por_dia else 'mes'), pontos


def resumir_despesas(despesas):
    """Total de gastos e gastos por categoria (maior primeiro). `despesas` tem .categoria e .valor."""
    por_categoria = {}
    total = 0.0
    for d in despesas:
        total += d.valor
        por_categoria[d.categoria] = por_categoria.get(d.categoria, 0.0) + d.valor
    categorias = [{'categoria': c, 'total': dinheiro(v), 'percentual': percentual(v, total)}
                  for c, v in sorted(por_categoria.items(), key=lambda i: (-i[1], i[0]))]
    return dinheiro(total), categorias


def resumir_periodo(agendamentos):
    """Resumo financeiro de uma lista de agendamentos (com .status, .data_hora, .servico, .animal.tutor).

    Devolve um dicionário com receita, a receber, perdido, ticket médio, taxa de cancelamento,
    receita por serviço e melhores tutores. A série do gráfico é montada à parte (montar_serie).
    """
    receita = a_receber = perdido = 0.0
    concluidos = em_aberto = cancelados = 0
    por_servico, por_tutor = {}, {}

    for ag in agendamentos:
        preco = ag.servico.preco
        if ag.status == 'CONCLUIDO':
            receita += preco
            concluidos += 1
            s = por_servico.setdefault(ag.servico_id, {'servico_id': ag.servico_id, 'nome': ag.servico.nome,
                                                        'atendimentos': 0, 'receita': 0.0})
            s['atendimentos'] += 1
            s['receita'] += preco
            tutor = ag.animal.tutor
            t = por_tutor.setdefault(tutor.id, {'tutor_id': tutor.id, 'nome': tutor.nome,
                                                 'atendimentos': 0, 'total': 0.0})
            t['atendimentos'] += 1
            t['total'] += preco
        elif ag.status == 'CANCELADO':
            perdido += preco
            cancelados += 1
        else:  # AGENDADO ou CONFIRMADO
            a_receber += preco
            em_aberto += 1

    servicos = sorted(por_servico.values(), key=lambda i: (-i['receita'], i['nome']))
    for s in servicos:
        s['percentual'] = percentual(s['receita'], receita)
        s['receita'] = dinheiro(s['receita'])
    tutores = sorted(por_tutor.values(), key=lambda i: (-i['total'], i['nome']))[:5]
    for t in tutores:
        t['total'] = dinheiro(t['total'])

    total = concluidos + em_aberto + cancelados
    return {
        'receita': dinheiro(receita),
        'atendimentos_concluidos': concluidos,
        'ticket_medio': dinheiro(receita / concluidos) if concluidos else 0.0,
        'a_receber': dinheiro(a_receber),
        'a_receber_qtd': em_aberto,
        'perdido': dinheiro(perdido),
        'cancelados_qtd': cancelados,
        'taxa_cancelamento': percentual(cancelados, total),
        'total_agendamentos': total,
        'por_servico': servicos,
        'top_tutores': tutores,
    }


# ---------- gastos fixos ----------

# Valores de REFERÊNCIA (R$ por mês) para um pet shop pequeno de banho e tosa. São só um ponto de partida:
# o administrador ajusta cada valor ao seu negócio. (descrição, categoria, valor, dia do vencimento)
# Não há botão nem rota para isso: a API cria esses gastos fixos sozinha, UMA vez, no primeiro acesso do
# administrador aos gastos (marca em `configuracoes` com esta chave; se ele apagar algum depois, não volta).
CHAVE_FIXOS_PADRAO = 'gastos_fixos_padrao_aplicados'
SALARIO_BASE_FUNCIONARIO = 1800.0   # salário de um auxiliar/tosador iniciante
ENCARGOS_FUNCIONARIO = 0.30         # encargos e benefícios (estimativa, ~30%)
FIXOS_PADRAO = [
    ('Aluguel do ponto', 'Aluguel', 2500.0, 5),
    ('Água e esgoto', 'Água', 250.0, 10),
    ('Energia elétrica', 'Energia', 600.0, 10),
    ('Internet e telefone', 'Internet e telefone', 150.0, 10),
    ('Produtos de banho e tosa (shampoo, condicionador, lâminas)', 'Produtos', 900.0, 15),
    ('Manutenção de equipamentos', 'Manutenção', 200.0, 20),
    ('Marketing e divulgação', 'Marketing', 300.0, 15),
    ('Contador', 'Outros', 350.0, 10),
]


def fixos_padrao(qtd_funcionarios: int):
    """Lista de gastos fixos de referência (criados sozinhos no primeiro acesso). A folha de pagamento vale
    (nº de funcionários, mínimo 1) x salário + encargos."""
    qtd = max(1, qtd_funcionarios)
    folha = round(qtd * SALARIO_BASE_FUNCIONARIO * (1 + ENCARGOS_FUNCIONARIO), 2)
    lista = [(f'Salários e encargos ({qtd} funcionário{"s" if qtd > 1 else ""})', 'Funcionários', folha, 5)]
    lista += FIXOS_PADRAO
    return [{'descricao': d, 'categoria': c, 'valor': v, 'dia_vencimento': dia, 'ativa': True}
            for d, c, v, dia in lista]


def intervalo_do_mes(mes: str):
    """'2026-11' -> (primeiro dia, último dia). Levanta ValueError se o texto for inválido."""
    ano, numero = mes.split('-')
    ano, numero = int(ano), int(numero)
    if not (1 <= numero <= 12) or len(mes) != 7:
        raise ValueError('mês inválido')
    return date(ano, numero, 1), date(ano, numero, monthrange(ano, numero)[1])


def data_do_vencimento(primeiro_dia: date, dia: int) -> date:
    """Dia do vencimento dentro do mês (nunca passa do último dia do mês)."""
    ultimo = monthrange(primeiro_dia.year, primeiro_dia.month)[1]
    return primeiro_dia.replace(day=min(dia, ultimo))


def ponto_de_equilibrio(gastos_fixos_mensais: float, ticket_medio: float):
    """Quantos atendimentos concluídos por mês cobrem os gastos fixos. None se não há ticket de referência."""
    if not ticket_medio or ticket_medio <= 0:
        return None
    return ceil(gastos_fixos_mensais / ticket_medio) if gastos_fixos_mensais > 0 else 0
