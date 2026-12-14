/* Pegasus — frontend vanilla (ES2020, zero dependências). Visual: Preto & Branco com Neon Branco, ícones SVG inline. */
(() => {
  'use strict';

  // =====================================================================
  // Ícones SVG monocromáticos (stroke currentColor, 1.5)
  // =====================================================================
  const ICONS = {
    menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
    panel: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
    refresh: '<path d="M20 11a8 8 0 1 0-2.3 5.7"/><path d="M20 4v7h-7"/>',
    settings: '<path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z"/><circle cx="12" cy="12" r="3"/>',
    alert: '<path d="M12 3 2 20h20L12 3z"/><path d="M12 10v4M12 17h.01"/>',
    bulb: '<path d="M9 18h6M10 21h4"/><path d="M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3z"/>',
    scale: '<path d="M12 3v18M7 21h10M5 7h14"/><path d="m5 7-3 7a3 3 0 0 0 6 0L5 7zM19 7l-3 7a3 3 0 0 0 6 0l-3-7z"/>',
    rocket: '<path d="M4.5 16.5c-1.5 1.3-2 5-2 5s3.7-.5 5-2c.7-.8.7-2.1-.1-2.9a2.2 2.2 0 0 0-2.9-.1z"/><path d="m12 15-3-3a22 22 0 0 1 2-4A12.9 12.9 0 0 1 22 2c0 2.7-.8 7.5-6 11a22.4 22.4 0 0 1-4 2z"/><path d="M9 12H4s.6-3 2-4c1.6-1.1 5 0 5 0M12 15v5s3-.6 4-2c1.1-1.6 0-5 0-5"/>',
    bolt: '<path d="M13 2 4 14h7l-1 8 9-12h-7l1-8z"/>',
    mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
    stop: '<rect x="6" y="6" width="12" height="12" rx="2"/>',
    loader: '<path d="M12 3a9 9 0 1 0 9 9"/>',
    'arrow-up': '<path d="M12 19V5M5 12l7-7 7 7"/>',
    x: '<path d="M18 6 6 18M6 6l12 12"/>',
    trash: '<path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v6M14 11v6"/>',
    copy: '<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v1"/>',
    inbox: '<path d="M22 12h-6l-2 3h-4l-2-3H2"/><path d="M5.5 5h13L22 12v6a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-6L5.5 5z"/>',
    pin: '<path d="m21 11-8.5 8.5a5 5 0 0 1-7-7l8.5-8.5a3.3 3.3 0 0 1 4.7 4.7l-8.5 8.5a1.7 1.7 0 0 1-2.4-2.4L15.5 7"/>',
    pushpin: '<path d="M12 17v5"/><path d="M9 3h6l-1 6 3 3v2H7v-2l3-3-1-6z"/>',
    check: '<path d="M20 6 9 17l-5-5"/>',
    'check-circle': '<circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/>',
    file: '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9l-6-6z"/><path d="M14 3v6h6M8 13h8M8 17h5"/>',
    folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z"/>',
    chevron: '<path d="m9 6 6 6-6 6"/>',
    key: '<circle cx="8" cy="15" r="4"/><path d="m11 12 9-9M17 6l3 3M15 8l2 2"/>',
    sparkle: '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8L19 15z"/>',
    message: '<path d="M21 12a8 8 0 0 1-11.6 7.1L4 21l1.9-5.4A8 8 0 1 1 21 12z"/>',
    target: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>',
    compass: '<circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2 5-5 2 2-5 5-2z"/>',
    pen: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"/>',
    code: '<path d="m16 18 6-6-6-6M8 6l-6 6 6 6"/>',
    shield: '<path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6l-8-3z"/><path d="m9 12 2 2 4-4"/>',
    film: '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M7 3v18M17 3v18M3 8h4M3 16h4M17 8h4M17 16h4M3 12h18"/>',
    bot: '<rect x="4" y="8" width="16" height="12" rx="2"/><path d="M12 4v4M9 13v2M15 13v2"/>',
    terminal: '<path d="m4 17 6-6-6-6M12 19h8"/>',
    delegate: '<path d="M5 4v7a3 3 0 0 0 3 3h11"/><path d="m15 10 4 4-4 4"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    brain: '<path d="M9 4a3 3 0 0 0-3 3 3 3 0 0 0-2 5 3 3 0 0 0 2 5 3 3 0 0 0 6 1V5a2 2 0 0 0-3-1z"/><path d="M15 4a3 3 0 0 1 3 3 3 3 0 0 1 2 5 3 3 0 0 1-2 5 3 3 0 0 1-6 1"/>',
    diff: '<path d="M7 4v8M3 8h8M13 18h8"/><path d="M5 20 19 4"/>',
    'arrow-right': '<path d="M5 12h14M13 6l6 6-6 6"/>',
    waveform: '<path d="M3 12h2M7 8v8M11 4v16M15 7v10M19 10v4M22 12h-1"/>',
    volume: '<path d="M11 5 6 9H3v6h3l5 4V5z"/><path d="M15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13"/>',
    'file-down': '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9l-6-6z"/><path d="M14 3v6h6M12 12v5M9.5 14.5 12 17l2.5-2.5"/>',
    at: '<circle cx="12" cy="12" r="4"/><path d="M16 8v5a3 3 0 0 0 6 0v-1a10 10 0 1 0-4 8"/>',
  };

  function icon(name, size = 16) {
    const body = ICONS[name] || ICONS.file;
    return `<svg class="ic" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
  }

  function iconEl(name, size = 16) {
    const span = document.createElement('span');
    span.className = 'ic-wrap';
    span.style.display = 'inline-flex';
    span.innerHTML = icon(name, size);
    return span;
  }

  function hydrateIcons(root = document) {
    for (const node of root.querySelectorAll('[data-icon]')) {
      if (node.dataset.hydrated) continue;
      node.innerHTML = icon(node.dataset.icon);
      node.dataset.hydrated = '1';
    }
  }

  // =====================================================================
  // Utilidades
  // =====================================================================
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  const FOLDERS = ['01-Inbox', '02-Ideias-Avaliadas', '03-Decisoes', '04-Projetos-OpenCode'];
  const FOLDER_ICONS = {
    '01-Inbox': 'inbox',
    '02-Ideias-Avaliadas': 'scale',
    '03-Decisoes': 'target',
    '04-Projetos-OpenCode': 'rocket',
  };
  const AGENT_ICONS = {
    gerente: 'target', estrategista: 'compass', copy: 'pen', pesquisador: 'search',
    dev: 'code', revisor: 'shield', video: 'film',
  };
  const DEFAULT_AGENTS = [
    { id: 'gerente', label: 'Gerente', role: 'Orquestrador Principal' },
    { id: 'estrategista', label: 'Estrategista', role: 'Estratégia e Planejamento' },
    { id: 'copy', label: 'Copy', role: 'Textos e Persuasão' },
    { id: 'pesquisador', label: 'Pesquisador', role: 'Pesquisa e Dados' },
    { id: 'dev', label: 'Dev', role: 'Desenvolvimento' },
    { id: 'revisor', label: 'Revisor', role: 'Revisão e Qualidade' },
    { id: 'video', label: 'Vídeo', role: 'Roteiro e Vídeo' },
  ];
  const STATUS_LABELS = {
    working: 'Trabalhando', running: 'Executando', starting: 'Iniciando', done: 'Concluído',
    error: 'Erro', idle: 'Ocioso', unknown: 'Desconhecido', failed: 'Falhou',
  };
  const ACTIVE_STATUSES = ['starting', 'running', 'working'];
  const LS = {
    sidebar: 'pegasus.sidebarCollapsed',
    folders: 'pegasus.openFolders',
    lastChat: 'pegasus.lastChat',
    mode: 'pegasus.mode',
    view: 'pegasus.view',
    pending: 'pegasus.pendingUpdates',
    ocAgent: 'pegasus.ocAgent',
  };
  const MODES = ['rapido', 'avaliar', 'opencode'];
  const MODE_PLACEHOLDERS = {
    rapido: 'Pergunte, anote ou dite uma ideia',
    avaliar: 'Peça para avaliar, comparar ou decidir entre suas ideias',
    opencode: 'Envie uma pesquisa ou missão direta para o OpenCode',
  };
  const MEMORY_PATH = 'MEMORIA.md';
  const OC_CHAT_DEFAULT_AGENT = 'pesquisador'; // pesquisa segura, não altera o Vault
  const CHAT_LIVE_MS = 2500;

  function escapeHtml(value) {
    return String(value ?? '').replace(/[&<>"']/g, (c) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[c]));
  }

  function el(tag, attrs = {}, ...children) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(attrs || {})) {
      if (value === null || value === undefined || value === false) continue;
      if (key === 'class') node.className = value;
      else if (key === 'text') node.textContent = value;
      else if (key === 'html') node.innerHTML = value;
      else if (key.startsWith('on') && typeof value === 'function') node.addEventListener(key.slice(2), value);
      else if (key === 'dataset') Object.assign(node.dataset, value);
      else node.setAttribute(key, value === true ? '' : String(value));
    }
    for (const child of children.flat()) {
      if (child === null || child === undefined || child === false) continue;
      node.append(child instanceof Node ? child : document.createTextNode(String(child)));
    }
    return node;
  }

  function fmtTime(ms) {
    if (!ms) return '';
    return new Date(ms).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
  }

  function fmtDate(ms) {
    if (!ms) return '';
    const d = new Date(ms);
    if (d.toDateString() === new Date().toDateString()) return `Hoje ${fmtTime(ms)}`;
    return d.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit', year: '2-digit' });
  }

  function fmtDateTime(ms) {
    if (!ms) return '';
    const d = new Date(ms);
    if (d.toDateString() === new Date().toDateString()) return fmtTime(ms);
    return d.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' }) + ' ' + fmtTime(ms);
  }

  function fmtDuration(sec) {
    if (sec === null || sec === undefined || Number.isNaN(Number(sec))) return '-';
    sec = Math.max(0, Math.round(Number(sec)));
    if (sec < 60) return `${sec}s`;
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    if (m < 60) return `${m}m ${String(s).padStart(2, '0')}s`;
    return `${Math.floor(m / 60)}h ${String(m % 60).padStart(2, '0')}m`;
  }

  function fmtNumber(n) {
    if (n === null || n === undefined || n === '') return '-';
    const v = Number(n);
    if (Number.isNaN(v)) return String(n);
    if (v >= 1e6) return (v / 1e6).toFixed(1).replace('.', ',') + 'M';
    if (v >= 1e4) return (v / 1e3).toFixed(1).replace('.', ',') + 'k';
    return v.toLocaleString('pt-BR');
  }

  function scoreClass(score) {
    const s = Number(score);
    if (Number.isNaN(s)) return '';
    if (s >= 7.5) return 'hi';
    if (s >= 5.5) return 'mid';
    return 'lo';
  }

  function scorePill(score) {
    return el('span', { class: `score-pill ${scoreClass(score)}`, text: Number(score).toFixed(2) });
  }

  function stripFrontmatter(text) {
    const s = String(text || '').replace(/^﻿/, '');
    const m = s.match(/^---[ \t]*\r?\n[\s\S]*?\r?\n(?:---|\.\.\.)[ \t]*(?:\r?\n|$)/);
    return m ? s.slice(m[0].length) : s;
  }

  function normalize(text) {
    return String(text || '').normalize('NFKD').replace(/[̀-ͯ]/g, '').toLowerCase();
  }

  async function copyText(text) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch (_) {
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.append(ta);
      ta.select();
      let ok = false;
      try { ok = document.execCommand('copy'); } catch (_) { ok = false; }
      ta.remove();
      return ok;
    }
  }

  function lsGet(key, fallback) {
    try {
      const v = localStorage.getItem(key);
      return v === null ? fallback : JSON.parse(v);
    } catch (_) { return fallback; }
  }

  function lsSet(key, value) {
    try { localStorage.setItem(key, JSON.stringify(value)); } catch (_) { /* ignora */ }
  }

  // =====================================================================
  // Markdown seguro (escapa tudo; só gera tags conhecidas)
  // =====================================================================
  const MD = (() => {
    const PH = '\u0000';

    function unescapeHtml(v) {
      return v.replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&');
    }

    function renderInline(text) {
      const codes = [];
      let s = String(text ?? '').replace(/`([^`\n]+)`/g, (_, code) => {
        codes.push(code);
        return `${PH}${codes.length - 1}${PH}`;
      });
      s = escapeHtml(s);
      s = s.replace(/\[\[([^\]|\n]+)(?:\|([^\]\n]+))?\]\]/g, (_, target, alias) => `<span class="wikilink">${alias || target}</span>`);
      s = s.replace(/\[([^\]\n]+)\]\(([^)\s]+)\)/g, (match, label, url) => {
        const raw = unescapeHtml(url);
        if (!/^(https?:|mailto:)/i.test(raw)) return match;
        return `<a href="${escapeHtml(raw)}" target="_blank" rel="noopener noreferrer">${label}</a>`;
      });
      s = s.replace(/(^|[\s(])(https?:\/\/[^\s<]+[^\s<.,;:!?)\]])/g, (_, pre, url) => {
        const raw = unescapeHtml(url);
        return `${pre}<a href="${escapeHtml(raw)}" target="_blank" rel="noopener noreferrer">${url}</a>`;
      });
      s = s.replace(/\*\*\*([^*\n]+?)\*\*\*/g, '<strong><em>$1</em></strong>');
      s = s.replace(/\*\*([^\n]+?)\*\*/g, '<strong>$1</strong>');
      s = s.replace(/(^|[^\w])__([^_\n]+?)__(?!\w)/g, '$1<strong>$2</strong>');
      s = s.replace(/(^|[^*\w])\*(?!\s)([^*\n]+?)\*(?!\*)/g, '$1<em>$2</em>');
      s = s.replace(/(^|[^\w])_(?!\s)([^_\n]+?)_(?!\w)/g, '$1<em>$2</em>');
      s = s.replace(/~~([^~\n]+?)~~/g, '<del>$1</del>');
      s = s.replace(new RegExp(`${PH}(\\d+)${PH}`, 'g'), (_, i) => `<code>${escapeHtml(codes[Number(i)])}</code>`);
      return s;
    }

    function codeBlock(code, lang) {
      return '<div class="code-block"><div class="code-head">' +
        `<span>${escapeHtml(lang || 'código')}</span>` +
        `<button type="button" class="act-btn" data-copy-code>${icon('copy')}Copiar</button></div>` +
        `<pre><code>${escapeHtml(code)}</code></pre></div>`;
    }

    const RE_FENCE = /^\s*(```+|~~~+)\s*([\w+#.-]*)\s*$/;
    const RE_HEADING = /^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$/;
    const RE_HR = /^\s{0,3}([-*_])(?:\s*\1){2,}\s*$/;
    const RE_QUOTE = /^\s{0,3}>/;
    const RE_LIST = /^(\s*)([-*+]|\d{1,9}[.)])\s+(.*)$/;
    const RE_TABLE_SEP = /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$/;

    function isTableStart(lines, i) {
      return lines[i].includes('|') && i + 1 < lines.length && RE_TABLE_SEP.test(lines[i + 1]) &&
        lines[i + 1].includes('-') && lines[i + 1].includes('|');
    }

    function isBlockStart(lines, i) {
      const l = lines[i];
      return RE_FENCE.test(l) || RE_HEADING.test(l) || RE_HR.test(l) || RE_QUOTE.test(l) || RE_LIST.test(l) || isTableStart(lines, i);
    }

    function splitRow(line) {
      let s = line.trim();
      if (s.startsWith('|')) s = s.slice(1);
      if (s.endsWith('|') && !s.endsWith('\\|')) s = s.slice(0, -1);
      const cells = [];
      let cur = '';
      for (let i = 0; i < s.length; i++) {
        if (s[i] === '\\' && s[i + 1] === '|') { cur += '|'; i++; continue; }
        if (s[i] === '|') { cells.push(cur.trim()); cur = ''; continue; }
        cur += s[i];
      }
      cells.push(cur.trim());
      return cells;
    }

    function cellHtml(raw, tag, align) {
      const plain = raw.replace(/[*_`]/g, '').trim();
      const classes = [];
      if (align) classes.push(align);
      else if (/^[-+]?\d+(?:[.,]\d+)?\s*%?$/.test(plain)) classes.push('num');
      let inner = renderInline(raw);
      if (tag === 'td' && plain.length < 48) {
        let v = '';
        if (/prioridade alta|executar/i.test(plain)) v = 'hi';
        else if (/validar/i.test(plain)) v = 'mid';
        else if (/congelar|descartar/i.test(plain)) v = 'lo';
        if (v) inner = `<span class="verdict ${v}">${inner}</span>`;
      }
      return `<${tag}${classes.length ? ` class="${classes.join(' ')}"` : ''}>${inner}</${tag}>`;
    }

    function renderTable(lines, i) {
      const header = splitRow(lines[i]);
      const aligns = splitRow(lines[i + 1]).map((c) => (/^:-+:$/.test(c) ? 'center' : /-+:$/.test(c) ? 'right' : ''));
      i += 2;
      const rows = [];
      while (i < lines.length && lines[i].trim() && lines[i].includes('|')) {
        rows.push(splitRow(lines[i]));
        i++;
      }
      let html = '<div class="table-wrap"><table><thead><tr>';
      header.forEach((h, idx) => { html += cellHtml(h, 'th', aligns[idx]); });
      html += '</tr></thead><tbody>';
      for (const row of rows) {
        html += '<tr>';
        for (let c = 0; c < header.length; c++) html += cellHtml(row[c] ?? '', 'td', aligns[c]);
        html += '</tr>';
      }
      html += '</tbody></table></div>';
      return { html, next: i };
    }

    function liHtml(text) {
      const m = text.match(/^\[([ xX])\]\s+([\s\S]*)$/);
      const body = (m ? m[2] : text).split('\n').map(renderInline).join('<br>');
      if (m) {
        const done = m[1].toLowerCase() === 'x';
        return {
          open: `<li class="task${done ? ' done-item' : ''}">`,
          inner: `<span class="task-box${done ? ' done' : ''}"></span><span>${body}</span>`,
        };
      }
      return { open: '<li>', inner: body };
    }

    function renderList(lines, start) {
      const items = [];
      let i = start;
      while (i < lines.length) {
        const line = lines[i];
        const m = line.match(RE_LIST);
        if (m) {
          items.push({
            indent: m[1].replace(/\t/g, '    ').length,
            ordered: /\d/.test(m[2]),
            start: parseInt(m[2], 10) || 1,
            text: m[3],
          });
          i++;
          continue;
        }
        if (line.trim() && /^\s{2,}\S/.test(line) && items.length && !isBlockStart(lines, i)) {
          items[items.length - 1].text += '\n' + line.trim();
          i++;
          continue;
        }
        if (!line.trim() && i + 1 < lines.length && RE_LIST.test(lines[i + 1])) {
          i++;
          continue;
        }
        break;
      }
      let idx = 0;
      function build(level) {
        const first = items[idx];
        let out = first.ordered ? `<ol${first.start > 1 ? ` start="${first.start}"` : ''}>` : '<ul>';
        while (idx < items.length && items[idx].indent >= level &&
          !(items[idx].indent === level && items[idx].ordered !== first.ordered)) {
          const it = items[idx];
          idx++;
          const li = liHtml(it.text);
          let inner = li.inner;
          if (idx < items.length && items[idx].indent > it.indent) inner += build(items[idx].indent);
          out += li.open + inner + '</li>';
        }
        return out + (first.ordered ? '</ol>' : '</ul>');
      }
      let html = '';
      while (idx < items.length) html += build(items[idx].indent);
      return { html, next: i };
    }

    function render(src) {
      const lines = String(src ?? '').replace(/\r\n?/g, '\n').split('\n');
      let html = '';
      let i = 0;
      while (i < lines.length) {
        const line = lines[i];
        const fence = line.match(RE_FENCE);
        if (fence) {
          const marker = fence[1];
          const buf = [];
          i++;
          while (i < lines.length && !lines[i].trim().startsWith(marker)) {
            buf.push(lines[i]);
            i++;
          }
          i++;
          html += codeBlock(buf.join('\n'), fence[2]);
          continue;
        }
        if (!line.trim()) { i++; continue; }
        const heading = line.match(RE_HEADING);
        if (heading) {
          const n = heading[1].length;
          html += `<h${n}>${renderInline(heading[2])}</h${n}>`;
          i++;
          continue;
        }
        if (RE_HR.test(line)) { html += '<hr>'; i++; continue; }
        if (isTableStart(lines, i)) {
          const t = renderTable(lines, i);
          html += t.html;
          i = t.next;
          continue;
        }
        if (RE_QUOTE.test(line)) {
          const buf = [];
          while (i < lines.length && RE_QUOTE.test(lines[i])) {
            buf.push(lines[i].replace(/^\s{0,3}>\s?/, ''));
            i++;
          }
          html += `<blockquote>${render(buf.join('\n'))}</blockquote>`;
          continue;
        }
        if (RE_LIST.test(line)) {
          const l = renderList(lines, i);
          html += l.html;
          i = l.next;
          continue;
        }
        const buf = [line];
        i++;
        while (i < lines.length && lines[i].trim() && !isBlockStart(lines, i)) {
          buf.push(lines[i]);
          i++;
        }
        html += `<p>${buf.map((l) => renderInline(l.trim())).join('<br>')}</p>`;
      }
      return html;
    }

    return { render, renderInline };
  })();

  // =====================================================================
  // API
  // =====================================================================
  class ApiError extends Error {
    constructor(message, status, code) {
      super(message);
      this.status = status;
      this.code = code;
    }
  }

  async function api(method, path, body, opts = {}) {
    const init = { method, headers: {}, cache: 'no-store' };
    if (body instanceof Blob) {
      init.body = body;
      init.headers['Content-Type'] = opts.contentType || body.type || 'application/octet-stream';
      if (opts.filename) init.headers['X-Filename'] = opts.filename;
    } else if (body !== undefined) {
      init.headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(body);
    }
    let res;
    try {
      res = await fetch(path, init);
    } catch (_) {
      setOffline(true);
      throw new ApiError('Servidor do Pegasus indisponível. Ele está rodando?', 0, 'offline');
    }
    setOffline(false);
    let data = null;
    try { data = await res.json(); } catch (_) { data = null; }
    if (!res.ok || (data && data.ok === false)) {
      throw new ApiError((data && data.error) || `Erro HTTP ${res.status}`, res.status, data && data.code);
    }
    return data || {};
  }

  // =====================================================================
  // Estado global
  // =====================================================================
  const state = {
    config: null,
    view: lsGet(LS.view, 'chat') === 'vault' ? 'vault' : 'chat',
    chatId: null,
    chatTitle: '',
    chats: [],
    hasMessages: false,
    mode: MODES.includes(lsGet(LS.mode, 'rapido')) ? lsGet(LS.mode, 'rapido') : 'rapido',
    ocAgent: String(lsGet(LS.ocAgent, OC_CHAT_DEFAULT_AGENT) || OC_CHAT_DEFAULT_AGENT),
    chatKind: 'chat',
    chatLive: { chatId: null, timer: null, node: null },
    pinned: [],
    sending: false,
    tree: null,
    sbQuery: '',
    openFolders: new Set(lsGet(LS.folders, ['01-Inbox'])),
    vaultView: { folder: 'all', query: '', results: null },
    note: null,
    noteTab: 'view',
    agents: DEFAULT_AGENTS.slice(),
    oc: { available: true, runs: [], live: null, selectedRun: null, timer: null, lastUpdate: 0, polling: false },
  };

  // =====================================================================
  // Referências do DOM
  // =====================================================================
  const dom = {
    app: $('#app'),
    sbSearch: $('#sb-search'),
    chatGroups: $('#chat-groups'),
    pinnedSection: $('#sb-pinned'),
    pinnedList: $('#pinned-list'),
    projectsSection: $('#sb-projects'),
    projectList: $('#project-list'),
    chatListEmpty: $('#chat-list-empty'),
    vaultTree: $('#vault-tree'),
    groqStatus: $('#groq-status'),
    groqStatusDot: $('#groq-status-dot'),
    groqStatusText: $('#groq-status-text'),
    chatTitle: $('#chat-title'),
    offline: $('#offline-badge'),
    ocPill: $('#oc-pill'),
    ocPillDot: $('#oc-pill-dot'),
    ocPillSub: $('#oc-pill-sub'),
    viewChat: $('#view-chat'),
    viewVault: $('#view-vault'),
    feedScroll: $('#feed-scroll'),
    hero: $('#hero'),
    emblem: $('#hero .emblem'),
    heroSlot: $('#hero-slot'),
    agentPicker: $('#agent-picker'),
    agentBtn: $('#agent-btn'),
    agentBtnIcon: $('#agent-btn-icon'),
    agentBtnLabel: $('#agent-btn-label'),
    agentMenu: $('#agent-menu'),
    dock: $('#dock'),
    composerWrap: $('#composer-wrap'),
    messages: $('#messages'),
    composer: $('#composer'),
    input: $('#input'),
    pinnedChips: $('#pinned-chips'),
    mentionPop: $('#mention-pop'),
    noteNext: $('#note-next'),
    sendBtn: $('#btn-send'),
    micBtn: $('#btn-mic'),
    voiceBtn: $('#btn-voice'),
    voiceLive: $('#voice-live'),
    vlRing: $('#vl-ring'),
    vlStatus: $('#vl-status'),
    vlSub: $('#vl-sub'),
    vlSend: $('#vl-send'),
    vlSendLabel: $('#vl-send-label'),
    vlEnd: $('#vl-end'),
    vaultSummary: $('#vault-summary'),
    notePdf: $('#note-pdf'),
    printSheet: $('#print-sheet'),
    recIndicator: $('#rec-indicator'),
    recTimer: $('#rec-timer'),
    vaultPathLabel: $('#vault-path-label'),
    vaultViewSearch: $('#vault-view-search'),
    vaultFilters: $('#vault-filters'),
    vaultList: $('#vault-list'),
    noteDrawer: $('#note-drawer'),
    notePath: $('#note-path'),
    noteTitle: $('#note-title'),
    noteFm: $('#note-fm'),
    noteView: $('#note-view'),
    noteEditor: $('#note-editor'),
    noteSave: $('#note-save'),
    ocDrawer: $('#oc-drawer'),
    ocSummary: $('#oc-summary'),
    ocAlerts: $('#oc-alerts'),
    ocAgents: $('#oc-agents'),
    ocTimeline: $('#oc-timeline'),
    ocRuns: $('#oc-runs'),
    ocUpdated: $('#oc-updated'),
    ocSaveSummary: $('#oc-save-summary'),
    specModal: $('#spec-modal'),
    specNotes: $('#spec-notes'),
    specExtra: $('#spec-extra'),
    specGenerate: $('#spec-generate'),
    specTitle: $('#spec-title'),
    specMarkdown: $('#spec-markdown'),
    specAgent: $('#spec-agent'),
    specWorkdir: $('#spec-workdir'),
    specError: $('#spec-error'),
    specStatus: $('#spec-status'),
    specRun: $('#spec-run'),
    noteModal: $('#note-modal'),
    newNoteFolder: $('#new-note-folder'),
    newNoteTitle: $('#new-note-title'),
    newNoteContent: $('#new-note-content'),
    newNoteError: $('#new-note-error'),
    newNoteSave: $('#new-note-save'),
    settingsModal: $('#settings-modal'),
    setKey: $('#set-key'),
    setKeyHint: $('#set-key-hint'),
    setTest: $('#set-test'),
    setModel: $('#set-model'),
    setFallbackHint: $('#set-fallback-hint'),
    setAutosend: $('#set-autosend'),
    setStartup: $('#set-startup'),
    setVaultPath: $('#set-vault-path'),
    setOpenVault: $('#set-open-vault'),
    setClaudeKey: $('#set-claude-key'),
    setClaudeHint: $('#set-claude-hint'),
    setClaudeTest: $('#set-claude-test'),
    setGeminiKey: $('#set-gemini-key'),
    setGeminiHint: $('#set-gemini-hint'),
    setGeminiTest: $('#set-gemini-test'),
    setProvider: $('#set-provider'),
    setProviderHint: $('#set-provider-hint'),
    setGroqReserve: $('#set-groq-reserve'),
    setLimite: $('#set-limite'),
    setCustos: $('#set-custos'),
    setConferente: $('#set-conferente'),
    thinkToggle: $('#think-toggle'),
    setError: $('#set-error'),
    setOk: $('#set-ok'),
    setSave: $('#set-save'),
    confirmModal: $('#confirm-modal'),
    toasts: $('#toasts'),
  };

  // =====================================================================
  // Feedback: toasts, offline, confirmação
  // =====================================================================
  function toast(message, kind = '', timeout = 3500) {
    const ic = kind === 'ok' ? 'check-circle' : kind === 'error' ? 'alert' : 'message';
    const t = el('div', { class: `toast ${kind}`, role: 'status' }, iconEl(ic), el('span', { text: message }));
    dom.toasts.append(t);
    setTimeout(() => {
      t.classList.add('leave');
      setTimeout(() => t.remove(), 220);
    }, timeout);
  }

  function setOffline(offline) {
    dom.offline.classList.toggle('hidden', !offline);
  }

  let confirmResolver = null;
  function confirmDialog(title, text, okLabel = 'Confirmar') {
    $('#confirm-title').textContent = title;
    $('#confirm-text').textContent = text;
    $('#confirm-ok').textContent = okLabel;
    openModal(dom.confirmModal);
    $('#confirm-ok').focus();
    return new Promise((resolve) => { confirmResolver = resolve; });
  }

  function settleConfirm(value) {
    closeModal(dom.confirmModal);
    if (confirmResolver) {
      const r = confirmResolver;
      confirmResolver = null;
      r(value);
    }
  }

  function setBtnLoading(btn, loading) {
    btn.classList.toggle('loading', loading);
    btn.disabled = loading;
  }

  function setFormMsg(node, msg) {
    node.replaceChildren();
    if (msg) node.append(iconEl(node.classList.contains('ok') ? 'check-circle' : 'alert'), el('span', { text: msg }));
    node.classList.toggle('hidden', !msg);
  }

  // =====================================================================
  // Modais e drawers
  // =====================================================================
  function openModal(modal) {
    modal.classList.add('open');
    modal.setAttribute('aria-hidden', 'false');
  }

  function closeModal(modal) {
    modal.classList.remove('open');
    modal.setAttribute('aria-hidden', 'true');
  }

  function isOpen(node) {
    return node.classList.contains('open');
  }

  function openDrawer(drawer) {
    const other = drawer === dom.noteDrawer ? dom.ocDrawer : dom.noteDrawer;
    if (isOpen(other)) other.classList.remove('open');
    drawer.classList.add('open');
    drawer.setAttribute('aria-hidden', 'false');
    if (drawer === dom.ocDrawer) {
      renderOcDrawer();
      pollOpencode();
    }
  }

  async function closeDrawer(drawer) {
    if (drawer === dom.noteDrawer && noteIsDirty()) {
      const ok = await confirmDialog('Descartar alterações?', 'Você editou esta nota e não salvou.', 'Descartar');
      if (!ok) return false;
    }
    drawer.classList.remove('open');
    drawer.setAttribute('aria-hidden', 'true');
    if (drawer === dom.noteDrawer) {
      state.note = null;
      highlightActiveNote();
    }
    if (drawer === dom.ocDrawer) scheduleOpencode();
    return true;
  }

  async function closeById(id) {
    const node = document.getElementById(id);
    if (!node) return;
    if (node.classList.contains('drawer')) await closeDrawer(node);
    else if (node === dom.confirmModal) settleConfirm(false);
    else closeModal(node);
  }

  // =====================================================================
  // Barra lateral e visões
  // =====================================================================
  function isNarrow() {
    return window.innerWidth <= 1000;
  }

  function setSidebarCollapsed(collapsed, persist = true) {
    dom.app.classList.toggle('sidebar-collapsed', collapsed);
    if (persist && !isNarrow()) lsSet(LS.sidebar, collapsed);
  }

  function collapseIfNarrow() {
    if (isNarrow()) setSidebarCollapsed(true, false);
  }

  function setView(view) {
    state.view = view === 'vault' ? 'vault' : 'chat';
    lsSet(LS.view, state.view);
    for (const seg of $$('.topbar .seg')) {
      const active = seg.dataset.view === state.view;
      seg.classList.toggle('active', active);
      seg.setAttribute('aria-selected', String(active));
    }
    dom.viewChat.classList.toggle('hidden', state.view !== 'chat');
    dom.viewVault.classList.toggle('hidden', state.view !== 'vault');
    dom.chatTitle.textContent = state.view === 'vault' ? '' : state.chatTitle;
    if (state.view === 'vault') {
      renderVaultView();
      if (state.vaultView.query) searchVaultView();
    } else {
      dom.input.focus();
    }
  }

  // =====================================================================
  // Configuração e status Groq
  // =====================================================================
  async function loadConfig() {
    try {
      state.config = await api('GET', '/api/config');
    } catch (_) {
      state.config = state.config || null;
    }
    updateGroqStatus();
    if (state.config) dom.vaultPathLabel.textContent = state.config.vault_path || 'Obsidian';
  }

  const PROVIDER_NAMES = { claude: 'Claude', gemini: 'Gemini', groq: 'Groq' };

  function updateGroqStatus(ai) {
    const info = ai || (state.config && state.config.ai) || { chain: [] };
    const chain = info.chain || [];
    const ok = chain.length > 0;
    dom.groqStatus.classList.toggle('warn', !ok);
    dom.groqStatusDot.className = `dot ${ok ? 'ok' : 'off'}`;
    dom.groqStatusText.textContent = ok ? (PROVIDER_NAMES[chain[0]] || 'Conectado') : 'Configurar';
    dom.groqStatus.title = ok
      ? `Conversa com ${chain.map((p) => PROVIDER_NAMES[p] || p).join(', depois ')}`
      : 'Clique para configurar uma chave de IA (Claude, Gemini ou Groq)';
  }

  async function heartbeat() {
    try {
      const h = await api('GET', '/api/health');
      if (state.config) {
        state.config.groq_key_configured = !!h.groq_configured;
        if (h.ai) state.config.ai = h.ai;
      }
      updateGroqStatus(h.ai);
    } catch (_) { /* setOffline já tratado */ }
  }

  // =====================================================================
  // Conversas (agrupadas por data)
  // =====================================================================
  async function loadChats() {
    try {
      const data = await api('GET', '/api/chats');
      state.chats = data.chats || [];
    } catch (_) {
      state.chats = state.chats || [];
    }
    renderChats();
  }

  function chatGroup(ts) {
    const startToday = new Date();
    startToday.setHours(0, 0, 0, 0);
    const t = Number(ts) || 0;
    if (t >= startToday.getTime()) return 'Hoje';
    if (t >= startToday.getTime() - 6 * 86400000) return 'Últimos 7 dias';
    return 'Anteriores';
  }

  function isActiveOc(status) {
    return ACTIVE_STATUSES.includes(status);
  }

  function chatItem(chat) {
    const isOc = chat.kind === 'opencode';
    const pinBtn = el('button', {
      class: `icon-btn${chat.pinned ? ' pinned' : ''}`, type: 'button',
      title: chat.pinned ? 'Desafixar' : 'Fixar no topo', 'aria-label': chat.pinned ? 'Desafixar' : 'Fixar no topo',
      html: icon('pushpin'),
      onclick: (ev) => { ev.stopPropagation(); togglePin(chat); },
    });
    const del = el('button', {
      class: 'icon-btn', type: 'button', title: isOc ? 'Excluir projeto' : 'Excluir conversa', 'aria-label': 'Excluir',
      html: icon('trash'),
      onclick: (ev) => { ev.stopPropagation(); deleteChat(chat); },
    });
    const status = isOc ? (isActiveOc(chat.oc_status) ? 'working' : (chat.oc_status || 'idle')) : null;
    return el('li', {
      class: `chat-item${isOc ? ' oc' : ''}${chat.id === state.chatId ? ' active' : ''}`,
      title: chat.title || 'Conversa',
      tabindex: '0',
      onclick: () => openChat(chat.id),
      onkeydown: (ev) => { if (ev.key === 'Enter') openChat(chat.id); },
    },
    isOc ? el('span', { class: 'chat-item-icon', html: icon('rocket', 14) }) : null,
    el('span', { class: 'chat-item-title', text: chat.title || 'Nova conversa' }),
    isOc ? el('span', { class: `dot ${status}`, title: STATUS_LABELS[status] || status }) : null,
    pinBtn, del);
  }

  function renderChats() {
    dom.chatGroups.replaceChildren();
    dom.pinnedList.replaceChildren();
    dom.projectList.replaceChildren();
    const q = normalize(state.sbQuery.trim());
    const chats = q ? state.chats.filter((c) => normalize(c.title).includes(q)) : state.chats;
    const pinned = chats.filter((c) => c.pinned);
    const projects = chats.filter((c) => !c.pinned && c.kind === 'opencode');
    const normal = chats.filter((c) => !c.pinned && c.kind !== 'opencode');
    for (const chat of pinned) dom.pinnedList.append(chatItem(chat));
    for (const chat of projects) dom.projectList.append(chatItem(chat));
    dom.pinnedSection.classList.toggle('hidden', !pinned.length);
    dom.projectsSection.classList.toggle('hidden', !projects.length);
    dom.chatListEmpty.textContent = q ? 'Nenhuma conversa encontrada.' : 'Nenhuma conversa ainda.';
    dom.chatListEmpty.classList.toggle('hidden', normal.length > 0);
    const groups = new Map([['Hoje', []], ['Últimos 7 dias', []], ['Anteriores', []]]);
    for (const chat of normal) groups.get(chatGroup(chat.updated_at)).push(chat);
    for (const [label, items] of groups) {
      if (!items.length) continue;
      const list = el('ul', { class: 'chat-list' });
      for (const chat of items) list.append(chatItem(chat));
      dom.chatGroups.append(el('h2', { class: 'group-title', text: label }), list);
    }
  }

  async function togglePin(chat) {
    try {
      const data = await api('PATCH', `/api/chats/${encodeURIComponent(chat.id)}`, { pinned: !chat.pinned });
      const idx = state.chats.findIndex((c) => c.id === chat.id);
      if (idx >= 0) state.chats[idx] = { ...state.chats[idx], ...data.chat };
      renderChats();
      loadChats();
    } catch (e) {
      toast(e.message, 'error');
    }
  }

  function setChatTitle(title) {
    state.chatTitle = title || '';
    if (state.view === 'chat') dom.chatTitle.textContent = state.chatTitle;
    document.title = title ? `${title} · Pegasus` : 'Pegasus';
  }

  function newChat() {
    stopChatLive();
    state.chatId = null;
    state.chatKind = 'chat';
    lsSet(LS.lastChat, null);
    dom.messages.replaceChildren();
    setChatTitle('');
    updateEmptyState();
    renderChats();
    setView('chat');
    collapseIfNarrow();
    dom.input.focus();
  }

  async function openChat(chatId, quiet = false) {
    try {
      const data = await api('GET', `/api/chats/${encodeURIComponent(chatId)}`);
      if (state.chatLive.chatId !== data.chat.id) stopChatLive();
      state.chatId = data.chat.id;
      state.chatKind = data.chat.kind === 'opencode' ? 'opencode' : 'chat';
      lsSet(LS.lastChat, state.chatId);
      dom.messages.replaceChildren();
      for (const msg of data.messages || []) dom.messages.append(renderMessage(msg));
      setChatTitle(data.chat.title);
      updateEmptyState();
      renderChats();
      if (!quiet) setView('chat');
      if (state.chatKind === 'opencode') {
        // Projeto OpenCode: composer segue no modo OpenCode com o agente do projeto (sem mudar a preferência salva)
        setMode('opencode');
        if (data.chat.opencode_agent) setOcAgent(data.chat.opencode_agent, false);
        startChatLive(state.chatId);
      } else if (state.mode === 'opencode') {
        setMode('rapido');
      }
      scrollToBottom(false);
      collapseIfNarrow();
    } catch (e) {
      if (!quiet) toast(e.message, 'error');
      if (e.status === 404) {
        lsSet(LS.lastChat, null);
        loadChats();
      }
    }
  }

  async function deleteChat(chat) {
    const ok = await confirmDialog('Excluir conversa?', `"${chat.title || 'Conversa'}" será removida do histórico. As notas do Vault não são apagadas.`, 'Excluir');
    if (!ok) return;
    try {
      await api('DELETE', `/api/chats/${encodeURIComponent(chat.id)}`);
      if (chat.id === state.chatLive.chatId) stopChatLive();
      if (chat.id === state.chatId) newChat();
      await loadChats();
      toast('Conversa excluída.');
    } catch (e) {
      toast(e.message, 'error');
    }
  }

  // =====================================================================
  // Feed de mensagens
  // =====================================================================
  function updateEmptyState() {
    const empty = dom.messages.children.length === 0;
    state.hasMessages = !empty;
    dom.viewChat.classList.toggle('empty', empty);
    dom.hero.classList.toggle('hidden', !empty);
    const target = empty ? dom.heroSlot : dom.dock;
    if (dom.composerWrap.parentElement !== target) {
      const hadFocus = document.activeElement === dom.input;
      target.append(dom.composerWrap);
      if (hadFocus) dom.input.focus();
    }
  }

  function scrollToBottom(smooth = true) {
    requestAnimationFrame(() => {
      dom.feedScroll.scrollTo({ top: dom.feedScroll.scrollHeight, behavior: smooth ? 'smooth' : 'auto' });
    });
  }

  function savedChip(action) {
    if (action.type === 'error' || !action.path) {
      return el('span', { class: 'saved-chip error' }, iconEl('alert'), el('span', { text: action.message || action.error || 'Ação não executada' }));
    }
    const verb = action.type === 'update_memory' ? 'Memória atualizada em'
      : action.type === 'update_note' ? 'Atualizado em' : 'Salvo em';
    const score = action.score !== undefined && action.score !== null ? ` · score ${Number(action.score).toFixed(2)}` : '';
    return el('button', {
      class: 'saved-chip', type: 'button', title: action.title || action.path,
      onclick: () => openNote(action.path),
    },
    iconEl('check'),
    el('span', { class: 'chip-path', text: `${verb} ${action.path}${score}` }),
    el('span', { class: 'chip-open', text: 'Abrir' }));
  }

  function actionButton(iconName, label, title, handler) {
    return el('button', { class: 'act-btn', type: 'button', title, onclick: handler }, iconEl(iconName), el('span', { text: label }));
  }

  function logoAvatar() {
    const img = el('img', { src: '/pegasus-logo.png', alt: '', width: '20', height: '20' });
    img.addEventListener('error', () => { img.remove(); });
    return el('div', { class: 'avatar' }, img);
  }

  function renderMessage(msg) {
    const isUser = msg.role === 'user';
    const wrap = el('div', { class: `msg ${isUser ? 'user' : 'assistant'}`, dataset: { id: msg.id || '' } });
    if (isUser) {
      wrap.append(el('div', { class: 'bubble', text: msg.content }));
    } else {
      const body = el('div', { class: 'assistant-body' }, el('div', { class: 'md', html: MD.render(msg.content) }));
      const metaBits = [fmtTime(msg.created_at), msg.model, msg.mode === 'avaliar' ? 'Avaliar & Decidir' : null,
        msg.meta && msg.meta.reasoning === 'longo' ? 'raciocínio longo' : null].filter(Boolean);
      if (metaBits.length) body.append(el('div', { class: 'msg-meta', text: metaBits.join(' · ') }));
      wrap.append(el('div', { class: 'assistant-row' }, logoAvatar(), body));
      const all = Array.isArray(msg.actions) ? msg.actions : [];
      const actions = all.filter((a) => a.type !== 'pending_update');
      const pending = all.filter((a) => a.type === 'pending_update');
      if (actions.length) wrap.append(el('div', { class: 'saved-chips' }, actions.map(savedChip)));
      const sources = (msg.meta && Array.isArray(msg.meta.sources)) ? msg.meta.sources : [];
      if (sources.length) {
        // Fontes citadas pelo modelo ([N1] notas, [S1] web), conferidas pelo Python contra o que foi enviado.
        const isWeb = (src) => src.tipo === 'web' && /^https?:\/\//i.test(src.url || '');
        wrap.append(el('div', { class: 'saved-chips sources' }, el('span', { class: 'sources-label', text: 'Fontes' }),
          sources.map((src) => isWeb(src)
            ? el('a', {
              class: 'saved-chip source web', href: src.url, target: '_blank', rel: 'noopener noreferrer', title: src.url,
            }, el('span', { class: 'chip-path', text: `[${src.id}] ${src.title || src.url}` }))
            : el('button', {
              class: 'saved-chip source', type: 'button', title: src.path, onclick: () => openNote(src.path),
            }, el('span', { class: 'chip-path', text: `[${src.id}] ${src.title || src.path}` })))));
      }
      for (const p of pending) wrap.append(pendingCard(msg, p));
    }
    const bar = el('div', { class: 'msg-actions' });
    bar.append(actionButton('inbox', 'Salvar na Inbox', 'Salvar este texto em 01-Inbox', (ev) => quickSave(msg, wrap, ev.currentTarget)));
    bar.append(actionButton('copy', 'Copiar', 'Copiar texto', async () => {
      toast((await copyText(msg.content)) ? 'Copiado.' : 'Não foi possível copiar.', '');
    }));
    if (!isUser) {
      if (ttsSupported()) {
        const listenBtn = actionButton('volume', 'Ouvir', 'Ler esta resposta em voz alta', () => toggleListen(msg.content, listenBtn));
        bar.append(listenBtn);
      }
      bar.append(actionButton('rocket', 'Enviar ao OpenCode', 'Gerar SPEC a partir desta resposta', () => {
        const paths = (msg.actions || [])
          .filter((a) => a.path && a.path !== MEMORY_PATH && a.type !== 'pending_update' && a.type !== 'error')
          .map((a) => a.path);
        openSpecModal({ notePaths: paths, chatExcerpt: msg.content });
      }));
    }
    wrap.append(bar);
    return wrap;
  }

  // ---------------------------------------------------------------------
  // Preview/diff antes de sobrescrever nota existente (pending_updates)
  // ---------------------------------------------------------------------
  const DIFF_MAX_LINES = 1500;
  const DIFF_CONTEXT = 2;

  function diffLines(oldText, newText) {
    const a = String(oldText || '').replace(/\r\n/g, '\n').split('\n');
    const b = String(newText || '').replace(/\r\n/g, '\n').split('\n');
    if (a.length > DIFF_MAX_LINES || b.length > DIFF_MAX_LINES) {
      return [...a.map((t) => ({ op: '-', text: t })), ...b.map((t) => ({ op: '+', text: t }))];
    }
    // LCS clássico (notas do Vault são pequenas; teto de linhas acima).
    const n = a.length;
    const m = b.length;
    const dp = Array.from({ length: n + 1 }, () => new Uint32Array(m + 1));
    for (let i = n - 1; i >= 0; i--) {
      for (let j = m - 1; j >= 0; j--) {
        dp[i][j] = a[i] === b[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
      }
    }
    const out = [];
    let i = 0;
    let j = 0;
    while (i < n && j < m) {
      if (a[i] === b[j]) { out.push({ op: ' ', text: a[i] }); i++; j++; }
      else if (dp[i + 1][j] >= dp[i][j + 1]) { out.push({ op: '-', text: a[i] }); i++; }
      else { out.push({ op: '+', text: b[j] }); j++; }
    }
    while (i < n) out.push({ op: '-', text: a[i++] });
    while (j < m) out.push({ op: '+', text: b[j++] });
    return out;
  }

  function renderDiff(oldText, newText) {
    const lines = diffLines(oldText, newText);
    const keep = lines.map((l, idx) => l.op !== ' ' || lines.slice(Math.max(0, idx - DIFF_CONTEXT), idx + DIFF_CONTEXT + 1).some((x) => x.op !== ' '));
    const box = el('div', { class: 'diff-view', role: 'region', 'aria-label': 'Diferenças' });
    let skipped = 0;
    const flushSkip = () => {
      if (skipped) box.append(el('div', { class: 'diff-line skip', text: `… ${skipped} linha${skipped > 1 ? 's' : ''} sem alteração` }));
      skipped = 0;
    };
    lines.forEach((l, idx) => {
      if (!keep[idx]) { skipped++; return; }
      flushSkip();
      const cls = l.op === '+' ? 'add' : l.op === '-' ? 'del' : 'ctx';
      box.append(el('div', { class: `diff-line ${cls}` }, el('span', { class: 'diff-op', text: l.op }), el('span', { class: 'diff-text', text: l.text || ' ' })));
    });
    flushSkip();
    const added = lines.filter((l) => l.op === '+').length;
    const removed = lines.filter((l) => l.op === '-').length;
    return { box, added, removed };
  }

  function pendingKey(msg, p) {
    return `${msg.id || 'novo'}|${p.path}`;
  }

  function pendingStatus(key) {
    const map = lsGet(LS.pending, {});
    return map && typeof map === 'object' ? map[key] || null : null;
  }

  function setPendingStatus(key, status) {
    const map = lsGet(LS.pending, {}) || {};
    map[key] = status;
    const keys = Object.keys(map);
    if (keys.length > 300) for (const k of keys.slice(0, keys.length - 300)) delete map[k];
    lsSet(LS.pending, map);
  }

  function pendingCard(msg, p) {
    const key = pendingKey(msg, p);
    const card = el('div', { class: 'pending-card' });
    const { box, added, removed } = renderDiff(p.old_content, p.new_content);
    const status = el('span', { class: 'pending-status' });
    const applyBtn = el('button', { class: 'btn primary', type: 'button' }, iconEl('check'), 'Aplicar alteração');
    const discardBtn = el('button', { class: 'btn ghost', type: 'button' }, iconEl('x'), 'Descartar');
    const actions = el('div', { class: 'pending-actions' }, status, el('div', { class: 'spacer' }), discardBtn, applyBtn);

    const settle = (kind) => {
      card.classList.add('settled', kind);
      applyBtn.remove();
      discardBtn.remove();
      status.replaceChildren(iconEl(kind === 'applied' ? 'check-circle' : 'x'),
        el('span', { text: kind === 'applied' ? 'Alteração aplicada no Vault' : 'Alteração descartada' }));
      if (kind === 'discarded') box.classList.add('hidden');
    };

    applyBtn.addEventListener('click', async () => {
      setBtnLoading(applyBtn, true);
      try {
        let current = null;
        try {
          current = (await api('GET', `/api/vault/note?path=${encodeURIComponent(p.path)}`)).content;
        } catch (e) {
          if (e.status !== 404) throw e;
        }
        if (current === null) {
          toast('A nota não existe mais no Vault. Nada foi aplicado.', 'error');
          return;
        }
        if (current !== p.old_content) {
          const ok = await confirmDialog('A nota mudou desde a proposta',
            `${p.path} foi editada depois desta sugestão. Aplicar vai substituir a versão atual inteira.`, 'Aplicar mesmo assim');
          if (!ok) return;
        }
        await api('PUT', '/api/vault/note', { path: p.path, content: p.new_content });
        setPendingStatus(key, 'applied');
        settle('applied');
        toast(`Nota atualizada: ${p.path}`, 'ok');
        loadTree();
        if (state.note && state.note.path === p.path && !noteIsDirty()) {
          state.note = null;
          openNote(p.path);
        }
      } catch (e) {
        toast(e.message, 'error');
      } finally {
        if (applyBtn.isConnected) setBtnLoading(applyBtn, false);
      }
    });
    discardBtn.addEventListener('click', () => {
      setPendingStatus(key, 'discarded');
      settle('discarded');
    });

    card.append(
      el('div', { class: 'pending-head' },
        iconEl('diff'),
        el('div', { class: 'pending-title' },
          el('span', { class: 'pending-kicker', text: 'Confirmar sobrescrita de nota' }),
          el('button', { class: 'pending-path', type: 'button', title: 'Abrir nota atual', text: p.path, onclick: () => openNote(p.path) })),
        el('span', { class: 'pending-count', text: `+${added} / -${removed}` })),
      box,
      actions,
    );
    const done = pendingStatus(key);
    if (done) settle(done);
    return card;
  }

  async function quickSave(msg, wrap, btn) {
    btn.disabled = true;
    try {
      const data = await api('POST', '/api/vault/quick-save', { content: msg.content, source: 'chat' });
      let chips = $('.saved-chips', wrap);
      if (!chips) {
        chips = el('div', { class: 'saved-chips' });
        wrap.insertBefore(chips, $('.msg-actions', wrap));
      }
      chips.append(savedChip({ type: 'create_note', path: data.path, title: data.title }));
      toast(`Salvo em ${data.path}`, 'ok');
      loadTree();
    } catch (e) {
      toast(e.message, 'error');
    } finally {
      btn.disabled = false;
    }
  }

  function typingIndicator(label) {
    return el('div', { class: 'msg assistant typing-msg' },
      el('div', { class: 'typing' },
        logoAvatar(),
        el('span', { class: 'typing-dots' }, el('i'), el('i'), el('i')),
        el('span', { text: label || (state.mode === 'avaliar' ? 'Lendo o Vault e montando a matriz' : 'Pensando') })));
  }

  // =====================================================================
  // Composer
  // =====================================================================
  function autosize() {
    dom.input.style.height = 'auto';
    dom.input.style.height = Math.min(dom.input.scrollHeight, 240) + 'px';
    updateSendState();
  }

  function updateSendState() {
    dom.sendBtn.disabled = state.sending || !dom.input.value.trim();
  }

  function setMode(mode) {
    state.mode = MODES.includes(mode) ? mode : 'rapido';
    lsSet(LS.mode, state.mode);
    for (const pill of $$('.mode-switch .mode-pill')) {
      const active = pill.dataset.mode === state.mode;
      pill.classList.toggle('active', active);
      pill.setAttribute('aria-checked', String(active));
    }
    dom.input.placeholder = MODE_PLACEHOLDERS[state.mode];
    dom.agentPicker.classList.toggle('hidden', state.mode !== 'opencode');
    if (state.mode !== 'opencode') closeAgentMenu();
    else renderAgentPicker();
  }

  // ---------------------------------------------------------------------
  // Mini-seletor de agente do OpenCode (modo "opencode" do composer)
  // ---------------------------------------------------------------------
  function agentById(id) {
    return state.agents.find((a) => a.id === id) || null;
  }

  function currentOcAgent() {
    return agentById(state.ocAgent) || agentById(OC_CHAT_DEFAULT_AGENT) || state.agents[0] || DEFAULT_AGENTS[0];
  }

  function setOcAgent(id, persist = true) {
    if (!agentById(id)) return;
    state.ocAgent = id;
    if (persist) lsSet(LS.ocAgent, id);
    renderAgentPicker();
  }

  function renderAgentPicker() {
    const agent = currentOcAgent();
    dom.agentBtnIcon.innerHTML = icon(AGENT_ICONS[agent.id] || 'bot', 14);
    dom.agentBtnLabel.textContent = agent.label || agent.id;
    dom.agentBtn.title = `Agente do OpenCode: ${agent.label || agent.id}${agent.role ? ` · ${agent.role}` : ''}`;
    if (!dom.agentMenu.classList.contains('hidden')) renderAgentMenu();
  }

  function renderAgentMenu() {
    dom.agentMenu.replaceChildren();
    const current = currentOcAgent();
    for (const a of state.agents) {
      const active = a.id === current.id;
      dom.agentMenu.append(el('button', {
        type: 'button', role: 'option', class: `agent-opt${active ? ' active' : ''}`,
        'aria-selected': String(active), dataset: { agent: a.id },
        onclick: () => { setOcAgent(a.id); closeAgentMenu(); dom.input.focus(); },
      },
      el('span', { class: 'agent-opt-icon', html: icon(AGENT_ICONS[a.id] || 'bot', 14) }),
      el('span', { class: 'agent-opt-main' },
        el('span', { class: 'agent-opt-name', text: a.label || a.id }),
        a.role ? el('span', { class: 'agent-opt-role', text: a.role }) : null),
      active ? el('span', { class: 'agent-opt-check', html: icon('check', 14) }) : null));
    }
  }

  function openAgentMenu() {
    renderAgentMenu();
    dom.agentMenu.classList.remove('hidden');
    dom.agentBtn.setAttribute('aria-expanded', 'true');
    const active = $('.agent-opt.active', dom.agentMenu) || $('.agent-opt', dom.agentMenu);
    if (active) active.focus();
  }

  function closeAgentMenu() {
    dom.agentMenu.classList.add('hidden');
    dom.agentBtn.setAttribute('aria-expanded', 'false');
  }

  function handleAgentMenuKey(ev) {
    const opts = $$('.agent-opt', dom.agentMenu);
    const idx = opts.indexOf(document.activeElement);
    if (ev.key === 'ArrowDown' || ev.key === 'ArrowUp') {
      ev.preventDefault();
      const delta = ev.key === 'ArrowDown' ? 1 : -1;
      const next = opts[(idx + delta + opts.length) % opts.length];
      if (next) next.focus();
    } else if (ev.key === 'Escape' || ev.key === 'Tab') {
      if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); }
      closeAgentMenu();
      dom.agentBtn.focus();
    }
  }

  function renderPinned() {
    dom.pinnedChips.replaceChildren();
    dom.pinnedChips.classList.toggle('hidden', state.pinned.length === 0);
    for (const note of state.pinned) {
      dom.pinnedChips.append(el('span', { class: 'pin-chip', title: note.path },
        el('span', { class: 'pin-label', onclick: () => openNote(note.path) }, iconEl('pin'), el('span', { text: note.title })),
        el('button', {
          type: 'button', title: 'Desafixar', 'aria-label': 'Desafixar', html: icon('x', 14),
          onclick: () => unpinNote(note.path),
        })));
    }
  }

  function pinNote(path, title) {
    if (state.pinned.some((n) => n.path === path)) {
      toast('Esta nota já está fixada.');
      return;
    }
    state.pinned.push({ path, title: title || path.split('/').pop() });
    renderPinned();
    toast('Nota fixada: vai no contexto da próxima mensagem.');
  }

  function unpinNote(path) {
    state.pinned = state.pinned.filter((n) => n.path !== path);
    renderPinned();
  }

  // ---------------------------------------------------------------------
  // Autocomplete @nota no composer (fixa a nota em pinned_notes)
  // ---------------------------------------------------------------------
  const mention = { open: false, start: -1, end: -1, items: [], index: 0 };
  const MENTION_RE = /(^|\s)@([^\s@]{0,60})$/;

  function mentionCandidates(query) {
    const q = normalize(query);
    const notes = allTreeNotes().sort((x, y) => (y.updated_at || 0) - (x.updated_at || 0));
    const hits = q ? notes.filter((n) => normalize(`${n.title} ${n.path}`).includes(q)) : notes;
    return hits.slice(0, 8);
  }

  function closeMention() {
    mention.open = false;
    mention.items = [];
    dom.mentionPop.classList.add('hidden');
    dom.mentionPop.replaceChildren();
    dom.input.removeAttribute('aria-activedescendant');
  }

  function renderMention() {
    dom.mentionPop.replaceChildren();
    if (!mention.items.length) {
      dom.mentionPop.append(el('div', { class: 'mention-empty', text: state.tree ? 'Nenhuma nota encontrada.' : 'Carregando o Vault…' }));
    }
    mention.items.forEach((n, idx) => {
      const item = el('div', {
        class: `mention-item${idx === mention.index ? ' active' : ''}`, role: 'option', id: `mention-${idx}`,
        'aria-selected': String(idx === mention.index), title: n.path,
        onmousedown: (ev) => { ev.preventDefault(); chooseMention(idx); },
        onmousemove: () => { if (mention.index !== idx) { mention.index = idx; renderMention(); } },
      },
      iconEl(FOLDER_ICONS[n.folder] || 'file'),
      el('div', { class: 'mention-main' },
        el('span', { class: 'mention-title', text: n.title || n.filename }),
        el('span', { class: 'mention-path', text: n.path })));
      dom.mentionPop.append(item);
    });
    dom.mentionPop.prepend(el('div', { class: 'mention-head' }, iconEl('at'), el('span', { text: 'Fixar nota do Vault no contexto' })));
    dom.mentionPop.classList.remove('hidden');
    if (mention.items.length) dom.input.setAttribute('aria-activedescendant', `mention-${mention.index}`);
    const active = $('.mention-item.active', dom.mentionPop);
    if (active) active.scrollIntoView({ block: 'nearest' });
  }

  function updateMention() {
    const caret = dom.input.selectionStart;
    if (caret !== dom.input.selectionEnd) { closeMention(); return; }
    const before = dom.input.value.slice(0, caret);
    const m = before.match(MENTION_RE);
    if (!m) { closeMention(); return; }
    if (!state.tree) loadTree().then(() => { if (mention.open) updateMention(); });
    const query = m[2];
    const wasOpen = mention.open;
    mention.open = true;
    mention.start = caret - query.length - 1;
    mention.end = caret;
    mention.items = mentionCandidates(query);
    if (!wasOpen || mention.index >= mention.items.length) mention.index = 0;
    renderMention();
  }

  function chooseMention(idx) {
    const note = mention.items[idx];
    if (!note) return;
    const v = dom.input.value;
    let before = v.slice(0, mention.start);
    let after = v.slice(mention.end);
    if (before.endsWith(' ') && after.startsWith(' ')) after = after.slice(1);
    dom.input.value = before + after;
    const pos = before.length;
    closeMention();
    dom.input.focus();
    dom.input.setSelectionRange(pos, pos);
    autosize();
    pinNote(note.path, note.title || note.filename);
  }

  function handleMentionKey(ev) {
    if (!mention.open) return false;
    if (ev.key === 'ArrowDown' || ev.key === 'ArrowUp') {
      ev.preventDefault();
      if (mention.items.length) {
        const delta = ev.key === 'ArrowDown' ? 1 : -1;
        mention.index = (mention.index + delta + mention.items.length) % mention.items.length;
        renderMention();
      }
      return true;
    }
    if ((ev.key === 'Enter' || ev.key === 'Tab') && !ev.shiftKey && mention.items.length) {
      ev.preventDefault();
      chooseMention(mention.index);
      return true;
    }
    if (ev.key === 'Escape') {
      ev.preventDefault();
      ev.stopPropagation();
      closeMention();
      return true;
    }
    return false;
  }

  function renderSendError(e, text, userEl, retry) {
    const errBox = el('div', { class: 'msg assistant' });
    const box = el('div', { class: 'msg-error' }, el('span', { class: 'err-text' }, iconEl('alert'), el('span', { text: e.message })));
    if (e.code === 'groq_key_missing' || e.code === 'groq_unauthorized') {
      box.append(el('button', { class: 'btn', type: 'button', onclick: openSettings }, iconEl('key'), 'Configurar chave'));
    }
    box.append(el('button', {
      class: 'btn', type: 'button',
      onclick: () => {
        errBox.remove();
        userEl.remove();
        updateEmptyState();
        retry(text);
      },
    }, iconEl('refresh'), 'Tentar novamente'));
    box.append(el('button', {
      class: 'btn ghost', type: 'button',
      onclick: () => {
        errBox.remove();
        userEl.remove();
        updateEmptyState();
        dom.input.value = text;
        autosize();
        dom.input.focus();
      },
    }, iconEl('pen'), 'Editar'));
    errBox.append(box);
    dom.messages.append(errBox);
    updateEmptyState();
    scrollToBottom();
  }

  // ---------------------------------------------------------------------
  // Chat contínuo com o OpenCode (sessão vinculada ao chat kind='opencode')
  // ---------------------------------------------------------------------
  function stopChatLive() {
    clearTimeout(state.chatLive.timer);
    if (state.chatLive.node) state.chatLive.node.remove();
    state.chatLive = { chatId: null, timer: null, node: null };
  }

  function startChatLive(chatId) {
    if (state.chatLive.chatId === chatId && state.chatLive.timer) return;
    clearTimeout(state.chatLive.timer);
    state.chatLive.chatId = chatId;
    pollChatLive(chatId);
  }

  function scheduleChatLive(chatId) {
    clearTimeout(state.chatLive.timer);
    state.chatLive.timer = setTimeout(() => pollChatLive(chatId), CHAT_LIVE_MS);
  }

  function liveBlock(data) {
    const agent = agentById(data.agent);
    const agentLabel = agent ? (agent.label || agent.id) : (data.agent || 'OpenCode');
    const others = (data.active_agents || []).filter((a) => a !== agentLabel);
    const head = el('div', { class: 'oc-live-head' },
      el('span', { class: 'dot working' }),
      el('span', { class: 'oc-live-title', text: 'OpenCode trabalhando' }),
      el('span', { class: 'sep', text: '·' }),
      el('span', { text: `Agente: ${agentLabel}` }),
      others.length ? el('span', { class: 'sep', text: '·' }) : null,
      others.length ? el('span', { text: `Ativos: ${others.join(', ')}` }) : null,
      el('span', { class: 'sep', text: '·' }),
      el('span', { text: fmtDuration(data.duration_sec || 0) }));
    const partial = String(data.partial_text || '').trim();
    const preview = partial
      ? el('div', { class: 'oc-live-preview md', html: MD.render(partial) })
      : el('div', { class: 'oc-live-preview empty', text: 'Aguardando o primeiro texto da resposta.' });
    const alerts = (data.alerts || []).length
      ? el('div', { class: 'oc-live-alerts' }, data.alerts.map((a) => el('span', { text: a.message })))
      : null;
    const actions = el('div', { class: 'oc-live-actions' },
      el('button', {
        class: 'btn', type: 'button',
        onclick: () => {
          state.oc.selectedRun = data.run_id || null;
          openDrawer(dom.ocDrawer);
          pollOpencode();
        },
      }, iconEl('clock'), 'Ver agentes ao vivo'));
    const body = el('div', { class: 'assistant-body' }, el('div', { class: 'oc-live' }, head, preview, alerts, actions));
    return el('div', { class: 'msg assistant oc-live-msg', dataset: { runId: data.run_id || '' } },
      el('div', { class: 'assistant-row' }, logoAvatar(), body));
  }

  function hasMessageEl(id) {
    return !!id && $$('.msg', dom.messages).some((n) => n.dataset.id === id);
  }

  async function pollChatLive(chatId) {
    if (state.chatId !== chatId || state.chatLive.chatId !== chatId) return;
    let data;
    try {
      data = await api('GET', `/api/opencode/chat/${encodeURIComponent(chatId)}/live`);
    } catch (e) {
      if (e.status === 404 || e.status === 501) { stopChatLive(); return; }
      scheduleChatLive(chatId);
      return;
    }
    if (state.chatId !== chatId || state.chatLive.chatId !== chatId) return;
    if (data.status === 'working') {
      const atBottom = dom.feedScroll.scrollHeight - dom.feedScroll.scrollTop - dom.feedScroll.clientHeight < 80;
      const node = liveBlock(data);
      if (state.chatLive.node && state.chatLive.node.isConnected) state.chatLive.node.replaceWith(node);
      else dom.messages.append(node);
      state.chatLive.node = node;
      updateEmptyState();
      if (atBottom) scrollToBottom(false);
      if (!hasActiveRun()) pollOpencode();
      scheduleChatLive(chatId);
      return;
    }
    // terminou: a resposta completa já foi gravada no histórico; recarrega o feed se ela ainda não aparece
    const replyId = data.reply_message_id;
    stopChatLive();
    if (replyId && !hasMessageEl(replyId)) {
      await openChat(chatId, true);
      scrollToBottom();
    }
    loadChats();
    pollOpencode();
  }

  async function sendOpencodeMission(text, fromInput) {
    if (state.view !== 'chat') setView('chat');
    state.sending = true;
    updateSendState();
    setThinking(true);
    const agent = currentOcAgent();
    const pinned = state.pinned.slice();
    const continuing = state.chatKind === 'opencode' && !!state.chatId;

    const userEl = renderMessage({ role: 'user', content: text, mode: 'opencode', created_at: Date.now(), actions: [] });
    if (!continuing) {
      // nova missão vira um projeto OpenCode próprio na sidebar
      stopChatLive();
      dom.messages.replaceChildren();
    }
    dom.messages.append(userEl);
    const typing = typingIndicator('Enviando ao OpenCode');
    dom.messages.append(typing);
    updateEmptyState();
    scrollToBottom();
    if (fromInput) {
      dom.input.value = '';
      autosize();
    }
    closeMention();
    closeAgentMenu();

    try {
      if (!state.config) await loadConfig();
      const data = await api('POST', '/api/opencode/chat', {
        chat_id: continuing ? state.chatId : null,
        message: text,
        agent: agent.id,
        pinned_notes: pinned.map((n) => n.path),
        workdir: (state.config && state.config.opencode_workdir) || '',
      });
      typing.remove();
      state.chatId = data.chat.id;
      state.chatKind = 'opencode';
      lsSet(LS.lastChat, state.chatId);
      if (data.user_message && data.user_message.id) userEl.dataset.id = data.user_message.id;
      setChatTitle(data.chat.title);
      state.pinned = [];
      renderPinned();
      state.oc.available = true;
      state.oc.selectedRun = data.run_id || null;
      stopChatLive();
      startChatLive(state.chatId);
      loadChats();
      pollOpencode();
    } catch (e) {
      typing.remove();
      if (e.status === 501) state.oc.available = false;
      renderSendError(e, text, userEl, (t) => sendOpencodeMission(t, false));
    } finally {
      state.sending = false;
      setThinking(false);
      updateSendState();
    }
  }

  async function sendMessage(textOverride, opts = {}) {
    const text = String(textOverride ?? dom.input.value).trim();
    const mode = opts.mode || state.mode;
    if (!text || state.sending) return null;
    if (mode === 'opencode') {
      await sendOpencodeMission(text, textOverride === undefined);
      return null;
    }
    if (state.view !== 'chat') setView('chat');
    state.sending = true;
    updateSendState();
    setThinking(true);

    const userEl = renderMessage({ role: 'user', content: text, mode, created_at: Date.now(), actions: [] });
    dom.messages.append(userEl);
    const typing = typingIndicator();
    dom.messages.append(typing);
    updateEmptyState();
    scrollToBottom();
    if (textOverride === undefined) {
      dom.input.value = '';
      autosize();
    }
    closeMention();

    let live = null;
    try {
      // Streaming: o texto aparece enquanto o modelo escreve; o evento final traz a mensagem gravada.
      let acc = '';
      let frame = 0;
      const paint = () => {
        frame = 0;
        if (!live) {
          live = renderMessage({ role: 'assistant', content: acc, created_at: Date.now(), actions: [] });
          live.classList.add('streaming');
          typing.remove();
          dom.messages.append(live);
        } else {
          // Atualiza só o texto (recriar o nó a cada pedaço reiniciaria a animação de entrada).
          const md = live.querySelector('.md');
          if (md) md.innerHTML = MD.render(acc);
        }
        scrollToBottom();
      };
      const data = await streamChat({
        chat_id: state.chatId,
        message: text,
        mode,
        pinned_notes: state.pinned.map((n) => n.path),
        ...(state.thinkMore ? { raciocinio: 'longo' } : {}),
      }, (piece) => {
        acc += piece;
        if (!frame) frame = requestAnimationFrame(paint);
      }, (status) => {
        // Andamento da pesquisa na web (Fase 2): mostra no indicador "Pensando".
        const label = typing.querySelector('.typing > span:last-child');
        if (label) label.textContent = status;
        if (!typing.isConnected) dom.messages.append(typing);
        scrollToBottom();
      });
      if (frame) cancelAnimationFrame(frame);
      typing.remove();
      state.chatId = data.chat_id;
      lsSet(LS.lastChat, state.chatId);
      if (data.user_message_id) userEl.dataset.id = data.user_message_id;
      setChatTitle(data.chat_title);
      const finalNode = renderMessage(data.assistant_message);
      if (live) {
        finalNode.classList.add('no-anim');  // já estava na tela: troca sem piscar
        live.replaceWith(finalNode);
      } else dom.messages.append(finalNode);
      live = null;
      state.pinned = [];
      renderPinned();
      scrollToBottom();
      loadChats();
      if ((data.assistant_message.actions || []).some((a) => a.path)) loadTree();
      return data.assistant_message;
    } catch (e) {
      typing.remove();
      if (live) live.remove();
      renderSendError(e, text, userEl, (t) => sendMessage(t, opts));
      return null;
    } finally {
      state.sending = false;
      setThinking(false);
      updateSendState();
    }
  }

  // POST /api/chat/stream (Server-Sent Events): chama onDelta a cada pedaço e devolve o evento "done".
  async function streamChat(body, onDelta, onStatus) {
    let res;
    try {
      res = await fetch('/api/chat/stream', {
        method: 'POST', cache: 'no-store',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
    } catch (_) {
      setOffline(true);
      throw new ApiError('Servidor do Pegasus indisponível. Ele está rodando?', 0, 'offline');
    }
    setOffline(false);
    if (!res.ok || !res.body) {
      let data = null;
      try { data = await res.json(); } catch (_) { data = null; }
      throw new ApiError((data && data.error) || `Erro HTTP ${res.status}`, res.status, data && data.code);
    }
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buf = '';
    let done = null;
    for (;;) {
      const { value, done: end } = await reader.read();
      if (value) buf += decoder.decode(value, { stream: true });
      let idx;
      while ((idx = buf.indexOf('\n\n')) >= 0) {
        const chunk = buf.slice(0, idx);
        buf = buf.slice(idx + 2);
        const line = chunk.split('\n').find((l) => l.startsWith('data: '));
        if (!line) continue;
        let ev;
        try { ev = JSON.parse(line.slice(6)); } catch (_) { continue; }
        if (ev.type === 'delta') onDelta(ev.text || '');
        else if (ev.type === 'status') { if (onStatus) onStatus(ev.text || ''); }
        else if (ev.type === 'done') done = ev;
        else if (ev.type === 'error') throw new ApiError(ev.error || 'Falha na resposta.', ev.status || 500, ev.code);
      }
      if (end) break;
    }
    if (!done) throw new ApiError('A resposta foi interrompida. Tente de novo.', 0, 'stream_cut');
    return done;
  }

  function handleQuickChip(kind) {
    if (kind === 'capturar') {
      setMode('rapido');
      dom.input.value = 'Anota essa ideia: ';
      autosize();
      dom.input.focus();
      dom.input.setSelectionRange(dom.input.value.length, dom.input.value.length);
    } else if (kind === 'avaliar') {
      setMode('avaliar');
      sendMessage('Avalie as ideias da minha Inbox com Retorno, Velocidade e Esforço, compare as opções e grave as avaliações e a decisão no Vault.');
    } else if (kind === 'opencode') {
      openSpecModal({});
    }
  }

  // =====================================================================
  // Microfone (MediaRecorder -> /api/transcribe)
  // =====================================================================
  const rec = { recorder: null, stream: null, chunks: [], startedAt: 0, timer: null, busy: false, mime: '' };
  const MAX_REC_MS = 10 * 60 * 1000;

  function pickMime() {
    const types = ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus', 'audio/mp4'];
    if (typeof MediaRecorder === 'undefined' || !MediaRecorder.isTypeSupported) return '';
    return types.find((t) => MediaRecorder.isTypeSupported(t)) || '';
  }

  function micErrorMessage(err) {
    switch (err && err.name) {
      case 'NotAllowedError':
      case 'SecurityError':
        return 'Permissão do microfone negada. Libere o acesso (ícone de cadeado na janela ou Configurações do Windows > Privacidade > Microfone).';
      case 'NotFoundError':
      case 'OverconstrainedError':
        return 'Nenhum microfone encontrado. Conecte um microfone e tente de novo.';
      case 'NotReadableError':
      case 'AbortError':
        return 'O microfone está em uso por outro aplicativo.';
      default:
        return 'Não foi possível acessar o microfone.';
    }
  }

  function setMicIcon(name) {
    dom.micBtn.innerHTML = icon(name);
  }

  // ---------------------------------------------------------------------
  // Pulso neon reativo à voz (Web Audio API nativa: AnalyserNode + RMS)
  // ---------------------------------------------------------------------
  const meter = { ctx: null, source: null, analyser: null, buf: null, raf: 0, level: 0 };

  function voiceTargets() {
    return [dom.emblem, dom.micBtn, dom.vlRing].filter(Boolean);
  }

  function setVoiceLevel(level) {
    const v = level.toFixed(3);
    for (const node of voiceTargets()) node.style.setProperty('--voice-level', v);
  }

  function startVoiceMeter(stream) {
    stopVoiceMeter();
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx || !stream) return;
    try {
      meter.ctx = new Ctx();
      meter.source = meter.ctx.createMediaStreamSource(stream);
      meter.analyser = meter.ctx.createAnalyser();
      meter.analyser.fftSize = 256;
      meter.analyser.smoothingTimeConstant = 0.78;
      meter.source.connect(meter.analyser);
      meter.buf = new Float32Array(meter.analyser.fftSize);
      if (meter.ctx.state === 'suspended') meter.ctx.resume().catch(() => {});
    } catch (_) {
      stopVoiceMeter();
      return;
    }
    const tick = () => {
      if (!meter.analyser) return;
      meter.analyser.getFloatTimeDomainData(meter.buf);
      let sum = 0;
      for (let i = 0; i < meter.buf.length; i++) sum += meter.buf[i] * meter.buf[i];
      const rms = Math.sqrt(sum / meter.buf.length);
      // -55 dBFS (silêncio) -> 0 ; -12 dBFS (voz forte) -> 1
      const db = 20 * Math.log10(rms || 1e-8);
      const target = Math.min(1, Math.max(0, (db + 55) / 43));
      meter.level += (target - meter.level) * (target > meter.level ? 0.35 : 0.12);
      setVoiceLevel(meter.level);
      meter.raf = requestAnimationFrame(tick);
    };
    meter.raf = requestAnimationFrame(tick);
  }

  function stopVoiceMeter() {
    if (meter.raf) cancelAnimationFrame(meter.raf);
    meter.raf = 0;
    try { if (meter.source) meter.source.disconnect(); } catch (_) { /* já desconectado */ }
    try { if (meter.analyser) meter.analyser.disconnect(); } catch (_) { /* já desconectado */ }
    if (meter.ctx) {
      const ctx = meter.ctx;
      try { if (ctx.state !== 'closed') ctx.close().catch(() => {}); } catch (_) { /* ignora */ }
    }
    meter.ctx = null;
    meter.source = null;
    meter.analyser = null;
    meter.buf = null;
    meter.level = 0;
    setVoiceLevel(0);
  }

  let thinkingCount = 0;
  function setThinking(on) {
    thinkingCount = Math.max(0, thinkingCount + (on ? 1 : -1));
    const active = thinkingCount > 0;
    for (const node of voiceTargets()) node.classList.toggle('thinking', active);
  }

  function setRecordingUi(on) {
    dom.micBtn.classList.toggle('recording', on);
    dom.composer.classList.toggle('recording', on);
    if (dom.emblem) dom.emblem.classList.toggle('recording', on);
    dom.recIndicator.classList.toggle('hidden', !on);
    dom.micBtn.title = on ? 'Parar e transcrever' : 'Gravar voz';
    dom.micBtn.setAttribute('aria-label', dom.micBtn.title);
    setMicIcon(on ? 'stop' : 'mic');
    if (!on) dom.recTimer.textContent = '00:00';
  }

  function stopStream() {
    stopVoiceMeter();
    if (rec.stream) {
      rec.stream.getTracks().forEach((t) => t.stop());
      rec.stream = null;
    }
  }

  async function toggleMic() {
    if (rec.busy || vl.active || vl.starting) return;
    if (rec.recorder && rec.recorder.state === 'recording') {
      stopRecording();
      return;
    }
    await startRecording();
  }

  async function startRecording() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || typeof MediaRecorder === 'undefined') {
      toast('Este navegador não suporta gravação de áudio.', 'error');
      return;
    }
    if (state.config && !state.config.groq_key_configured) {
      toast('Configure a chave Groq para transcrever sua voz.', 'error');
      openSettings();
      return;
    }
    rec.busy = true;
    try {
      rec.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    } catch (err) {
      rec.busy = false;
      toast(micErrorMessage(err), 'error', 6000);
      return;
    }
    rec.mime = pickMime();
    try {
      rec.recorder = new MediaRecorder(rec.stream, rec.mime ? { mimeType: rec.mime } : undefined);
    } catch (_) {
      stopStream();
      rec.busy = false;
      toast('Não foi possível iniciar a gravação.', 'error');
      return;
    }
    rec.chunks = [];
    rec.recorder.ondataavailable = (ev) => { if (ev.data && ev.data.size) rec.chunks.push(ev.data); };
    rec.recorder.onstop = onRecordingStop;
    rec.recorder.onerror = () => {
      toast('Erro durante a gravação.', 'error');
      try { rec.recorder.stop(); } catch (_) { /* já parado */ }
    };
    rec.recorder.start(250);
    rec.startedAt = Date.now();
    rec.busy = false;
    setRecordingUi(true);
    startVoiceMeter(rec.stream);
    rec.timer = setInterval(() => {
      const elapsed = Date.now() - rec.startedAt;
      const s = Math.floor(elapsed / 1000);
      dom.recTimer.textContent = `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
      if (elapsed >= MAX_REC_MS) {
        toast('Limite de 10 minutos atingido. Transcrevendo.');
        stopRecording();
      }
    }, 250);
  }

  function stopRecording() {
    clearInterval(rec.timer);
    rec.timer = null;
    try {
      if (rec.recorder && rec.recorder.state !== 'inactive') rec.recorder.stop();
    } catch (_) {
      onRecordingStop();
    }
  }

  async function onRecordingStop() {
    clearInterval(rec.timer);
    rec.timer = null;
    const duration = Date.now() - rec.startedAt;
    const mime = ((rec.recorder && rec.recorder.mimeType) || rec.mime || 'audio/webm').split(';')[0].trim() || 'audio/webm';
    rec.recorder = null;
    stopStream();
    setRecordingUi(false);
    const blob = new Blob(rec.chunks, { type: mime });
    rec.chunks = [];
    if (duration < 700 || blob.size < 500) {
      toast('Gravação muito curta. Fale por pelo menos 1 segundo.', 'error');
      return;
    }
    const ext = mime.includes('ogg') ? 'ogg' : mime.includes('mp4') ? 'm4a' : mime.includes('wav') ? 'wav' : 'webm';
    rec.busy = true;
    dom.micBtn.classList.add('busy');
    dom.micBtn.disabled = true;
    setMicIcon('loader');
    setThinking(true);
    const prevPlaceholder = dom.input.placeholder;
    dom.input.placeholder = 'Transcrevendo sua voz';
    try {
      const data = await api('POST', '/api/transcribe', blob, { contentType: mime, filename: `gravacao.${ext}` });
      const text = String(data.text || '').trim();
      if (!text) {
        toast('Não entendi nada na gravação. Tente falar mais perto do microfone.', 'error');
        return;
      }
      const current = dom.input.value.trimEnd();
      dom.input.value = current ? `${current} ${text}` : text;
      autosize();
      dom.input.focus();
      if (state.config && state.config.auto_send_voice) sendMessage();
    } catch (e) {
      toast(e.message, 'error', 6000);
      if (e.code === 'groq_key_missing' || e.code === 'groq_unauthorized') openSettings();
    } finally {
      setThinking(false);
      rec.busy = false;
      dom.micBtn.classList.remove('busy');
      dom.micBtn.disabled = false;
      setMicIcon('mic');
      dom.input.placeholder = prevPlaceholder;
    }
  }

  // =====================================================================
  // Leitura em voz alta (speechSynthesis nativo, PT-BR)
  // =====================================================================
  const tts = { token: 0, onStop: null };

  function ttsSupported() {
    return 'speechSynthesis' in window && typeof window.SpeechSynthesisUtterance !== 'undefined';
  }

  function pickVoice() {
    let voices = [];
    try { voices = window.speechSynthesis.getVoices() || []; } catch (_) { return null; }
    const pt = voices.filter((v) => /^pt([-_]|$)/i.test(v.lang || ''));
    if (!pt.length) return null;
    const rank = (v) => (/^pt[-_]br$/i.test(v.lang) ? 100 : 0)
      + (/natural|neural|online/i.test(v.name) ? 50 : 0)
      + (/microsoft/i.test(v.name) ? 10 : 0);
    return pt.slice().sort((a, b) => rank(b) - rank(a))[0];
  }

  if (ttsSupported()) {
    // As vozes carregam de forma assíncrona no Chromium/Edge.
    try { window.speechSynthesis.addEventListener('voiceschanged', () => { pickVoice(); }); } catch (_) { /* ignora */ }
  }

  function cleanForSpeech(markdown) {
    let t = stripFrontmatter(String(markdown || '')).replace(/\r\n/g, '\n');
    t = t.replace(/```[\s\S]*?```/g, '\nTrecho de código omitido.\n');
    t = t.replace(/(?:^[ \t]*\|.*\|[ \t]*(?:\n|$))+/gm, (blk) => {
      const rows = blk.trim().split('\n').filter((r) => !/^[\s:|-]+$/.test(r)).length;
      const data = Math.max(0, rows - 1);
      return `\nTabela com ${data} linha${data === 1 ? '' : 's'} omitida.\n`;
    });
    t = t.replace(/!\[([^\]]*)\]\([^)]*\)/g, '$1');
    t = t.replace(/\[\[([^\]|]+\|)?([^\]]+)\]\]/g, (_, __, name) => String(name).split('/').pop());
    t = t.replace(/\[([^\]]+)\]\([^)]*\)/g, '$1');
    t = t.replace(/https?:\/\/\S+/g, 'link');
    t = t.replace(/<[^>]+>/g, ' ');
    const lines = t.split('\n').map((line) => {
      let l = line.replace(/^\s{0,3}#{1,6}\s*/, '').replace(/^\s*>\s?/, '').replace(/^\s*[-*+]\s+/, '').replace(/^\s*\d+[.)]\s+/, '');
      if (/^\s*([-*_])\1{2,}\s*$/.test(l)) return '';
      l = l.replace(/`([^`]*)`/g, '$1').replace(/(\*\*|__|~~|\*)/g, '').trim();
      if (l && !/[.!?:;…]$/.test(l)) l += '.';
      return l;
    });
    return lines.filter(Boolean).join('\n').replace(/[ \t]+/g, ' ').trim();
  }

  function chunkForSpeech(text) {
    const parts = text.split(/(?<=[.!?…])\s+|\n+/).map((p) => p.trim()).filter(Boolean);
    const chunks = [];
    let cur = '';
    for (const part of parts) {
      if (cur && (cur.length + part.length + 1) > 200) { chunks.push(cur); cur = part; }
      else cur = cur ? `${cur} ${part}` : part;
    }
    if (cur) chunks.push(cur);
    return chunks;
  }

  function stopSpeaking() {
    tts.token++;
    if (ttsSupported()) { try { window.speechSynthesis.cancel(); } catch (_) { /* ignora */ } }
    const cb = tts.onStop;
    tts.onStop = null;
    if (cb) cb();
  }

  function speakText(rawMarkdown, { onEnd, onError, onStop } = {}) {
    stopSpeaking();
    const done = (fn, arg) => { tts.onStop = null; if (fn) fn(arg); };
    if (!ttsSupported()) {
      setTimeout(() => done(onError, new Error('Leitura em voz alta indisponível.')), 0);
      return false;
    }
    const chunks = chunkForSpeech(cleanForSpeech(rawMarkdown));
    const my = ++tts.token;
    tts.onStop = onStop || null;
    if (!chunks.length) {
      setTimeout(() => { if (tts.token === my) done(onEnd); }, 0);
      return true;
    }
    const voice = pickVoice();
    const next = (i) => {
      if (tts.token !== my) return;
      if (i >= chunks.length) { done(onEnd); return; }
      const u = new window.SpeechSynthesisUtterance(chunks[i]);
      u.lang = (voice && voice.lang) || 'pt-BR';
      if (voice) u.voice = voice;
      u.rate = 1;
      u.onend = () => next(i + 1);
      u.onerror = (ev) => {
        if (tts.token !== my) return;
        if (ev && (ev.error === 'canceled' || ev.error === 'interrupted')) return;
        done(onError, new Error('Falha na leitura em voz alta.'));
      };
      try { window.speechSynthesis.speak(u); } catch (e) { done(onError, e); }
    };
    next(0);
    return true;
  }

  function setListenState(btn, on) {
    btn.dataset.speaking = on ? '1' : '';
    btn.title = on ? 'Parar a leitura' : 'Ler esta resposta em voz alta';
    btn.replaceChildren(iconEl(on ? 'stop' : 'volume'), el('span', { text: on ? 'Parar' : 'Ouvir' }));
  }

  function toggleListen(content, btn) {
    if (btn.dataset.speaking === '1') { stopSpeaking(); return; }
    const off = () => setListenState(btn, false);
    speakText(content, {
      onEnd: off,
      onStop: off,
      onError: () => { off(); toast('Não foi possível ler em voz alta.', 'error'); },
    });
    setListenState(btn, true);
  }

  // =====================================================================
  // Conversa por voz (mãos-livres): ouvir -> transcrever -> responder -> falar
  // =====================================================================
  const vl = {
    active: false, starting: false, phase: 'idle', token: 0, stream: null, recorder: null, chunks: [], mime: '',
    startedAt: 0, speechMs: 0, lastVoiceAt: 0, lastTick: 0, timer: null, errors: 0, discard: false, manual: false,
  };
  const VL_THRESHOLD = 0.3;      // nível normalizado (~ -42 dBFS)
  const VL_MIN_SPEECH_MS = 400;
  const VL_SILENCE_MS = 1800;
  const VL_IDLE_RESTART_MS = 45000;
  const VL_MAX_TURN_MS = 120000;
  const VL_TICK_MS = 80;
  const VL_PHASES = {
    listening: ['Ouvindo...', 'Fale normalmente. O envio é automático após uma pausa.', 'Enviar agora'],
    transcribing: ['Transcrevendo...', 'Convertendo sua voz em texto.', 'Enviar agora'],
    thinking: ['Pensando...', 'Aguardando a resposta do Pegasus.', 'Enviar agora'],
    speaking: ['Falando...', 'Escutando a resposta. Pule para falar.', 'Pular fala'],
  };

  function vlSetPhase(phase) {
    vl.phase = phase;
    const [status, sub, sendLabel] = VL_PHASES[phase] || VL_PHASES.listening;
    dom.vlStatus.textContent = status;
    dom.vlSub.textContent = sub;
    dom.vlSendLabel.textContent = sendLabel;
    dom.vlSend.disabled = !(phase === 'listening' || phase === 'speaking');
    dom.vlRing.classList.toggle('recording', phase === 'listening');
    dom.vlRing.classList.toggle('thinking', phase === 'transcribing' || phase === 'thinking');
    dom.vlRing.classList.toggle('speaking', phase === 'speaking');
    if (dom.emblem) dom.emblem.classList.toggle('recording', phase === 'listening');
  }

  async function startVoiceLive() {
    if (vl.active || vl.starting) return;
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || typeof MediaRecorder === 'undefined') {
      toast('Este navegador não suporta gravação de áudio.', 'error');
      return;
    }
    if (state.config && !state.config.groq_key_configured) {
      toast('Configure a chave Groq para conversar por voz.', 'error');
      openSettings();
      return;
    }
    if (rec.busy || (rec.recorder && rec.recorder.state === 'recording') || state.sending) {
      toast('Finalize a gravação ou o envio atual antes de iniciar a conversa por voz.', 'error');
      return;
    }
    vl.starting = true;
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    } catch (err) {
      vl.starting = false;
      toast(micErrorMessage(err), 'error', 6000);
      return;
    }
    vl.starting = false;
    if (state.chatKind === 'opencode') newChat();
    if (state.view !== 'chat') setView('chat');
    vl.active = true;
    vl.token++;
    vl.errors = 0;
    vl.stream = stream;
    vl.mime = pickMime();
    dom.voiceLive.classList.remove('hidden');
    dom.voiceBtn.classList.add('active');
    dom.micBtn.disabled = true;
    startVoiceMeter(stream);
    vl.timer = setInterval(vlTick, VL_TICK_MS);
    vlListen();
  }

  function endVoiceLive() {
    if (!vl.active) return;
    vl.active = false;
    vl.token++;
    vl.phase = 'idle';
    clearInterval(vl.timer);
    vl.timer = null;
    stopSpeaking();
    const recorder = vl.recorder;
    vl.recorder = null;
    vl.chunks = [];
    if (recorder && recorder.state !== 'inactive') {
      vl.discard = true;
      try { recorder.stop(); } catch (_) { /* já parado */ }
    }
    stopVoiceMeter();
    if (vl.stream) {
      vl.stream.getTracks().forEach((t) => t.stop());
      vl.stream = null;
    }
    dom.voiceLive.classList.add('hidden');
    dom.vlRing.classList.remove('recording', 'thinking', 'speaking');
    if (dom.emblem) dom.emblem.classList.remove('recording');
    dom.voiceBtn.classList.remove('active');
    dom.micBtn.disabled = false;
    if (dom.input) dom.input.focus();
  }

  function toggleVoiceLive() {
    if (vl.active) endVoiceLive();
    else startVoiceLive();
  }

  function vlListen() {
    if (!vl.active) return;
    vl.token++;
    const t = vl.token;
    vl.chunks = [];
    vl.discard = false;
    vl.manual = false;
    vl.speechMs = 0;
    vl.lastVoiceAt = 0;
    vl.startedAt = Date.now();
    vl.lastTick = vl.startedAt;
    let recorder;
    try {
      recorder = new MediaRecorder(vl.stream, vl.mime ? { mimeType: vl.mime } : undefined);
    } catch (_) {
      toast('Não foi possível iniciar a gravação.', 'error');
      endVoiceLive();
      return;
    }
    vl.recorder = recorder;
    recorder.ondataavailable = (ev) => { if (ev.data && ev.data.size) vl.chunks.push(ev.data); };
    recorder.onstop = () => { vlOnStop(recorder, t); };
    recorder.start(250);
    vlSetPhase('listening');
  }

  function vlTick() {
    if (!vl.active || vl.phase !== 'listening' || !vl.recorder || vl.recorder.state !== 'recording') return;
    const now = Date.now();
    const dt = now - vl.lastTick;
    vl.lastTick = now;
    if (meter.level >= VL_THRESHOLD) {
      vl.speechMs += dt;
      vl.lastVoiceAt = now;
    }
    const silent = now - vl.lastVoiceAt;
    if (vl.speechMs >= VL_MIN_SPEECH_MS && (silent >= VL_SILENCE_MS || now - vl.startedAt >= VL_MAX_TURN_MS)) {
      vlFinish(false, false);
    } else if (vl.speechMs > 0 && vl.speechMs < VL_MIN_SPEECH_MS && silent >= VL_SILENCE_MS) {
      vl.speechMs = 0; // ruído curto, não é fala
    } else if (vl.speechMs < VL_MIN_SPEECH_MS && now - vl.startedAt >= VL_IDLE_RESTART_MS) {
      vlFinish(true, false); // reinicia a captura para não acumular silêncio
    }
  }

  function vlFinish(discard, manual) {
    const recorder = vl.recorder;
    if (!vl.active || !recorder || recorder.state !== 'recording') return;
    vl.discard = !!discard;
    vl.manual = !!manual;
    vl.phase = 'stopping';
    try { recorder.stop(); } catch (_) { vlListen(); }
  }

  function vlSendNow() {
    if (!vl.active) return;
    if (vl.phase === 'listening') vlFinish(false, true);
    else if (vl.phase === 'speaking') { stopSpeaking(); vlListen(); }
  }

  async function vlOnStop(recorder, t) {
    if (!vl.active || t !== vl.token || vl.recorder !== recorder) return;
    vl.recorder = null;
    if (vl.discard) { vlListen(); return; }
    const mime = ((recorder.mimeType || vl.mime || 'audio/webm').split(';')[0].trim()) || 'audio/webm';
    const blob = new Blob(vl.chunks, { type: mime });
    vl.chunks = [];
    const duration = Date.now() - vl.startedAt;
    const heardSpeech = vl.speechMs >= VL_MIN_SPEECH_MS || (vl.manual && duration >= 700);
    if (!heardSpeech || blob.size < 500) { vlListen(); return; } // silêncio: volta a ouvir sem alarde
    const ext = mime.includes('ogg') ? 'ogg' : mime.includes('mp4') ? 'm4a' : mime.includes('wav') ? 'wav' : 'webm';
    vlSetPhase('transcribing');
    let text = '';
    try {
      const data = await api('POST', '/api/transcribe', blob, { contentType: mime, filename: `voz.${ext}` });
      text = String(data.text || '').trim();
    } catch (e) {
      if (!vl.active || t !== vl.token) return;
      toast(e.message, 'error', 6000);
      if (e.code === 'groq_key_missing' || e.code === 'groq_unauthorized') {
        endVoiceLive();
        openSettings();
        return;
      }
      vlRetryLater(t);
      return;
    }
    if (!vl.active || t !== vl.token) return;
    if (!text) { vlListen(); return; }
    vlSetPhase('thinking');
    const reply = await sendMessage(text, { mode: 'rapido' });
    if (!vl.active || t !== vl.token) return;
    if (!reply) { vlRetryLater(t); return; }
    vl.errors = 0;
    vlSetPhase('speaking');
    const resume = () => { if (vl.active && t === vl.token) vlListen(); };
    speakText(reply.content, { onEnd: resume, onError: resume });
  }

  function vlRetryLater(t) {
    vl.errors++;
    if (vl.errors >= 3) {
      toast('Conversa por voz encerrada após falhas seguidas.', 'error');
      endVoiceLive();
      return;
    }
    setTimeout(() => { if (vl.active && t === vl.token) vlListen(); }, 1200);
  }

  // =====================================================================
  // Vault: árvore da barra lateral
  // =====================================================================
  let treeSeq = 0;
  async function loadTree() {
    const seq = ++treeSeq;
    try {
      const data = await api('GET', '/api/vault/tree');
      if (seq !== treeSeq) return;
      state.tree = data;
      if (data.vault_path) dom.vaultPathLabel.textContent = data.vault_path;
      renderTree();
      if (state.view === 'vault') {
        if (state.vaultView.query) searchVaultView();
        else renderVaultView();
      }
    } catch (e) {
      if (seq !== treeSeq) return;
      dom.vaultTree.replaceChildren(el('p', { class: 'sb-empty', text: `Vault indisponível: ${e.message}` }));
    }
  }

  function filterNotes(notes, q) {
    if (!q) return notes;
    const nq = normalize(q);
    return notes.filter((n) => normalize(`${n.title} ${n.filename}`).includes(nq));
  }

  function renderTree() {
    dom.vaultTree.replaceChildren();
    const tree = state.tree;
    if (!tree || !Array.isArray(tree.folders)) return;
    const q = state.sbQuery.trim();
    for (const folder of tree.folders) {
      const notes = filterNotes(folder.notes || [], q);
      const open = q ? notes.length > 0 : state.openFolders.has(folder.name);
      const wrap = el('div', { class: `vault-folder${open ? ' open' : ''}`, dataset: { folder: folder.name } });
      const head = el('button', {
        class: 'folder-head', type: 'button', title: folder.name,
        onclick: () => {
          const nowOpen = !wrap.classList.contains('open');
          wrap.classList.toggle('open', nowOpen);
          if (!q) {
            if (nowOpen) state.openFolders.add(folder.name);
            else state.openFolders.delete(folder.name);
            lsSet(LS.folders, Array.from(state.openFolders));
          }
        },
      },
      el('span', { class: 'folder-caret', html: icon('chevron', 12) }),
      iconEl(FOLDER_ICONS[folder.name] || 'folder'),
      el('span', { class: 'folder-name', text: folder.name }),
      el('span', { class: 'folder-count', text: String(q ? notes.length : (folder.count ?? notes.length)) }));
      const list = el('ul', { class: 'folder-notes' });
      if (!notes.length) list.append(el('li', { class: 'folder-empty', text: q ? 'Nada encontrado' : 'Vazia' }));
      for (const note of notes) {
        const item = el('li', {
          class: 'note-item', title: `${note.title}\n${note.path}`, tabindex: '0', dataset: { path: note.path },
          onclick: () => openNote(note.path),
          onkeydown: (ev) => { if (ev.key === 'Enter') openNote(note.path); },
        }, el('span', { class: 'note-item-title', text: note.title || note.filename }));
        if (note.score !== null && note.score !== undefined) item.append(scorePill(note.score));
        list.append(item);
      }
      wrap.append(head, list);
      dom.vaultTree.append(wrap);
    }
    highlightActiveNote();
  }

  function highlightActiveNote() {
    const current = state.note ? state.note.path : null;
    for (const item of $$('.note-item', dom.vaultTree)) item.classList.toggle('active', item.dataset.path === current);
  }

  function allTreeNotes(tree = state.tree) {
    const out = [];
    for (const folder of (tree && tree.folders) || []) {
      for (const note of folder.notes || []) out.push({ ...note, folder: folder.name });
    }
    return out;
  }

  // =====================================================================
  // Visão Vault (filtros, busca, lista, nova nota)
  // =====================================================================
  let vaultSearchSeq = 0;
  async function searchVaultView() {
    const q = state.vaultView.query.trim();
    if (!q) {
      state.vaultView.results = null;
      renderVaultView();
      return;
    }
    const seq = ++vaultSearchSeq;
    try {
      const data = await api('GET', `/api/vault/tree?q=${encodeURIComponent(q)}`);
      if (seq !== vaultSearchSeq) return;
      state.vaultView.results = data;
      renderVaultView();
    } catch (e) {
      toast(e.message, 'error');
    }
  }

  function renderVaultSummary() {
    const folders = (state.tree && state.tree.folders) || [];
    const count = (name) => { const f = folders.find((x) => x.name === name); return f ? (f.notes || []).length : 0; };
    const stats = [['Inbox', '01-Inbox'], ['Avaliadas', '02-Ideias-Avaliadas'], ['Decisões', '03-Decisoes'], ['OpenCode', '04-Projetos-OpenCode']];
    const top = allTreeNotes(state.tree)
      .filter((n) => n.folder === '02-Ideias-Avaliadas' && n.score !== null && n.score !== undefined && Number.isFinite(Number(n.score)))
      .sort((a, b) => Number(b.score) - Number(a.score))
      .slice(0, 3);
    const topBody = top.length
      ? el('ol', { class: 'vs-top-list' }, top.map((n, i) => el('li', {},
        el('button', { type: 'button', class: 'vs-top-item', title: n.path, onclick: () => openNote(n.path) },
          el('span', { class: 'vs-rank', text: String(i + 1) }),
          el('span', { class: 'vs-top-title', text: n.title || n.filename }),
          scorePill(n.score)))))
      : el('p', { class: 'vs-empty', text: 'Nenhuma ideia pontuada ainda' });
    dom.vaultSummary.replaceChildren(
      el('div', { class: 'vs-stats' }, stats.map(([label, folder]) => el('div', { class: 'vs-stat' },
        el('b', { text: String(count(folder)) }), el('span', { text: label })))),
      el('div', { class: 'vs-top' }, el('h3', { class: 'vs-title', text: 'Top 3 por Score' }), topBody));
  }

  function renderVaultView() {
    renderVaultSummary();
    const source = state.vaultView.results || state.tree;
    const folders = (source && source.folders) || [];
    const all = allTreeNotes(source);
    const current = state.vaultView.folder;

    dom.vaultFilters.replaceChildren();
    const chip = (key, label, count, iconName) => el('button', {
      class: `filter-chip${current === key ? ' active' : ''}`, type: 'button', role: 'tab',
      onclick: () => { state.vaultView.folder = key; renderVaultView(); },
    }, iconName ? iconEl(iconName) : null, el('span', { text: label }), el('span', { class: 'count', text: String(count) }));
    dom.vaultFilters.append(chip('all', 'Todas', all.length, null));
    for (const name of FOLDERS) {
      const f = folders.find((x) => x.name === name);
      dom.vaultFilters.append(chip(name, name, f ? (f.notes || []).length : 0, FOLDER_ICONS[name]));
    }

    const notes = (current === 'all' ? all : all.filter((n) => n.folder === current))
      .sort((a, b) => (b.updated_at || 0) - (a.updated_at || 0));
    dom.vaultList.replaceChildren();
    if (!notes.length) {
      dom.vaultList.append(el('div', { class: 'empty-state' },
        iconEl('folder', 20),
        el('span', { text: state.vaultView.query ? 'Nenhuma nota encontrada para esta busca.' : 'Nenhuma nota nesta pasta ainda.' })));
      return;
    }
    for (const n of notes) {
      dom.vaultList.append(el('div', {
        class: 'vault-row', tabindex: '0', title: n.path,
        onclick: () => openNote(n.path),
        onkeydown: (ev) => { if (ev.key === 'Enter') openNote(n.path); },
      },
      el('span', { class: 'row-icon', html: icon(FOLDER_ICONS[n.folder] || 'file') }),
      el('div', { class: 'row-main' },
        el('div', { class: 'row-title', text: n.title || n.filename }),
        el('div', { class: 'row-file', text: n.filename })),
      el('span', { class: 'row-folder', text: n.folder }),
      el('span', { class: 'row-score' }, n.score !== null && n.score !== undefined ? scorePill(n.score) : ''),
      el('span', { class: 'row-date', text: fmtDate(n.updated_at) })));
    }
  }

  function openNewNoteModal() {
    dom.newNoteFolder.replaceChildren(...FOLDERS.map((f) => el('option', { value: f, text: f })));
    const preferred = FOLDERS.includes(state.vaultView.folder) ? state.vaultView.folder : '01-Inbox';
    dom.newNoteFolder.value = preferred;
    dom.newNoteTitle.value = '';
    dom.newNoteContent.value = '';
    setFormMsg(dom.newNoteError, '');
    openModal(dom.noteModal);
    dom.newNoteTitle.focus();
  }

  async function createNewNote() {
    const title = dom.newNoteTitle.value.trim();
    if (!title) {
      setFormMsg(dom.newNoteError, 'Informe um título para a nota.');
      dom.newNoteTitle.focus();
      return;
    }
    setBtnLoading(dom.newNoteSave, true);
    try {
      const data = await api('POST', '/api/vault/note', {
        folder: dom.newNoteFolder.value, title, content: dom.newNoteContent.value,
      });
      closeModal(dom.noteModal);
      toast(`Nota criada em ${data.path}`, 'ok');
      await loadTree();
      openNote(data.path);
    } catch (e) {
      setFormMsg(dom.newNoteError, e.message);
    } finally {
      setBtnLoading(dom.newNoteSave, false);
    }
  }

  // =====================================================================
  // Drawer de Nota
  // =====================================================================
  function noteIsDirty() {
    return !!(state.note && dom.noteEditor.value !== state.note.content);
  }

  function setNoteTab(tab) {
    state.noteTab = tab;
    for (const t of $$('[data-note-tab]')) t.classList.toggle('active', t.dataset.noteTab === tab);
    const editing = tab === 'edit';
    dom.noteEditor.classList.toggle('hidden', !editing);
    dom.noteView.classList.toggle('hidden', editing);
    dom.noteFm.classList.toggle('hidden', editing);
    dom.noteSave.classList.toggle('hidden', !editing);
    if (editing) dom.noteEditor.focus();
    else if (state.note) dom.noteView.innerHTML = MD.render(stripFrontmatter(dom.noteEditor.value));
  }

  function renderNoteFm(fm) {
    dom.noteFm.replaceChildren();
    for (const [key, value] of Object.entries(fm || {})) {
      if (key === 'titulo' || key === 'title' || value === '' || value === null || value === undefined) continue;
      const shown = Array.isArray(value) ? value.join(', ') : String(value);
      if (!shown) continue;
      dom.noteFm.append(el('span', { class: 'fm-chip' }, `${key}: `, el('b', { text: shown })));
    }
  }

  function showNoteInDrawer(data) {
    state.note = data;
    const isMemory = !!data.isMemory;
    dom.notePath.textContent = data.path;
    dom.noteTitle.textContent = data.title || data.path;
    dom.noteEditor.value = data.content || '';
    renderNoteFm(data.frontmatter);
    dom.noteView.innerHTML = MD.render(stripFrontmatter(data.content));
    for (const id of ['#note-pin', '#note-opencode', '#note-delete']) $(id).classList.toggle('hidden', isMemory);
    renderNoteNext(data);
    setNoteTab('view');
    openDrawer(dom.noteDrawer);
    highlightActiveNote();
    collapseIfNarrow();
  }

  async function openNote(path) {
    if (!path) return;
    if (path === MEMORY_PATH) { openMemory(); return; }
    if (state.note && state.note.path !== path && noteIsDirty()) {
      const ok = await confirmDialog('Descartar alterações?', 'Você editou a nota aberta e não salvou.', 'Descartar');
      if (!ok) return;
    }
    try {
      const data = await api('GET', `/api/vault/note?path=${encodeURIComponent(path)}`);
      showNoteInDrawer(data);
    } catch (e) {
      toast(e.status === 404 ? 'Nota não encontrada (pode ter sido movida ou excluída no Obsidian).' : e.message, 'error');
      if (e.status === 404) loadTree();
    }
  }

  async function openMemory() {
    if (state.note && state.note.path !== MEMORY_PATH && noteIsDirty()) {
      const ok = await confirmDialog('Descartar alterações?', 'Você editou a nota aberta e não salvou.', 'Descartar');
      if (!ok) return;
    }
    try {
      const data = await api('GET', '/api/vault/memory');
      const content = data.content || '';
      const fm = {};
      const m = content.match(/^---\r?\n([\s\S]*?)\r?\n---/);
      if (m) {
        for (const line of m[1].split(/\r?\n/)) {
          const kv = line.match(/^([A-Za-z0-9_-]+)\s*:\s*(.*)$/);
          if (kv) fm[kv[1]] = kv[2].replace(/^["']|["']$/g, '');
        }
      }
      showNoteInDrawer({ path: data.path || MEMORY_PATH, title: 'Memória persistente', frontmatter: fm, content, isMemory: true });
    } catch (e) {
      toast(e.message, 'error');
    }
  }

  // ---------------------------------------------------------------------
  // Pipeline 1-clique: Inbox -> Avaliar -> Decidir -> OpenCode
  // ---------------------------------------------------------------------
  function noteFolder(path) {
    return String(path || '').split('/')[0];
  }

  async function startFromNote(note, mode, prompt) {
    if (!(await closeDrawer(dom.noteDrawer))) return;
    setView('chat');
    if (!state.pinned.some((n) => n.path === note.path)) {
      state.pinned.push({ path: note.path, title: note.title || note.path.split('/').pop() });
      renderPinned();
    }
    setMode(mode);
    dom.input.value = prompt;
    autosize();
    dom.input.focus();
    dom.input.setSelectionRange(dom.input.value.length, dom.input.value.length);
  }

  async function specFromNote(note) {
    if (!(await closeDrawer(dom.noteDrawer))) return;
    openSpecModal({ notePaths: [note.path] });
  }

  function renderNoteNext(note) {
    dom.noteNext.replaceChildren();
    const folder = note && !note.isMemory ? noteFolder(note.path) : '';
    const step = (iconName, label, title, handler, primary = false) => el('button', {
      class: `btn${primary ? ' primary' : ''}`, type: 'button', title, onclick: handler,
    }, iconEl(iconName), el('span', { text: label }));
    const buttons = [];
    if (folder === '01-Inbox') {
      buttons.push(step('scale', 'Avaliar esta ideia', 'Fixa a nota e prepara a avaliação no chat', () => startFromNote(note, 'avaliar',
        'Avalie a ideia fixada nos critérios Retorno, Velocidade e Esforço e salve em 02-Ideias-Avaliadas.'), true));
    } else if (folder === '02-Ideias-Avaliadas') {
      buttons.push(step('target', 'Comparar & Decidir', 'Compara esta ideia com as demais e registra a decisão', () => startFromNote(note, 'avaliar',
        'Compare a ideia fixada com as outras ideias avaliadas do Vault em uma matriz comparativa e registre a decisão em 03-Decisoes.'), true));
      buttons.push(step('rocket', 'Executar no OpenCode', 'Abre o SPEC com esta ideia selecionada', () => specFromNote(note)));
    } else if (folder === '03-Decisoes') {
      buttons.push(step('rocket', 'Gerar SPEC OpenCode', 'Abre o SPEC com esta decisão selecionada', () => specFromNote(note), true));
    }
    if (!buttons.length) {
      dom.noteNext.classList.add('hidden');
      return;
    }
    dom.noteNext.append(el('span', { class: 'note-next-label' }, iconEl('arrow-right'), el('span', { text: 'Próximo passo' })), ...buttons);
    dom.noteNext.classList.remove('hidden');
  }

  // ---------------------------------------------------------------------
  // Exportar PDF (layout editorial via window.print + #print-sheet)
  // ---------------------------------------------------------------------
  let printTitleBackup = null;

  function clearPrintSheet() {
    document.body.classList.remove('printing-note');
    dom.printSheet.replaceChildren();
    if (printTitleBackup !== null) { document.title = printTitleBackup; printTitleBackup = null; }
  }

  function exportNotePdf() {
    const note = state.note;
    if (!note) return;
    const content = note.content || '';
    const fm = note.frontmatter && typeof note.frontmatter === 'object' ? note.frontmatter : {};
    const metaBits = [];
    for (const [key, value] of Object.entries(fm)) {
      if (key === 'titulo' || key === 'title' || value === '' || value === null || value === undefined) continue;
      const shown = Array.isArray(value) ? value.join(', ') : String(value);
      if (shown && shown.length <= 120) metaBits.push(`${key}: ${shown}`);
    }
    const title = note.title || note.path;
    const body = el('div', { class: 'md', html: MD.render(stripFrontmatter(content)) });
    dom.printSheet.replaceChildren(
      el('h1', { class: 'ps-title', text: title }),
      el('p', { class: 'ps-path', text: `${note.path} · ${new Date().toLocaleDateString('pt-BR')}` }),
      metaBits.length ? el('p', { class: 'ps-meta', text: metaBits.join(' · ') }) : null,
      body);
    printTitleBackup = document.title;
    document.title = title;
    document.body.classList.add('printing-note');
    try {
      window.print();
    } catch (_) {
      clearPrintSheet();
      toast('Não foi possível abrir a impressão.', 'error');
    }
  }

  async function saveNote() {
    if (!state.note) return;
    setBtnLoading(dom.noteSave, true);
    try {
      if (state.note.isMemory) {
        await api('PUT', '/api/vault/memory', { content: dom.noteEditor.value });
        toast('Memória salva em MEMORIA.md.', 'ok');
        state.note = null;
        await openMemory();
        setNoteTab('view');
        return;
      }
      await api('PUT', '/api/vault/note', { path: state.note.path, content: dom.noteEditor.value });
      toast('Nota salva no Vault.', 'ok');
      const path = state.note.path;
      state.note = null;
      await openNote(path);
      setNoteTab('view');
      loadTree();
    } catch (e) {
      toast(e.message, 'error');
    } finally {
      setBtnLoading(dom.noteSave, false);
    }
  }

  async function deleteNote() {
    if (!state.note) return;
    const note = state.note;
    const ok = await confirmDialog('Excluir nota?', `${note.path} será apagada do Vault (também some do Obsidian).`, 'Excluir');
    if (!ok) return;
    try {
      await api('DELETE', `/api/vault/note?path=${encodeURIComponent(note.path)}`);
      dom.noteEditor.value = note.content;
      state.note = null;
      dom.noteDrawer.classList.remove('open');
      unpinNote(note.path);
      toast('Nota excluída.');
      loadTree();
    } catch (e) {
      toast(e.message, 'error');
    }
  }

  // =====================================================================
  // Modal de Prévia de SPEC
  // =====================================================================
  let specSource = { notePaths: [], chatExcerpt: '' };

  function fillAgentSelect(select, selected) {
    select.replaceChildren();
    for (const a of state.agents) {
      const opt = el('option', { value: a.id, text: `${a.label || a.id}${a.role ? ` · ${a.role}` : ''}` });
      if (a.id === selected) opt.selected = true;
      select.append(opt);
    }
  }

  function renderSpecNotePicker(selected) {
    dom.specNotes.replaceChildren();
    const notes = allTreeNotes();
    if (specSource.chatExcerpt) dom.specNotes.append(el('div', { class: 'pick-group', text: 'Trecho do chat incluído automaticamente' }));
    if (!notes.length) {
      dom.specNotes.append(el('div', { class: 'empty-block', text: 'Nenhuma nota no Vault ainda.' }));
      return;
    }
    let lastFolder = null;
    for (const note of notes) {
      if (note.folder !== lastFolder) {
        lastFolder = note.folder;
        dom.specNotes.append(el('div', { class: 'pick-group', text: note.folder }));
      }
      const cb = el('input', { type: 'checkbox', value: note.path });
      cb.checked = selected.includes(note.path);
      dom.specNotes.append(el('label', { class: 'pick-item', title: note.path }, cb, el('span', { text: note.title || note.filename })));
    }
  }

  function selectedSpecNotes() {
    return $$('input[type="checkbox"]', dom.specNotes).filter((c) => c.checked).map((c) => c.value);
  }

  function setSpecError(msg) {
    setFormMsg(dom.specError, msg);
  }

  async function openSpecModal({ notePaths = [], chatExcerpt = '', title = '' } = {}) {
    specSource = { notePaths: notePaths.slice(), chatExcerpt: chatExcerpt || '' };
    if (!state.tree) await loadTree();
    if (!state.config) await loadConfig();
    renderSpecNotePicker(notePaths);
    dom.specExtra.value = '';
    dom.specTitle.value = title || '';
    dom.specMarkdown.value = '';
    dom.specWorkdir.value = (state.config && state.config.opencode_workdir) || '';
    updateWorkdirHint();
    fillAgentSelect(dom.specAgent, (state.config && state.config.opencode_default_agent) || 'gerente');
    dom.specStatus.textContent = '';
    setSpecError(state.oc.available ? '' : 'Módulo OpenCode ainda não instalado: você pode revisar, mas o disparo ficará indisponível.');
    openModal(dom.specModal);
    if (notePaths.length || chatExcerpt) generateSpec();
    else dom.specExtra.focus();
  }

  function samePath(a, b) {
    const norm = (v) => String(v || '').trim().replace(/[\\/]+$/, '').replace(/\\/g, '/').toLowerCase();
    return !!norm(a) && norm(a) === norm(b);
  }

  function updateWorkdirHint() {
    const hint = $('#spec-workdir-hint');
    if (!hint) return;
    const vaultPath = state.config && state.config.vault_path;
    hint.textContent = samePath(dom.specWorkdir.value, vaultPath)
      ? 'Atenção: este diretório é o próprio Vault. Arquivos de código criados pelo OpenCode vão parar nas suas notas. Para projetos de código, use uma pasta separada.'
      : 'Pasta onde o OpenCode cria e edita arquivos. Para projetos de código use uma pasta fora do Vault.';
  }

  async function generateSpec() {
    const notes = selectedSpecNotes();
    if (!notes.length && !specSource.chatExcerpt) {
      setSpecError('Selecione ao menos uma nota (ou abra a partir de uma resposta do chat).');
      return;
    }
    setSpecError('');
    setBtnLoading(dom.specGenerate, true);
    dom.specStatus.textContent = 'Gerando prévia com a Groq';
    try {
      const data = await api('POST', '/api/opencode/prepare-spec', {
        note_paths: notes,
        extra_instructions: dom.specExtra.value.trim(),
        chat_excerpt: specSource.chatExcerpt || '',
      });
      if (data.suggested_title && !dom.specTitle.value.trim()) dom.specTitle.value = data.suggested_title;
      dom.specMarkdown.value = data.spec_markdown || '';
      if (data.suggested_agent && state.agents.some((a) => a.id === data.suggested_agent)) dom.specAgent.value = data.suggested_agent;
      dom.specStatus.textContent = 'Prévia gerada. Revise antes de disparar.';
    } catch (e) {
      setSpecError(e.message);
      dom.specStatus.textContent = '';
      if (e.status === 501) state.oc.available = false;
    } finally {
      setBtnLoading(dom.specGenerate, false);
    }
  }

  async function runSpec() {
    const title = dom.specTitle.value.trim();
    const spec = dom.specMarkdown.value.trim();
    if (!title) { setSpecError('Informe o título do projeto.'); dom.specTitle.focus(); return; }
    if (!spec) { setSpecError('O SPEC está vazio. Gere a prévia ou escreva o conteúdo.'); dom.specMarkdown.focus(); return; }
    setSpecError('');
    setBtnLoading(dom.specRun, true);
    dom.specStatus.textContent = 'Salvando SPEC e disparando o OpenCode';
    try {
      const data = await api('POST', '/api/opencode/run', {
        title,
        agent: dom.specAgent.value || 'gerente',
        spec_markdown: spec,
        workdir: dom.specWorkdir.value.trim(),
        source_notes: selectedSpecNotes(),
      });
      closeModal(dom.specModal);
      toast(`OpenCode disparado. SPEC salvo em ${data.spec_path}`, 'ok', 5000);
      state.oc.selectedRun = data.run_id || null;
      loadTree();
      if (data.chat && data.chat.id) await openChat(data.chat.id);
      else loadChats();
      openDrawer(dom.ocDrawer);
    } catch (e) {
      setSpecError(e.message);
      dom.specStatus.textContent = '';
      if (e.status === 501) state.oc.available = false;
    } finally {
      setBtnLoading(dom.specRun, false);
    }
  }

  // =====================================================================
  // OpenCode Ao Vivo
  // =====================================================================
  async function loadAgents() {
    try {
      const data = await api('GET', '/api/opencode/agents');
      if (Array.isArray(data.agents) && data.agents.length) state.agents = data.agents;
      state.oc.available = true;
    } catch (e) {
      if (e.status === 501) state.oc.available = false;
    }
  }

  function hasActiveRun() {
    const runs = state.oc.runs || [];
    return runs.some((r) => ACTIVE_STATUSES.includes(r.status)) || (state.oc.live && state.oc.live.status === 'working');
  }

  function scheduleOpencode() {
    clearTimeout(state.oc.timer);
    const drawerOpen = isOpen(dom.ocDrawer);
    let delay = drawerOpen || hasActiveRun() ? 2500 : 20000;
    if (!state.oc.available) delay = drawerOpen ? 10000 : 60000;
    if (document.hidden && !drawerOpen) delay = Math.max(delay, 15000);
    state.oc.timer = setTimeout(pollOpencode, delay);
  }

  async function pollOpencode() {
    clearTimeout(state.oc.timer);
    if (state.oc.polling) return;
    state.oc.polling = true;
    try {
      const q = state.oc.selectedRun ? `?run_id=${encodeURIComponent(state.oc.selectedRun)}` : '';
      const data = await api('GET', `/api/opencode/status${q}`);
      state.oc.available = true;
      state.oc.runs = Array.isArray(data.runs) ? data.runs : [];
      state.oc.live = data.live || null;
      state.oc.lastUpdate = Date.now();
    } catch (e) {
      if (e.status === 501) {
        state.oc.available = false;
        state.oc.runs = [];
        state.oc.live = null;
      }
      if (e.status === 404 && state.oc.selectedRun) state.oc.selectedRun = null;
    } finally {
      state.oc.polling = false;
      renderOcPill();
      if (isOpen(dom.ocDrawer)) renderOcDrawer();
      scheduleOpencode();
    }
  }

  function currentRun() {
    const runs = state.oc.runs || [];
    if (state.oc.selectedRun) return runs.find((r) => r.run_id === state.oc.selectedRun) || null;
    return runs[0] || null;
  }

  function overallStatus() {
    const live = state.oc.live;
    const run = currentRun();
    if (live && live.status) return live.status;
    if (run && run.status) return run.status;
    return 'idle';
  }

  function renderOcPill() {
    const status = state.oc.available ? overallStatus() : 'off';
    const active = status === 'working' || ACTIVE_STATUSES.includes(status);
    dom.ocPillDot.className = `dot ${status}`;
    dom.ocPill.classList.toggle('working', active);
    let sub = '';
    if (!state.oc.available) sub = 'não instalado';
    else if (active) sub = STATUS_LABELS[status] || status;
    else if (status === 'error') sub = 'erro';
    else if (status === 'done') sub = 'concluído';
    dom.ocPillSub.textContent = sub;
    dom.ocPill.title = state.oc.available ? `OpenCode Ao Vivo: ${STATUS_LABELS[status] || status}` : 'Módulo OpenCode não instalado';
  }

  function statBox(label, valueNode) {
    return el('div', { class: 'oc-stat' }, el('div', { class: 'label', text: label }), el('div', { class: 'value' }, valueNode));
  }

  function runDurationSec(run, live) {
    if (run && run.started_at) return ((run.finished_at || Date.now()) - run.started_at) / 1000;
    if (live && Array.isArray(live.agents) && live.agents.length) {
      return Math.max(0, ...live.agents.map((a) => Number(a.duration_sec) || 0)) || null;
    }
    return null;
  }

  function alertNode(alert) {
    const isErr = typeof alert === 'object' && alert && /err/i.test(alert.level || alert.type || '');
    const text = typeof alert === 'string' ? alert : (alert.message || alert.text || alert.error || JSON.stringify(alert));
    return el('div', { class: `alert${isErr ? ' error' : ''}` }, iconEl(isErr ? 'x' : 'alert'), el('span', { text }));
  }

  function toolLabel(tool) {
    if (typeof tool === 'string') return tool;
    const name = tool.name || tool.tool || tool.type || 'tool';
    return tool.status ? `${name} · ${tool.status}` : name;
  }

  function timelineItem(item) {
    const ts = item.ts || item.time || item.time_created || item.created_at || null;
    const agentId = item.agent || item.agent_id || '';
    const agent = state.agents.find((a) => a.id === agentId);
    const iconName = item.type === 'delegation' ? 'delegate' : item.type === 'tool' ? 'terminal' : 'message';
    const text = item.label || item.text || item.summary || item.tool || item.type || '';
    const who = agent ? agent.label : agentId;
    return el('li', {},
      el('span', { class: 't-time', text: ts ? fmtTime(Number(ts) < 1e12 ? Number(ts) * 1000 : Number(ts)) : '' }),
      el('span', { class: 't-icon', html: icon(iconName) }),
      el('span', { class: 't-text' }, who ? el('b', { text: `${who}: ` }) : '', String(text)));
  }

  function renderOcDrawer() {
    const live = state.oc.live;
    const run = currentRun();
    const status = overallStatus();

    dom.ocSummary.replaceChildren();
    dom.ocAlerts.replaceChildren();
    dom.ocAgents.replaceChildren();
    dom.ocTimeline.replaceChildren();
    dom.ocRuns.replaceChildren();

    if (!state.oc.available) {
      dom.ocSummary.append(el('div', { class: 'empty-block', text: 'Módulo OpenCode ainda não instalado. Com opencode_bridge.py na pasta do Pegasus, este painel mostra as sessões ao vivo.' }));
      dom.ocSaveSummary.classList.add('hidden');
      dom.ocUpdated.textContent = '';
      return;
    }

    dom.ocSummary.append(el('div', { class: 'oc-session-title', text: (live && live.title) || (run && `[Pegasus] ${run.title}`) || 'Nenhuma sessão ainda' }));
    const totals = (live && live.totals) || {};
    dom.ocSummary.append(el('div', { class: 'oc-stats' },
      statBox('Status', el('span', { class: 'value-inline' }, el('span', { class: `dot ${status}` }), ` ${STATUS_LABELS[status] || status}`)),
      statBox('Duração', document.createTextNode(fmtDuration(runDurationSec(run, live)))),
      statBox('Tokens', document.createTextNode(`${fmtNumber(totals.tokens_in)} / ${fmtNumber(totals.tokens_out)}`)),
      statBox('Ativos', document.createTextNode(String(totals.working_count ?? 0)))));

    for (const alert of (live && live.alerts) || []) dom.ocAlerts.append(alertNode(alert));
    if (run && run.status === 'error' && run.exit_code !== null && run.exit_code !== undefined && !(live && (live.alerts || []).length)) {
      dom.ocAlerts.append(alertNode({ level: 'error', message: `O OpenCode terminou com código ${run.exit_code}.` }));
    }

    const liveAgents = new Map(((live && live.agents) || []).map((a) => [a.id, a]));
    const ordered = state.agents.map((a) => ({ ...a, ...(liveAgents.get(a.id) || {}), _live: liveAgents.has(a.id) }));
    for (const a of liveAgents.values()) {
      if (!state.agents.some((x) => x.id === a.id)) ordered.push({ ...a, _live: true });
    }
    for (const a of ordered) {
      const st = a._live ? (a.status || 'idle') : 'idle';
      const meta = [a.model, a._live && a.duration_sec !== undefined ? fmtDuration(a.duration_sec) : null].filter(Boolean).join(' · ') || (a.role || '');
      const card = el('div', { class: `agent-card ${st}` },
        el('div', { class: 'agent-head' },
          el('span', { class: 'agent-icon', html: icon(AGENT_ICONS[a.id] || 'bot') }),
          el('span', { class: 'agent-name', text: a.label || a.id }),
          el('span', { class: 'agent-state', text: STATUS_LABELS[st] || st }),
          el('span', { class: `dot ${st}` })),
        el('div', { class: 'agent-meta', text: meta }));
      if (a.latest_text) card.append(el('div', { class: 'agent-text', text: a.latest_text }));
      const tools = Array.isArray(a.tools) ? a.tools.slice(-4) : [];
      if (tools.length) card.append(el('div', { class: 'agent-tools' }, tools.map((t) => el('span', { class: 'tool-pill', text: toolLabel(t) }))));
      dom.ocAgents.append(card);
    }

    const timeline = (live && live.timeline) || [];
    if (!timeline.length) dom.ocTimeline.append(el('li', { class: 'empty-block', text: 'Sem eventos ainda.' }));
    for (const item of timeline.slice(-40).reverse()) dom.ocTimeline.append(timelineItem(item));

    const runs = state.oc.runs || [];
    if (!runs.length) dom.ocRuns.append(el('li', { class: 'empty-block', text: 'Nenhum envio feito pelo Pegasus ainda.' }));
    for (const r of runs) {
      const active = run && r.run_id === run.run_id;
      dom.ocRuns.append(el('li', {
        class: `run-item${active ? ' active' : ''}`, tabindex: '0', title: r.spec_path || '',
        onclick: () => { state.oc.selectedRun = r.run_id; pollOpencode(); },
      },
      el('span', { class: `dot ${r.status || 'idle'}` }),
      el('span', { class: 'run-title', text: r.title || r.run_id }),
      el('span', { class: 'run-meta', text: `${r.agent || ''} · ${fmtDateTime(r.started_at)}` })));
    }

    const done = run && (run.status === 'done' || status === 'done');
    const label = $('.btn-label', dom.ocSaveSummary);
    dom.ocSaveSummary.classList.toggle('hidden', !run || !(done || run.summary_path));
    if (run && run.summary_path) {
      label.textContent = 'Abrir resumo';
      dom.ocSaveSummary.dataset.mode = 'open';
    } else {
      label.textContent = 'Salvar Resumo no Vault';
      dom.ocSaveSummary.dataset.mode = 'save';
    }
    dom.ocUpdated.textContent = state.oc.lastUpdate ? `Atualizado às ${new Date(state.oc.lastUpdate).toLocaleTimeString('pt-BR')}` : '';
  }

  async function saveSummary() {
    const run = currentRun();
    if (!run) return;
    if (dom.ocSaveSummary.dataset.mode === 'open' && run.summary_path) {
      openNote(run.summary_path);
      return;
    }
    setBtnLoading(dom.ocSaveSummary, true);
    try {
      const data = await api('POST', '/api/opencode/save-summary', { run_id: run.run_id });
      toast(`Resumo salvo em ${data.summary_path}`, 'ok', 5000);
      loadTree();
      await pollOpencode();
    } catch (e) {
      toast(e.message, 'error');
    } finally {
      setBtnLoading(dom.ocSaveSummary, false);
    }
  }

  // =====================================================================
  // Configurações
  // =====================================================================
  function setSettingsMessage(kind, msg) {
    setFormMsg(dom.setError, kind === 'error' ? msg : '');
    setFormMsg(dom.setOk, kind === 'ok' ? msg : '');
  }

  async function openSettings() {
    await loadConfig();
    const cfg = state.config || {};
    dom.setKey.value = '';
    dom.setKey.placeholder = cfg.groq_key_configured ? cfg.groq_key_masked : 'gsk_... (cole sua chave da Groq)';
    dom.setKeyHint.textContent = cfg.groq_key_configured
      ? `Chave atual: ${cfg.groq_key_masked}. Deixe em branco para manter.`
      : 'Nenhuma chave configurada. Crie uma grátis em console.groq.com/keys.';
    dom.setModel.replaceChildren();
    for (const m of cfg.available_models || []) {
      const opt = el('option', { value: m, text: m });
      if (m === cfg.groq_chat_model) opt.selected = true;
      dom.setModel.append(opt);
    }
    dom.setFallbackHint.textContent = cfg.groq_fallback_model ? `Fallback automático: ${cfg.groq_fallback_model} · Voz: ${cfg.groq_whisper_model || 'whisper-large-v3-turbo'}` : '';
    for (const [input, hint, ok, masked, placeholder] of [
      [dom.setClaudeKey, dom.setClaudeHint, cfg.claude_key_configured, cfg.claude_key_masked, 'sk-ant-... (opcional)'],
      [dom.setGeminiKey, dom.setGeminiHint, cfg.gemini_key_configured, cfg.gemini_key_masked, 'AIza... (opcional)'],
    ]) {
      input.value = '';
      input.placeholder = ok ? masked : placeholder;
      hint.textContent = ok ? `Chave atual: ${masked}. Deixe em branco para manter.` : 'Nenhuma chave configurada.';
    }
    dom.setProvider.replaceChildren();
    const labels = { auto: 'Automático (Claude, senão Gemini, senão Groq)', claude: 'Claude', gemini: 'Gemini', groq: 'Groq' };
    for (const p of cfg.chat_providers || ['auto']) {
      const opt = el('option', { value: p, text: labels[p] || p });
      if (p === cfg.chat_provedor) opt.selected = true;
      dom.setProvider.append(opt);
    }
    const chain = (cfg.ai && cfg.ai.chain) || [];
    dom.setProviderHint.textContent = chain.length
      ? `Agora a conversa usa: ${chain.map((p) => PROVIDER_NAMES[p] || p).join(' → ')}.`
      : 'Nenhuma chave de IA configurada ainda.';
    dom.setGroqReserve.checked = !!cfg.groq_reserva_conversa;
    dom.setLimite.value = cfg.limite_mensal_usd ?? '';
    dom.setConferente.value = cfg.conferente || 'auto';
    loadCustos();
    dom.setAutosend.checked = !!cfg.auto_send_voice;
    dom.setStartup.checked = !!cfg.startup_enabled;
    dom.setVaultPath.textContent = cfg.vault_path || '';
    dom.setVaultPath.title = cfg.vault_path || '';
    setSettingsMessage('', '');
    openModal(dom.settingsModal);
    (cfg.groq_key_configured ? dom.setModel : dom.setKey).focus();
  }

  async function loadCustos() {
    dom.setCustos.textContent = 'Carregando gastos do mês...';
    try {
      const c = await api('GET', '/api/custos');
      const fmt = (v) => `US$ ${Number(v || 0).toFixed(2)}`;
      let txt = `Gasto em ${c.mes}: ${fmt(c.total_usd)} de ${fmt(c.limite_usd)}`;
      if (c.percentual != null) txt += ` (${c.percentual}%)`;
      txt += c.bloqueado ? '. Limite atingido: só provedores gratuitos até o próximo mês.' : '.';
      const linhas = (c.modelos || []).map((m) =>
        `${m.model}: ${m.chamadas} chamadas, ${fmt(m.custo_usd)}${m.preco_conhecido ? '' : ' (preço não configurado)'}`);
      dom.setCustos.textContent = [txt, ...linhas].join('\n');
    } catch (e) {
      dom.setCustos.textContent = 'Não foi possível ler os gastos: ' + e.message;
    }
  }

  function setThinkMore(on) {
    state.thinkMore = !!on;
    dom.thinkToggle.classList.toggle('active', state.thinkMore);
    dom.thinkToggle.setAttribute('aria-pressed', String(state.thinkMore));
  }

  async function testGroq() {
    setSettingsMessage('', '');
    setBtnLoading(dom.setTest, true);
    try {
      const key = dom.setKey.value.trim();
      const data = await api('POST', '/api/config/test-groq', key ? { groq_api_key: key } : {});
      setSettingsMessage('ok', data.message || 'Chave válida.');
    } catch (e) {
      setSettingsMessage('error', e.message);
    } finally {
      setBtnLoading(dom.setTest, false);
    }
  }

  async function testProvider(provider, input, btn) {
    setSettingsMessage('', '');
    setBtnLoading(btn, true);
    try {
      const key = input.value.trim();
      const data = await api('POST', '/api/config/test-provider', key ? { provider, api_key: key } : { provider });
      setSettingsMessage('ok', data.message || 'Chave válida.');
    } catch (e) {
      setSettingsMessage('error', e.message);
    } finally {
      setBtnLoading(btn, false);
    }
  }

  async function saveSettings() {
    setSettingsMessage('', '');
    const body = {
      groq_chat_model: dom.setModel.value,
      auto_send_voice: dom.setAutosend.checked,
      startup_enabled: dom.setStartup.checked,
      chat_provedor: dom.setProvider.value || 'auto',
      groq_reserva_conversa: dom.setGroqReserve.checked,
      conferente: dom.setConferente.value || 'auto',
    };
    if (dom.setLimite.value.trim() !== '') body.limite_mensal_usd = dom.setLimite.value.trim();
    const key = dom.setKey.value.trim();
    if (key) body.groq_api_key = key;
    const claudeKey = dom.setClaudeKey.value.trim();
    if (claudeKey) body.anthropic_api_key = claudeKey;
    const geminiKey = dom.setGeminiKey.value.trim();
    if (geminiKey) body.gemini_api_key = geminiKey;
    setBtnLoading(dom.setSave, true);
    try {
      state.config = await api('POST', '/api/config', body);
      dom.setKey.value = '';
      dom.setClaudeKey.value = '';
      dom.setGeminiKey.value = '';
      updateGroqStatus();
      closeModal(dom.settingsModal);
      toast('Configurações salvas.', 'ok');
    } catch (e) {
      setSettingsMessage('error', e.message);
      await loadConfig();
      dom.setStartup.checked = !!(state.config && state.config.startup_enabled);
    } finally {
      setBtnLoading(dom.setSave, false);
    }
  }

  async function openVaultFolder() {
    try {
      await api('POST', '/api/system/open-vault-folder', {});
    } catch (e) {
      setSettingsMessage('error', e.message);
    }
  }

  // =====================================================================
  // Eventos
  // =====================================================================
  function bindEvents() {
    $('#btn-collapse').addEventListener('click', () => setSidebarCollapsed(true));
    $('#btn-expand').addEventListener('click', () => setSidebarCollapsed(false));
    $('#sidebar-backdrop').addEventListener('click', () => setSidebarCollapsed(true, false));
    $('#btn-new-chat').addEventListener('click', newChat);
    $('#btn-settings').addEventListener('click', openSettings);
    dom.groqStatus.addEventListener('click', openSettings);
    $('#btn-vault-refresh').addEventListener('click', () => { loadTree(); toast('Vault recarregado.'); });
    dom.ocPill.addEventListener('click', () => openDrawer(dom.ocDrawer));
    for (const seg of $$('.topbar .seg')) seg.addEventListener('click', () => setView(seg.dataset.view));

    let sbTimer = null;
    dom.sbSearch.addEventListener('input', () => {
      clearTimeout(sbTimer);
      sbTimer = setTimeout(() => {
        state.sbQuery = dom.sbSearch.value;
        renderChats();
        renderTree();
      }, 150);
    });
    dom.sbSearch.addEventListener('keydown', (ev) => {
      if (ev.key === 'Escape') {
        dom.sbSearch.value = '';
        state.sbQuery = '';
        renderChats();
        renderTree();
      }
    });

    let vvTimer = null;
    dom.vaultViewSearch.addEventListener('input', () => {
      clearTimeout(vvTimer);
      vvTimer = setTimeout(() => {
        state.vaultView.query = dom.vaultViewSearch.value;
        searchVaultView();
      }, 250);
    });
    $('#btn-new-note').addEventListener('click', openNewNoteModal);
    $('#btn-memory').addEventListener('click', openMemory);
    $('#btn-memory-vault').addEventListener('click', openMemory);
    dom.newNoteSave.addEventListener('click', createNewNote);
    dom.newNoteTitle.addEventListener('keydown', (ev) => { if (ev.key === 'Enter') { ev.preventDefault(); dom.newNoteContent.focus(); } });

    for (const card of $$('.hero-card')) card.addEventListener('click', () => handleQuickChip(card.dataset.chip));
    for (const pill of $$('.mode-switch .mode-pill')) {
      pill.addEventListener('click', () => {
        setMode(pill.dataset.mode);
        dom.input.focus();
      });
    }
    dom.agentBtn.addEventListener('click', (ev) => {
      ev.stopPropagation();
      if (dom.agentMenu.classList.contains('hidden')) openAgentMenu();
      else closeAgentMenu();
    });
    dom.agentBtn.addEventListener('keydown', (ev) => {
      if ((ev.key === 'ArrowDown' || ev.key === 'ArrowUp') && dom.agentMenu.classList.contains('hidden')) {
        ev.preventDefault();
        openAgentMenu();
      }
    });
    dom.agentMenu.addEventListener('keydown', handleAgentMenuKey);
    document.addEventListener('mousedown', (ev) => {
      if (!dom.agentMenu.classList.contains('hidden') && !dom.agentPicker.contains(ev.target)) closeAgentMenu();
    });

    dom.composer.addEventListener('submit', (ev) => { ev.preventDefault(); sendMessage(); });
    dom.input.addEventListener('input', () => { autosize(); updateMention(); });
    dom.input.addEventListener('click', updateMention);
    dom.input.addEventListener('blur', () => setTimeout(() => { if (document.activeElement !== dom.input) closeMention(); }, 120));
    dom.input.addEventListener('keyup', (ev) => {
      if (ev.key === 'ArrowLeft' || ev.key === 'ArrowRight' || ev.key === 'Home' || ev.key === 'End') updateMention();
    });
    dom.input.addEventListener('keydown', (ev) => {
      if (ev.isComposing || ev.keyCode === 229) return;
      if (handleMentionKey(ev)) return;
      if (ev.key === 'Enter' && !ev.shiftKey && !ev.isComposing && ev.keyCode !== 229) {
        ev.preventDefault();
        sendMessage();
      }
    });
    dom.micBtn.addEventListener('click', toggleMic);
    dom.voiceBtn.addEventListener('click', toggleVoiceLive);
    dom.vlSend.addEventListener('click', vlSendNow);
    dom.vlEnd.addEventListener('click', endVoiceLive);
    dom.notePdf.addEventListener('click', exportNotePdf);
    window.addEventListener('afterprint', clearPrintSheet);

    for (const tab of $$('[data-note-tab]')) tab.addEventListener('click', () => setNoteTab(tab.dataset.noteTab));
    dom.noteSave.addEventListener('click', saveNote);
    dom.noteEditor.addEventListener('keydown', (ev) => {
      if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 's') {
        ev.preventDefault();
        saveNote();
      }
    });
    $('#note-pin').addEventListener('click', () => { if (state.note) pinNote(state.note.path, state.note.title); });
    dom.specWorkdir.addEventListener('input', updateWorkdirHint);
    $('#note-opencode').addEventListener('click', () => { if (state.note) openSpecModal({ notePaths: [state.note.path] }); });
    $('#note-delete').addEventListener('click', deleteNote);

    dom.specGenerate.addEventListener('click', generateSpec);
    dom.specRun.addEventListener('click', runSpec);
    dom.specExtra.addEventListener('keydown', (ev) => { if (ev.key === 'Enter') { ev.preventDefault(); generateSpec(); } });

    $('#oc-new').addEventListener('click', () => openSpecModal({}));
    dom.ocSaveSummary.addEventListener('click', saveSummary);

    dom.setTest.addEventListener('click', testGroq);
    dom.setClaudeTest.addEventListener('click', () => testProvider('claude', dom.setClaudeKey, dom.setClaudeTest));
    dom.setGeminiTest.addEventListener('click', () => testProvider('gemini', dom.setGeminiKey, dom.setGeminiTest));
    dom.setSave.addEventListener('click', saveSettings);
    dom.setOpenVault.addEventListener('click', openVaultFolder);
    dom.setKey.addEventListener('keydown', (ev) => { if (ev.key === 'Enter') { ev.preventDefault(); saveSettings(); } });

    $('#confirm-ok').addEventListener('click', () => settleConfirm(true));
    $('#confirm-cancel').addEventListener('click', () => settleConfirm(false));

    document.addEventListener('click', (ev) => {
      const closer = ev.target.closest('[data-close]');
      if (closer) {
        closeById(closer.dataset.close);
        return;
      }
      const copyBtn = ev.target.closest('[data-copy-code]');
      if (copyBtn) {
        const code = copyBtn.closest('.code-block')?.querySelector('code');
        if (code) copyText(code.textContent).then((ok) => toast(ok ? 'Código copiado.' : 'Não foi possível copiar.'));
      }
    });

    for (const modal of [dom.specModal, dom.settingsModal, dom.noteModal, dom.confirmModal]) {
      modal.addEventListener('mousedown', (ev) => {
        if (ev.target !== modal) return;
        if (modal === dom.confirmModal) settleConfirm(false);
        else closeModal(modal);
      });
    }

    document.addEventListener('keydown', (ev) => {
      if (ev.key !== 'Escape') return;
      if (vl.active) { ev.preventDefault(); endVoiceLive(); return; }
      if (isOpen(dom.confirmModal)) { settleConfirm(false); return; }
      for (const m of [dom.specModal, dom.settingsModal, dom.noteModal]) {
        if (isOpen(m)) { closeModal(m); return; }
      }
      if (rec.recorder && rec.recorder.state === 'recording') return;
      if (isOpen(dom.noteDrawer)) { closeDrawer(dom.noteDrawer); return; }
      if (isOpen(dom.ocDrawer)) { closeDrawer(dom.ocDrawer); return; }
      if (isNarrow() && !dom.app.classList.contains('sidebar-collapsed')) setSidebarCollapsed(true, false);
    });

    document.addEventListener('visibilitychange', () => {
      if (!document.hidden) {
        loadTree();
        pollOpencode();
      }
    });

    let lastNarrow = isNarrow();
    window.addEventListener('resize', () => {
      const narrow = isNarrow();
      if (narrow !== lastNarrow) {
        lastNarrow = narrow;
        setSidebarCollapsed(narrow ? true : !!lsGet(LS.sidebar, false), false);
      }
    });

    window.addEventListener('pagehide', () => { endVoiceLive(); stopSpeaking(); });
    window.addEventListener('beforeunload', (ev) => {
      if (noteIsDirty() || (rec.recorder && rec.recorder.state === 'recording')) {
        ev.preventDefault();
        ev.returnValue = '';
      }
    });

    for (const img of $$('img.brand-logo, img.emblem-logo')) {
      img.addEventListener('error', () => { img.classList.add('hidden'); });
    }
  }

  // =====================================================================
  // Inicialização
  // =====================================================================
  async function init() {
    hydrateIcons();
    setSidebarCollapsed(isNarrow() ? true : !!lsGet(LS.sidebar, false), false);
    setMode(state.mode);
    dom.thinkToggle.addEventListener('click', () => setThinkMore(!state.thinkMore));
    bindEvents();
    renderPinned();
    updateEmptyState();
    autosize();
    setView(state.view);

    await loadConfig();
    await Promise.all([loadChats(), loadTree(), loadAgents()]);
    if (!agentById(state.ocAgent)) {
      const fallback = OC_CHAT_DEFAULT_AGENT;
      state.ocAgent = agentById(fallback) ? fallback : (state.agents[0] || DEFAULT_AGENTS[0]).id;
    }
    renderAgentPicker();
    renderOcPill();
    pollOpencode();

    const last = lsGet(LS.lastChat, null);
    if (last && state.chats.some((c) => c.id === last)) await openChat(last, true);
    if (state.view === 'chat') dom.input.focus();

    setInterval(heartbeat, 30000);
    setInterval(() => { if (!document.hidden) loadTree(); }, 60000);
  }

  // Exposto apenas para diagnóstico no console (sem dados sensíveis).
  window.Pegasus = { renderMarkdown: MD.render, state };

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
