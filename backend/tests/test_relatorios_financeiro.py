# Versão 1.8: relatórios financeiros (ganhos dos últimos 15 dias, 30 dias e 12 meses, receita por serviço etc.).
# Só o administrador acessa; o funcionário recebe 403.
from datetime import date, datetime, timedelta
import pytest
from app import models, financeiro


def lancar(db, animal, servico, dias_atras, status='CONCLUIDO', hora=10):
    """Cria direto no banco um agendamento no passado (a API só aceita datas futuras)."""
    d = (datetime.now() - timedelta(days=dias_atras)).replace(hour=hora, minute=0, second=0, microsecond=0)
    ag = models.Agendamento(animal_id=animal['id'], servico_id=servico['id'], data_hora=d, status=status)
    db.add(ag)
    db.commit()
    return ag


def criar_servico(client, admin, nome, preco):
    return client.post('/servicos', json={'nome': nome, 'descricao': 'Descrição do serviço',
                                          'preco': preco, 'duracao_min': 30}, headers=admin).json()


ROTAS = ['/relatorios/financeiro/ganhos', '/relatorios/financeiro', '/relatorios/financeiro/exportar']


# ---- permissões ----

def test_funcionario_nao_acessa_o_financeiro(client, funcionario):
    for rota in ROTAS:
        assert client.get(rota, headers=funcionario).status_code == 403


def test_tutor_e_visitante_nao_acessam_o_financeiro(client, tutor):
    for rota in ROTAS:
        assert client.get(rota, headers=tutor).status_code == 403
        assert client.get(rota).status_code == 401


# ---- ganhos recentes ----

def test_ganhos_por_janela(client, db_session, admin, tutor, animal, servico):
    lancar(db_session, animal, servico, 2)     # dentro dos 15 dias (R$ 50)
    lancar(db_session, animal, servico, 20)    # só dentro dos 30 dias
    lancar(db_session, animal, servico, 100)   # só dentro de 12 meses
    lancar(db_session, animal, servico, 3, status='CANCELADO')   # cancelado não é ganho
    lancar(db_session, animal, servico, 4, status='CONFIRMADO')  # confirmado também não
    corpo = client.get('/relatorios/financeiro/ganhos', headers=admin).json()
    por = {p['chave']: p for p in corpo['periodos']}
    assert por['quinzena']['ganhos'] == 50 and por['quinzena']['atendimentos'] == 1
    assert por['mes']['ganhos'] == 100 and por['mes']['atendimentos'] == 2
    assert por['ano']['ganhos'] == 150 and por['ano']['atendimentos'] == 3
    assert por['mes']['ticket_medio'] == 50


def test_ganhos_comparam_com_o_periodo_anterior(client, db_session, admin, tutor, animal, servico):
    lancar(db_session, animal, servico, 2)
    lancar(db_session, animal, servico, 3)      # quinzena atual: R$ 100
    lancar(db_session, animal, servico, 20)     # quinzena anterior (dias 16 a 30): R$ 50
    por = {p['chave']: p for p in client.get('/relatorios/financeiro/ganhos', headers=admin).json()['periodos']}
    assert por['quinzena']['ganhos_anterior'] == 50
    assert por['quinzena']['variacao_percentual'] == 100.0


def test_variacao_sem_base_de_comparacao_e_nula(client, db_session, admin, tutor, animal, servico):
    lancar(db_session, animal, servico, 1)
    por = {p['chave']: p for p in client.get('/relatorios/financeiro/ganhos', headers=admin).json()['periodos']}
    assert por['quinzena']['variacao_percentual'] is None


def test_ganhos_sem_dados_zerados(client, admin):
    corpo = client.get('/relatorios/financeiro/ganhos', headers=admin).json()
    assert [p['ganhos'] for p in corpo['periodos']] == [0, 0, 0]
    assert corpo['a_receber_futuro'] == 0


def test_a_receber_futuro_soma_agendados_e_confirmados(client, admin, tutor, animal, servico):
    d = (datetime.now() + timedelta(days=2)).replace(hour=10, minute=0, second=0, microsecond=0)
    r = client.post('/agendamentos', json={'animal_id': animal['id'], 'servico_id': servico['id'],
                                           'data_hora': d.isoformat()}, headers=tutor)
    assert r.status_code == 201
    corpo = client.get('/relatorios/financeiro/ganhos', headers=admin).json()
    assert corpo['a_receber_futuro'] == 50
    assert corpo['a_receber_futuro_qtd'] == 1


# ---- financeiro do período ----

def test_financeiro_do_periodo(client, db_session, admin, tutor, animal, servico):
    tosa = criar_servico(client, admin, 'Tosa', 80)
    lancar(db_session, animal, servico, 1)                       # +50
    lancar(db_session, animal, tosa, 2)                          # +80
    lancar(db_session, animal, tosa, 3, status='CANCELADO')      # perdido 80
    lancar(db_session, animal, servico, 4, status='AGENDADO')    # a receber 50
    hoje = date.today()
    url = f'/relatorios/financeiro?inicio={hoje - timedelta(days=10)}&fim={hoje}'
    c = client.get(url, headers=admin).json()
    assert c['receita'] == 130 and c['atendimentos_concluidos'] == 2
    assert c['ticket_medio'] == 65
    assert c['a_receber'] == 50 and c['a_receber_qtd'] == 1
    assert c['perdido'] == 80 and c['cancelados_qtd'] == 1
    assert c['taxa_cancelamento'] == 25.0
    assert [s['nome'] for s in c['por_servico']] == ['Tosa', 'Banho']
    assert c['por_servico'][0]['receita'] == 80 and c['por_servico'][0]['percentual'] == 61.5
    assert c['top_tutores'][0]['nome'] == 'Ana' and c['top_tutores'][0]['total'] == 130
    assert c['agrupamento'] == 'dia' and len(c['serie']) == 11
    assert sum(p['ganhos'] for p in c['serie']) == 130
    assert 'mensagem' not in c


def test_financeiro_agrupa_por_mes_em_periodos_longos(client, db_session, admin, tutor, animal, servico):
    lancar(db_session, animal, servico, 5)
    hoje = date.today()
    c = client.get(f'/relatorios/financeiro?inicio={hoje - timedelta(days=200)}&fim={hoje}', headers=admin).json()
    assert c['agrupamento'] == 'mes'
    assert sum(p['ganhos'] for p in c['serie']) == 50


def test_financeiro_padrao_e_os_ultimos_30_dias(client, admin):
    c = client.get('/relatorios/financeiro', headers=admin).json()
    assert c['fim'] == date.today().isoformat()
    assert c['inicio'] == (date.today() - timedelta(days=29)).isoformat()
    assert c['mensagem'] == 'Nenhum agendamento encontrado para o período'
    assert c['receita'] == 0 and c['ticket_medio'] == 0


def test_financeiro_valida_o_periodo(client, admin):
    r = client.get('/relatorios/financeiro?inicio=2026-05-10&fim=2026-05-01', headers=admin)
    assert r.status_code == 400
    r = client.get('/relatorios/financeiro?inicio=2024-01-01&fim=2026-01-01', headers=admin)
    assert r.status_code == 400
    assert r.json() == {'detail': 'O período máximo é de 12 meses'}


# ---- exportação ----

def test_exportar_financeiro_csv_so_com_concluidos_e_total(client, db_session, admin, tutor, animal, servico):
    lancar(db_session, animal, servico, 1)
    lancar(db_session, animal, servico, 2)
    lancar(db_session, animal, servico, 3, status='CANCELADO')
    r = client.get('/relatorios/financeiro/exportar', headers=admin)
    assert r.status_code == 200
    assert 'text/csv' in r.headers['content-type']
    assert 'relatorio-financeiro.csv' in r.headers['content-disposition']
    linhas = r.content.decode('utf-8-sig').strip().splitlines()
    assert linhas[0] == 'Data;Horário;Serviço;Pet;Tutor;Valor (R$)'
    assert len(linhas) == 4  # cabeçalho + 2 concluídos + total
    assert linhas[-1].startswith('TOTAL') and linhas[-1].endswith('100,00')


# =====================================================================================
# Versão 1.9: gastos (despesas), gastos fixos mensais com valores padrão, lucro e ponto de equilíbrio.
# Versão 2.0: os gastos fixos padrão não têm mais botão nem rota; a API os cria sozinha no primeiro acesso do administrador.
# =====================================================================================

def gasto(client, admin, valor=100, dias_atras=1, categoria='Produtos', descricao='Shampoo'):
    d = (date.today() - timedelta(days=dias_atras)).isoformat()
    return client.post('/relatorios/financeiro/despesas', headers=admin,
                       json={'descricao': descricao, 'categoria': categoria, 'valor': valor, 'data': d})


@pytest.fixture()
def sem_padroes(db_session):
    """Marca os gastos fixos de referência como já criados, para o teste partir de uma lista de fixos vazia."""
    db_session.add(models.Configuracao(chave=financeiro.CHAVE_FIXOS_PADRAO, valor='1'))
    db_session.commit()


ROTAS_GASTOS = ['/relatorios/financeiro/despesas', '/relatorios/financeiro/despesas-fixas',
                '/relatorios/financeiro/categorias-despesa']


def test_gastos_so_para_administrador(client, funcionario, tutor):
    for cabecalho in (funcionario, tutor):
        for rota in ROTAS_GASTOS:
            assert client.get(rota, headers=cabecalho).status_code == 403
        corpo = {'descricao': 'Aluguel', 'categoria': 'Aluguel', 'valor': 100, 'data': date.today().isoformat()}
        assert client.post('/relatorios/financeiro/despesas', headers=cabecalho, json=corpo).status_code == 403
        assert client.post('/relatorios/financeiro/despesas-fixas/lancar?mes=2026-01', headers=cabecalho).status_code == 403
    assert client.get('/relatorios/financeiro/despesas').status_code == 401


def test_cria_lista_e_exclui_gasto(client, admin):
    r = gasto(client, admin, 120.5, 2, 'Água', 'Conta de água')
    assert r.status_code == 201
    criado = r.json()
    assert criado['valor'] == 120.5 and criado['categoria'] == 'Água' and criado['fixa_id'] is None
    lista = client.get('/relatorios/financeiro/despesas', headers=admin).json()
    assert [g['id'] for g in lista] == [criado['id']]
    assert client.delete(f"/relatorios/financeiro/despesas/{criado['id']}", headers=admin).status_code == 204
    assert client.get('/relatorios/financeiro/despesas', headers=admin).json() == []
    assert client.delete(f"/relatorios/financeiro/despesas/{criado['id']}", headers=admin).status_code == 404


def test_gasto_invalido_da_422(client, admin):
    hoje = date.today().isoformat()
    base = {'descricao': 'Aluguel', 'categoria': 'Aluguel', 'valor': 100, 'data': hoje}
    for mudanca in ({'valor': 0}, {'valor': -5}, {'categoria': 'Viagem'}, {'descricao': '  '}, {'data': 'ontem'}):
        r = client.post('/relatorios/financeiro/despesas', headers=admin, json={**base, **mudanca})
        assert r.status_code == 422, mudanca


def test_lista_de_gastos_respeita_o_periodo(client, admin):
    gasto(client, admin, 10, 1)
    gasto(client, admin, 20, 100)
    assert len(client.get('/relatorios/financeiro/despesas', headers=admin).json()) == 1  # padrão: 30 dias
    hoje = date.today()
    url = f'/relatorios/financeiro/despesas?inicio={hoje - timedelta(days=200)}&fim={hoje}'
    assert len(client.get(url, headers=admin).json()) == 2
    assert client.get('/relatorios/financeiro/despesas?inicio=2026-05-10&fim=2026-05-01', headers=admin).status_code == 400


def test_lucro_e_gastos_no_periodo(client, db_session, admin, tutor, animal, servico):
    lancar(db_session, animal, servico, 1)   # receita R$ 50
    lancar(db_session, animal, servico, 2)   # receita R$ 50
    gasto(client, admin, 30, 1, 'Produtos')
    gasto(client, admin, 10, 2, 'Energia', 'Luz')
    gasto(client, admin, 999, 300, 'Aluguel')   # fora do período
    hoje = date.today()
    c = client.get(f'/relatorios/financeiro?inicio={hoje - timedelta(days=10)}&fim={hoje}', headers=admin).json()
    assert c['receita'] == 100 and c['despesas'] == 40 and c['lucro'] == 60
    assert c['margem_lucro'] == 60.0
    assert [(g['categoria'], g['total']) for g in c['despesas_por_categoria']] == [('Produtos', 30), ('Energia', 10)]
    assert c['despesas_por_categoria'][0]['percentual'] == 75.0


def test_periodo_so_com_gastos_nao_diz_que_esta_vazio(client, admin):
    gasto(client, admin, 50, 1)
    c = client.get('/relatorios/financeiro', headers=admin).json()
    assert c['despesas'] == 50 and c['lucro'] == -50 and 'mensagem' not in c


def test_ganhos_trazem_gastos_e_lucro_por_janela(client, db_session, admin, tutor, animal, servico):
    lancar(db_session, animal, servico, 2)
    gasto(client, admin, 20, 3)
    gasto(client, admin, 5, 100)
    por = {p['chave']: p for p in client.get('/relatorios/financeiro/ganhos', headers=admin).json()['periodos']}
    assert por['quinzena']['despesas'] == 20 and por['quinzena']['lucro'] == 30
    assert por['ano']['despesas'] == 25 and por['ano']['lucro'] == 25


# ---- gastos fixos ----

URL_FIXOS = '/relatorios/financeiro/despesas-fixas'


def test_gastos_fixos_padrao_ja_vem_prontos_no_primeiro_acesso(client, db_session, admin, funcionario):
    # Não existe botão nem rota para isso: a API cria sozinha, na primeira vez que o administrador abre os fixos.
    corpo = client.get(URL_FIXOS, headers=admin).json()
    assert len(corpo['itens']) == 9
    categorias = {i['categoria'] for i in corpo['itens']}
    assert {'Aluguel', 'Água', 'Energia', 'Funcionários', 'Internet e telefone'} <= categorias
    folha = next(i for i in corpo['itens'] if i['categoria'] == 'Funcionários')
    assert folha['valor'] == 2340.0          # 1 funcionário ativo: 1.800 + 30% de encargos
    assert corpo['total_ativas'] == round(sum(i['valor'] for i in corpo['itens']), 2)
    # abrir de novo não duplica
    assert len(client.get(URL_FIXOS, headers=admin).json()['itens']) == 9


def test_gastos_fixos_padrao_tambem_aparecem_ao_abrir_o_resumo(client, admin):
    c = client.get('/relatorios/financeiro', headers=admin).json()
    assert c['gastos_fixos_mensais'] > 0
    assert len(client.get(URL_FIXOS, headers=admin).json()['itens']) == 9


def test_gastos_fixos_padrao_nao_voltam_depois_de_apagados(client, admin):
    itens = client.get(URL_FIXOS, headers=admin).json()['itens']
    for item in itens:
        assert client.delete(f"{URL_FIXOS}/{item['id']}", headers=admin).status_code == 204
    corpo = client.get(URL_FIXOS, headers=admin).json()
    assert corpo['itens'] == [] and corpo['total_ativas'] == 0


def test_gasto_fixo_igual_ao_padrao_cadastrado_antes_nao_duplica(client, admin):
    client.post(URL_FIXOS, headers=admin, json={'descricao': 'aluguel do ponto', 'categoria': 'Aluguel',
                                                'valor': 3000, 'dia_vencimento': 8})
    itens = client.get(URL_FIXOS, headers=admin).json()['itens']
    assert len(itens) == 9                    # o cadastrado vale como o "Aluguel do ponto" (sem repetir)
    assert [i['valor'] for i in itens if i['descricao'].lower() == 'aluguel do ponto'] == [3000]


def test_nao_ha_rota_publica_para_criar_os_gastos_padrao(client, admin):
    assert client.post(f'{URL_FIXOS}/padrao', headers=admin).status_code in (404, 405)


def test_cria_edita_desativa_e_exclui_fixo(client, admin, sem_padroes):
    base = {'descricao': 'Aluguel', 'categoria': 'Aluguel', 'valor': 2500, 'dia_vencimento': 5}
    fixa = client.post('/relatorios/financeiro/despesas-fixas', headers=admin, json=base).json()
    assert fixa['ativa'] is True
    r = client.put(f"/relatorios/financeiro/despesas-fixas/{fixa['id']}", headers=admin,
                   json={**base, 'valor': 2800, 'ativa': False})
    assert r.json()['valor'] == 2800 and r.json()['ativa'] is False
    assert client.get('/relatorios/financeiro/despesas-fixas', headers=admin).json()['total_ativas'] == 0
    assert client.delete(f"/relatorios/financeiro/despesas-fixas/{fixa['id']}", headers=admin).status_code == 204
    assert client.put('/relatorios/financeiro/despesas-fixas/999', headers=admin, json=base).status_code == 404
    assert client.delete('/relatorios/financeiro/despesas-fixas/999', headers=admin).status_code == 404


def test_fixo_invalido_da_422(client, admin):
    base = {'descricao': 'Aluguel', 'categoria': 'Aluguel', 'valor': 2500, 'dia_vencimento': 5}
    for mudanca in ({'dia_vencimento': 0}, {'dia_vencimento': 29}, {'valor': 0}, {'categoria': 'X'}):
        r = client.post('/relatorios/financeiro/despesas-fixas', headers=admin, json={**base, **mudanca})
        assert r.status_code == 422, mudanca


def test_lancar_fixos_do_mes_nao_duplica(client, admin):
    base = {'descricao': 'Aluguel', 'categoria': 'Aluguel', 'valor': 2500, 'dia_vencimento': 5}
    client.post('/relatorios/financeiro/despesas-fixas', headers=admin, json=base)
    client.post('/relatorios/financeiro/despesas-fixas', headers=admin,
                json={**base, 'descricao': 'Parado', 'ativa': False})   # inativo não é lançado
    mes = date.today().strftime('%Y-%m')
    r = client.post(f'/relatorios/financeiro/despesas-fixas/lancar?mes={mes}', headers=admin)
    assert r.status_code == 200 and r.json() == {'mes': mes, 'lancadas': 1, 'ja_lancadas': 0}
    r = client.post(f'/relatorios/financeiro/despesas-fixas/lancar?mes={mes}', headers=admin)
    assert r.json() == {'mes': mes, 'lancadas': 0, 'ja_lancadas': 1}
    fim = date.today() + timedelta(days=31)   # o vencimento (dia 5) pode cair depois de hoje
    gastos = client.get(f'/relatorios/financeiro/despesas?inicio={mes}-01&fim={fim}', headers=admin).json()
    assert [(g['descricao'], g['valor'], g['categoria']) for g in gastos] == [('Aluguel', 2500, 'Aluguel')]
    assert gastos[0]['fixa_id'] is not None


def test_lancar_mes_invalido_ou_futuro_da_400(client, admin):
    for mes in ('2026-13', 'abc', '2026-1'):
        assert client.post(f'/relatorios/financeiro/despesas-fixas/lancar?mes={mes}', headers=admin).status_code == 400
    futuro = (date.today().replace(day=1) + timedelta(days=40)).strftime('%Y-%m')
    r = client.post(f'/relatorios/financeiro/despesas-fixas/lancar?mes={futuro}', headers=admin)
    assert r.status_code == 400
    assert r.json() == {'detail': 'Só é possível lançar o mês atual ou meses anteriores'}


def test_ponto_de_equilibrio(client, db_session, admin, tutor, animal, servico, sem_padroes):
    client.post('/relatorios/financeiro/despesas-fixas', headers=admin,
                json={'descricao': 'Aluguel', 'categoria': 'Aluguel', 'valor': 1000, 'dia_vencimento': 5})
    lancar(db_session, animal, servico, 1)   # ticket médio R$ 50
    c = client.get('/relatorios/financeiro', headers=admin).json()
    assert c['gastos_fixos_mensais'] == 1000 and c['ticket_referencia'] == 50
    assert c['ponto_equilibrio'] == 20       # 1000 / 50
    assert c['atendimentos_mensais_equivalentes'] == 1.0   # 1 atendimento em 30 dias


def test_ponto_de_equilibrio_sem_atendimentos_usa_o_preco_medio_dos_servicos(client, admin, servico, sem_padroes):
    client.post('/relatorios/financeiro/despesas-fixas', headers=admin,
                json={'descricao': 'Aluguel', 'categoria': 'Aluguel', 'valor': 1000, 'dia_vencimento': 5})
    c = client.get('/relatorios/financeiro', headers=admin).json()
    assert c['ticket_referencia'] == 50 and c['ponto_equilibrio'] == 20
