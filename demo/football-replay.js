/* Rejeu d'exécutions réelles de l'agent football.
 *
 * Aucun modèle ici et aucun calcul de réponse : la page affiche ce que l'agent LangGraph a fait, étape par étape,
 * quand un vrai LLM lui a posé les questions de golden.yaml (voir .github/workflows/eval-llm.yml).
 *
 * Utilisation : <div id="fa-replay"></div>, puis football-replay-data.js, puis ce fichier. Voir demo/README.md.
 */
(function (root) {
  'use strict';

  const norm = s => String(s).normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const EMPTY_WORDS = new Set(('a au aux avec ce combien comment dans de des du elle en est et il la le les on ou par pour quel ' +
    'quelle quels quelles qui sa se ses son sur un une l d t m n s qu y fait ete ont sont etait').split(' '));
  const words = q => norm(q).split(/[^a-z0-9]+/).filter(w => w && !EMPTY_WORDS.has(w));

  const FILTERS = {
    all: ['Toutes', () => true],
    right: ['Justes', r => r.outcome === 'juste'],
    wrong: ['Échecs', r => r.outcome !== 'juste'],
    checked: ['Le contrôle est intervenu', r => r.draft_flagged],
    refusal: ['Réponse attendue : « je ne sais pas »', r => r.expected === 'refus'],
    comment: ['Commentées', r => Boolean(r.comment)]
  };

  /** Questions enregistrées qui contiennent tous les mots tapés. Aucune correspondance : liste vide, jamais d'invention. */
  function search(results, query, filter) {
    const wanted = words(query || '');
    const typed = (query || '').trim() !== '';
    return results.filter(r => {
      if (!FILTERS[filter || 'all'][1](r)) return false;
      if (!typed) return true;
      const text = norm(r.question);
      return wanted.length > 0 && wanted.every(w => text.includes(w));
    });
  }

  const fr = x => String(x).replace('.', ',');
  const seconds = ms => ms < 1000 ? ms + ' ms' : fr((ms / 1000).toFixed(1)) + ' s';
  const expected = r => r.expected === 'refus' ? 'dire que les données ne permettent pas de répondre'
    : r.expected.map(v => typeof v === 'number' ? fr(Math.round(v * 100) / 100) : v).join(', ');

  function verdict(r) {
    if (r.outcome === 'juste') return r.flagged ? ['Juste, affichée avec un avertissement', 'warn'] : ['Juste', 'ok'];
    if (r.outcome === 'sans réponse') return ['Sans réponse', 'warn'];
    return r.flagged ? ['Fausse, affichée avec un avertissement', 'warn'] : ['Fausse, sans avertissement', 'bad'];
  }

  /** Résultat d'outil → { fields: [[clé, valeur]], tables: [{ name, columns, rows, hidden }] }. */
  function tabulate(result) {
    const fields = [], tables = [];
    for (const [k, v] of Object.entries(result)) {
      if (k.endsWith('_hidden') || k === 'columns' || k === 'query' || v === null) continue;
      if (Array.isArray(v) && v.length === 1 && typeof v[0] === 'object') {
        fields.push(...Object.entries(v[0]).filter(e => e[1] !== null)); // une seule ligne : tout reste visible sans défiler
      } else if (Array.isArray(v) && v.length && typeof v[0] === 'object') {
        tables.push({ name: k, columns: Object.keys(v[0]), rows: v.map(o => Object.values(o)), hidden: result[k + '_hidden'] || 0 });
      } else if (Array.isArray(v)) fields.push([k, v.length ? v.join(', ') : 'aucune ligne']);
      else if (typeof v === 'object') fields.push(...Object.entries(v).filter(e => e[1] !== null));
      else fields.push([k, v]);
    }
    return { fields, tables };
  }

  const api = { search, tabulate, verdict, expected, FILTERS };
  if (typeof module !== 'undefined' && module.exports) { module.exports = api; return; }
  root.FootballReplay = api;

  // ------------------------------------------------------------------ interface

  const CSS = `
.fr{--fr-ok:var(--ok,#1E7A46);--fr-bad:var(--bad,#B3261E);--fr-warn:var(--signal,#A34A0B);--fr-line:var(--line,#D6DBE3);
  --fr-muted:var(--muted,#4D5562);--fr-accent:var(--accent,#1F4E8C);--fr-soft:var(--accent-soft,#E7EEF8);
  --fr-mono:var(--mono,ui-monospace,Menlo,monospace);background:var(--surface,#fff);color:var(--ink,#141820);
  border:1.5px solid var(--fr-accent);border-radius:8px;overflow:hidden;font-size:15px;line-height:1.5}
.fr *{box-sizing:border-box}
.fr p{margin:0}
.fr-head{padding:14px 18px;background:var(--fr-soft);border-bottom:1px solid var(--fr-line);display:flex;flex-direction:column;gap:10px}
.fr-meta{font-size:14px;color:var(--fr-muted)}
.fr-row{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.fr button,.fr select,.fr input{font:inherit;color:inherit;background:var(--surface,#fff);border:1px solid var(--fr-line);border-radius:4px;padding:8px 12px;min-height:44px}
.fr button{cursor:pointer}
.fr button[aria-pressed=true]{background:var(--fr-accent);border-color:var(--fr-accent);color:var(--paper,#fff)}
.fr :focus-visible{outline:2px solid var(--fr-warn);outline-offset:2px}
.fr-score{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px}
.fr-score div{background:var(--surface,#fff);border:1px solid var(--fr-line);border-radius:6px;padding:10px 12px;font-size:14px}
.fr-score b{display:block;font-size:22px;font-variant-numeric:tabular-nums}
.fr-body{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.7fr)}
.fr-side{border-right:1px solid var(--fr-line);padding:14px;display:flex;flex-direction:column;gap:10px;min-width:0}
.fr-side input,.fr-side select{width:100%}
.fr-list{list-style:none;margin:0;padding:0;max-height:560px;overflow-y:auto;display:flex;flex-direction:column;gap:4px}
.fr-list button{width:100%;text-align:left;display:flex;flex-direction:column;gap:2px;border-color:transparent;padding:8px 10px}
.fr-list button:hover{border-color:var(--fr-line)}
.fr-tag{font-size:13px;color:var(--fr-muted)}
.fr .ok{color:var(--fr-ok)}.fr .bad{color:var(--fr-bad)}.fr .warn{color:var(--fr-warn)}
.fr-list button[aria-pressed=true] .fr-tag{color:inherit}
.fr-main{padding:18px;display:flex;flex-direction:column;gap:14px;min-width:0}
.fr-q{font-size:19px;font-weight:600;margin:0;line-height:1.3}
.fr-verdict{border-left:4px solid currentColor;padding:2px 12px}
.fr-verdict span{color:var(--ink,#141820)}
.fr-comment{background:var(--fr-soft);border-radius:6px;padding:10px 12px}
.fr-steps{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:12px}
.fr-steps li{border:1px solid var(--fr-line);border-radius:6px;padding:10px 12px;display:flex;flex-direction:column;gap:8px;min-width:0}
.fr-steps li[hidden]{display:none}
.fr-steps h4{margin:0;font-size:15px;display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap}
.fr-steps h4 small{font-weight:400;font-family:var(--fr-mono);font-size:13px;color:var(--fr-muted)}
.fr pre{margin:0;padding:10px 12px;border-radius:4px;background:var(--code-bg,#121821);color:var(--code-ink,#E5EAF2);font-family:var(--fr-mono);font-size:13px;white-space:pre-wrap;overflow-wrap:anywhere}
.fr-text{white-space:pre-wrap;overflow-wrap:anywhere}
.fr mark{background:none;color:var(--fr-bad);font-weight:700;text-decoration:underline wavy}
.fr-table{overflow-x:auto}
.fr table{border-collapse:collapse;font-size:13px;font-variant-numeric:tabular-nums;width:auto}
.fr th,.fr td{padding:4px 10px 4px 0;border-bottom:1px solid var(--fr-line);text-align:left;white-space:nowrap}
.fr-credit{padding:10px 18px;border-top:1px solid var(--fr-line);font-size:13px;color:var(--fr-muted)}
@media (max-width:760px){.fr-body{grid-template-columns:minmax(0,1fr)}.fr-side{border-right:0;border-bottom:1px solid var(--fr-line)}.fr-list{max-height:260px}}`;

  function h(tag, attrs, ...children) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
      else if (v === true) e.setAttribute(k, '');
      else if (v !== false && v != null) e.setAttribute(k, v);
    }
    e.append(...children.filter(c => c != null));
    return e;
  }

  /** Texte du LLM, les nombres refusés par le contrôle étant soulignés. */
  function answerText(text, refused) {
    const p = h('p', { class: 'fr-text' });
    let rest = text;
    for (const token of refused || []) {
      const i = rest.indexOf(token);
      if (i < 0) continue;
      p.append(rest.slice(0, i), h('mark', {}, token));
      rest = rest.slice(i + token.length);
    }
    p.append(rest || (text ? '' : '(réponse vide)'));
    return p;
  }

  function toolResult(result) {
    const { fields, tables } = tabulate(result);
    const out = [];
    if (fields.length) out.push(h('p', { class: 'fr-text' }, fields.map(([k, v]) => k + ' : ' + (typeof v === 'number' ? fr(v) : v)).join(' · ')));
    for (const t of tables) {
      out.push(h('div', { class: 'fr-table', tabindex: '0', role: 'region', 'aria-label': 'Résultat : ' + t.name },
        h('table', {}, h('thead', {}, h('tr', {}, ...t.columns.map(c => h('th', { scope: 'col' }, c)))),
          h('tbody', {}, ...t.rows.map(r => h('tr', {}, ...r.map(v => h('td', {}, v === null ? '' : typeof v === 'number' ? fr(v) : String(v)))))))));
      if (t.hidden) out.push(h('p', { class: 'fr-tag' }, 'et ' + t.hidden + ' lignes de plus, vues par le LLM mais non affichées ici'));
    }
    return out;
  }

  function stepCard(step, next, i) {
    const title = (name, small) => h('h4', {}, h('span', {}, (i + 1) + '. ' + name), h('small', {}, small || ''));
    if (step.type === 'llm') {
      const small = seconds(step.latency_ms) + ' · ' + step.input_tokens + ' jetons lus, ' + step.output_tokens + ' écrits';
      if (step.tool_calls.length) {
        return h('li', {}, title('Le LLM choisit ' + (step.tool_calls.length > 1 ? 'des outils' : 'un outil'), small),
          h('p', {}, step.tool_calls.map(c => c.name).join(', ')));
      }
      if ('unreadable' in step) {
        return h('li', {}, title("Message illisible", small), step.unreadable ? h('pre', {}, step.unreadable) : null,
          h('p', { class: 'warn' }, "Le modèle a écrit " + step.output_tokens + " jetons, mais le serveur n'a transmis ni texte ni appel d'outil. L'agent lui demande de recommencer."));
      }
      const refused = next && next.type === 'verify' ? next.unsupported : [];
      return h('li', {}, title('Le LLM rédige une réponse', small), answerText(step.content, refused));
    }
    if (step.type === 'tool') {
      const sql = step.name === 'run_sql';
      const call = sql ? String(step.args.query || '') : step.name + '(' + Object.entries(step.args).map(([k, v]) => k + '=' + JSON.stringify(v)).join(', ') + ')';
      return h('li', {}, title(sql ? 'Requête SQL' : 'Outil ' + step.name, seconds(step.latency_ms)), h('pre', {}, call), ...toolResult(step.result));
    }
    if (step.type === 'verify') {
      const n = step.checked.length;
      const text = !n ? 'Aucun nombre à contrôler dans cette réponse.'
        : step.ok ? n + (n > 1 ? ' nombres retrouvés' : ' nombre retrouvé') + ' dans les résultats des outils : ' + step.checked.join(' ; ')
          : 'Non justifié par les résultats des outils : ' + step.unsupported.join(' ; ');
      return h('li', {}, title('Contrôle des chiffres'), h('p', { class: step.ok ? (n ? 'ok' : '') : 'bad' }, text),
        step.feedback ? h('p', {}, 'La réponse est renvoyée au LLM pour correction.')
          : !step.ok ? h('p', {}, "Deuxième refus : la réponse est affichée avec un avertissement.") : null);
    }
    return h('li', {}, title("Arrêt : trop d'étapes sans réponse"));
  }

  function init(host, data) {
    if (!data || !data.runs.length) { host.textContent = 'Exécutions enregistrées introuvables (football-replay-data.js).'; return; }
    if (!document.getElementById('fr-css')) document.head.append(h('style', { id: 'fr-css' }, CSS));
    let run = data.runs.filter(r => r.meta.set === 'golden').pop() || data.runs[0], filter = 'all', current = null, timer = null;

    const models = h('div', { class: 'fr-row', role: 'group', 'aria-label': 'Modèle' });
    const meta = h('p', { class: 'fr-meta' }), score = h('div', { class: 'fr-score' });
    const input = h('input', { type: 'search', 'aria-label': 'Chercher parmi les questions enregistrées', placeholder: 'Chercher : Haaland, Euro 2020…', oninput: () => list() });
    const select = h('select', { 'aria-label': 'Filtrer', onchange: e => { filter = e.target.value; list(); } },
      ...Object.entries(FILTERS).map(([k, [label]]) => h('option', { value: k }, label)));
    const ul = h('ul', { class: 'fr-list' }), count = h('p', { class: 'fr-tag', 'aria-live': 'polite' }), main = h('div', { class: 'fr-main' });

    function header() {
      const m = run.meta, s = run.summary;
      models.replaceChildren(...data.runs.map(r => h('button', { type: 'button', 'aria-pressed': String(r === run), onclick: () => { run = r; header(); list(); show((current && r.results.find(x => x.id === current.id)) || r.results[0]); } }, r.meta.model + (r.meta.set === 'holdout' ? ' · jeu réservé' : ''))));
      meta.replaceChildren('Enregistré le ' + m.date + ' sur ' + (m.machines || [m.machine]).join(' et ') + ' (' + m.server + '). ',
        m.run_url ? h('a', { href: m.run_url }, "Journal de l'exécution") : '',
        m.set === 'holdout' ? '. Ces questions n’ont jamais servi à corriger l’agent.' : '. Ces questions ont aussi servi à corriger l’agent.');
      const card = (big, text) => h('div', {}, h('b', {}, big), text);
      score.replaceChildren(
        card(s.with_check.correct + ' / ' + s.questions, 'réponses justes (' + s.without_check.correct + ' sans le contrôle des chiffres)'),
        card(s.without_check.wrong_silent + ' → ' + s.with_check.wrong_silent, 'réponses fausses affichées sans avertissement, sans puis avec le contrôle'),
        card(s.with_check.correct_refusals + ' / ' + s.refusal_questions, 'questions sans réponse possible où l’agent le dit'),
        card(fr(s.latency_median_s) + ' s', 'durée médiane d’une réponse, sans carte graphique'));
    }

    function list() {
      const found = search(run.results, input.value, filter);
      ul.replaceChildren(...found.map(r => {
        const [label, cls] = verdict(r);
        return h('li', {}, h('button', { type: 'button', 'aria-pressed': String(Boolean(current) && r.id === current.id), onclick: () => { show(r); list(); } },
          h('span', {}, r.question), h('span', { class: 'fr-tag ' + cls }, label + (r.comment ? ' · commentée' : ''))));
      }));
      count.textContent = found.length ? found.length + ' question' + (found.length > 1 ? 's' : '') + ' sur ' + run.results.length
        : 'Aucune question enregistrée ne correspond. Cette page ne contient pas de modèle et ne calcule aucune réponse : pour poser votre question, installez le projet (voir le README).';
    }

    function show(r) {
      clearInterval(timer);
      current = r;
      const [label, cls] = verdict(r);
      const cards = r.steps.map((s, i) => stepCard(s, r.steps[i + 1], i));
      const end = h('div', { class: 'fr-verdict ' + cls }, h('b', {}, label), h('br'), h('span', {}, 'Réponse attendue, recalculée en SQL : ' + expected(r) + '. Durée totale : ' + seconds(Math.round(r.latency_s * 1000)) + '.'));
      if (r.expected === 'refus') end.lastChild.textContent = 'Attendu : ' + expected(r) + '. Durée totale : ' + seconds(Math.round(r.latency_s * 1000)) + '.';
      const rest = [end, r.comment ? h('p', { class: 'fr-comment' }, r.comment) : null, r.error ? h('p', { class: 'bad' }, r.error) : null].filter(Boolean);
      const replay = h('button', { type: 'button', onclick: () => {
        clearInterval(timer);
        const all = [...cards, ...rest];
        all.forEach(c => { c.hidden = true; });
        let k = 0;
        const step = () => { if (k < all.length) all[k++].hidden = false; else clearInterval(timer); };
        step();
        timer = setInterval(step, 1200);
      } }, 'Revoir pas à pas');
      main.replaceChildren(h('h3', { class: 'fr-q' }, r.question), h('div', { class: 'fr-row' }, replay), h('ol', { class: 'fr-steps' }, ...cards), ...rest);
    }

    host.classList.add('fr');
    host.replaceChildren(
      h('div', { class: 'fr-head' }, h('p', {}, h('b', {}, 'Rejeu d’exécutions réelles. '), 'Un vrai LLM a répondu à ces questions ; cette page montre chaque étape enregistrée, erreurs comprises. Elle ne contient pas de modèle.'), models, meta, score),
      h('div', { class: 'fr-body' }, h('div', { class: 'fr-side' }, input, select, count, ul), main),
      h('p', { class: 'fr-credit' }, 'Données : StatsBomb Open Data. Code et évaluation : ', h('a', { href: 'https://github.com/AmineOub-code/football-analyst-agent' }, 'football-analyst-agent'), '.'));
    header();
    show(run.results.find(r => r.comment && r.retried && r.outcome === 'juste') || run.results.find(r => r.comment) || run.results[0]);
    list();
  }

  root.FootballReplay.init = init;
  const boot = () => document.querySelectorAll('#fa-replay').forEach(e => init(e, root.FA_REPLAY));
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot); else boot();
})(typeof window !== 'undefined' ? window : globalThis);
