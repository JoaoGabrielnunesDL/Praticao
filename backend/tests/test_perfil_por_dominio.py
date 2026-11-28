import pytest
from app import regras


def _entrar(client, email, senha='123456'):
    r = client.post('/login', data={'username': email, 'password': senha})
    assert r.status_code == 200
    return {'Authorization': 'Bearer ' + r.json()['access_token']}


def _corpo(email, **extra):
    return {'nome': 'Pessoa Nova', 'email': email, 'senha': '123456', **extra}


# ---------- a regra em si (sem banco) ----------
@pytest.mark.parametrize('email, esperado', [
    ('maria@funcionario.praticao.com.br', 'funcionario'),
    ('Maria@FUNCIONARIO.Praticao.com.br', 'funcionario'),  # sem diferenciar maiúsculas
    ('  joao@adm.praticao.com.br ', 'administrador'),
    ('ana@praticao.com.br', None),
    ('ana@teste.com', None),
    ('x@evil.adm.praticao.com.br', None),                  # só o domínio exato vale
    ('x@adm.praticao.com.br.evil.com', None),
    ('adm.praticao.com.br@gmail.com', None),               # o texto antes do @ não conta
])
def test_perfil_pelo_email(email, esperado):
    assert regras.perfil_pelo_email(email) == esperado


# ---------- administrador cadastrando em POST /admin/usuarios ----------
def test_admin_cadastra_email_de_funcionario_e_o_perfil_vem_do_dominio(client, admin):
    # Mesmo que o corpo peça "tutor" ou "administrador", o domínio decide.
    for i, pedido in enumerate(['tutor', 'administrador', 'funcionario']):
        r = client.post('/admin/usuarios', headers=admin,
                        json=_corpo(f'func{i}@funcionario.praticao.com.br', perfil=pedido))
        assert r.status_code == 201 and r.json()['perfil'] == 'funcionario'


def test_admin_cadastra_email_de_administrador_e_o_perfil_vem_do_dominio(client, admin):
    r = client.post('/admin/usuarios', headers=admin, json=_corpo('gerente@adm.praticao.com.br', perfil='tutor'))
    assert r.status_code == 201 and r.json()['perfil'] == 'administrador'
    # E o novo administrador de fato tem permissão de administrador.
    novo = _entrar(client, 'gerente@adm.praticao.com.br')
    assert client.get('/admin/usuarios/busca', headers=novo).status_code == 200


def test_admin_cadastra_outro_dominio_usa_o_perfil_do_corpo(client, admin):
    r = client.post('/admin/usuarios', headers=admin, json=_corpo('a@teste.com', perfil='tutor'))
    assert r.json()['perfil'] == 'tutor'
    r = client.post('/admin/usuarios', headers=admin, json=_corpo('b@teste.com'))
    assert r.json()['perfil'] == 'funcionario'  # padrão da rota


def test_so_administrador_cadastra_pela_rota_admin(client, tutor, funcionario):
    corpo = _corpo('gerente@adm.praticao.com.br')
    assert client.post('/admin/usuarios', headers=tutor, json=corpo).status_code == 403
    assert client.post('/admin/usuarios', headers=funcionario, json=corpo).status_code == 403
    assert client.post('/admin/usuarios', json=corpo).status_code == 401


# ---------- cadastro público (/cadastro) ----------
def test_cadastro_publico_segue_o_dominio_do_email(client):
    r = client.post('/cadastro', json=_corpo('maria@funcionario.praticao.com.br'))
    assert r.status_code == 201 and r.json()['perfil'] == 'funcionario'
    r = client.post('/cadastro', json=_corpo('joao@adm.praticao.com.br'))
    assert r.status_code == 201 and r.json()['perfil'] == 'administrador'
    r = client.post('/cadastro', json=_corpo('ana@teste.com'))
    assert r.json()['perfil'] == 'tutor'  # os demais continuam tutores
    # O perfil vale de verdade: o administrador criado assim entra na tela de usuários.
    assert client.get('/admin/usuarios/busca', headers=_entrar(client, 'joao@adm.praticao.com.br')).status_code == 200
    # E o funcionário vê relatórios, mas não administra usuários.
    func = _entrar(client, 'maria@funcionario.praticao.com.br')
    assert client.get('/relatorios/agendamentos', headers=func).status_code == 200
    assert client.get('/admin/usuarios/busca', headers=func).status_code == 403


@pytest.mark.parametrize('texto', ['a', 'joao.silva', 'joao_silva', 'joao-silva', 'joao+loja', 'joao123', '2026'])
def test_qualquer_texto_antes_do_arroba_vale(client, texto):
    r = client.post('/cadastro', json=_corpo(f'{texto}@adm.praticao.com.br'))
    assert r.status_code == 201 and r.json()['perfil'] == 'administrador'
    r = client.post('/cadastro', json=_corpo(f'{texto}@funcionario.praticao.com.br'))
    assert r.status_code == 201 and r.json()['perfil'] == 'funcionario'


def test_cadastro_publico_ignora_perfil_enviado_no_corpo(client):
    r = client.post('/cadastro', json=_corpo('esperto@teste.com', perfil='administrador'))
    assert r.status_code == 201 and r.json()['perfil'] == 'tutor'


def test_email_parecido_com_o_dominio_continua_tutor(client):
    for email in ('a@praticao.com.br', 'a@x.adm.praticao.com.br', 'a@adm.praticao.com', 'adm.praticao.com.br@gmail.com'):
        r = client.post('/cadastro', json=_corpo(email))
        assert r.status_code == 201 and r.json()['perfil'] == 'tutor'


# ---------- troca de gerente: o novo administrador exclui o antigo ----------
def test_novo_administrador_exclui_o_antigo(client, admin):
    r = client.post('/admin/usuarios', headers=admin, json=_corpo('novo@adm.praticao.com.br'))
    assert r.json()['perfil'] == 'administrador'
    novo = _entrar(client, 'novo@adm.praticao.com.br')

    antigo = client.get('/admin/usuarios/busca?busca=admin@teste.com', headers=novo).json()['itens'][0]
    assert antigo['perfil'] == 'administrador'
    assert client.delete(f"/admin/usuarios/{antigo['id']}", headers=novo).status_code == 204

    # O antigo some e sobra o novo; o novo continua sem poder excluir a si mesmo.
    assert client.post('/login', data={'username': 'admin@teste.com', 'password': '123456'}).status_code == 401
    restantes = client.get('/admin/usuarios/busca?perfil=administrador', headers=novo).json()
    assert restantes['total'] == 1 and restantes['itens'][0]['email'] == 'novo@adm.praticao.com.br'
    meu_id = restantes['itens'][0]['id']
    assert client.delete(f'/admin/usuarios/{meu_id}', headers=novo).status_code == 400


# ---------- tutor -> funcionário (a tela usa PATCH /admin/usuarios/{id}/perfil) ----------
def test_admin_promove_tutor_a_funcionario_e_as_permissoes_mudam(client, admin, tutor):
    tutor_id = client.get('/me', headers=tutor).json()['id']
    assert client.get('/relatorios/agendamentos', headers=tutor).status_code == 403  # tutor não vê relatórios

    r = client.patch(f'/admin/usuarios/{tutor_id}/perfil', headers=admin, json={'perfil': 'funcionario'})
    assert r.status_code == 200 and r.json()['perfil'] == 'funcionario'

    # O mesmo token passa a valer como funcionário (o perfil é lido do banco a cada requisição).
    assert client.get('/relatorios/agendamentos', headers=tutor).status_code == 200
    # Funcionário não vira administrador sozinho.
    assert client.patch(f'/admin/usuarios/{tutor_id}/perfil', headers=tutor, json={'perfil': 'administrador'}).status_code == 403
