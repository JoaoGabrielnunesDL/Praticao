import csv
import io
from datetime import date, datetime, time, timedelta
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.database import get_db
from app import models, schemas, auth, financeiro
from app.routes.relatorios import _consulta_do_periodo, _com_relacionamentos

# Financeiro: SOMENTE administrador (o funcionário recebe 403, mesmo sabendo a URL).
router = APIRouter(prefix='/relatorios/financeiro', tags=['Relatórios financeiros'])

PERIODO_PADRAO_DIAS = 30


def _somar_concluidos(db: Session, inicio: date, fim: date):
    """(total em R$, quantidade) dos atendimentos CONCLUIDO com data entre inicio e fim (inclusive)."""
    total, qtd = (
        db.query(func.coalesce(func.sum(models.Servico.preco), 0), func.count(models.Agendamento.id))
        .join(models.Servico, models.Servico.id == models.Agendamento.servico_id)
        .filter(
            models.Agendamento.status == 'CONCLUIDO',
            models.Agendamento.data_hora >= datetime.combine(inicio, time.min),
            models.Agendamento.data_hora < datetime.combine(fim, time.min) + timedelta(days=1),
        )
        .one()
    )
    return financeiro.dinheiro(total), int(qtd)


def _somar_despesas(db: Session, inicio: date, fim: date) -> float:
    total = db.query(func.coalesce(func.sum(models.Despesa.valor), 0)).filter(
        models.Despesa.data >= inicio, models.Despesa.data <= fim).scalar()
    return financeiro.dinheiro(total)


def _garantir_fixos_padrao(db: Session = Depends(get_db), _=Depends(auth.exigir_admin)):
    """Por debaixo dos panos: no primeiro acesso do administrador aos gastos, cria os gastos fixos de referência
    (aluguel, água, energia, funcionários...). Roda UMA única vez: a marca fica em `configuracoes`, então, se o
    administrador apagar algum gasto depois, ele não volta. Os valores são só uma referência (editáveis na tela)."""
    if db.get(models.Configuracao, financeiro.CHAVE_FIXOS_PADRAO):
        return
    funcionarios = db.query(func.count(models.Usuario.id)).filter(
        models.Usuario.perfil == 'funcionario', models.Usuario.ativo.is_(True)).scalar()
    fixas = db.query(models.DespesaFixa).all()
    categorias = {f.categoria for f in fixas}
    descricoes = {f.descricao.lower() for f in fixas}
    for item in financeiro.fixos_padrao(int(funcionarios)):
        # Se o administrador já cadastrou algo igual (mesma descrição) ou a folha de funcionários, não duplica.
        if item['descricao'].lower() in descricoes or (item['categoria'] == 'Funcionários' and 'Funcionários' in categorias):
            continue
        db.add(models.DespesaFixa(**item))
    db.add(models.Configuracao(chave=financeiro.CHAVE_FIXOS_PADRAO, valor='1'))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()   # outra requisição aplicou os padrões ao mesmo tempo (o resultado é o mesmo)


@router.get('/ganhos')
def ganhos_recentes(db: Session = Depends(get_db), _=Depends(auth.exigir_admin)):
    """Ganhos dos últimos 15 dias, 30 dias e 12 meses, cada um comparado com o período anterior de mesmo tamanho."""
    hoje = date.today()
    periodos = []
    for chave, rotulo, dias, inicio, fim, ini_ant, fim_ant in financeiro.janelas_de_ganhos(hoje):
        ganhos, atendimentos = _somar_concluidos(db, inicio, fim)
        anterior, _ = _somar_concluidos(db, ini_ant, fim_ant)
        despesas = _somar_despesas(db, inicio, fim)
        periodos.append({
            'chave': chave,
            'rotulo': rotulo,
            'dias': dias,
            'inicio': inicio,
            'fim': fim,
            'ganhos': ganhos,
            'atendimentos': atendimentos,
            'ticket_medio': financeiro.dinheiro(ganhos / atendimentos) if atendimentos else 0.0,
            'ganhos_anterior': anterior,
            'variacao_percentual': financeiro.variacao_percentual(ganhos, anterior),
            'despesas': despesas,
            'lucro': financeiro.dinheiro(ganhos - despesas),
        })

    # Previsão: o que ainda deve entrar (agendados e confirmados de agora em diante).
    a_receber, qtd = (
        db.query(func.coalesce(func.sum(models.Servico.preco), 0), func.count(models.Agendamento.id))
        .join(models.Servico, models.Servico.id == models.Agendamento.servico_id)
        .filter(
            models.Agendamento.status.in_(['AGENDADO', 'CONFIRMADO']),
            models.Agendamento.data_hora >= datetime.now(),
        )
        .one()
    )
    return {
        'periodos': periodos,
        'a_receber_futuro': financeiro.dinheiro(a_receber),
        'a_receber_futuro_qtd': int(qtd),
    }


def _gastos_fixos_mensais(db: Session) -> float:
    total = db.query(func.coalesce(func.sum(models.DespesaFixa.valor), 0)).filter(models.DespesaFixa.ativa.is_(True)).scalar()
    return financeiro.dinheiro(total)


def _equilibrio(db: Session, ticket_medio: float, concluidos: int, inicio: date, fim: date):
    """Ponto de equilíbrio: atendimentos por mês que cobrem os gastos fixos ativos (ticket do período; se não houver,
    o preço médio dos serviços ativos)."""
    fixos = _gastos_fixos_mensais(db)
    ticket = ticket_medio or financeiro.dinheiro(
        db.query(func.coalesce(func.avg(models.Servico.preco), 0)).filter(models.Servico.ativo.is_(True)).scalar())
    dias = (fim - inicio).days + 1
    return {
        'gastos_fixos_mensais': fixos,
        'ticket_referencia': ticket,
        'ponto_equilibrio': financeiro.ponto_de_equilibrio(fixos, ticket),
        # Quanto o período equivale a um mês de 30 dias, para comparar com o ponto de equilíbrio.
        'atendimentos_mensais_equivalentes': round(concluidos * 30 / dias, 1),
    }


def _periodo_padrao(inicio: date | None, fim: date | None):
    fim = fim or date.today()
    inicio = inicio or fim - timedelta(days=PERIODO_PADRAO_DIAS - 1)
    return inicio, fim


@router.get('', dependencies=[Depends(_garantir_fixos_padrao)])
def financeiro_do_periodo(
    inicio: date | None = None,
    fim: date | None = None,
    db: Session = Depends(get_db),
    _=Depends(auth.exigir_admin),
):
    """Resumo financeiro do período (padrão: últimos 30 dias): receita, a receber, perdas, ticket médio,
    gráfico de ganhos, receita por serviço e melhores tutores."""
    inicio, fim = _periodo_padrao(inicio, fim)
    agendamentos = _com_relacionamentos(_consulta_do_periodo(db, inicio, fim)).all()

    resultado = financeiro.resumir_periodo(agendamentos)
    concluidos = [(ag.data_hora.date(), ag.servico.preco) for ag in agendamentos if ag.status == 'CONCLUIDO']
    agrupamento, serie = financeiro.montar_serie(concluidos, inicio, fim)
    despesas = db.query(models.Despesa).filter(models.Despesa.data >= inicio, models.Despesa.data <= fim).all()
    total_despesas, por_categoria = financeiro.resumir_despesas(despesas)
    resultado.update({
        'inicio': inicio, 'fim': fim, 'agrupamento': agrupamento, 'serie': serie,
        'despesas': total_despesas,
        'despesas_por_categoria': por_categoria,
        'lucro': financeiro.dinheiro(resultado['receita'] - total_despesas),
        'margem_lucro': financeiro.percentual(resultado['receita'] - total_despesas, resultado['receita']),
    })
    resultado.update(_equilibrio(db, resultado['ticket_medio'], resultado['atendimentos_concluidos'], inicio, fim))
    if not agendamentos and not despesas:
        resultado['mensagem'] = 'Nenhum agendamento encontrado para o período'
    return resultado


@router.get('/exportar')
def exportar_financeiro_csv(
    inicio: date | None = None,
    fim: date | None = None,
    db: Session = Depends(get_db),
    _=Depends(auth.exigir_admin),
):
    """CSV (abre no Excel) com os atendimentos concluídos do período e o total ganho."""
    inicio, fim = _periodo_padrao(inicio, fim)
    agendamentos = _com_relacionamentos(_consulta_do_periodo(db, inicio, fim, 'CONCLUIDO')).all()
    saida = io.StringIO()
    escritor = csv.writer(saida, delimiter=';')
    escritor.writerow(['Data', 'Horário', 'Serviço', 'Pet', 'Tutor', 'Valor (R$)'])
    total = 0.0
    for ag in agendamentos:
        total += ag.servico.preco
        escritor.writerow([
            ag.data_hora.strftime('%d/%m/%Y'),
            ag.data_hora.strftime('%H:%M'),
            ag.servico.nome,
            ag.animal.nome,
            ag.animal.tutor.nome,
            f'{ag.servico.preco:.2f}'.replace('.', ','),
        ])
    escritor.writerow(['TOTAL', '', '', '', f'{len(agendamentos)} atendimentos', f'{total:.2f}'.replace('.', ',')])
    return Response(
        content=saida.getvalue().encode('utf-8-sig'),
        media_type='text/csv; charset=utf-8',
        headers={'Content-Disposition': 'attachment; filename="relatorio-financeiro.csv"'},
    )


# ---------- despesas (gastos) ----------

@router.get('/categorias-despesa')
def categorias_de_despesa(_=Depends(auth.exigir_admin)):
    return {'categorias': schemas.CATEGORIAS_DESPESA}


@router.post('/despesas', response_model=schemas.DespesaSaida, status_code=201)
def criar_despesa(dados: schemas.DespesaCriar, db: Session = Depends(get_db), _=Depends(auth.exigir_admin)):
    despesa = models.Despesa(**dados.model_dump())
    db.add(despesa)
    db.commit()
    db.refresh(despesa)
    return despesa


@router.get('/despesas', response_model=list[schemas.DespesaSaida])
def listar_despesas(
    inicio: date | None = None,
    fim: date | None = None,
    db: Session = Depends(get_db),
    _=Depends(auth.exigir_admin),
):
    """Gastos do período (padrão: últimos 30 dias), do mais recente para o mais antigo."""
    inicio, fim = _periodo_padrao(inicio, fim)
    if inicio > fim:
        raise HTTPException(status_code=400, detail='A data inicial não pode ser maior que a final')
    if (fim - inicio).days > 366:
        raise HTTPException(status_code=400, detail='O período máximo é de 12 meses')
    return (db.query(models.Despesa)
            .filter(models.Despesa.data >= inicio, models.Despesa.data <= fim)
            .order_by(models.Despesa.data.desc(), models.Despesa.id.desc()).all())


@router.delete('/despesas/{despesa_id}', status_code=204)
def excluir_despesa(despesa_id: int, db: Session = Depends(get_db), _=Depends(auth.exigir_admin)):
    despesa = db.get(models.Despesa, despesa_id)
    if not despesa:
        raise HTTPException(status_code=404, detail='Despesa não encontrada')
    db.delete(despesa)
    db.commit()


# ---------- gastos fixos mensais ----------

@router.get('/despesas-fixas', dependencies=[Depends(_garantir_fixos_padrao)])
def listar_fixas(db: Session = Depends(get_db), _=Depends(auth.exigir_admin)):
    """Gastos fixos mensais. Na primeira vez já vêm os gastos de referência (criados sozinhos, sem botão)."""
    fixas = db.query(models.DespesaFixa).order_by(models.DespesaFixa.dia_vencimento, models.DespesaFixa.id).all()
    return {
        'itens': [schemas.DespesaFixaSaida.model_validate(f) for f in fixas],
        'total_ativas': _gastos_fixos_mensais(db),
    }


@router.post('/despesas-fixas', response_model=schemas.DespesaFixaSaida, status_code=201)
def criar_fixa(dados: schemas.DespesaFixaCriar, db: Session = Depends(get_db), _=Depends(auth.exigir_admin)):
    fixa = models.DespesaFixa(**dados.model_dump())
    db.add(fixa)
    db.commit()
    db.refresh(fixa)
    return fixa


@router.put('/despesas-fixas/{fixa_id}', response_model=schemas.DespesaFixaSaida)
def editar_fixa(fixa_id: int, dados: schemas.DespesaFixaCriar, db: Session = Depends(get_db), _=Depends(auth.exigir_admin)):
    fixa = db.get(models.DespesaFixa, fixa_id)
    if not fixa:
        raise HTTPException(status_code=404, detail='Gasto fixo não encontrado')
    for campo, valor in dados.model_dump().items():
        setattr(fixa, campo, valor)
    db.commit()
    db.refresh(fixa)
    return fixa


@router.delete('/despesas-fixas/{fixa_id}', status_code=204)
def excluir_fixa(fixa_id: int, db: Session = Depends(get_db), _=Depends(auth.exigir_admin)):
    fixa = db.get(models.DespesaFixa, fixa_id)
    if not fixa:
        raise HTTPException(status_code=404, detail='Gasto fixo não encontrado')
    db.delete(fixa)   # os lançamentos já feitos continuam no histórico de gastos
    db.commit()


@router.post('/despesas-fixas/lancar')
def lancar_fixas_do_mes(mes: str, db: Session = Depends(get_db), _=Depends(auth.exigir_admin)):
    """Lança em Gastos os fixos ATIVOS do mês (`mes=AAAA-MM`), na data do vencimento de cada um.
    Pode ser chamado de novo: o que já foi lançado naquele mês não é duplicado. Só mês atual ou anterior."""
    try:
        primeiro, ultimo = financeiro.intervalo_do_mes(mes)
    except ValueError:
        raise HTTPException(status_code=400, detail='Mês inválido. Use AAAA-MM, por exemplo 2026-11')
    if primeiro > date.today().replace(day=1):
        raise HTTPException(status_code=400, detail='Só é possível lançar o mês atual ou meses anteriores')
    ja = {
        fixa_id for (fixa_id,) in db.query(models.Despesa.fixa_id).filter(
            models.Despesa.fixa_id.isnot(None), models.Despesa.data >= primeiro, models.Despesa.data <= ultimo)
    }
    lancadas = 0
    for fixa in db.query(models.DespesaFixa).filter(models.DespesaFixa.ativa.is_(True)).all():
        if fixa.id in ja:
            continue
        db.add(models.Despesa(descricao=fixa.descricao, categoria=fixa.categoria, valor=fixa.valor,
                              data=financeiro.data_do_vencimento(primeiro, fixa.dia_vencimento), fixa_id=fixa.id))
        lancadas += 1
    db.commit()
    return {'mes': mes, 'lancadas': lancadas, 'ja_lancadas': len(ja)}
