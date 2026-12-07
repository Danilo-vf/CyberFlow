const API_URL = '/api/incidentes';
const STATUS_OPCOES = ['Aberto', 'Em Análise', 'Resolvido'];
const APP_VERSION = 'v1.0.1';
const HEALTH_URL = '/api/health';

const form = document.getElementById('incident-form');
const btnSalvar = document.getElementById('btn-salvar');
const tableBody = document.getElementById('table-body');
const feedbackBanner = document.getElementById('feedback-banner');

let feedbackTimeout = null;

form.addEventListener('submit', salvarIncidente);
listarIncidentes();

function mostrarFeedback(mensagem, tipo = 'erro') {
    if (!feedbackBanner) return;

    feedbackBanner.textContent = mensagem;
    feedbackBanner.style.display = 'block';

    if (tipo === 'erro') {
        feedbackBanner.style.backgroundColor = 'rgba(220, 38, 38, 0.15)';
        feedbackBanner.style.border = '1px solid #ef4444';
        feedbackBanner.style.color = '#fca5a5';
    } else {
        feedbackBanner.style.backgroundColor = 'rgba(22, 163, 74, 0.15)';
        feedbackBanner.style.border = '1px solid #22c55e';
        feedbackBanner.style.color = '#86efac';
    }

    clearTimeout(feedbackTimeout);
    feedbackTimeout = setTimeout(() => {
        feedbackBanner.style.display = 'none';
    }, 5000);
}

async function requisitar(url, options = {}) {
    const response = await fetch(url, options);

    if (!response.ok) {
        let mensagem = `Erro HTTP ${response.status}`;
        try {
            const errData = await response.json();
            mensagem = errData.erro || mensagem;
        } catch {
            // Resposta não veio em JSON (ex.: erro HTML do Nginx)
        }
        throw new Error(mensagem);
    }

    return response.json();
}

async function listarIncidentes() {
    try {
        renderizarMensagemTabela('Carregando incidentes...');
        const incidentes = await requisitar(API_URL);
        renderizarTabela(incidentes);
    } catch (error) {
        console.error(error);
        renderizarMensagemTabela('Erro ao carregar os dados. O servidor pode estar inicializando.', true);
    }
}

async function salvarIncidente(e) {
    e.preventDefault();

    const payload = {
        titulo: document.getElementById('titulo').value.trim(),
        categoria: document.getElementById('categoria').value.trim(),
        descricao: document.getElementById('descricao').value.trim()
    };

    const textoOriginal = btnSalvar.textContent;
    btnSalvar.disabled = true;
    btnSalvar.textContent = 'Salvando...';

    try {
        await requisitar(API_URL, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });

        form.reset();
        mostrarFeedback('Incidente registrado com sucesso.', 'sucesso');
        await listarIncidentes();
    } catch (error) {
        console.error(error);
        mostrarFeedback(`Ocorreu um erro: ${error.message}`, 'erro');
    } finally {
        btnSalvar.disabled = false;
        btnSalvar.textContent = textoOriginal;
    }
}

async function atualizarStatus(id, novoStatus, selectElement) {
    if (!novoStatus) return;

    try {
        await requisitar(`${API_URL}/${id}/status`, {
            method: 'PATCH',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ status: novoStatus })
        });

        mostrarFeedback(`Status do incidente #${id} atualizado para "${novoStatus}".`, 'sucesso');
        await listarIncidentes();
    } catch (error) {
        console.error(error);
        if (selectElement) selectElement.value = '';
        mostrarFeedback(`Erro ao mudar status: ${error.message}`, 'erro');
    }
}

function renderizarMensagemTabela(texto, isErro = false) {
    tableBody.innerHTML = '';
    const tr = document.createElement('tr');
    const td = document.createElement('td');
    td.colSpan = 6;
    td.style.textAlign = 'center';
    if (isErro) td.style.color = '#ef4444';
    td.textContent = texto;
    tr.appendChild(td);
    tableBody.appendChild(tr);
}

function criarSelectStatus(incidente) {
    const select = document.createElement('select');
    select.className = 'status-select';
    select.setAttribute('aria-label', `Alterar status do incidente #${incidente.id}`);

    const optPadrao = document.createElement('option');
    optPadrao.value = '';
    optPadrao.disabled = true;
    optPadrao.selected = true;
    optPadrao.textContent = 'Alterar status...';
    select.appendChild(optPadrao);

    STATUS_OPCOES.forEach(statusTexto => {
        const opt = document.createElement('option');
        opt.value = statusTexto;
        opt.textContent = statusTexto;
        select.appendChild(opt);
    });

    select.addEventListener('change', (e) => {
        atualizarStatus(incidente.id, e.target.value, e.target);
    });

    return select;
}

function renderizarTabela(incidentes) {
    tableBody.innerHTML = '';

    if (incidentes.length === 0) {
        renderizarMensagemTabela('Nenhum incidente registrado.');
        return;
    }

    incidentes.forEach(incidente => {
        const tr = document.createElement('tr');
        const statusClass = incidente.status.replace(/\s+/g, '');

        const tdId = document.createElement('td');
        tdId.textContent = `#${incidente.id}`;

        const tdTitulo = document.createElement('td');
        tdTitulo.textContent = incidente.titulo;

        const tdCategoria = document.createElement('td');
        tdCategoria.textContent = incidente.categoria;

        const tdDescricao = document.createElement('td');
        tdDescricao.style.maxWidth = '250px';
        tdDescricao.style.whiteSpace = 'nowrap';
        tdDescricao.style.overflow = 'hidden';
        tdDescricao.style.textOverflow = 'ellipsis';
        tdDescricao.title = incidente.descricao;
        tdDescricao.textContent = incidente.descricao;

        const tdStatus = document.createElement('td');
        const spanBadge = document.createElement('span');
        spanBadge.className = `badge badge-${statusClass}`;
        spanBadge.textContent = incidente.status;
        tdStatus.appendChild(spanBadge);

        const tdAcoes = document.createElement('td');
        tdAcoes.appendChild(criarSelectStatus(incidente));

        tr.append(tdId, tdTitulo, tdCategoria, tdDescricao, tdStatus, tdAcoes);
        tableBody.appendChild(tr);
    });
}

function inicializarRodape() {
    const versionEl = document.getElementById('app-version');
    if (versionEl) {
        versionEl.textContent = `Versão: ${APP_VERSION}`;
    }
}

async function verificarSaudeApi() {
    const dotEl = document.getElementById('api-health-dot');
    const textEl = document.getElementById('api-health-text');
    if (!dotEl || !textEl) return;

    try {
        const response = await fetch(HEALTH_URL);
        if (!response.ok) throw new Error(`HTTP ${response.status}`);

        dotEl.style.backgroundColor = '#22c55e';
        textEl.textContent = 'API Online';
        textEl.style.color = '#86efac';
    } catch {
        dotEl.style.backgroundColor = '#ef4444';
        textEl.textContent = 'API Offline';
        textEl.style.color = '#fca5a5';
    }
}

inicializarRodape();
verificarSaudeApi();