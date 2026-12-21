/* Football Analyst Agent : démo hors ligne dans le navigateur.

   Reprend l'agent du dépôt (https://github.com/AmineOub-code/football-analyst-agent) sans serveur :
   - les 6 outils sont réimplémentés en JavaScript sur les mêmes vues StatsBomb (fichier football-agent-data.js,
     généré par `python -m football_agent.demo.export`) ;
   - un routeur déterministe en français remplace le LLM : il choisit les outils et leurs arguments,
     puis rédige la réponse à partir des résultats ;
   - la vérification des chiffres est un portage de agent/verifier.py : chaque nombre de la réponse doit
     venir d'un résultat d'outil, d'une déduction simple, ou de la question.
   Aucune requête réseau, aucune dépendance. La partie DOM ne s'active que si #fa-demo existe.

   Mode IA (facultatif) : si le conteneur porte data-llm-endpoint (ex. /api/agent sur le portfolio), un vrai LLM
   choisit les outils côté serveur (mêmes outils, mêmes données, même vérification) ; sinon, ou en cas d'échec,
   la démo reste 100 % hors ligne. */
(function (root) {
  'use strict';

  // ------------------------------------------------------------------ texte

  function norm(s) {
    // équivalent de tools._norm : NFKD, ASCII seulement, minuscules, tirets -> espaces
    return String(s == null ? '' : s).normalize('NFKD').replace(/[^\x00-\x7F]/g, '')
      .toLowerCase().replace(/-/g, ' ').replace(/\s+/g, ' ').trim();
  }
  function normQ(s) {
    // question : apostrophes et ponctuation -> espaces
    return norm(String(s || '').replace(/[’'`]/g, ' ')).replace(/[?!.,;:()«»"]/g, ' ').replace(/\s+/g, ' ').trim();
  }

  // ------------------------------------------------------------------ similarité (rapidfuzz)

  function lcs(a, b) {
    if (!a.length || !b.length) return 0;
    let prev = new Array(b.length + 1).fill(0), cur = new Array(b.length + 1).fill(0);
    for (let i = 1; i <= a.length; i++) {
      const ca = a.charCodeAt(i - 1);
      for (let j = 1; j <= b.length; j++) {
        cur[j] = ca === b.charCodeAt(j - 1) ? prev[j - 1] + 1 : (prev[j] > cur[j - 1] ? prev[j] : cur[j - 1]);
      }
      const t = prev; prev = cur; cur = t;
    }
    return prev[b.length];
  }
  const indel = (a, b) => a.length + b.length - 2 * lcs(a, b);
  function ratio(a, b) {
    const n = a.length + b.length;
    if (!n) return 100;
    return 100 * (1 - indel(a, b) / n);
  }
  function tokenSetRatio(a, b) {
    const ta = new Set(a.split(' ').filter(Boolean)), tb = new Set(b.split(' ').filter(Boolean));
    if (!ta.size || !tb.size) return 0;
    const inter = [...ta].filter(t => tb.has(t)).sort();
    const dab = [...ta].filter(t => !tb.has(t)).sort(), dba = [...tb].filter(t => !ta.has(t)).sort();
    if (inter.length && (!dab.length || !dba.length)) return 100;
    const sab = dab.join(' '), sba = dba.join(' '), sect = inter.join(' ');
    const sl = sect.length, sabLen = sl + (sl ? 1 : 0) + sab.length, sbaLen = sl + (sl ? 1 : 0) + sba.length;
    let res = 100 * (1 - indel(sab, sba) / (sabLen + sbaLen));
    if (!sl) return res;
    const dA = (sl ? 1 : 0) + sab.length, dB = (sl ? 1 : 0) + sba.length;
    res = Math.max(res, 100 * (1 - dA / (sl + sabLen)), 100 * (1 - dB / (sl + sbaLen)));
    return res;
  }
  function partialRatio(a, b) {
    const [s, l] = a.length <= b.length ? [a, b] : [b, a];
    if (!s.length) return 0;
    let best = 0;
    for (let i = 0; i + s.length <= l.length; i++) {
      best = Math.max(best, ratio(s, l.slice(i, i + s.length)));
      if (best === 100) break;
    }
    return best;
  }
  function wratio(a, b) {
    // version simplifiée de rapidfuzz.fuzz.WRatio
    if (!a || !b) return 0;
    const lr = Math.max(a.length, b.length) / Math.min(a.length, b.length);
    let r = ratio(a, b);
    if (lr < 1.5) return Math.max(r, 0.95 * tokenSetRatio(a, b));
    const scale = lr < 8 ? 0.9 : 0.6;
    return Math.max(r, partialRatio(a, b) * scale, tokenSetRatio(a, b) * 0.95 * scale);
  }
  const r1 = x => Math.round(x * 10) / 10;

  // ------------------------------------------------------------------ nombres

  const round = (x, d) => { const f = Math.pow(10, d); return Math.round((x + Number.EPSILON * Math.sign(x)) * f) / f; };
  function fr(x, d) {
    if (d === undefined) d = Number.isInteger(x) ? 0 : 2;
    return x.toLocaleString('fr-FR', { minimumFractionDigits: d, maximumFractionDigits: d });
  }

  // ------------------------------------------------------------------ vérification (port de verifier.py)

  const NUMBER_RE = /(?<![\w/])[-−]?\d+(?:[ \u202f\u00a0]\d{3})*(?:[.,]\d+)?\s?%?(?![\w/])/g;
  const SEASON_RE = /\b(19|20)\d{2}\s*[/-]\s*(19|20)?\d{2}\b/g;
  const DATE_RE = /\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}\/\d{1,2}\/\d{2,4}\b/g;
  const MAX_PAIRWISE = 120;

  function parseNumber(token) {
    let t = token.trim().replace('−', '-');
    const pct = t.endsWith('%');
    t = t.replace(/%$/, '').trim().replace(/[ \u202f\u00a0]/g, '').replace(',', '.');
    const decimals = t.includes('.') ? t.split('.')[1].length : 0;
    return [parseFloat(t), decimals, pct];
  }
  function extractNumbers(text) {
    const cleaned = String(text).replace(DATE_RE, ' ').replace(SEASON_RE, ' ');
    const out = [];
    for (const m of cleaned.matchAll(NUMBER_RE)) {
      const tok = m[0].trim();
      const [v, , pct] = parseNumber(tok);
      if (!pct && v >= 1900 && v <= 2100 && Number.isInteger(v)) continue; // une année
      out.push(tok);
    }
    return out;
  }
  function collectValues(obj, acc) {
    acc = acc || new Set();
    if (typeof obj === 'boolean' || obj == null) return acc;
    if (typeof obj === 'number') acc.add(obj);
    else if (typeof obj === 'string') {
      for (const m of obj.matchAll(NUMBER_RE)) { const v = parseNumber(m[0])[0]; if (isFinite(v)) acc.add(v); }
    } else if (Array.isArray(obj)) obj.forEach(v => collectValues(v, acc));
    else if (typeof obj === 'object') Object.values(obj).forEach(v => collectValues(v, acc));
    return acc;
  }
  const near = (value, decimals, cand) => Math.abs(cand - value) <= 0.5 * Math.pow(10, -decimals) + 1e-9;

  function verifyAnswer(answer, toolOutputs, question, derivable) {
    const qv = extractNumbers(question || '').map(t => parseNumber(t)[0]);
    const pool = [...new Set([...collectValues(toolOutputs), ...qv])];
    const deriv = [...collectValues(derivable !== undefined ? derivable : toolOutputs)];
    const small = deriv.length <= MAX_PAIRWISE ? deriv : [];
    const rep = { ok: true, checked: [], supported: [], derived: [], unsupported: [] };
    for (const tok of extractNumbers(answer)) {
      const [value, decimals, pct] = parseNumber(tok);
      rep.checked.push(tok);
      const targets = pct ? [value, value / 100] : [value];
      if (targets.some(t => pool.some(c => near(t, t === value ? decimals : decimals + 2, c)))) { rep.supported.push(tok); continue; }
      if ([0, 1, 2, 3].includes(value) && !pct && decimals === 0) { rep.supported.push(tok); continue; }
      let found = false;
      outer: for (const a of small) for (const b of small) {
        if (a === b) continue;
        const cands = [a - b];
        if (b && (pct || decimals > 0)) cands.push(pct ? 100 * a / b : a / b);
        if (cands.some(c => near(value, decimals, c))) { found = true; break outer; }
      }
      (found ? rep.derived : rep.unsupported).push(tok);
    }
    rep.ok = rep.unsupported.length === 0;
    return rep;
  }
  function compactForLLM(result) {
    // comme graph.compact_for_llm : la carte des tirs ne compte que par son résumé
    const out = {};
    for (const [k, v] of Object.entries(result || {})) {
      if (k.startsWith('_')) continue;
      if (k === 'shots' && Array.isArray(v)) { out.shots_count = v.length; continue; }
      out[k] = Array.isArray(v) && v.length > 25 ? v.slice(0, 25) : v;
    }
    return out;
  }

  // ------------------------------------------------------------------ base

  const COMP_ALIASES = {
    'ligue 1 2021/2022': 'Ligue 1 2021/2022', 'ligue 1 2022/2023': 'Ligue 1 2022/2023',
    'coupe du monde 2022': 'Coupe du monde 2022', 'euro 2024': 'Euro 2024'
  };
  const TEAM_ALIASES = {
    psg: 'Paris Saint-Germain', paris: 'Paris Saint-Germain', 'paris saint germain': 'Paris Saint-Germain',
    om: 'Olympique de Marseille', marseille: 'Olympique de Marseille', ol: 'Lyon', lyon: 'Lyon',
    monaco: 'AS Monaco', nice: 'OGC Nice', reims: 'Stade de Reims', brest: 'Stade Brestois', ajaccio: 'AC Ajaccio',
    'saint etienne': 'Saint-Étienne', asse: 'Saint-Étienne', clermont: 'Clermont Foot',
  };
  // sélections nationales : nom français -> nom StatsBomb (sert aussi d'alias de recherche)
  const NATIONS_FR = {
    Maroc: 'Morocco', Argentine: 'Argentina', Allemagne: 'Germany', Angleterre: 'England', Espagne: 'Spain', 'Brésil': 'Brazil',
    Croatie: 'Croatia', 'Pays-Bas': 'Netherlands', Belgique: 'Belgium', Suisse: 'Switzerland', Italie: 'Italy', Pologne: 'Poland',
    Danemark: 'Denmark', 'Écosse': 'Scotland', 'Pays de Galles': 'Wales', 'États-Unis': 'United States', 'Corée du Sud': 'South Korea',
    Japon: 'Japan', Mexique: 'Mexico', 'Arabie saoudite': 'Saudi Arabia', 'Sénégal': 'Senegal', Tunisie: 'Tunisia', Cameroun: 'Cameroon',
    'Équateur': 'Ecuador', Serbie: 'Serbia', Autriche: 'Austria', Hongrie: 'Hungary', 'République tchèque': 'Czech Republic',
    Slovaquie: 'Slovakia', 'Slovénie': 'Slovenia', Roumanie: 'Romania', Turquie: 'Turkey', 'Géorgie': 'Georgia', Albanie: 'Albania',
    Australie: 'Australia', Qatar: 'Qatar', Canada: 'Canada', Portugal: 'Portugal', France: 'France', Ghana: 'Ghana', Iran: 'Iran',
    Uruguay: 'Uruguay', 'Costa Rica': 'Costa Rica', Ukraine: 'Ukraine'
  };
  const NAME_FR = {};
  for (const [frn, en] of Object.entries(NATIONS_FR)) { TEAM_ALIASES[norm(frn)] = en; NAME_FR[en] = frn; }
  Object.assign(TEAM_ALIASES, { hollande: 'Netherlands', galles: 'Wales', usa: 'United States', coree: 'South Korea', tchequie: 'Czech Republic' });
  const teamFr = t => NAME_FR[t] || t;
  const RESULT_FR = { V: 'victoire', N: 'nul', D: 'défaite' };
  const BODY_FR = { Head: 'tête', 'Right Foot': 'pied droit', 'Left Foot': 'pied gauche', Other: 'autre' };

  function competition(value) {
    if (!value) return null;
    const key = norm(value);
    for (const [a, l] of Object.entries(COMP_ALIASES)) if (norm(a) === key) return l;
    for (const [a, l] of Object.entries(COMP_ALIASES)) if (key.includes(norm(a)) || norm(a).includes(key)) return l;
    return value;
  }

  function createDB(D) {
    const players = D.players.map((p, i) => {
      const disp = norm(p[0]), full = norm(p[1]);
      return { i, name: p[0], full: p[1], minutes: p[2], disp, nfull: full, toks: [...new Set([...disp.split(' '), ...full.split(' ')])] };
    });
    const matchTeams = D.teams.slice(0, D.nMatchTeams);
    const matches = D.matches.map((m, i) => ({
      i, comp: D.comps[m[0]], date: m[1], stage: D.stages[m[2]], home: D.teams[m[3]], away: D.teams[m[4]], hs: m[5], as: m[6]
    }));
    const cols = D.pstatsCols;
    const pstats = D.pstats.map(r => {
      const o = { player_i: r[0], player: D.players[r[0]][0], team: D.teams[r[1]], competition_label: D.comps[r[2]] };
      for (let k = 3; k < cols.length; k++) o[cols[k]] = r[k];
      return o;
    });
    const teamMatches = D.teamMatches.map(r => {
      const m = matches[r[0]];
      return {
        competition_label: m.comp, match_date: m.date, stage: m.stage, team: D.teams[r[1]], opponent: D.teams[r[2]],
        venue: r[3] ? 'domicile' : 'extérieur', goals_for: r[4], goals_against: r[5], result: r[6],
        xg_for: r[7] / 100, xg_against: r[8] / 100, _xf: r[7], _xa: r[8]
      };
    });
    const S = D.shots, sc = D.xgScale;
    const shots = S.m.map((mi, k) => {
      const m = matches[mi];
      return {
        k, player_i: S.p[k], player: D.players[S.p[k]][0], team: D.teams[S.t[k]], opponent: D.teams[S.o[k]],
        competition_label: m.comp, match_date: m.date, minute: S.min[k], x: S.x[k], y: S.y[k], is_goal: !!S.g[k],
        shot_type: D.shotTypes[S.s[k]] || null, body_part: D.bodyParts[S.b[k]] || null,
        _sb: S.sb[k], _xm: S.xm[k], statsbomb_xg: S.sb3[k] / 1000, xg_model: S.xm3[k] / 1000
      };
    });

    function resolvePlayer(name, limit) {
      const q = norm(name), single = q.split(' ').length === 1;
      const scored = [];
      for (const p of players) {
        let s = Math.max(ratio(q, p.disp), ratio(q, p.nfull), tokenSetRatio(q, p.disp));
        if (single) { for (const t of p.toks) { const v = ratio(q, t); if (v > s) s = v; } }
        else s = Math.max(s, tokenSetRatio(q, p.nfull));
        scored.push([r1(s), p.minutes, p]);
      }
      scored.sort((a, b) => b[0] - a[0] || b[1] - a[1]);
      return scored.slice(0, limit || 5).map(([s, mins, p]) => ({ player: p.name, player_i: p.i, score: s, minutes: mins }));
    }
    function resolveTeam(name, limit) {
      const key = norm(name);
      if (TEAM_ALIASES[key] && matchTeams.includes(TEAM_ALIASES[key])) return [{ team: TEAM_ALIASES[key], score: 100 }];
      const hits = matchTeams.map(t => ({ team: t, score: r1(wratio(key, norm(t))) }));
      hits.sort((a, b) => b.score - a.score);
      return hits.slice(0, limit || 3);
    }
    return { D, players, matchTeams, matches, pstats, teamMatches, shots, resolvePlayer, resolveTeam };
  }

  // ------------------------------------------------------------------ outils (port de tools.py)

  function createTools(db) {
    const D = db.D;
    function player(name) {
      const hits = db.resolvePlayer(name);
      return hits.length && hits[0].score >= 85 ? [hits[0], hits] : [null, hits];
    }
    function team(name) {
      const hits = db.resolveTeam(name);
      return hits.length && hits[0].score >= 80 ? hits[0].team : null;
    }
    const homonyms = hits => {
      const others = hits.slice(1).filter(h => h.score >= 95).map(h => h.player);
      return others.length ? { other_matching_players: others } : {};
    };
    const clean = hits => hits.map(h => ({ player: h.player, score: h.score, minutes: h.minutes }));
    const SHOT_COLS = ['player', 'opponent', 'competition_label', 'match_date', 'minute', 'x', 'y', 'is_goal', 'shot_type', 'body_part', 'statsbomb_xg', 'xg_model'];
    const shotRow = r => { const o = {}; for (const c of SHOT_COLS) o[c] = r[c]; return o; };
    const strip = o => { const c = {}; for (const [k, v] of Object.entries(o)) if (!k.startsWith('_') && k !== 'player_i') c[k] = v; return c; };

    function find_entity({ name, kind }) {
      if (kind === 'team') return { query: name, candidates: db.resolveTeam(name) };
      return { query: name, candidates: clean(db.resolvePlayer(name)) };
    }
    function player_stats({ player: name, competition: c }) {
      const [best, hits] = player(name);
      if (!best) return { error: 'Joueur ambigu ou introuvable.', candidates: clean(hits) };
      const comp = competition(c);
      const rows = db.pstats.filter(r => r.player_i === best.player_i && (!comp || r.competition_label === comp))
        .sort((a, b) => a.competition_label < b.competition_label ? -1 : 1).map(strip);
      const out = Object.assign({ player: best.player, competition: comp, rows }, homonyms(hits));
      if (!rows.length) out.note = best.player + " n'a joué aucun match dans les données pour ce filtre.";
      return out;
    }
    function team_results({ team: t, competition: c, opponent }) {
      const name = team(t);
      if (!name) return { error: 'Équipe introuvable.', candidates: db.resolveTeam(t) };
      const comp = competition(c);
      let opp = null;
      if (opponent) {
        opp = team(opponent);
        if (!opp) return { error: 'Adversaire introuvable.', candidates: db.resolveTeam(opponent) };
      }
      const rows = db.teamMatches.filter(r => r.team === name && (!comp || r.competition_label === comp) && (!opp || r.opponent === opp))
        .sort((a, b) => a.match_date < b.match_date ? -1 : a.match_date > b.match_date ? 1 : 0);
      const sum = (k) => rows.reduce((s, r) => s + r[k], 0);
      const summary = {
        matches: rows.length,
        wins: rows.filter(r => r.result === 'V').length,
        draws: rows.filter(r => r.result === 'N').length,
        losses: rows.filter(r => r.result === 'D').length,
        goals_for: sum('goals_for'), goals_against: sum('goals_against'),
        xg_for: round(sum('_xf') / 100, 2), xg_against: round(sum('_xa') / 100, 2)
      };
      return { team: name, competition: comp, summary, matches: rows.map(strip) };
    }
    function shot_map({ player: pn, team: tn, competition: c, opponent }) {
      const conds = [], title = [];
      let hits = null;
      if (pn) {
        const [best, h] = player(pn); hits = h;
        if (!best) return { error: 'Joueur ambigu ou introuvable.', candidates: clean(h) };
        conds.push(s => s.player_i === best.player_i); title.push(best.player);
      }
      if (tn) {
        const name = team(tn);
        if (!name) return { error: 'Équipe introuvable.', candidates: db.resolveTeam(tn) };
        conds.push(s => s.team === name); title.push(name);
      }
      if (!conds.length) return { error: 'Indique un joueur ou une équipe.' };
      const comp = competition(c);
      if (comp) conds.push(s => s.competition_label === comp);
      if (opponent) {
        const opp = team(opponent);
        if (!opp) return { error: 'Adversaire introuvable.', candidates: db.resolveTeam(opponent) };
        conds.push(s => s.opponent === opp); title.push('contre ' + opp);
      }
      const rows = db.shots.filter(s => conds.every(f => f(s)));
      const sc = D.xgScale, goals = rows.filter(s => s.is_goal).length;
      const sb = rows.reduce((a, s) => a + s._sb, 0), xm = rows.reduce((a, s) => a + s._xm, 0);
      const summary = {
        shots: rows.length, goals,
        xg_statsbomb: round(sb / sc, 2), xg_model: round(xm / sc, 2),
        goals_minus_xg: round(goals - sb / sc, 2),
        headers: rows.filter(s => s.body_part === 'Head').length,
        penalties: rows.filter(s => s.shot_type === 'Penalty').length,
        avg_distance_yards: rows.length ? round(rows.reduce((a, s) => a + Math.hypot(120 - s.x, 40 - s.y), 0) / rows.length, 1) : null
      };
      if (!rows.length) summary.note = 'Aucun tir trouvé pour ce filtre (joueur ou équipe absent de cette compétition ?).';
      return Object.assign({}, pn ? homonyms(hits) : {}, {
        title: title.concat(comp ? [comp] : []).join(' · '), summary, shots: rows.map(shotRow), _display: 'shot_map'
      });
    }
    function geometry(x, y) {
      const dist = Math.hypot(120 - x, 40 - y);
      const a = Math.atan2(36 - y, 120 - x), b = Math.atan2(44 - y, 120 - x);
      let ang = Math.abs(b - a); if (ang > Math.PI) ang = 2 * Math.PI - ang;
      return [dist, ang];
    }
    function gridXg(x, y, body, ndef) {
      const G = D.xgGrid;
      const vals = G.values[(G.bodies.includes(body) ? body : 'Right Foot') + '|' + Math.max(0, Math.min(2, ndef | 0))];
      const fx = Math.max(0, Math.min(G.nx - 1, (x - G.x0) / G.step)), fy = Math.max(0, Math.min(G.ny - 1, (y - G.y0) / G.step));
      const i0 = Math.floor(fx), j0 = Math.floor(fy), i1 = Math.min(G.nx - 1, i0 + 1), j1 = Math.min(G.ny - 1, j0 + 1);
      const tx = fx - i0, ty = fy - j0, v = (i, j) => vals[j * G.nx + i] / G.scale;
      return (v(i0, j0) * (1 - tx) + v(i1, j0) * tx) * (1 - ty) + (v(i0, j1) * (1 - tx) + v(i1, j1) * tx) * ty;
    }
    function predict_xg({ x, y, body_part, shot_type, defenders_in_cone, under_pressure, one_on_one }) {
      x = +x; y = +y;
      const [dist, ang] = geometry(x, y);
      if (shot_type === 'Penalty') return { xg: D.xgGrid.penalty, distance_yards: round(dist, 1), method: 'taux observé' };
      const out = {
        xg: round(gridXg(x, y, body_part || 'Right Foot', defenders_in_cone == null ? 1 : defenders_in_cone), 3),
        distance_yards: round(dist, 1), angle_degrees: round(ang * 180 / Math.PI, 1), model: D.xgGrid.model
      };
      if (x < D.xgGrid.x0) out.note = 'Tir hors de la grille de la démo (x < ' + D.xgGrid.x0 + ') : valeur du bord de grille.';
      if (under_pressure || one_on_one || (shot_type && shot_type !== 'Open Play')) out.note = 'La démo fixe : tir dans le jeu, sans pression ni face-à-face.';
      return out;
    }

    // run_sql : la démo n'a pas de moteur SQL ; elle exécute en JavaScript une liste fermée de requêtes
    // (classements, comptages de tirs, score d'un match) et renvoie la requête SQL équivalente.
    const PLAYER_METRICS = ['goals', 'xg_statsbomb', 'xg_model', 'assists', 'shots', 'key_passes', 'minutes', 'penalty_goals'];
    function run_sql(args) {
      const q = args.template;
      if (q === 'top_players') {
        const m = PLAYER_METRICS.includes(args.metric) ? args.metric : 'goals', comp = competition(args.competition);
        const agg = new Map();
        const team = args.team ? (args.team === 'Olympique de Marseille' ? ['Olympique de Marseille', 'Marseille'] : [args.team]) : null;
        for (const r of db.pstats) {
          if (comp && r.competition_label !== comp) continue;
          if (team && !team.includes(r.team)) continue;
          const a = agg.get(r.player_i) || { player: r.player, value: 0 };
          a.value += r[m] || 0; agg.set(r.player_i, a);
        }
        const rows = [...agg.values()].map(a => ({ player: a.player, [m]: round(a.value, 2) }))
          .sort((a, b) => b[m] - a[m]).slice(0, args.limit || 5);
        const w = [];
        if (comp) w.push("competition_label = '" + comp + "'");
        if (team) w.push('team IN (' + team.map(t => "'" + t + "'").join(', ') + ')');
        const sql = 'SELECT player, SUM(' + m + ') AS ' + m + ' FROM v_player_stats' + (w.length ? ' WHERE ' + w.join(' AND ') : '') +
          ' GROUP BY player ORDER BY 2 DESC LIMIT ' + (args.limit || 5);
        return { query: sql, columns: ['player', m], rows, row_count: rows.length };
      }
      if (q === 'top_teams') {
        const m = ['xg_for', 'goals_for', 'goals_against', 'xg_against'].includes(args.metric) ? args.metric : 'xg_for';
        const comp = competition(args.competition), agg = new Map();
        const raw = { xg_for: '_xf', xg_against: '_xa' }[m];
        for (const r of db.teamMatches) {
          if (comp && r.competition_label !== comp) continue;
          agg.set(r.team, (agg.get(r.team) || 0) + (raw ? r[raw] : r[m]));
        }
        const rows = [...agg.entries()].map(([t, v]) => ({ team: t, [m]: raw ? round(v / 100, 2) : v }))
          .sort((a, b) => b[m] - a[m]).slice(0, args.limit || 5);
        const sql = 'SELECT team, SUM(' + m + ') AS ' + m + ' FROM v_team_matches' + (comp ? " WHERE competition_label = '" + comp + "'" : '') +
          ' GROUP BY team ORDER BY 2 DESC LIMIT ' + (args.limit || 5);
        return { query: sql, columns: ['team', m], rows, row_count: rows.length };
      }
      if (q === 'count_shots') {
        const comp = competition(args.competition), w = [];
        if (comp) w.push("competition_label = '" + comp + "'");
        if (args.body_part) w.push("body_part = '" + args.body_part + "'");
        if (args.shot_type) w.push("shot_type = '" + args.shot_type + "'");
        if (args.goals_only) w.push('is_goal');
        const rows = db.shots.filter(s => (!comp || s.competition_label === comp) && (!args.body_part || s.body_part === args.body_part) &&
          (!args.shot_type || s.shot_type === args.shot_type) && (!args.goals_only || s.is_goal));
        return { query: 'SELECT COUNT(*) AS n FROM v_shots' + (w.length ? ' WHERE ' + w.join(' AND ') : ''), columns: ['n'], rows: [{ n: rows.length }], row_count: 1 };
      }
      if (q === 'final') {
        const comp = competition(args.competition) || 'Coupe du monde 2022', stage = args.stage || 'Final';
        const rows = db.matches.filter(m => m.comp === comp && m.stage === stage)
          .map(m => ({ match_date: m.date, home_team: m.home, away_team: m.away, home_score: m.hs, away_score: m.as }));
        return {
          query: "SELECT match_date, home_team, away_team, home_score, away_score FROM matches WHERE competition_label = '" + comp + "' AND stage = '" + stage + "'",
          columns: ['match_date', 'home_team', 'away_team', 'home_score', 'away_score'], rows, row_count: rows.length
        };
      }
      return { error: "Cette démo n'exécute qu'une liste fermée de requêtes." };
    }
    return { find_entity, player_stats, team_results, shot_map, predict_xg, run_sql, gridXg, geometry };
  }

  // ------------------------------------------------------------------ routeur (remplace le LLM)

  const STOP = new Set(('a au aux avec combien comment contre dans de des du elle en est et il la le les leur ma mon ne ni nous ou par pas pour qu que quel quelle quels quelles qui sa se ses son sur ta ton tu un une vos votre y ' +
    'a t il elle ont ete etait fait faites fait marque marques marquee buts but tir tirs tente tentes tentee passe passes decisive decisives delivre delivrees minutes minute joue jouees jouee match matchs ' +
    'xg total totaux carte cartes montre montrer affiche afficher donne donner selon modele combien quel quelle penalty penaltys penalties penaltis transforme transformes tete pied droit gauche ' +
    'coupe monde euro ligue saison championnat finale score resultat resultats victoire victoires defaite defaites nul nuls bilan encaisse encaisses cumule accumule plus moins meilleur meilleurs ' +
    'joueur joueurs equipe equipes classement top cette ces ce dans donnees donnee hors seances seance pendant lors depuis avant apres entre fois tous toutes tout cles cle obtenues obtenu obtenue ' +
    'avec qatar mondial cdm statistiques stats analyse resume parle infos info sais tu peux moi est ce que quoi qui est tirs ceux celles domicile exterieur').split(/\s+/));
  const FIRSTNAMES_OK = 3; // longueur minimale d'un mot candidat

  function parseCompetitions(q) {
    if (/coupe du monde|mondial|\bcdm\b|world cup|qatar/.test(q)) return ['Coupe du monde 2022'];
    if (/\beuro\b/.test(q)) return ['Euro 2024'];
    if (/ligue 1|\bl1\b|championnat/.test(q)) {
      const a = /2021 ?\/? ?(20)?22|21 ?\/ ?22|2021 2022/.test(q), b = /2022 ?\/? ?(20)?23|22 ?\/ ?23|2022 2023/.test(q);
      if (a && !b) return ['Ligue 1 2021/2022'];
      if (b && !a) return ['Ligue 1 2022/2023'];
      return ['Ligue 1 2021/2022', 'Ligue 1 2022/2023'];
    }
    // saison seule (« en 21/22 ») : seule la Ligue 1 a des saisons à cheval sur deux années
    if (/\b(20)?21 ?\/ ?(20)?22\b/.test(q)) return ['Ligue 1 2021/2022'];
    if (/\b(20)?22 ?\/ ?(20)?23\b/.test(q)) return ['Ligue 1 2022/2023'];
    return [];
  }
  function cleanForEntities(q) {
    return ' ' + q.replace(/coupe du monde( 2022)?|ligue 1( 20\d\d ?\/? ?(20)?\d\d)?|\beuro( 2024)?\b|\b20\d\d\b|\d+(\/\d+)?/g, ' ') + ' ';
  }
  function findTeams(db, q) {
    const s = cleanForEntities(q), found = [];
    const names = Object.keys(TEAM_ALIASES).concat(db.matchTeams.map(norm));
    for (const n of names.sort((a, b) => b.length - a.length)) {
      const re = new RegExp('(^|\\s)' + n.replace(/[.*+?^${}()|[\]\\/]/g, '\\$&') + '(?=\\s|$)', 'g');
      let m;
      while ((m = re.exec(s))) {
        const pos = m.index + m[1].length;
        if (found.some(f => pos < f.end && pos + n.length > f.pos)) continue;
        const team = TEAM_ALIASES[n] && db.matchTeams.includes(TEAM_ALIASES[n]) ? TEAM_ALIASES[n] : db.matchTeams.find(t => norm(t) === n);
        if (!team) continue;
        found.push({ text: n, pos, end: pos + n.length, team });
      }
    }
    return found.sort((a, b) => a.pos - b.pos);
  }
  function findPlayer(db, q, teams, caps) {
    let s = cleanForEntities(q);
    for (const t of teams) s = s.slice(0, t.pos) + ' '.repeat(t.end - t.pos) + s.slice(t.end);
    const toks = s.split(' ').filter(t => t.length >= FIRSTNAMES_OK && !STOP.has(t));
    let best = null;
    const seen = new Set();
    for (let n = 3; n >= 1; n--) {
      for (let i = 0; i + n <= toks.length; i++) {
        const cand = toks.slice(i, i + n).join(' ');
        if (seen.has(cand) || !new RegExp('(^|\\s)' + cand + '(\\s|$)').test(s)) continue;
        seen.add(cand);
        const hit = db.resolvePlayer(cand, 1)[0];
        const need = n === 1 ? 90 : 85;
        if (hit && hit.score >= need && (!best || hit.score > best.score + 0.01)) best = { text: cand, score: hit.score, player: hit.player };
      }
    }
    // nom complet écrit par l'utilisateur (« Zinédine Zidane ») : on transmet tout le nom à l'outil,
    // comme le ferait le LLM ; c'est l'outil qui décide si le joueur existe (seuil 85).
    if (best && caps && caps.size) {
      for (const cand of seen) {
        if (cand.length > best.text.length && (' ' + cand + ' ').includes(' ' + best.text + ' ') &&
            cand.split(' ').every(t => caps.has(t))) best = { text: cand, score: null, player: null };
      }
    }
    return best;
  }
  function unknownName(question, teams) {
    // nom propre non reconnu : mots à majuscule hors début de phrase (« Zinédine Zidane »)
    const words = question.replace(/[?!.,;:()«»"]/g, ' ').split(/\s+/).filter(Boolean);
    const caps = [];
    for (let i = 1; i < words.length; i++) {
      const w = words[i].replace(/^[dl][’']/i, '');
      if (/^[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ'-]{2,}$/.test(w) && !/^(Coupe|Monde|Euro|Ligue|Championnat|PSG|Paris|Selon|Quel|Quelle)$/.test(w) &&
          !teams.some(t => norm(w) === t.text || t.text.includes(norm(w)))) caps.push(w);
      else if (caps.length) break;
    }
    return caps.length ? caps.join(' ') : null;
  }

  const METRICS = [
    [/penalt/, 'penalty_goals', 'penaltys marqués'],
    [/passes? decisive|passeur|assist/, 'assists', 'passes décisives'],
    [/passes? cle/, 'key_passes', 'passes clés'],
    [/minute/, 'minutes', 'minutes jouées'],
    [/\bxg\b|buts attendus|expected/, 'xg_statsbomb', 'xG'],
    [/\btirs?\b|tente/, 'shots', 'tirs'],
    [/\bbuts?\b|marque|buteur/, 'goals', 'buts'],
    [/\bmatchs?\b|joue/, 'matches', 'matchs']
  ];
  function metricsIn(q) {
    const out = [];
    for (const [re, col] of METRICS) if (re.test(q) && !out.includes(col)) out.push(col);
    if (out.includes('penalty_goals')) return ['penalty_goals'];
    if (out.includes('assists')) return out.filter(c => c !== 'goals');
    return out;
  }

  function plan(db, question) {
    const q = normQ(question);
    const comps = parseCompetitions(q);
    const comp = comps.length === 1 ? comps[0] : null;
    const teams = findTeams(db, q);
    const caps = new Set(String(question).trim().split(/[\s?!.,;:()«»"]+/).map(w => w.replace(/^[dlDL][’']/, ''))
      .filter((w, i) => /^[A-ZÀ-ÖØ-Þ]/.test(w) && (i > 0 || !(STOP.has(norm(w)) || /^(compar|montr|donn|affich|dessin|cherch|trouv|stat)/.test(norm(w))))).map(norm));
    const pl = findPlayer(db, q, teams, caps);
    let pl2 = null;
    if (pl) {
      const masked = q.replace(new RegExp('(^|\\s)' + pl.text + '(?=\\s|$)'), m => m.replace(/\S/g, ' '));
      pl2 = findPlayer(db, masked, findTeams(db, masked), caps);
      if (pl2 && pl2.player === pl.player) pl2 = null;
    }
    const isXg = /\bxg\b/.test(q);
    const ask = { question, q, comps, comp, teams, player: pl, player2: pl2 };

    if (isXg && !pl && !teams.length && /(selon|votre|ton|notre) modele|d un (tir|penalty)|un tir|simul|a \d+ (metres?|m|yards?)|point de penalty|penalty/.test(q)) {
      const args = { x: 108, y: 40, body_part: 'Right Foot', shot_type: 'Open Play', defenders_in_cone: 1 };
      if (/penalty|penalt/.test(q) && !/point de penalty/.test(q)) args.shot_type = 'Penalty';
      const md = q.match(/(\d+(?:[.,]\d+)?) ?(metres?|m\b|yards?)/);
      if (md) { const v = parseFloat(md[1].replace(',', '.')); args.x = round(120 - (/yard/.test(md[2]) ? v : v * 1.0936), 1); }
      if (/tete/.test(q)) args.body_part = 'Head'; else if (/pied gauche|gauche/.test(q)) args.body_part = 'Left Foot';
      const nd = q.match(/(\d) defenseurs?|(aucun|sans) defenseur/);
      if (nd) args.defenders_in_cone = nd[1] ? Math.min(2, +nd[1]) : 0;
      return Object.assign(ask, { intent: 'xg', calls: [['predict_xg', args]] });
    }
    if (/\bfinale\b/.test(q) && !pl) {
      const stage = /petite finale|3e place|troisieme place/.test(q) ? '3rd Place Final' : 'Final';
      return Object.assign(ask, { intent: 'final', calls: [['run_sql', { template: 'final', competition: comp || 'Coupe du monde 2022', stage }]] });
    }
    const superl = /le plus|la plus|les plus|plus de |meilleur|classement|\btop\b/.test(q);
    if (superl && !pl && (!teams.length || /quelle equipe|quelles equipes|joueur|buteur|passeur/.test(q))) {
      if (/quelle equipe|quelles equipes/.test(q) || (!teams.length && /equipe/.test(q))) {
        const metric = /encaiss/.test(q) ? 'goals_against' : /\bxg\b/.test(q) ? 'xg_for' : 'goals_for';
        return Object.assign(ask, { intent: 'top_teams', calls: [['run_sql', { template: 'top_teams', metric, competition: comp, limit: 5 }]] });
      }
      const ms = metricsIn(q), metric = ms.find(m => m !== 'matches') || 'goals';
      const a = { template: 'top_players', metric, competition: comp, limit: 5 };
      if (teams.length) a.team = teams[0].team;
      return Object.assign(ask, { intent: 'top_players', calls: [['run_sql', a]] });
    }
    if (!pl && !teams.length && /combien/.test(q) && /\b(buts?|tirs?|penalt\w*)\b/.test(q)) {
      const args = { template: 'count_shots', competition: comp };
      if (/tete/.test(q)) args.body_part = 'Head';
      if (/penalt/.test(q)) args.shot_type = 'Penalty';
      args.goals_only = /\bbuts?\b|transforme|marque|reussi/.test(q);
      return Object.assign(ask, { intent: 'count_shots', calls: [['run_sql', args]] });
    }
    const wantsMap = /carte|montre|affiche|visualis|dessine/.test(q);
    if (pl && pl2) {
      const calls = [pl, pl2].map(x => ['player_stats', Object.assign({ player: x.text }, comp ? { competition: comp } : {})]);
      return Object.assign(ask, { intent: 'compare', calls });
    }
    if (pl) {
      const calls = [];
      const args = { player: pl.text };
      if (comp) args.competition = comp;
      if (!wantsMap || metricsIn(q).length) calls.push(['player_stats', args]);
      if (wantsMap || /\btirs?\b/.test(q)) {
        const a = Object.assign({}, args);
        if (teams[0]) a.opponent = teams[0].text;
        calls.push(['shot_map', a]);
      }
      return Object.assign(ask, { intent: 'player', calls });
    }
    const FOOT = /match|but|victoire|gagn|perdu|defaite|nul|score|resultat|bilan|encaiss|xg|tir|joue|contre|affront|stat|classement|saison|domicile|exterieur|adversaire|forme|parcours/;
    const onlyName = teams.length && q.replace(new RegExp(teams.map(t => t.text).join('|'), 'g'), '').replace(/\b(le|la|les|l|de|du|des|en|et)\b/g, '').trim() === '';
    if (teams.length && (FOOT.test(q) || onlyName || comps.length)) {
      const args = { team: teams[0].text };
      if (comp) args.competition = comp;
      if (teams[1]) args.opponent = teams[1].text;
      if (wantsMap) return Object.assign(ask, { intent: 'team_map', calls: [['shot_map', args]] });
      return Object.assign(ask, { intent: 'team', calls: [['team_results', args]] });
    }
    const unk = unknownName(question, teams);
    if (unk) return Object.assign(ask, { intent: 'unknown', unknown: unk, calls: [['find_entity', { name: unk, kind: 'player' }]] });
    return Object.assign(ask, { intent: 'unsupported', calls: [] });
  }

  // ------------------------------------------------------------------ rédaction

  const COLS_FR = {
    goals: 'buts', assists: 'passes décisives', xg_statsbomb: 'xG', xg_model: 'xG (notre modèle)', shots: 'tirs', minutes: 'minutes',
    key_passes: 'passes clés', penalty_goals: 'penaltys marqués', matches: 'matchs', goals_for: 'buts marqués',
    goals_against: 'buts encaissés', xg_for: 'xG cumulés', xg_against: 'xG concédés'
  };
  const SINGULAR = { assists: 'passe décisive', shots: 'tir', key_passes: 'passe clé', penalty_goals: 'penalty marqué', minutes: 'minute' };
  // retrouve l'écriture d'origine d'un passage normalisé de la question (« zinedine zidane » -> « Zinédine Zidane »)
  function original(question, text) {
    const words = String(question).split(/[\s?!.,;:()«»"]+/).map(w => w.replace(/^[dlDL][’']/, '')).filter(Boolean);
    const want = text.split(' '), n = want.length;
    for (let i = 0; i + n <= words.length; i++) if (words.slice(i, i + n).map(norm).join(' ') === text) return words.slice(i, i + n).join(' ');
    return text;
  }
  const plural = (n, one, many) => fr(n) + ' ' + (n === 1 || n === 0 ? one : many);
  const valFmt = (col, v) => fr(v, /xg/.test(col) ? 2 : 0);

  function describeRow(r, ms) {
    const parts = [];
    for (const m of ms) {
      if (m === 'xg_statsbomb') parts.push(fr(r.xg_statsbomb, 2) + ' xG (StatsBomb ; ' + fr(r.xg_model, 2) + ' selon notre modèle)');
      else if (m === 'goals') parts.push(plural(r.goals, 'but', 'buts') + (r.penalty_goals ? ' dont ' + plural(r.penalty_goals, 'penalty', 'penaltys') : ''));
      else if (m === 'matches') parts.push(plural(r.matches, 'match', 'matchs') + ' (' + fr(r.starts) + ' titularisations)');
      else parts.push(fr(r[m]) + ' ' + (r[m] <= 1 && SINGULAR[m] ? SINGULAR[m] : COLS_FR[m]));
    }
    return parts.join(', ');
  }

  function compose(p, results) {
    const q = p.q;
    const get = name => (results.find(r => r.name === name) || {}).result;
    if (p.intent === 'unsupported') {
      return "Je ne sais pas traiter cette question dans la démo hors ligne. Elle comprend les questions sur un joueur " +
        "(buts, passes décisives, xG, tirs, minutes), une équipe (résultats, bilan contre un adversaire), une carte des tirs, " +
        "un classement ou le xG d'un tir. L'agent complet, avec un vrai LLM et le SQL libre, est sur GitHub.";
    }
    if (p.intent === 'unknown') {
      const r = get('find_entity'), best = r && r.candidates && r.candidates[0];
      if (best && best.score >= 85) return 'Vouliez-vous dire ' + best.player + ' ? Reformulez avec ce nom.';
      return 'Je ne trouve aucun joueur « ' + p.unknown + ' » dans ces données (PSG en Ligue 1 2021/2022 et 2022/2023, Coupe du monde 2022, Euro 2024). Je ne réponds pas sans donnée.';
    }
    if (p.intent === 'xg') {
      const r = get('predict_xg');
      if (r.method) return 'Selon notre modèle, un penalty vaut ' + fr(r.xg, 2) + ' xG : c\'est le taux de réussite observé dans les données.';
      return 'Selon notre modèle (' + r.model + '), un tir ' + ({ Head: 'de la tête', 'Left Foot': 'du pied gauche', 'Right Foot': 'du pied droit' }[p.calls[0][1].body_part] || '') +
        ' à ' + fr(r.distance_yards, 1) + ' yards du but, angle ' + fr(r.angle_degrees, 1) + ' °, vaut ' + fr(r.xg, 2) + ' xG' +
        (r.note ? '. ' + r.note : '.');
    }
    if (p.intent === 'final') {
      const r = get('run_sql'), m = r.rows[0];
      if (!m) return 'Aucun match de ce type dans les données.';
      return (p.calls[0][1].stage === 'Final' ? 'Finale' : 'Match pour la 3e place') + ' (' + m.match_date + ') : ' + teamFr(m.home_team) + ' ' + m.home_score +
        '–' + m.away_score + ' ' + teamFr(m.away_team) + ' (score à la fin du temps réglementaire et des prolongations, hors tirs au but).';
    }
    if (p.intent === 'top_players' || p.intent === 'top_teams') {
      const r = get('run_sql'), col = r.columns[1], top = r.rows[0];
      if (!top) return 'Aucune donnée pour ce filtre.';
      const a0 = p.calls[0][1];
      const who = top.player || teamFr(top.team), scope = ' (' + (a0.team ? teamFr(a0.team) + ', ' : '') + (p.comp || 'toutes compétitions des données') + ')';
      const rest = r.rows.slice(1, 4).map(x => (x.player || teamFr(x.team)) + ' ' + valFmt(col, x[col])).join(', ');
      return who + ' est en tête' + scope + ' avec ' + valFmt(col, top[col]) + ' ' + COLS_FR[col] + '. Suivent : ' + rest + '.';
    }
    if (p.intent === 'count_shots') {
      const r = get('run_sql'), n = r.rows[0].n, a = p.calls[0][1];
      const what = a.goals_only ? (a.shot_type === 'Penalty' ? 'penaltys transformés' : a.body_part === 'Head' ? 'buts de la tête' : 'buts') :
        (a.shot_type === 'Penalty' ? 'penaltys tirés' : a.body_part === 'Head' ? 'tirs de la tête' : 'tirs');
      return fr(n) + ' ' + what + (p.comp ? ' en ' + p.comp : ' dans toutes les données') + (a.shot_type === 'Penalty' ? ' (hors séances de tirs au but)' : '') + '.';
    }
    if (p.intent === 'player') {
      const ps = get('player_stats'), sm = get('shot_map'), lines = [];
      const err = (ps && ps.error) || (sm && sm.error);
      if (err) {
        const cands = ((ps && ps.candidates) || (sm && sm.candidates) || []).filter(c => c.score >= 70).slice(0, 3);
        return 'Je ne trouve aucun joueur « ' + original(p.question, p.player.text) + ' » dans ces données (PSG en Ligue 1 2021/2022 et 2022/2023, ' +
          'Coupe du monde 2022, Euro 2024). Je ne réponds pas sans donnée.' + (cands.length ? ' Noms proches : ' + cands.map(c => c.player).join(', ') + '.' : '');
      }
      if (ps) {
        let rows = ps.rows;
        if (!p.comp && p.comps.length) rows = rows.filter(r => p.comps.includes(r.competition_label));
        if (!rows.length) return (ps.note || ps.player + " n'a joué aucun match dans les données pour ce filtre.");
        let ms = metricsIn(q).filter(m => m !== 'shots' || !sm);
        if (!ms.length) ms = sm ? [] : ['goals', 'assists', 'xg_statsbomb', 'minutes'];
        if (ms.length) {
          if (rows.length === 1) lines.push(ps.player + ' (' + teamFr(rows[0].team) + ', ' + rows[0].competition_label + ') : ' + describeRow(rows[0], ms) + '.');
          else { lines.push(ps.player + ', par compétition :'); rows.forEach(r => lines.push('• ' + r.competition_label + ' (' + teamFr(r.team) + ') : ' + describeRow(r, ms) + '.')); }
        }
        if (ps.other_matching_players) lines.push('Attention, autres joueurs au nom proche : ' + ps.other_matching_players.join(', ') + '.');
      }
      if (sm) {
        const s = sm.summary;
        if (!s.shots) lines.push(s.note);
        else lines.push('Carte des tirs (' + sm.title + ') : ' + plural(s.shots, 'tir', 'tirs') + ', ' + plural(s.goals, 'but', 'buts') + ' pour ' +
          fr(s.xg_statsbomb, 2) + ' xG, soit ' + (s.goals_minus_xg >= 0 ? '+' : '') + fr(s.goals_minus_xg, 2) + ' par rapport aux xG. ' +
          'Distance moyenne : ' + fr(s.avg_distance_yards, 1) + ' yards.');
      }
      return lines.join('\n');
    }
    if (p.intent === 'compare') {
      const lines = [];
      let ms = metricsIn(q);
      if (!ms.length) ms = ['goals', 'assists', 'xg_statsbomb', 'minutes'];
      for (const r of results) {
        const ps = r.result;
        if (ps.error) { lines.push('« ' + original(p.question, r.args.player) + ' » : introuvable dans ces données.'); continue; }
        let rows = ps.rows;
        if (!p.comp && p.comps.length) rows = rows.filter(x => p.comps.includes(x.competition_label));
        if (!rows.length) { lines.push(ps.player + ' : aucun match pour ce filtre.'); continue; }
        rows.forEach(x => lines.push('• ' + ps.player + ', ' + x.competition_label + ' (' + teamFr(x.team) + ') : ' + describeRow(x, ms) + '.'));
      }
      return lines.join('\n');
    }
    if (p.intent === 'team_map') {
      const sm = get('shot_map');
      if (sm.error) return sm.error;
      const s = sm.summary;
      return 'Carte des tirs (' + sm.title + ') : ' + plural(s.shots, 'tir', 'tirs') + ', ' + plural(s.goals, 'but', 'buts') + ' pour ' + fr(s.xg_statsbomb, 2) + ' xG.';
    }
    if (p.intent === 'team') {
      const r = get('team_results');
      if (r.error) return r.error + ' Candidats : ' + (r.candidates || []).map(c => c.team).join(', ') + '.';
      const s = r.summary, opp = p.calls[0][1].opponent;
      const scope = (opp ? ' contre ' + teamFr(r.matches[0] ? r.matches[0].opponent : '') : '') + (r.competition ? ' en ' + r.competition : ' dans ces données');
      if (!s.matches) {
        return 'Aucun match de ' + teamFr(r.team) + (opp ? ' contre cet adversaire' : '') + (r.competition ? ' en ' + r.competition : '') +
          ' dans ces données. En Ligue 1, seuls les matchs du PSG sont disponibles (StatsBomb Open Data).';
      }
      const parts = [teamFr(r.team) + scope + ' : ' + plural(s.matches, 'match', 'matchs') + ', ' + plural(s.wins, 'victoire', 'victoires') + ', ' +
        plural(s.draws, 'nul', 'nuls') + ', ' + plural(s.losses, 'défaite', 'défaites') + '. Buts : ' + fr(s.goals_for) + ' marqués, ' +
        fr(s.goals_against) + ' encaissés (xG ' + fr(s.xg_for, 2) + ' pour, ' + fr(s.xg_against, 2) + ' contre).'];
      if (s.matches <= 8) parts.push(r.matches.map(m => '• ' + m.match_date + ' ' + (m.venue === 'domicile' ? 'contre ' : 'à ') + teamFr(m.opponent) + ' : ' +
        m.goals_for + '–' + m.goals_against + ' (' + RESULT_FR[m.result] + ')').join('\n'));
      return parts.join('\n');
    }
    return '';
  }

  // ------------------------------------------------------------------ agent

  function createAgent(data) {
    const db = createDB(data), tools = createTools(db);
    const now = () => (typeof performance !== 'undefined' ? performance.now() : Date.now());
    function ask(question) {
      const t0 = now();
      question = String(question || '').slice(0, 300);
      const p = plan(db, question);
      const steps = [{ type: 'llm', router: true, intent: p.intent, tool_calls: p.calls.map(([name, args]) => ({ name, args })) }];
      const results = [];
      for (const [name, args] of p.calls) {
        const t = now(), result = tools[name](args), ms = Math.max(0, Math.round(now() - t));
        const rows = result.rows || result.matches || result.shots || result.candidates || [];
        results.push({ name, args, result });
        steps.push({ type: 'tool', name, args, latency_ms: ms, rows: Array.isArray(rows) ? rows.length : 0, error: result.error || null, query: result.query || null });
      }
      const answer = compose(p, results);
      const outputs = results.map(r => r.result);
      const verification = verifyAnswer(answer, outputs, question, outputs.map(compactForLLM));
      steps.push(Object.assign({ type: 'verify' }, verification));
      const map = results.map(r => r.result).find(r => r && r._display === 'shot_map' && !r.error);
      return { question, intent: p.intent, answer, steps, verification, shot_map: map || null, tools_used: p.calls.map(c => c[0]), latency_ms: Math.round(now() - t0) };
    }
    return { ask, tools, db, plan: q => plan(db, q) };
  }

  const api = { createAgent, verifyAnswer, extractNumbers, parseNumber, norm, ratio, tokenSetRatio, compactForLLM };
  if (typeof module !== 'undefined' && module.exports) { module.exports = api; return; }
  root.FootballAgent = api;

  // ------------------------------------------------------------------ interface

  const SUGGESTIONS = [
    ['Buts de Messi au Mondial 2022', 'Combien de buts Lionel Messi a-t-il marqués à la Coupe du monde 2022 ?'],
    ['xG de Mbappé au Mondial', 'Quel était le total de xG de Mbappé à la Coupe du monde 2022 ?'],
    ['Carte des tirs de Mbappé', 'Montre la carte des tirs de Mbappé en Ligue 1 2022/2023'],
    ['PSG contre l\'OM', 'Combien de victoires le PSG a-t-il obtenues contre l\'Olympique de Marseille ?'],
    ['Plus de xG au Mondial', 'Quelle équipe a cumulé le plus de xG à la Coupe du monde 2022 ?'],
    ['Meilleur passeur Ligue 1 22/23', 'Qui a délivré le plus de passes décisives en Ligue 1 2022/2023 ?'],
    ['Buts de la tête, Euro 2024', 'Combien de buts de la tête ont été marqués à l\'Euro 2024 ?'],
    ['Finale du Mondial 2022', 'Quel a été le score de la finale de la Coupe du monde 2022 ?'],
    ['xG d\'un penalty', 'Selon votre modèle, quel est le xG d\'un penalty ?'],
    ['Zidane à l\'Euro 2024 ?', 'Combien de buts Zinédine Zidane a-t-il marqués à l\'Euro 2024 ?']
  ];
  const SVGNS = 'http://www.w3.org/2000/svg';
  function svg(tag, attrs, parent) {
    const el = document.createElementNS(SVGNS, tag);
    for (const [k, v] of Object.entries(attrs || {})) el.setAttribute(k, v);
    if (parent) parent.appendChild(el);
    return el;
  }
  function el(tag, attrs, text) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, v);
    if (text != null) e.textContent = text;
    return e;
  }

  // demi-terrain vertical, but en haut : svgX = y, svgY = 120 - x (comme web/src/components/ShotMap.tsx)
  const DEPTH = 40; // on dessine les 40 derniers yards : presque tous les tirs y sont
  function drawPitch(host) {
    host.textContent = '';
    const s = svg('svg', { viewBox: '-2 -4 84 ' + (DEPTH + 6), class: 'fa-pitch', role: 'img', 'aria-label': 'Surface de réparation et 40 derniers yards, but en haut' }, host);
    svg('rect', { x: 0, y: 0, width: 80, height: DEPTH, class: 'fa-grass' }, s);
    const g = svg('g', { class: 'fa-lines' }, s);
    svg('path', { d: 'M 0 ' + DEPTH + ' L 0 0 L 80 0 L 80 ' + DEPTH }, g);
    svg('rect', { x: 18, y: 0, width: 44, height: 18 }, g);
    svg('rect', { x: 30, y: 0, width: 20, height: 6 }, g);
    svg('rect', { x: 36, y: -2, width: 8, height: 2, class: 'fa-goal' }, g);
    svg('circle', { cx: 40, cy: 12, r: 0.4, class: 'fa-spot' }, g);
    svg('path', { d: 'M 32 18 A 10 10 0 0 0 48 18' }, g);
    return s;
  }
  const rad = xg => 0.7 + 2.4 * Math.sqrt(Math.max(xg, 0));

  function initUI(rootEl) {
    if (!root.FA_DATA) { rootEl.querySelector('.fa-answer').textContent = 'Données de la démo introuvables (football-agent-data.js).'; return; }
    const agent = createAgent(root.FA_DATA);
    const $ = sel => rootEl.querySelector(sel);
    const form = $('.fa-form'), input = $('.fa-input'), answerEl = $('.fa-answer'), traceEl = $('.fa-trace'), verifEl = $('.fa-verif');
    const mapHost = $('.fa-map'), mapTitle = $('.fa-map-title'), mapStats = $('.fa-map-stats'), hoverEl = $('.fa-hover');
    const tabs = rootEl.querySelectorAll('.fa-tab'), simCtl = $('.fa-sim-ctl'), legMap = $('.fa-leg-map'), legSim = $('.fa-leg-sim');
    let mode = 'sim', lastMap = null, sim = { x: 108, y: 40 };

    const samples = $('.fa-samples');
    SUGGESTIONS.forEach(([label, q]) => { const b = el('button', { type: 'button', title: q }, label); b.addEventListener('click', () => { input.value = q; run(); }); samples.appendChild(b); });

    function setMode(m) {
      mode = m;
      legMap.hidden = m !== 'map'; legSim.hidden = m !== 'sim';
      tabs.forEach(t => t.setAttribute('aria-pressed', String(t.dataset.mode === m)));
      simCtl.hidden = m !== 'sim';
      render();
    }
    tabs.forEach(t => t.addEventListener('click', () => setMode(t.dataset.mode)));
    rootEl.querySelectorAll('input[name=fa-body], input[name=fa-def]').forEach(i => i.addEventListener('change', render));

    function render() {
      const s = drawPitch(mapHost);
      hoverEl.textContent = '';
      if (mode === 'map') {
        if (!lastMap) { mapTitle.textContent = 'Carte des tirs'; mapStats.textContent = 'Posez une question sur les tirs d\'un joueur ou d\'une équipe.'; return; }
        mapTitle.textContent = lastMap.title;
        const sm = lastMap.summary;
        mapStats.textContent = fr(sm.shots) + ' tirs · ' + fr(sm.goals) + ' buts · ' + fr(sm.xg_statsbomb, 2) + ' xG · buts − xG ' + (sm.goals_minus_xg >= 0 ? '+' : '') + fr(sm.goals_minus_xg, 2);
        const g = svg('g', {}, s);
        let far = 0;
        [...lastMap.shots].sort((a, b) => a.is_goal - b.is_goal).forEach(sh => {
          const cy = 120 - sh.x; if (cy > DEPTH) { far++; return; }
          const c = svg('circle', { cx: sh.y, cy, r: rad(sh.statsbomb_xg), class: sh.is_goal ? 'fa-shot fa-goal-shot' : 'fa-shot' }, g);
          const label = sh.player + ' · ' + sh.match_date + ' contre ' + sh.opponent + ', ' + sh.minute + "' · " + (BODY_FR[sh.body_part] || sh.body_part) +
            (sh.shot_type === 'Penalty' ? ', penalty' : '') + ' · xG ' + fr(sh.statsbomb_xg, 2) + (sh.is_goal ? ' · BUT' : '');
          svg('title', {}, c).textContent = label;
          c.addEventListener('mouseenter', () => { hoverEl.textContent = label; });
          c.addEventListener('click', ev => { ev.stopPropagation(); hoverEl.textContent = label; });
        });
        if (far) mapStats.textContent += ' · ' + fr(far) + ' tir' + (far > 1 ? 's' : '') + ' de plus de ' + DEPTH + ' yards non dessiné' + (far > 1 ? 's' : '');
        return;
      }
      // simulateur xG
      mapTitle.textContent = 'Simulateur xG : touchez le terrain';
      const body = (rootEl.querySelector('input[name=fa-body]:checked') || {}).value || 'Right Foot';
      const nd = +((rootEl.querySelector('input[name=fa-def]:checked') || {}).value || 1);
      const G = root.FA_DATA.xgGrid;
      // champ de xG en fond (une cellule par point de grille)
      const heat = svg('g', { opacity: 0.6 }, s);
      for (let x = 120; x > 120 - DEPTH; x--) for (let y = 0; y < 80; y++) {
        const v = agent.tools.gridXg(x - 0.5, y + 0.5, body, nd);
        if (v < 0.015) continue;
        svg('rect', { x: y, y: 120 - x, width: 1.04, height: 1.04, class: 'fa-heat', 'fill-opacity': Math.min(1, v * 1.6).toFixed(2) }, heat);
      }
      const r = agent.tools.predict_xg({ x: sim.x, y: sim.y, body_part: body, defenders_in_cone: nd });
      svg('line', { x1: sim.y, y1: 120 - sim.x, x2: 36, y2: 0, class: 'fa-cone' }, s);
      svg('line', { x1: sim.y, y1: 120 - sim.x, x2: 44, y2: 0, class: 'fa-cone' }, s);
      svg('circle', { cx: sim.y, cy: 120 - sim.x, r: rad(r.xg), class: 'fa-shot fa-goal-shot' }, s);
      mapStats.textContent = 'xG ' + fr(r.xg, 2) + ' · ' + fr(r.distance_yards, 1) + ' yards · angle ' + fr(r.angle_degrees, 1) + ' ° · modèle : ' + r.model;
      s.addEventListener('click', ev => {
        const pt = s.createSVGPoint(); pt.x = ev.clientX; pt.y = ev.clientY;
        const p = pt.matrixTransform(s.getScreenCTM().inverse());
        if (p.x < 0 || p.x > 80 || p.y < 0 || p.y > DEPTH) return;
        sim = { x: round(120 - p.y, 1), y: round(p.x, 1) };
        render();
      });
    }

    function stepLine(st) {
      if (st.type === 'gate') return '⊘ ' + st.note;
      if (st.type === 'llm' && !st.router) return 'LLM (' + st.provider + ' · ' + st.model + ') ' + st.ms + ' ms → ' +
        (st.tool_calls.length ? 'appelle ' + st.tool_calls.map(c => c.name).join(', ') : 'rédige la réponse');
      if (st.type === 'llm') return 'Routeur (remplace le LLM) → intention « ' + st.intent + ' » · ' + (st.tool_calls.length ? st.tool_calls.map(c => c.name).join(', ') : 'aucun outil');
      if (st.type === 'tool') return '→ ' + st.name + '(' + JSON.stringify(st.args) + ') ' + st.latency_ms + ' ms · ' + st.rows + ' ligne' + (st.rows > 1 ? 's' : '') +
        (st.error ? ' · erreur : ' + st.error : '') + (st.query ? '\n    SQL équivalent, calculé en JavaScript : ' + st.query : '');
      return '✓ Vérification : ' + st.checked.length + ' chiffre' + (st.checked.length > 1 ? 's' : '') + ' contrôlé' + (st.checked.length > 1 ? 's' : '') +
        (st.unsupported.length ? ' · NON SOURCÉS : ' + st.unsupported.join(', ') : ' · tous sourcés');
    }

    function showXgShot(a) {
      sim = { x: a.x, y: a.y };
      const b = rootEl.querySelector('input[name=fa-body][value="' + a.body_part + '"]'); if (b) b.checked = true;
      const d = rootEl.querySelector('input[name=fa-def][value="' + a.defenders_in_cone + '"]'); if (d) d.checked = true;
      setMode('sim');
    }

    // ---- mode IA facultatif (LLM derrière un point d'accès du même site, ex. /api/agent du portfolio)
    const endpoint = rootEl.getAttribute('data-llm-endpoint');
    const noteEl = $('.fa-note'), liveEl = rootEl.querySelector('.bench-head .live'), submitBtn = form.querySelector('button[type=submit]');
    const OFFLINE_NOTE = noteEl ? noteEl.textContent : '', OFFLINE_LIVE = liveEl ? liveEl.textContent : '';
    let agentMode = 'offline', llmOk = false, llmName = 'LLM', history = [], busy = false, btnLlm = null, btnOff = null, notice = null;
    const REASONS = {
      no_key: 'clé API du LLM non configurée', origin: 'origine refusée', rate_limit: 'trop de questions en une minute',
      ip_daily_limit: 'quota du jour atteint pour votre connexion', daily_limit: 'quota du jour atteint pour le site',
      timeout: "le LLM n'a pas répondu à temps", llm_rate_limit: 'le LLM est saturé', llm_error: 'erreur du LLM', network: 'serveur injoignable'
    };
    function setAgentMode(m) {
      agentMode = m;
      if (btnLlm) { btnLlm.setAttribute('aria-pressed', String(m === 'llm')); btnOff.setAttribute('aria-pressed', String(m === 'offline')); }
      if (noteEl) noteEl.textContent = m === 'llm'
        ? 'Mode IA : un vrai LLM (' + llmName + ') choisit les outils et leurs arguments ; les outils tournent sur le serveur avec les mêmes données StatsBomb, puis chaque chiffre de la réponse est vérifié. Sinon, l\'agent s\'abstient.'
        : OFFLINE_NOTE;
      if (liveEl) liveEl.textContent = m === 'llm' ? 'IA ' + llmName + ' · chiffres vérifiés' : OFFLINE_LIVE;
    }
    function setLlmAvailable(ok, why) {
      llmOk = ok;
      if (!btnLlm) return;
      btnLlm.disabled = !ok;
      btnLlm.title = ok ? '' : 'Mode IA indisponible' + (why ? ' (' + why + ')' : '');
    }
    function showNotice(text) { if (notice) { notice.textContent = text; notice.hidden = !text; } }
    if (endpoint && typeof fetch === 'function') {
      const bar = el('div', { class: 'fa-tabs fa-modebar', role: 'group', 'aria-label': "Mode de l'agent" });
      btnLlm = el('button', { type: 'button' }, 'IA (LLM)');
      btnOff = el('button', { type: 'button' }, 'Hors ligne (routeur)');
      bar.appendChild(btnLlm); bar.appendChild(btnOff);
      notice = el('p', { class: 'fa-note fa-notice', role: 'status' });
      notice.hidden = true;
      form.parentNode.insertBefore(bar, noteEl || form);
      form.parentNode.insertBefore(notice, form);
      btnLlm.addEventListener('click', () => { if (llmOk) { setAgentMode('llm'); showNotice(''); } });
      btnOff.addEventListener('click', () => { setAgentMode('offline'); showNotice(''); });
      setLlmAvailable(false, 'vérification en cours');
      setAgentMode('offline');
      fetch(endpoint, { method: 'GET', headers: { Accept: 'application/json' }, credentials: 'same-origin' })
        .then(r => (r.ok ? r.json() : null))
        .then(j => {
          if (j && j.ok) {
            if (j.name) { llmName = String(j.name); btnLlm.textContent = 'IA (' + llmName + ')'; }
            setLlmAvailable(true); setAgentMode('llm');
          } else setLlmAvailable(false, 'non configuré');
        })
        .catch(() => setLlmAvailable(false, 'pas de serveur'));
    }

    function fallback(qtxt, reason, status) {
      setAgentMode('offline');
      if (reason === 'no_key' || reason === 'origin') setLlmAvailable(false, REASONS[reason]);
      showNotice('Mode IA indisponible (' + (REASONS[reason] || reason || 'erreur') + (status ? ', code ' + status : '') + ') : réponse du routeur hors ligne.');
      runOffline(qtxt);
    }

    function runLlm(qtxt) {
      if (busy) return;
      busy = true;
      if (submitBtn) submitBtn.disabled = true;
      showNotice('');
      answerEl.textContent = "L'agent réfléchit : le LLM (" + llmName + ') choisit ses outils, puis la réponse est vérifiée…';
      traceEl.textContent = '';
      verifEl.textContent = '';
      verifEl.className = 'fa-verif';
      fetch(endpoint, {
        method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({ question: qtxt, history: history.slice(-2) })
      })
        .then(r => r.json().catch(() => ({ fallback: true, reason: 'llm_error', status: r.status })))
        .then(j => {
          if (!j || j.fallback || !j.mode) { fallback(qtxt, j && j.reason, j && j.status); return; }
          answerEl.textContent = j.answer;
          const t = j.trace || {}, tok = t.tokens ? (t.tokens.prompt || 0) + (t.tokens.completion || 0) : 0;
          traceEl.textContent = (j.steps || []).map(stepLine).join('\n') + '\nTotal : ' + fr(t.ms || 0) + ' ms sur le serveur · ' +
            fr(t.llmCalls || 0) + ' appel' + ((t.llmCalls || 0) > 1 ? 's' : '') + ' au LLM' + (tok ? ' · ' + fr(tok) + ' tokens' : '') + '.';
          const v = j.verification;
          if (j.status === 'answered' && v) {
            verifEl.textContent = v.checked.length ? 'Réponse IA vérifiée · chiffres sourcés : ' + v.checked.join(' · ') : 'Réponse IA vérifiée · aucun chiffre à contrôler.';
            verifEl.className = 'fa-verif ok';
          } else if (j.status === 'refused') {
            verifEl.textContent = 'Hors périmètre : aucun appel au LLM.';
            verifEl.className = 'fa-verif';
          } else {
            verifEl.textContent = j.status === 'abstained'
              ? 'Réponse retirée : chiffres non sourcés même après une reprise' + (v && v.unsupported && v.unsupported.length ? ' (' + v.unsupported.join(', ') + ')' : '') + '.'
              : "Limite d'étapes atteinte.";
            verifEl.className = 'fa-verif bad';
          }
          if (j.status === 'answered') { history.push({ question: qtxt, answer: j.answer }); history = history.slice(-2); }
          if (j.shot_map) { lastMap = j.shot_map; setMode('map'); }
          else if (j.xg_shot) showXgShot(j.xg_shot);
        })
        .catch(() => fallback(qtxt, 'network'))
        .then(() => { busy = false; if (submitBtn) submitBtn.disabled = false; });
    }

    function run() {
      const qtxt = input.value.trim();
      if (!qtxt) return;
      if (endpoint && agentMode === 'llm' && llmOk) { runLlm(qtxt); return; }
      runOffline(qtxt);
    }

    function runOffline(qtxt, isPreview) {
      const res = agent.ask(qtxt);
      answerEl.textContent = res.answer;
      // Exemple affiché au chargement : calculé hors ligne pour ne pas consommer le quota gratuit du LLM à chaque visite.
      const previewNote = isPreview && endpoint
        ? 'Exemple calculé hors ligne au chargement, sans appel au LLM. Posez une question ou cliquez sur un exemple : c\'est alors le LLM qui répond.\n'
        : '';
      traceEl.textContent = previewNote + res.steps.map(stepLine).join('\n') + '\nTotal : ' + res.latency_ms + ' ms, dans votre navigateur.';
      const v = res.verification;
      verifEl.textContent = (isPreview && endpoint ? 'Exemple hors ligne · ' : '') +
        (v.checked.length ? (v.ok ? 'Chiffres vérifiés : ' + v.checked.join(' · ') : 'Chiffres non sourcés : ' + v.unsupported.join(', ')) : 'Aucun chiffre à vérifier.');
      verifEl.className = 'fa-verif ' + (v.ok ? 'ok' : 'bad');
      if (res.shot_map) { lastMap = res.shot_map; setMode('map'); }
      else if (res.intent === 'xg') showXgShot(res.steps[1].args);
    }
    form.addEventListener('submit', ev => { ev.preventDefault(); run(); });
    setMode('sim');
    input.value = SUGGESTIONS[0][1];
    runOffline(input.value.trim(), true);
  }

  function boot() { document.querySelectorAll('#fa-demo').forEach(initUI); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot); else boot();
})(typeof window !== 'undefined' ? window : globalThis);
