# PratiCão 🐾

Sistema de gestão de animais e agendamento de serviços de banho e tosa (monolito, versão final da API, **v2.0**).
Tutores cadastram animais e agendam serviços; funcionários acompanham a agenda e os relatórios; administradores também gerenciam serviços e usuários e acompanham o financeiro (ganhos, gastos e lucro) nos relatórios.

## Tecnologias

| Camada | Tecnologias |
|---|---|
| Front-end | HTML, CSS e JavaScript puro (sem framework), fonte Figtree |
| API (back-end) | Python 3.14, FastAPI, Uvicorn, Pydantic, SQLAlchemy, psycopg2 |
| Banco de dados | PostgreSQL 16 |
| Segurança | login com JWT (python-jose), senhas com hash bcrypt, perfis tutor / funcionário / administrador (o perfil também pode vir do domínio do e-mail, veja abaixo) |
| Testes | pytest + httpx (rodam dentro do Docker, em banco separado) |
| Infraestrutura | Docker e Docker Compose (banco + API), Live Server ou `python -m http.server` para o front |

## Estrutura do repositório

```
praticao/
├── backend/                  # API + banco (roda SOMENTE no Docker)
│   ├── app/                  #   código da API (main, models, schemas, auth, routes/)
│   ├── tests/                #   testes pytest
│   ├── seed.py               #   dados iniciais (usuários e serviços)
│   ├── Dockerfile
│   ├── docker-compose.yml    #   PostgreSQL + API  ← é aqui que se roda o docker
│   ├── requirements.txt
│   ├── .env / .env.example   #   variáveis (SECRET_KEY, banco, RECUPERACAO_DEMO)
│   └── README.md             #   endpoints, regras de negócio, problemas comuns
├── frontend/                 # Telas estáticas  ← é aqui que está o index.html
│   ├── index.html            #   página inicial (+ demais .html na mesma pasta)
│   ├── css/  js/  img/
│   └── js/config.js          #   endereço da API, contatos e expediente
├── docs/
│   └── frontend.md           # documentação detalhada de cada tela
├── .vscode/settings.json     # Live Server já apontando para frontend/ (porta 5500)
├── .editorconfig
├── .gitignore
└── README.md
```

Os arquivos dentro de `backend/` e `frontend/` são exatamente os mesmos das versões separadas: nenhuma rota da API, nenhum link entre telas e nenhum comando de execução mudou. Só a pasta onde cada comando é executado.

## Rodar do zero (primeira vez, em qualquer PC)

**Pré-requisitos:** Git, Docker Desktop (aberto, status "running") e VS Code com a extensão Live Server. Não precisa instalar Python nem PostgreSQL.

```powershell
# 1. Baixar o projeto
git clone https://github.com/JoaoGabrielnunesDL/Praticao.git
cd Praticao\backend

# 2. Criar o .env (ele não vai para o Git; cada pessoa cria o seu)
copy .env.example .env        # Linux/Mac: cp .env.example .env

# 3. Gerar a SECRET_KEY e colar no .env, na linha SECRET_KEY=
python -c "import secrets; print(secrets.token_urlsafe(48))"

# 4. Subir banco + API
docker compose up -d --build
```

Confira com `docker compose logs -f api` (deve mostrar `Application startup complete`) e abra http://localhost:8000/docs.
Depois, no VS Code, abra a pasta `Praticao` (a raiz) e clique em **Go Live**: o site abre em http://localhost:5500.

> Se aparecer `container name "/praticao-db" is already in use`, há um container de uma versão antiga: `docker rm -f praticao-db praticao-api` e suba de novo.

## Como rodar (detalhado)

Você precisa só do **Docker Desktop** (ou Docker Engine + Compose). Não precisa instalar Python nem PostgreSQL.

### 1. Back-end (banco + API) — pasta `backend/`

```bash
cd backend
docker compose up -d --build
```

- API: http://localhost:8000 (a raiz redireciona para o Swagger em http://localhost:8000/docs)
- Logs: `docker compose logs -f api`
- Se o `.env` não existir: `cp .env.example .env` e preencha `SECRET_KEY` (veja o comentário dentro do arquivo).

### 2. Front-end — pasta `frontend/`

O front precisa ser servido na **porta 5500** (é a única origem liberada no CORS da API).

**Opção A – VS Code (Live Server):** abra a pasta raiz `praticao/` no VS Code e clique em **Go Live**. O `.vscode/settings.json` já serve `frontend/` em http://localhost:5500. (Ou clique com o direito em `frontend/index.html` › *Open with Live Server*.)

**Opção B – sem VS Code:**

```bash
cd frontend
python -m http.server 5500
```

Acesse **http://localhost:5500** (abre o `index.html`).

## Resumo: onde está cada coisa

| O que | Onde | Comando / endereço |
|---|---|---|
| Docker (banco + API) | `backend/docker-compose.yml` | `cd backend && docker compose up -d --build` |
| `index.html` (início do site) | `frontend/index.html` | http://localhost:5500 |
| Swagger da API | — | http://localhost:8000/docs |
| Testes | `backend/` | `docker compose run --rm api python -m pytest -q` |
| Banco do zero (apaga dados) | `backend/` | `docker compose down -v && docker compose up -d --build` |
| Endereço da API usado pelo front | `frontend/js/config.js` | `API_URL = 'http://localhost:8000'` |

## Como iniciar a API (resumo)

```powershell
cd backend
copy .env.example .env        # só se o .env não existir; depois preencha SECRET_KEY
docker compose up -d --build  # sobe PostgreSQL + API (cria tabelas e dados iniciais sozinho)
```

Pronto: Swagger em http://localhost:8000/docs. Para abrir o site: Live Server na raiz (Go Live) ou `cd frontend && python -m http.server 5500`, e acesse http://localhost:5500.
Para parar: `docker compose down` (mantém os dados) · para zerar o banco: `docker compose down -v`.

## Funções da API (resumo)

Swagger interativo em http://localhost:8000/docs. A tabela completa, com filtros, corpos e códigos de erro, está em [`backend/README.md`](backend/README.md#endpoints).

| Área | Rotas | Quem acessa |
|---|---|---|
| Conta | `POST /cadastro`, `POST /login`, `POST /recuperar-senha`, `POST /redefinir-senha` | público |
| | `GET/PUT /me`, `POST /me/alterar-senha`, `POST /logout` | usuário logado |
| Animais | `GET/POST /animais`, `GET/PUT/DELETE /animais/{id}` | tutor (só os próprios) |
| Serviços | `GET /servicos` (ativos; `?todos=true` para funcionário/administrador) | público |
| | `POST /servicos`, `PUT /servicos/{id}`, `PATCH .../ativar`, `PATCH .../desativar`, `DELETE /servicos/{id}` | administrador |
| Agendamentos | `POST/GET /agendamentos` (filtros `data` ou `inicio`/`fim`), `GET /agendamentos/horarios`, `POST /agendamentos/{id}/cancelar` | tutor (os seus) ou funcionário (todos) |
| | `PATCH /agendamentos/{id}/status` | funcionário ou administrador |
| Administração | `POST/GET /admin/usuarios`, `GET /admin/usuarios/busca`, `GET /admin/usuarios/{id}` e `/detalhes`, `PATCH .../perfil`, `.../ativar`, `.../desativar`, `DELETE /admin/usuarios/{id}` | administrador |
| Relatórios | `GET /relatorios/agendamentos`, `/agendamentos/itens`, `/agendamentos/exportar` (CSV) | funcionário ou administrador |
| Financeiro | `GET /relatorios/financeiro`, `/ganhos`, `/exportar` (CSV), `/categorias-despesa` | administrador |
| Gastos | `GET/POST /relatorios/financeiro/despesas`, `DELETE .../despesas/{id}`; `GET/POST .../despesas-fixas`, `PUT/DELETE .../despesas-fixas/{id}`, `POST .../despesas-fixas/lancar` | administrador |
| Geral | `GET /ola` | público |

## Contas de teste (criadas pelo `seed.py`, senha `123456`)

| Perfil | E-mail | Entra em |
|---|---|---|
| Administrador | admin@praticao.com | `painel-admin.html` |
| Funcionário | funcionario@praticao.com | `painel-funcionario.html` |
| Tutor | tutor@teste.com | `painel.html` |

### Perfil pelo e-mail (funcionário e administrador)

O perfil de uma conta nova vem do **domínio do e-mail** (o que vem depois do `@`). Qualquer texto antes do `@` vale (`maria`, `joao.silva`, `loja2026`...):

| E-mail termina em | Perfil criado |
|---|---|
| `@funcionario.praticao.com.br` | funcionário |
| `@adm.praticao.com.br` | administrador |
| qualquer outro | tutor no cadastro público; no `POST /admin/usuarios`, o perfil enviado (padrão: funcionário) |

- Vale no cadastro público (`/cadastro`) e no cadastro feito pelo administrador (`POST /admin/usuarios`, onde o domínio vale mais que o perfil enviado). O `perfil` enviado no `/cadastro` é ignorado.
- ⚠️ Não existe confirmação de e-mail: qualquer pessoa que se cadastrar com um e-mail `@adm.praticao.com.br` vira administrador. Serve para a demonstração; em uso real, é preciso confirmar o e-mail antes de aceitar esses domínios.
- **Tutor → funcionário:** o administrador abre **Gerenciar usuários › Ver detalhes › Alterar perfil** (usa `PATCH /admin/usuarios/{id}/perfil`).
- **Troca de gerente:** o novo administrador (e-mail `@adm.praticao.com.br`) entra e exclui o administrador antigo em **Gerenciar usuários › Excluir**. Ninguém exclui a si mesmo, então sempre sobra um administrador. Se o antigo tiver animais cadastrados, a exclusão dá 409: use **Desativar**.

## Passo a passo: testar os perfis (v1.5 em diante)

1. Suba o projeto (`cd backend && docker compose up -d --build`) e abra o site em http://localhost:5500.
2. **Funcionário pelo e-mail:** em *Criar sua conta*, cadastre-se com qualquer texto antes de `@funcionario.praticao.com.br` (ex.: `maria@funcionario.praticao.com.br`). Você entra em `painel-funcionario.html`.
3. **Administrador pelo e-mail:** cadastre-se com qualquer texto antes de `@adm.praticao.com.br` (ex.: `joao@adm.praticao.com.br`). Você entra em `painel-admin.html`.
4. **Tutor → funcionário:** como administrador, abra **Gerenciar usuários**, procure o tutor, clique em **Ver detalhes**, escolha o perfil em **Alterar perfil** e confirme em **Salvar perfil**.
5. **Troca de gerente:** entre com o novo administrador, procure o administrador antigo (ex.: `admin@praticao.com`) em **Gerenciar usuários** e clique em **Excluir**. Sua conta continua como administrador. Se o antigo tiver animais, use **Desativar**.
6. **Testes automáticos:** `cd backend && docker compose run --rm api python -m pytest -q` (os testes do domínio estão em `tests/test_perfil_por_dominio.py`).

Para uma conta de funcionário ou administrador com outro e-mail, o administrador usa `POST /admin/usuarios` no Swagger (http://localhost:8000/docs).

## Passo a passo: ver o financeiro (v1.8, só administrador)

1. Entre como administrador (`admin@praticao.com`, senha `123456`) e abra **Relatórios**: no topo aparecem os **Ganhos recentes** (15 dias, 30 dias e 12 meses) e, depois de gerar o relatório, o **Financeiro do período**. O funcionário abre a mesma tela, mas **não vê** o financeiro (e a API devolve 403 nas rotas `/relatorios/financeiro/*`).
2. O `seed.py` não cria atendimentos passados, então num banco novo os valores começam em R$ 0,00. Para ver números: como tutor, faça agendamentos; como funcionário ou administrador, na **Agenda**, mude o status para **Confirmado** e depois **Concluído**. Só atendimento **concluído** conta como ganho; pendentes e confirmados aparecem em **A receber**; cancelados em **Perdido**.
3. O valor de cada atendimento é o preço atual do serviço (o agendamento não guarda o preço da época).
4. **Gastos (v1.9, simplificado na v2.0):** a parte *Gastos fixos mensais* já abre com os gastos de um pet shop pequeno prontos (aluguel, água, energia, internet, funcionários, produtos, manutenção, marketing e contador): a API cria esses valores **sozinha, uma única vez**, no primeiro acesso do administrador, e não existe botão para isso. Os valores são só uma **referência** e podem ser editados (altere e clique em **Salvar**); para incluir outro, use **Novo gasto fixo › Adicionar fixo**. Escolha o mês e clique em **Lançar fixos do mês**: eles entram em *Gastos do período* (clicar de novo não duplica; só vale para o mês atual ou anteriores). Gastos avulsos entram em **Gastos do período › Adicionar gasto**. O lucro (receita − gastos), os gastos por categoria e o ponto de equilíbrio se atualizam na hora.
5. Testes automáticos do financeiro: `cd backend && docker compose run --rm api python -m pytest tests/test_relatorios_financeiro.py -q`.

## Histórico de versões

| Versão | O que mudou |
|---|---|
| 2.0 | **Gastos mais simples (só administrador):** a função visível de "valores padrão" saiu da tela. Os gastos fixos de referência para pet shop (aluguel, água, energia, internet, funcionários, produtos, manutenção, marketing e contador) agora são criados **por debaixo dos panos, uma única vez**, no primeiro acesso do administrador aos gastos (valores editáveis; o que for apagado depois não volta). Na tela ficam as ações **Adicionar gasto** e **Novo gasto fixo** (mais *Lançar fixos do mês*, *Salvar* e *Excluir* de cada item). Removida a rota `POST /relatorios/financeiro/despesas-fixas/padrao`. Nova tabela `configuracoes` (marcas internas, criada sozinha). Testes e documentação atualizados |
| 1.9 | **Gastos no financeiro (só administrador):** lançamento de gastos por categoria (aluguel, água, energia, internet, funcionários, produtos, manutenção, marketing, impostos, outros), **gastos fixos mensais com valores padrão** para pet shop (editáveis) e **lançar o mês** sem duplicar, lucro e margem, gastos por categoria, ponto de equilíbrio e lucro nos cartões de ganhos. Novas tabelas `despesas` e `despesas_fixas` (criadas sozinhas) e rotas `/relatorios/financeiro/despesas*`. Novo documento de ideias: [`docs/financeiro-ideias.md`](docs/financeiro-ideias.md) |
| 1.8 | **Relatórios financeiros (só administrador):** ganhos dos últimos 15 dias, 30 dias e 12 meses com comparação ao período anterior, a receber (agendados), receita, ticket médio, perdas por cancelamento, gráfico de ganhos, receita por serviço, melhores tutores e exportação CSV. Novas rotas `/relatorios/financeiro/*` (funcionário recebe 403); seção financeira na tela Relatórios aparece só para o administrador |
| 1.7 | README com o passo a passo dos perfis e este histórico; regra de manter o README atualizado a cada mudança |
| 1.6 | O perfil pelo domínio do e-mail vale sempre no cadastro público (sem variável de ambiente) |
| 1.5 | Perfil pelo domínio do e-mail (`@funcionario.praticao.com.br`, `@adm.praticao.com.br`); tela **Alterar perfil** em Gerenciar usuários; troca de gerente |
| 1.4 | Versão recebida como base |

## Documentação

- API, regras de negócio e problemas comuns: [`backend/README.md`](backend/README.md)
- Telas do front-end: [`docs/frontend.md`](docs/frontend.md)
- Financeiro: o que já tem, valores de referência dos gastos fixos e ideias para evoluir: [`docs/financeiro-ideias.md`](docs/financeiro-ideias.md)
- Critérios de aceitação x o que a API faz (e qual teste cobre): [`docs/criterios-de-aceitacao.md`](docs/criterios-de-aceitacao.md)
- Convenções do back-end: [`backend/CLAUDE.md`](backend/CLAUDE.md)

> O `.env` incluído é só de desenvolvimento. Em uso real, troque senhas e `SECRET_KEY`, defina `RECUPERACAO_DEMO=0` e **não** versione o `.env`.