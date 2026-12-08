const API_URL = '/api/incidentes';
const MODELOS_URL = '/api/modelos-incidente';
const HEALTH_URL = '/api/health';
const APP_VERSION = 'v1.1.0';
const STATUS_OPCOES = ['Aberto', 'Em Análise', 'Resolvido'];
const INTERVALO_SAUDE_MS = 15000;
const SVG_NS = 'http://www.w3.org/2000/svg';

const estado = {
    incidentes: [],
    carregado: false,
    falhaCarga: false,
    filtro: 'todos',
    busca: '',
    selecionado: null,
    modelos: [],
    modelo: null, // id do modelo escolhido; null = em branco
    saude: null,  // { api: 'ok'|'erro', db: 'ok'|'erro'|null, quando: Date }
    atualizandoStatus: false
};

const views = {
    incidentes: document.getElementById('view-incidentes'),
    novo: document.getElementById('view-novo'),
    saude: document.getElementById('view-saude')
};
const feedbackBanner = document.getElementById('feedback-banner');
const form = document.getElementById('incident-form');
const btnSalvar = document.getElementById('btn-salvar');
let feedbackTimeout = null;

/* ---------------- utilitários de DOM (sempre textContent, nunca innerHTML com dados) ---------------- */

function el(tag, props = {}, ...filhos) {
    const e = document.createElement(tag);
    for (const [chave, valor] of Object.entries(props)) {
        if (valor === null || valor === undefined || valor === false) continue;
        if (chave === 'class') e.className = valor;
        else if (chave === 'text') e.textContent = valor;
        else if (chave.startsWith('on')) e.addEventListener(chave.slice(2), valor);
        else e.setAttribute(chave, valor === true ? '' : valor);
    }
    filhos.flat().forEach((f) => {
        if (f === null || f === undefined || f === false) return;
        e.append(f);
    });
    return e;
}

function svg(largura, caminhos, atributos = {}) {
    const s = document.createElementNS(SVG_NS, 'svg');
    s.setAttribute('width', largura);
    s.setAttribute('height', largura);
    s.setAttribute('viewBox', atributos.viewBox || '0 0 14 14');
    s.setAttribute('aria-hidden', 'true');
    caminhos.forEach(([tag, attrs]) => {
        const n = document.createElementNS(SVG_NS, tag);
        Object.entries(attrs).forEach(([k, v]) => n.setAttribute(k, v));
        s.appendChild(n);
    });
    return s;
}

function iconeStatus(status, tamanho = 14) {
    if (status === 'Aberto') {
        return svg(tamanho, [['circle', { cx: 7, cy: 7, r: 5, fill: '#FF7B6B' }]]);
    }
    if (status === 'Em Análise') {
        return svg(tamanho, [
            ['circle', { cx: 7, cy: 7, r: 5.2, fill: 'none', stroke: '#F4B544', 'stroke-width': 1.6 }],
            ['path', { d: 'M7 1.8a5.2 5.2 0 0 1 0 10.4Z', fill: '#F4B544' }]
        ]);
    }
    if (status === 'Resolvido') {
        return svg(tamanho, [
            ['circle', { cx: 7, cy: 7, r: 6, fill: '#4FD6A5' }],
            ['path', { d: 'm4.3 7.2 1.9 1.9 3.6-3.9', fill: 'none', stroke: '#0A0E14', 'stroke-width': 1.6, 'stroke-linecap': 'round', 'stroke-linejoin': 'round' }]
        ]);
    }
    return svg(16, [
        ['path', { d: 'M6 4.5h9M6 9h9M6 13.5h9', fill: 'none', stroke: 'currentColor', 'stroke-width': 1.6, 'stroke-linecap': 'round' }]
    ], { viewBox: '0 0 18 18' });
}

function classeStatus(status) {
    if (status === 'Aberto') return 'aberto';
    if (status === 'Em Análise') return 'analise';
    return 'resolvido';
}

function criarSelo(status) {
    return el('span', { class: `selo ${classeStatus(status)}` }, iconeStatus(status), status);
}

function icone(tipo) {
    const base = { fill: 'none', stroke: 'currentColor', 'stroke-width': 1.6, 'stroke-linecap': 'round', 'stroke-linejoin': 'round' };
    const mapa = {
        phishing: [['path', { ...base, d: 'M2.5 5.5h13v8h-13zM2.5 6l6.5 4.5L15.5 6' }]],
        ransomware: [['rect', { ...base, x: 4, y: 8, width: 10, height: 7, rx: 1.5 }], ['path', { ...base, d: 'M6.5 8V6a2.5 2.5 0 0 1 5 0v2' }]],
        malware: [['path', { ...base, d: 'M9 2.5 15 6v5c0 2.5-2.7 4-6 5-3.3-1-6-2.5-6-5V6z' }], ['path', { ...base, d: 'M9 7v3M9 12.2v.1' }]],
        ddos: [['path', { ...base, d: 'M2.5 11.5l3-4 3 2.5 3-5 3.5 6.5' }]],
        vazamento: [['path', { ...base, d: 'M9 2.5s4.5 4.5 4.5 8A4.5 4.5 0 0 1 4.5 10.5c0-3.5 4.5-8 4.5-8z' }]],
        acesso: [['circle', { ...base, cx: 9, cy: 6.5, r: 3 }], ['path', { ...base, d: 'M3.5 15c.7-2.7 2.8-4 5.5-4s4.8 1.3 5.5 4' }]]
    };
    return svg(18, mapa[tipo] || mapa.malware, { viewBox: '0 0 18 18' });
}

function tipoIconeModelo(id) {
    if (id.startsWith('vazamento')) return 'vazamento';
    if (id.startsWith('acesso')) return 'acesso';
    return id;
}

/* ---------------- datas ---------------- */

function dataValida(iso) {
    const d = new Date(iso);
    return Number.isNaN(d.getTime()) ? null : d;
}

const dois = (n) => String(n).padStart(2, '0');

function dataCurta(iso) {
    const d = dataValida(iso);
    if (!d) return iso || '';
    return `${dois(d.getDate())}/${dois(d.getMonth() + 1)} · ${dois(d.getHours())}:${dois(d.getMinutes())}`;
}

function dataLonga(iso) {
    const d = dataValida(iso);
    if (!d) return iso || '';
    return `Registrado em ${dois(d.getDate())}/${dois(d.getMonth() + 1)}/${d.getFullYear()} às ${dois(d.getHours())}:${dois(d.getMinutes())}`;
}

/* ---------------- avisos e requisições ---------------- */

function mostrarFeedback(mensagem, tipo = 'erro') {
    feedbackBanner.textContent = mensagem;
    feedbackBanner.className = `feedback ${tipo === 'erro' ? 'erro' : 'sucesso'}`;
    feedbackBanner.hidden = false;
    clearTimeout(feedbackTimeout);
    feedbackTimeout = setTimeout(() => { feedbackBanner.hidden = true; }, 5000);
}

async function requisitar(url, options = {}) {
    const response = await fetch(url, options);

    if (!response.ok) {
        let mensagem = `Erro HTTP ${response.status}`;
        try {
            const errData = await response.json();
            mensagem = errData.erro || mensagem;
        } catch {
            // Resposta que não veio em JSON (ex.: erro HTML do Nginx)
        }
        throw new Error(mensagem);
    }

    return response.json();
}

/* ---------------- navegação ---------------- */

function rotaAtual() {
    const nome = window.location.hash.replace('#', '');
    return views[nome] ? nome : 'incidentes';
}

function navegar() {
    const rota = rotaAtual();
    Object.entries(views).forEach(([nome, secao]) => { secao.hidden = nome !== rota; });
    document.querySelectorAll('[data-nav]').forEach((a) => {
        const ativo = a.dataset.nav === rota;
        a.classList.toggle('on', ativo);
        if (ativo) a.setAttribute('aria-current', 'page');
        else a.removeAttribute('aria-current');
    });
    if (rota === 'novo') {
        garantirModelos();
        renderizarFormularioNovo();
    }
    if (rota === 'saude') verificarSaude();
    window.scrollTo(0, 0);
}

window.addEventListener('hashchange', navegar);

/* ---------------- incidentes ---------------- */

function incidentesVisiveis() {
    const termo = estado.busca.trim().toLowerCase();
    return estado.incidentes.filter((i) =>
        (estado.filtro === 'todos' || i.status === estado.filtro) &&
        (!termo || `${i.titulo} ${i.categoria}`.toLowerCase().includes(termo)));
}

function incidenteSelecionado(visiveis) {
    const atual = estado.incidentes.find((i) => i.id === estado.selecionado);
    if (atual && visiveis.some((v) => v.id === atual.id)) return atual;
    return visiveis[0] || null;
}

async function carregarIncidentes() {
    try {
        estado.incidentes = await requisitar(API_URL);
        estado.falhaCarga = false;
    } catch (error) {
        console.error(error);
        estado.falhaCarga = true;
    } finally {
        estado.carregado = true;
    }
    renderizarIncidentes();
}

function renderizarKpis() {
    const contar = (s) => estado.incidentes.filter((i) => i.status === s).length;
    const itens = [
        ['todos', 'Total', estado.incidentes.length],
        ['Aberto', 'Aberto', contar('Aberto')],
        ['Em Análise', 'Em Análise', contar('Em Análise')],
        ['Resolvido', 'Resolvido', contar('Resolvido')]
    ];
    const caixa = document.getElementById('kpis');
    caixa.replaceChildren(...itens.map(([chave, rotulo, n]) => el('button', {
        type: 'button',
        class: `kpi${estado.filtro === chave ? ' on' : ''}`,
        'aria-pressed': estado.filtro === chave ? 'true' : 'false',
        onclick: () => { estado.filtro = chave; renderizarIncidentes(); }
    },
    el('span', { class: 'kpi-rotulo' }, iconeStatus(chave === 'todos' ? '' : chave), rotulo),
    el('span', { class: 'kpi-valor' }, String(n)))));
}

function renderizarLista(visiveis, selecionado) {
    const lista = document.getElementById('lista');

    if (!estado.carregado) {
        lista.replaceChildren(el('p', { class: 'vazio', text: 'Carregando incidentes...' }));
        return;
    }
    if (estado.falhaCarga) {
        lista.replaceChildren(el('p', { class: 'vazio erro', text: 'Erro ao carregar os dados. O servidor pode estar inicializando.' }));
        return;
    }
    if (visiveis.length === 0) {
        const texto = estado.incidentes.length === 0 ? 'Nenhum incidente registrado.' : 'Nenhum incidente encontrado.';
        lista.replaceChildren(el('p', { class: 'vazio', text: texto }));
        return;
    }

    lista.replaceChildren(...visiveis.map((i) => el('button', {
        type: 'button',
        class: `linha${selecionado && i.id === selecionado.id ? ' sel' : ''}`,
        onclick: () => { estado.selecionado = i.id; renderizarIncidentes(); }
    },
    el('span', { class: 'l-id mono', text: `#${i.id}` }),
    el('span', { class: 'l-inc' },
        el('span', { class: 'l-titulo', text: i.titulo }),
        el('span', { class: 'l-desc', text: i.descricao })),
    el('span', { class: 'l-cat', text: i.categoria }),
    el('span', { class: 'l-quando mono', text: dataCurta(i.data_hora) }),
    el('span', { class: 'l-status' }, criarSelo(i.status)))));
}

function renderizarDetalhe(selecionado) {
    const caixa = document.getElementById('detalhe');
    if (!selecionado) {
        caixa.replaceChildren(el('p', { class: 'vazio', text: 'Selecione um incidente para ver os detalhes.' }));
        return;
    }
    const passos = STATUS_OPCOES.map((s) => el('button', {
        type: 'button',
        class: `sg${selecionado.status === s ? ' on' : ''}`,
        'aria-pressed': selecionado.status === s ? 'true' : 'false',
        disabled: estado.atualizandoStatus,
        onclick: () => atualizarStatus(selecionado.id, s)
    }, iconeStatus(s), s));

    caixa.replaceChildren(
        el('div', { class: 'd-topo' },
            el('span', { class: 'd-id mono', text: `#${selecionado.id}` }),
            el('span', { class: 'd-cat', text: selecionado.categoria })),
        el('div', {},
            el('h2', { text: selecionado.titulo }),
            el('p', { class: 'd-data mono', text: dataLonga(selecionado.data_hora) })),
        el('div', {},
            el('h3', { text: 'Descrição' }),
            el('p', { class: 'd-desc', text: selecionado.descricao || 'Sem descrição.' })),
        el('div', {},
            el('h3', { text: 'Andamento' }),
            el('div', { class: 'segs', role: 'group', 'aria-label': 'Alterar status' }, passos)));
}

function renderizarIncidentes() {
    const visiveis = incidentesVisiveis();
    const selecionado = incidenteSelecionado(visiveis);
    if (selecionado) estado.selecionado = selecionado.id;
    renderizarKpis();
    renderizarLista(visiveis, selecionado);
    renderizarDetalhe(selecionado);
}

async function atualizarStatus(id, novoStatus) {
    const incidente = estado.incidentes.find((i) => i.id === id);
    if (!incidente || incidente.status === novoStatus || estado.atualizandoStatus) return;

    estado.atualizandoStatus = true;
    renderizarIncidentes();
    try {
        await requisitar(`${API_URL}/${id}/status`, {
            method: 'PATCH',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ status: novoStatus })
        });
        mostrarFeedback(`Status do incidente #${id} atualizado para "${novoStatus}".`, 'sucesso');
        await carregarIncidentes();
    } catch (error) {
        console.error(error);
        mostrarFeedback(`Erro ao mudar status: ${error.message}`, 'erro');
    } finally {
        estado.atualizandoStatus = false;
        renderizarIncidentes();
    }
}

document.getElementById('busca').addEventListener('input', (e) => {
    estado.busca = e.target.value;
    renderizarIncidentes();
});

/* ---------------- novo incidente ---------------- */

async function garantirModelos() {
    if (estado.modelos.length > 0) return;
    try {
        estado.modelos = await requisitar(MODELOS_URL);
    } catch (error) {
        console.error(error);
        estado.modelos = [];
    }
    if (rotaAtual() === 'novo' && estado.modelo === null && !estado.modeloEscolhidoManual && estado.modelos.length > 0) {
        escolherModelo(estado.modelos[0].id);
    } else {
        renderizarModelos();
    }
}

function modeloAtual() {
    return estado.modelos.find((m) => m.id === estado.modelo) || null;
}

function escolherModelo(id) {
    estado.modelo = id;
    estado.modeloEscolhidoManual = true;
    const m = modeloAtual();
    document.getElementById('titulo').value = m ? m.titulo : '';
    document.getElementById('categoria').value = m ? m.categoria : '';
    document.getElementById('descricao').value = m ? m.descricao : '';
    renderizarFormularioNovo();
}

function renderizarModelos() {
    const lista = document.getElementById('modelos-lista');
    if (estado.modelos.length === 0) {
        lista.replaceChildren(el('p', { class: 'dica', text: 'Modelos indisponíveis no momento. Você pode começar em branco.' }));
    } else {
        lista.replaceChildren(...estado.modelos.map((m) => el('button', {
            type: 'button',
            class: `mrow${estado.modelo === m.id ? ' on' : ''}`,
            'aria-pressed': estado.modelo === m.id ? 'true' : 'false',
            onclick: () => escolherModelo(m.id)
        }, icone(tipoIconeModelo(m.id)), el('span', { text: m.categoria }))));
    }
    document.getElementById('btn-branco').classList.toggle('on', estado.modelo === null);
}

function renderizarFormularioNovo() {
    const m = modeloAtual();
    const categoria = document.getElementById('categoria');
    categoria.readOnly = Boolean(m);
    if (m) categoria.value = m.categoria;
    categoria.removeAttribute('list');
    if (!m) categoria.setAttribute('list', 'lista-categorias');
    document.getElementById('form-dica').textContent = m
        ? 'Cópia do modelo. O original não muda. Categoria definida pelo modelo.'
        : 'Título e categoria são obrigatórios.';
    renderizarModelos();
}

document.getElementById('btn-branco').addEventListener('click', () => {
    estado.modelo = null;
    estado.modeloEscolhidoManual = true;
    form.reset();
    renderizarFormularioNovo();
});

async function salvarIncidente(e) {
    e.preventDefault();

    const titulo = document.getElementById('titulo').value.trim();
    const categoria = document.getElementById('categoria').value.trim();
    const descricao = document.getElementById('descricao').value.trim();

    if (!titulo || (!estado.modelo && !categoria)) {
        mostrarFeedback('Preencha o título e a categoria.', 'erro');
        return;
    }

    const textoOriginal = btnSalvar.textContent;
    btnSalvar.disabled = true;
    btnSalvar.textContent = 'Salvando...';

    try {
        let criado;
        if (estado.modelo) {
            // Padrão Prototype: o backend clona o modelo e aplica os textos escolhidos à cópia.
            criado = await requisitar(`${API_URL}/modelos/${encodeURIComponent(estado.modelo)}/clonar`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ titulo, descricao })
            });
        } else {
            criado = await requisitar(API_URL, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ titulo, categoria, descricao })
            });
        }

        estado.selecionado = criado.id;
        estado.filtro = 'todos';
        estado.busca = '';
        document.getElementById('busca').value = '';
        form.reset();
        estado.modelo = null;
        estado.modeloEscolhidoManual = false;
        mostrarFeedback('Incidente registrado com sucesso.', 'sucesso');
        await carregarIncidentes();
        window.location.hash = '#incidentes';
    } catch (error) {
        console.error(error);
        mostrarFeedback(`Ocorreu um erro: ${error.message}`, 'erro');
    } finally {
        btnSalvar.disabled = false;
        btnSalvar.textContent = textoOriginal;
    }
}

form.addEventListener('submit', salvarIncidente);

/* ---------------- saúde do sistema ---------------- */

async function verificarSaude() {
    let resultado;
    try {
        const response = await fetch(HEALTH_URL);
        let corpo = null;
        try { corpo = await response.json(); } catch { /* corpo que não é JSON */ }
        resultado = {
            api: response.ok ? 'ok' : 'erro',
            db: corpo && typeof corpo.db === 'string' ? corpo.db : null
        };
    } catch {
        resultado = { api: 'erro', db: null };
    }
    estado.saude = { ...resultado, quando: new Date() };
    renderizarSaude();
}

function renderizarSaude() {
    const s = estado.saude;
    const ponto = document.getElementById('status-ponto');
    const texto = document.getElementById('status-texto');
    const versao = document.getElementById('status-versao');
    versao.textContent = APP_VERSION;
    if (s) {
        ponto.className = `ponto ${s.api === 'ok' ? 'ok' : 'erro'}`;
        texto.textContent = s.api === 'ok' ? 'API online' : 'API offline';
    }

    const caixa = document.getElementById('saude-cards');
    if (!s) {
        caixa.replaceChildren();
        return;
    }
    const rotuloDb = s.db === 'ok' ? 'Conectado' : (s.db === null ? 'Sem resposta' : 'Com falha');
    const cartao = (rotulo, valor, nota, status) => el('div', { class: 'kpi' },
        el('span', { class: 'kpi-rotulo' }, status ? svg(14, [['circle', { cx: 7, cy: 7, r: 5, fill: status === 'ok' ? '#4FD6A5' : '#FF7B6B' }]]) : null, rotulo),
        el('span', { class: 'kpi-valor menor', text: valor }),
        el('span', { class: 'kpi-nota', text: nota }));

    caixa.replaceChildren(
        cartao('API', s.api === 'ok' ? 'Online' : 'Offline', 'resposta de /health', s.api),
        cartao('Banco de dados', rotuloDb, 'PostgreSQL no Compose', s.db === 'ok' ? 'ok' : 'erro'),
        cartao('Versão', APP_VERSION, 'interface e API'),
        cartao('Última verificação', `${dois(s.quando.getHours())}:${dois(s.quando.getMinutes())}:${dois(s.quando.getSeconds())}`, 'atualiza a cada 15 s'));
}

document.getElementById('btn-verificar').addEventListener('click', verificarSaude);

/* ---------------- início ---------------- */

navegar();
renderizarIncidentes();
carregarIncidentes();
verificarSaude();
setInterval(verificarSaude, INTERVALO_SAUDE_MS);
