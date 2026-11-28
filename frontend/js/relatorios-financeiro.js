// Financeiro dos Relatórios (SOMENTE administrador). O funcionário abre a mesma tela, mas aqui nada é mostrado
// nem pedido à API (e a API devolve 403 mesmo que alguém tente chamar a rota direto). Usa:
//   GET /relatorios/financeiro/ganhos                 -> ganhos dos últimos 15 dias, 30 dias e 12 meses (+ comparação e a receber futuro)
//   GET /relatorios/financeiro?inicio=&fim=           -> receita, ticket médio, a receber, perdas, série, por serviço, melhores tutores
//   GET /relatorios/financeiro/exportar?inicio=&fim=  -> CSV dos atendimentos concluídos
//   GET /relatorios/financeiro/despesas?inicio=&fim=  -> gastos lançados no período (POST cria, DELETE /despesas/{id} exclui)
//   /relatorios/financeiro/despesas-fixas (+ /lancar?mes=AAAA-MM) -> gastos fixos mensais (a API já os cria com valores de referência no primeiro acesso)
// Precisa de comum.js ($, esc, moeda), auth.js, api.js e estados.js. Carregado antes de relatorios.js, que chama Financeiro.*
const Financeiro = (() => {
  const ehAdmin = () => Auth.perfil() === 'administrador';
  const dataCurta = iso => iso.split('-').reverse().join('/');
  const pct = n => Number(n).toLocaleString('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + '%';
  const inteiro = n => Number(n).toLocaleString('pt-BR', { maximumFractionDigits: 0 });
  let pedido = 0;            // ignora respostas antigas se o período mudar rápido
  let periodoAtual = null;

  // ---------- ganhos recentes (15 dias, 30 dias, 12 meses) ----------
  function variacaoHTML(p) {
    const base = p.dias === 365 ? '12 meses anteriores' : `${p.dias} dias anteriores`;
    if (p.variacao_percentual === null) return `<span class="fin-var neutro">Sem base de comparação (${base} sem ganhos)</span>`;
    const v = p.variacao_percentual;
    if (v === 0) return `<span class="fin-var neutro">= Igual aos ${base}</span>`;
    // Seta + palavra além da cor, para não depender só da cor.
    return `<span class="fin-var ${v > 0 ? 'sobe' : 'desce'}">${v > 0 ? '▲' : '▼'} ${pct(Math.abs(v))} ${v > 0 ? 'a mais' : 'a menos'} que os ${base}</span>`;
  }

  function ganhosHTML(d) {
    const cartoes = d.periodos.map(p => `<article class="fin-card">
        <h3>${esc(p.rotulo)}</h3>
        <strong class="fin-valor">${moeda(p.ganhos)}</strong>
        <span class="fin-sub">${inteiro(p.atendimentos)} atendimento${p.atendimentos === 1 ? '' : 's'} concluído${p.atendimentos === 1 ? '' : 's'}${p.atendimentos ? ` · ticket médio ${moeda(p.ticket_medio)}` : ''}</span>
        ${variacaoHTML(p)}
        <span class="fin-lucro ${p.lucro < 0 ? 'prejuizo' : ''}">Gastos ${moeda(p.despesas)} · ${p.lucro < 0 ? 'Prejuízo' : 'Lucro'} <strong>${moeda(Math.abs(p.lucro))}</strong></span>
        <span class="fin-datas">${dataCurta(p.inicio)} a ${dataCurta(p.fim)}</span>
      </article>`).join('');
    const previsto = `<article class="fin-card previsao">
        <h3>A receber (agendados)</h3>
        <strong class="fin-valor">${moeda(d.a_receber_futuro)}</strong>
        <span class="fin-sub">${inteiro(d.a_receber_futuro_qtd)} atendimento${d.a_receber_futuro_qtd === 1 ? '' : 's'} pendente${d.a_receber_futuro_qtd === 1 ? '' : 's'} ou confirmado${d.a_receber_futuro_qtd === 1 ? '' : 's'} daqui para frente</span>
        <span class="fin-datas">Previsão: só entra como ganho depois de concluído</span>
      </article>`;
    return cartoes + previsto;
  }

  async function carregarGanhos() {
    const caixa = $('fin-ganhos');
    caixa.innerHTML = '<p class="carregando">Carregando ganhos...</p>';
    try {
      caixa.innerHTML = ganhosHTML(await api('/relatorios/financeiro/ganhos'));
    } catch (x) {
      caixa.innerHTML = Estados.erro(x, 'data-fin-ganhos');
      if (x.status === 401) tratarErro(x);
    }
  }

  // ---------- análise do período ----------
  function kpisHTML(d) {
    const cartao = (classe, rotulo, valor, detalhe) => `<div class="fin-kpi ${classe}">
        <span class="fin-kpi-rot">${rotulo}</span><strong>${valor}</strong><small>${detalhe}</small></div>`;
    const prejuizo = d.lucro < 0;
    return cartao('ganho', 'Receita (concluídos)', moeda(d.receita), `${inteiro(d.atendimentos_concluidos)} atendimento${d.atendimentos_concluidos === 1 ? '' : 's'}`)
      + cartao('gasto', 'Gastos', moeda(d.despesas), 'Aluguel, contas, funcionários, produtos...')
      + cartao(prejuizo ? 'perda' : 'lucro', prejuizo ? 'Prejuízo' : 'Lucro', moeda(Math.abs(d.lucro)), d.receita ? `Margem de ${pct(d.margem_lucro)} sobre a receita` : 'Receita menos gastos')
      + cartao('ticket', 'Ticket médio', moeda(d.ticket_medio), 'Valor médio por atendimento concluído')
      + cartao('aberto', 'A receber', moeda(d.a_receber), `${inteiro(d.a_receber_qtd)} pendente${d.a_receber_qtd === 1 ? '' : 's'} ou confirmado${d.a_receber_qtd === 1 ? '' : 's'}`)
      + cartao('perda', 'Perdido em cancelamentos', moeda(d.perdido), `${inteiro(d.cancelados_qtd)} cancelado${d.cancelados_qtd === 1 ? '' : 's'} · taxa de ${pct(d.taxa_cancelamento)}`);
  }

  // Escala "redonda" para o eixo (1, 2, 2,5, 5, 10 x potência de 10), com cerca de 4 intervalos.
  function escala(maior) {
    const bruto = (maior || 1) / 4;
    const base = 10 ** Math.floor(Math.log10(bruto));
    const passo = [1, 2, 2.5, 5, 10].map(m => m * base).find(p => p >= bruto) || base * 10;
    return { passo, topo: passo * Math.ceil((maior || 1) / passo) };
  }

  function serieHTML(d) {
    const pontos = d.serie;
    const maior = Math.max(...pontos.map(p => p.ganhos));
    if (!maior) return '<p class="vazio-grafico">Nenhum atendimento concluído neste período.</p>';
    const L = 640, A = 240, ml = 62, mr = 8, mt = 10, mb = 30;
    const w = L - ml - mr, h = A - mt - mb;
    const { passo, topo } = escala(maior);
    const y = v => mt + h - (v / topo) * h;
    const larg = w / pontos.length;
    const bw = Math.max(2, larg * 0.7);
    let grade = '';
    for (let v = 0; v <= topo + 1e-9; v += passo) {
      grade += `<line x1="${ml}" x2="${L - mr}" y1="${y(v)}" y2="${y(v)}" class="${v === 0 ? 'eixo' : 'linha'}"/>`
        + `<text x="${ml - 8}" y="${y(v) + 4}" text-anchor="end" class="num">R$ ${inteiro(v)}</text>`;
    }
    const barras = pontos.map((p, i) => {
      const x = ml + i * larg + (larg - bw) / 2;
      const alt = p.ganhos ? Math.max(2, (p.ganhos / topo) * h) : 0;
      return `<rect x="${x.toFixed(1)}" y="${(mt + h - alt).toFixed(1)}" width="${bw.toFixed(1)}" height="${alt.toFixed(1)}" rx="${Math.min(4, bw / 2).toFixed(1)}" class="barra"><title>${p.rotulo}: ${moeda(p.ganhos)} (${p.atendimentos} atendimento${p.atendimentos === 1 ? '' : 's'})</title></rect>`;
    }).join('');
    // No máximo ~8 rótulos no eixo X, para não amontoar.
    const salto = Math.ceil(pontos.length / 8);
    const rotulos = pontos.map((p, i) => i % salto === 0
      ? `<text x="${(ml + i * larg + larg / 2).toFixed(1)}" y="${A - 8}" text-anchor="middle" class="num">${p.rotulo}</text>` : '').join('');
    const resumo = `Ganhos por ${d.agrupamento === 'dia' ? 'dia' : 'mês'}: total ${moeda(d.receita)}`;
    return `<svg class="fin-svg" viewBox="0 0 ${L} ${A}" role="img" aria-label="${esc(resumo)}">${grade}${barras}${rotulos}</svg>`;
  }

  function servicosHTML(d) {
    if (!d.por_servico.length) return '<p class="vazio-grafico">Nenhum serviço concluído neste período.</p>';
    return `<ul class="fin-lista">${d.por_servico.map(s => `<li>
        <span class="fin-linha"><span class="fin-nome">${esc(s.nome)}</span><strong>${moeda(s.receita)}</strong></span>
        <span class="fin-trilho" aria-hidden="true"><span style="width:${Math.max(2, s.percentual)}%"></span></span>
        <small>${pct(s.percentual)} da receita · ${inteiro(s.atendimentos)} atendimento${s.atendimentos === 1 ? '' : 's'}</small>
      </li>`).join('')}</ul>`;
  }

  function tutoresHTML(d) {
    if (!d.top_tutores.length) return '<p class="vazio-grafico">Nenhum atendimento concluído neste período.</p>';
    return `<ol class="fin-ranking">${d.top_tutores.map(t => `<li>
        <span class="fin-nome">${esc(t.nome)}</span>
        <small>${inteiro(t.atendimentos)} atendimento${t.atendimentos === 1 ? '' : 's'}</small>
        <strong>${moeda(t.total)}</strong></li>`).join('')}</ol>`;
  }

  // ---------- gastos (v1.9) ----------
  let categorias = [];
  const opcoes = (atual = '') => categorias.map(c => `<option value="${esc(c)}"${c === atual ? ' selected' : ''}>${esc(c)}</option>`).join('');

  async function carregarCategorias() {
    if (categorias.length) return;
    categorias = (await api('/relatorios/financeiro/categorias-despesa')).categorias;
    $('gasto-categoria').innerHTML = opcoes();
    $('fixo-categoria').innerHTML = opcoes();
  }

  function categoriasHTML(d) {
    if (!d.despesas_por_categoria.length) return '<p class="vazio-grafico">Nenhum gasto lançado neste período.</p>';
    return `<ul class="fin-lista gasto">${d.despesas_por_categoria.map(c => `<li>
        <span class="fin-linha"><span class="fin-nome">${esc(c.categoria)}</span><strong>${moeda(c.total)}</strong></span>
        <span class="fin-trilho" aria-hidden="true"><span style="width:${Math.max(2, c.percentual)}%"></span></span>
        <small>${pct(c.percentual)} dos gastos</small></li>`).join('')}</ul>`;
  }

  // Ponto de equilíbrio: quantos atendimentos por mês cobrem os gastos fixos ativos.
  function equilibrioHTML(d) {
    if (!d.gastos_fixos_mensais) {
      return '<p class="vazio-grafico">Cadastre seus <strong>gastos fixos mensais</strong> (mais abaixo) para saber quantos atendimentos por mês cobrem as contas.</p>';
    }
    if (!d.ponto_equilibrio) return `<p class="vazio-grafico">Sem ticket de referência: cadastre serviços ou conclua atendimentos para calcular.</p>`;
    const feito = d.atendimentos_mensais_equivalentes;
    const alcance = Math.min(100, (feito / d.ponto_equilibrio) * 100);
    const acima = feito >= d.ponto_equilibrio;
    return `<p class="fin-eq-numero"><strong>${inteiro(d.ponto_equilibrio)}</strong> atendimentos por mês</p>
      <p class="fin-eq-txt">cobrem os gastos fixos de <strong>${moeda(d.gastos_fixos_mensais)}</strong>/mês (ticket de referência ${moeda(d.ticket_referencia)}).</p>
      <span class="fin-trilho ${acima ? 'ok' : 'alerta'}" role="img" aria-label="${pct(alcance)} do ponto de equilíbrio"><span style="width:${Math.max(2, alcance)}%"></span></span>
      <p class="fin-eq-txt">Neste período: o equivalente a <strong>${String(feito).replace('.', ',')}</strong> atendimentos/mês.
        ${acima ? '<span class="fin-var sobe">✔ Acima do ponto de equilíbrio</span>'
                : `<span class="fin-var desce">▼ Abaixo: faltam cerca de ${inteiro(Math.ceil(d.ponto_equilibrio - feito))} atendimentos/mês</span>`}</p>`;
  }

  function gastosHTML(lista) {
    if (!lista.length) return '<p class="vazio-grafico">Nenhum gasto lançado neste período.</p>';
    const total = lista.reduce((t, g) => t + g.valor, 0);
    return `<ul class="fin-gastos-lista">${lista.map(g => `<li>
        <span class="fin-g-data">${dataCurta(g.data)}</span>
        <span class="fin-g-desc"><span class="fin-nome">${esc(g.descricao)}</span>
          <small>${esc(g.categoria)}${g.fixa_id ? ' · fixo mensal' : ''}</small></span>
        <strong>${moeda(g.valor)}</strong>
        <button type="button" class="btn btn-contorno btn-pequeno" data-gasto-excluir="${g.id}" aria-label="Excluir gasto ${esc(g.descricao)}">Excluir</button>
      </li>`).join('')}</ul><p class="fin-g-total">Total do período: <strong>${moeda(total)}</strong></p>`;
  }

  function fixosHTML(d) {
    if (!d.itens.length) return '<p class="vazio-grafico">Nenhum gasto fixo cadastrado. Use <strong>Novo gasto fixo</strong>, logo abaixo, para cadastrar o primeiro.</p>';
    return `<ul class="fin-fixos-lista">${d.itens.map(f => `<li><form class="fin-fixa${f.ativa ? '' : ' inativa'}" data-fixa-id="${f.id}" novalidate>
        <label class="fin-campo fin-grande"><span>Descrição</span><input name="descricao" type="text" maxlength="150" value="${esc(f.descricao)}" required></label>
        <label class="fin-campo"><span>Categoria</span><select name="categoria">${opcoes(f.categoria)}</select></label>
        <label class="fin-campo"><span>Valor mensal (R$)</span><input name="valor" type="number" min="0.01" step="0.01" inputmode="decimal" value="${f.valor}" required></label>
        <label class="fin-campo fin-estreito"><span>Dia venc.</span><input name="dia_vencimento" type="number" min="1" max="28" value="${f.dia_vencimento}" required></label>
        <label class="fin-ativa"><input name="ativa" type="checkbox"${f.ativa ? ' checked' : ''}> Ativo</label>
        <span class="fin-fixa-acoes">
          <button class="btn btn-contorno btn-pequeno" type="submit">Salvar</button>
          <button class="btn btn-contorno btn-pequeno" type="button" data-fixa-excluir="${f.id}" aria-label="Excluir gasto fixo ${esc(f.descricao)}">Excluir</button>
        </span></form></li>`).join('')}</ul>
      <p class="fin-g-total">Total dos fixos ativos: <strong>${moeda(d.total_ativas)}</strong> por mês</p>`;
  }

  async function carregarGastos() {
    const caixa = $('fin-lista-gastos');
    try {
      caixa.innerHTML = gastosHTML(await api(`/relatorios/financeiro/despesas?inicio=${periodoAtual.inicio}&fim=${periodoAtual.fim}`));
    } catch (x) {
      caixa.innerHTML = Estados.erro(x, 'data-fin-tentar');
      if (x.status === 401) tratarErro(x);
    }
  }

  async function carregarFixos() {
    const caixa = $('fin-lista-fixos');
    try {
      await carregarCategorias();
      caixa.innerHTML = fixosHTML(await api('/relatorios/financeiro/despesas-fixas'));
    } catch (x) {
      caixa.innerHTML = Estados.erro(x, 'data-fin-tentar');
      if (x.status === 401) tratarErro(x);
    }
  }

  // Depois de mudar um gasto: refaz o período (lucro, categorias, equilíbrio) e os cartões de ganhos (lucro).
  async function atualizarTudo() {
    await carregarPeriodo(periodoAtual);
    carregarGanhos();
  }

  function erroCampo(id, texto) {
    const caixa = $(id);
    caixa.textContent = texto || '';
    caixa.hidden = !texto;
    return !!texto;
  }
  const numero = valor => Number(String(valor).replace(',', '.'));

  async function enviar(botao, texto, acao) {
    const rotulo = botao.textContent;
    botao.disabled = true;
    botao.textContent = texto;
    try { return await acao(); } finally { botao.disabled = false; botao.textContent = rotulo; }
  }

  async function adicionarGasto(e) {
    e.preventDefault();
    const dados = { descricao: $('gasto-descricao').value.trim(), categoria: $('gasto-categoria').value,
                    valor: numero($('gasto-valor').value), data: $('gasto-data').value };
    if (erroCampo('erro-gasto', dados.descricao.length < 2 ? 'Informe a descrição do gasto.'
      : !(dados.valor > 0) ? 'Informe um valor maior que zero.' : !dados.data ? 'Informe a data do gasto.' : '')) return;
    try {
      await enviar($('btn-gasto'), 'Salvando...', () => api('/relatorios/financeiro/despesas', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(dados) }));
      $('gasto-descricao').value = '';
      $('gasto-valor').value = '';
      mostrarMensagem('sucesso', 'Gasto adicionado!');
      await atualizarTudo();
    } catch (x) { x.status === 401 ? tratarErro(x) : erroCampo('erro-gasto', x.message); }
  }

  async function excluirGasto(id) {
    if (!(await perguntar({ titulo: 'Excluir este gasto?', texto: 'Ele deixa de entrar no lucro do período.', rotulo: 'Excluir' }))) return;
    try {
      await api(`/relatorios/financeiro/despesas/${id}`, { method: 'DELETE' });
      mostrarMensagem('sucesso', 'Gasto excluído.');
      await atualizarTudo();
    } catch (x) { tratarErro(x); }
  }

  async function adicionarFixo(e) {
    e.preventDefault();
    const dados = { descricao: $('fixo-descricao').value.trim(), categoria: $('fixo-categoria').value,
                    valor: numero($('fixo-valor').value), dia_vencimento: Number($('fixo-dia').value), ativa: true };
    if (erroCampo('erro-fixo', dados.descricao.length < 2 ? 'Informe a descrição do gasto fixo.'
      : !(dados.valor > 0) ? 'Informe um valor maior que zero.'
      : !(dados.dia_vencimento >= 1 && dados.dia_vencimento <= 28) ? 'O dia do vencimento deve ficar entre 1 e 28.' : '')) return;
    try {
      await enviar($('btn-fixo'), 'Salvando...', () => api('/relatorios/financeiro/despesas-fixas', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(dados) }));
      $('fixo-descricao').value = '';
      $('fixo-valor').value = '';
      mostrarMensagem('sucesso', 'Gasto fixo adicionado!');
      await carregarFixos();
      atualizarTudo();   // o ponto de equilíbrio usa os fixos
    } catch (x) { x.status === 401 ? tratarErro(x) : erroCampo('erro-fixo', x.message); }
  }

  async function salvarFixo(form) {
    const f = new FormData(form);
    const dados = { descricao: String(f.get('descricao')).trim(), categoria: f.get('categoria'), valor: numero(f.get('valor')),
                    dia_vencimento: Number(f.get('dia_vencimento')), ativa: form.elements.ativa.checked };
    if (erroCampo('erro-fixo', dados.descricao.length < 2 ? 'Informe a descrição do gasto fixo.'
      : !(dados.valor > 0) ? 'Informe um valor maior que zero.'
      : !(dados.dia_vencimento >= 1 && dados.dia_vencimento <= 28) ? 'O dia do vencimento deve ficar entre 1 e 28.' : '')) return;
    try {
      await enviar(form.querySelector('[type=submit]'), 'Salvando...', () => api(`/relatorios/financeiro/despesas-fixas/${form.dataset.fixaId}`, {
        method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(dados) }));
      mostrarMensagem('sucesso', 'Gasto fixo salvo!');
      await carregarFixos();
      atualizarTudo();
    } catch (x) { x.status === 401 ? tratarErro(x) : erroCampo('erro-fixo', x.message); }
  }

  async function excluirFixo(id) {
    if (!(await perguntar({ titulo: 'Excluir este gasto fixo?', texto: 'Os gastos já lançados em meses anteriores continuam no histórico.', rotulo: 'Excluir' }))) return;
    try {
      await api(`/relatorios/financeiro/despesas-fixas/${id}`, { method: 'DELETE' });
      mostrarMensagem('sucesso', 'Gasto fixo excluído.');
      await carregarFixos();
      atualizarTudo();
    } catch (x) { tratarErro(x); }
  }

  async function lancarMes() {
    const mes = $('fixos-mes').value;
    if (!mes) return erroCampo('erro-fixo', 'Escolha o mês que será lançado.');
    erroCampo('erro-fixo', '');
    try {
      const r = await enviar($('btn-fixos-lancar'), 'Lançando...', () => api(`/relatorios/financeiro/despesas-fixas/lancar?mes=${mes}`, { method: 'POST' }));
      mostrarMensagem('sucesso', r.lancadas ? `${r.lancadas} gasto(s) fixo(s) lançado(s) em ${mes.split('-').reverse().join('/')}.`
        : `Nada novo para lançar em ${mes.split('-').reverse().join('/')}: os fixos ativos já foram lançados.`);
      await atualizarTudo();
    } catch (x) { x.status === 401 ? tratarErro(x) : erroCampo('erro-fixo', x.message); }
  }

  // Chamado por relatorios.js depois que o resumo do período foi gerado (também mostra períodos só com gastos).
  async function carregarPeriodo(periodo) {
    if (!ehAdmin()) return;
    const secao = $('fin-periodo');
    periodoAtual = periodo;
    const meu = ++pedido;
    secao.hidden = false;
    $('fin-conteudo').hidden = true;
    $('fin-estado').innerHTML = '<p class="carregando">Calculando financeiro...</p>';
    try {
      const d = await api(`/relatorios/financeiro?inicio=${periodo.inicio}&fim=${periodo.fim}`);
      if (meu !== pedido) return;
      $('fin-estado').innerHTML = '';
      $('fin-kpis').innerHTML = kpisHTML(d);
      $('t-fin-serie').textContent = `Ganhos por ${d.agrupamento === 'dia' ? 'dia' : 'mês'}`;
      $('fin-serie').innerHTML = serieHTML(d);
      $('fin-servicos').innerHTML = servicosHTML(d);
      $('fin-tutores').innerHTML = tutoresHTML(d);
      $('fin-categorias').innerHTML = categoriasHTML(d);
      $('fin-equilibrio').innerHTML = equilibrioHTML(d);
      $('gasto-data').value = $('gasto-data').value || hojeISO();
      carregarGastos();
      $('fin-conteudo').hidden = false;
    } catch (x) {
      if (meu !== pedido) return;
      $('fin-estado').innerHTML = Estados.erro(x, 'data-fin-tentar');
      if (x.status === 401) tratarErro(x);
    }
  }

  async function exportar() {
    if (!periodoAtual) return;
    const botao = $('btn-exportar-fin');
    const rotulo = botao.textContent;
    botao.disabled = true;
    botao.textContent = 'Gerando arquivo...';
    try {
      const resposta = await fetch(`${API_URL}/relatorios/financeiro/exportar?inicio=${periodoAtual.inicio}&fim=${periodoAtual.fim}`,
        { headers: { Authorization: 'Bearer ' + Auth.token() } });
      if (!resposta.ok) {
        const dados = await resposta.json().catch(() => null);
        const erro = new Error(mensagemErro(dados));
        erro.status = resposta.status;
        throw erro;
      }
      const url = URL.createObjectURL(await resposta.blob());
      const a = document.createElement('a');
      a.href = url;
      a.download = `financeiro-${periodoAtual.inicio}_a_${periodoAtual.fim}.csv`;
      document.body.append(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      mostrarMensagem('sucesso', 'Relatório financeiro exportado com sucesso!');
    } catch (x) {
      tratarErro(x.status ? x : new Error('Não foi possível exportar o financeiro. Confira se a API está rodando.'));
    } finally {
      botao.disabled = false;
      botao.textContent = rotulo;
    }
  }

  function iniciar() {
    if (!ehAdmin()) return;    // funcionário: a seção continua escondida e nenhuma chamada é feita
    $('fin-resumo').hidden = false;
    $('fin-resumo').addEventListener('click', e => { if (e.target.closest('[data-fin-ganhos]')) carregarGanhos(); });
    $('fin-estado').addEventListener('click', e => { if (e.target.closest('[data-fin-tentar]') && periodoAtual) carregarPeriodo(periodoAtual); });
    $('btn-exportar-fin').addEventListener('click', exportar);
    $('form-gasto').addEventListener('submit', adicionarGasto);
    $('form-fixo').addEventListener('submit', adicionarFixo);
    $('btn-fixos-lancar').addEventListener('click', lancarMes);
    $('fixos-mes').value = hojeISO().slice(0, 7);
    $('fin-lista-gastos').addEventListener('click', e => { const b = e.target.closest('[data-gasto-excluir]'); if (b) excluirGasto(b.dataset.gastoExcluir); });
    $('fin-lista-fixos').addEventListener('click', e => { const b = e.target.closest('[data-fixa-excluir]'); if (b) excluirFixo(b.dataset.fixaExcluir); });
    $('fin-lista-fixos').addEventListener('submit', e => { e.preventDefault(); salvarFixo(e.target); });
    carregarFixos();
    carregarGanhos();
  }

  return { iniciar, carregarPeriodo };
})();
