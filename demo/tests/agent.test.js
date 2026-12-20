// Tests de la démo navigateur sur les vraies données exportées (demo/football-agent-data.js).
// Lancement : node --test demo/tests/
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('path');
const FA = require(path.join(__dirname, '..', 'football-agent.js'));
const DATA = require(path.join(__dirname, '..', 'football-agent-data.js'));

const agent = FA.createAgent(DATA);
const num = s => parseFloat(String(s).replace(/[\s\u202f\u00a0]/g, '').replace(',', '.'));
const has = (answer, value, decimals = 0) =>
  FA.extractNumbers(answer).some(t => Math.abs(num(t) - value) <= 0.5 * 10 ** -decimals + 1e-9);

// Questions du jeu d'évaluation (src/football_agent/eval/golden.yaml) : valeurs attendues
// recalculées par la requête SQL de chaque question sur la base DuckDB réelle.
const GOLDEN = [
  ['Combien de buts Lionel Messi a-t-il marqués à la Coupe du monde 2022 ?', [[7]], ['player_stats']],
  ['Quel était le total de xG de Mbappé à la Coupe du monde 2022 ?', [[4.23, 2]], ['player_stats']],
  ['Combien de passes décisives Messi a-t-il délivrées en Ligue 1 2022/2023 ?', [[14]], ['player_stats']],
  ['Combien de buts Neymar a-t-il marqués avec le PSG en Ligue 1 2021/2022 ?', [[11]], ['player_stats']],
  ['Combien de minutes Achraf Hakimi a-t-il jouées à la Coupe du monde 2022 ?', [[661]], ['player_stats']],
  ["Quel joueur a accumulé le plus de xG à l'Euro 2024, et combien ?", [[3.78, 2]], ['run_sql'], 'Kai Havertz'],
  ['Qui a marqué le plus de buts à la Coupe du monde 2022, et combien ?', [[8]], ['run_sql'], 'Kylian Mbappé'],
  ["Combien de victoires le PSG a-t-il obtenues contre l'Olympique de Marseille dans ces données ?", [[3]], ['team_results']],
  ['Combien de buts le PSG a-t-il marqués en Ligue 1 2022/2023 dans ces données ?', [[80]], ['team_results']],
  ["Combien de matchs la France a-t-elle joués à l'Euro 2024 ?", [[6]], ['team_results']],
  ['Combien de buts le Maroc a-t-il encaissés à la Coupe du monde 2022 ?', [[5]], ['team_results']],
  ['Quel a été le score de la finale de la Coupe du monde 2022 (hors tirs au but) ?', [[3]], ['run_sql'], '3–3'],
  ['Quelle équipe a cumulé le plus de xG à la Coupe du monde 2022, et combien ?', [[13.94, 2]], ['run_sql'], 'Argentine'],
  ["Combien de buts de la tête ont été marqués à l'Euro 2024 ?", [[18]], ['run_sql']],
  ['Combien de tirs Kylian Mbappé a-t-il tentés en Ligue 1 2022/2023 ?', [[128]], ['shot_map']],
  ['Combien de penaltys ont été transformés pendant les matchs de la Coupe du monde 2022, hors séances de tirs au but ?', [[17]], ['run_sql']],
  ["Selon votre modèle, quel est le xG d'un penalty ?", [[0.72, 2]], ['predict_xg']],
  ['Combien de penaltys Messi a-t-il marqués à la Coupe du monde 2022 ?', [[4]], ['player_stats']]
];

for (const [q, values, tools, text] of GOLDEN) {
  test('golden : ' + q, () => {
    const r = agent.ask(q);
    for (const [v, d] of values) assert.ok(has(r.answer, v, d || 0), `${v} absent de « ${r.answer} »`);
    for (const t of tools) assert.ok(r.tools_used.includes(t), `outil ${t} non appelé (${r.tools_used})`);
    if (text) assert.ok(r.answer.includes(text), `« ${text} » absent de « ${r.answer} »`);
    assert.ok(r.verification.ok, 'vérification : ' + r.verification.unsupported);
  });
}

test('refus : joueur absent des données (Zidane)', () => {
  const r = agent.ask("Combien de buts Zinédine Zidane a-t-il marqués à l'Euro 2024 ?");
  assert.match(r.answer, /Je ne trouve aucun joueur « Zinédine Zidane »/);
  assert.equal(FA.extractNumbers(r.answer).filter(t => num(t) > 3 && num(t) < 1900).length, 0);
});

test('refus : match hors des données (Lyon contre Lens)', () => {
  const r = agent.ask('Combien de buts Lyon a-t-il marqués contre Lens en Ligue 1 2022/2023 ?');
  assert.match(r.answer, /Aucun match/);
  assert.match(r.answer, /seuls les matchs du PSG/);
});

test('question hors sujet : aucun outil appelé', () => {
  const r = agent.ask('Quelle est la capitale de la France ?');
  assert.equal(r.intent, 'unsupported');
  assert.deepEqual(r.tools_used, []);
});

test('outils : mêmes valeurs que la vue v_player_stats', () => {
  const r = agent.tools.player_stats({ player: 'Mbappe', competition: 'coupe du monde 2022' });
  assert.equal(r.player, 'Kylian Mbappé');
  assert.equal(r.rows.length, 1);
  assert.equal(r.rows[0].goals, 8);
  assert.equal(r.rows[0].xg_statsbomb, 4.23);
  assert.equal(r.rows[0].minutes, 654);
});

test('outils : homonymes signalés (Dembélé)', () => {
  const r = agent.tools.player_stats({ player: 'Dembele' });
  assert.equal(r.player, 'Ousmane Dembélé');
  assert.ok(r.other_matching_players.length >= 1);
});

test('outils : carte des tirs et résumé cohérents', () => {
  const r = agent.tools.shot_map({ player: 'Kylian Mbappé', competition: 'Ligue 1 2022/2023' });
  assert.equal(r.summary.shots, 128);
  assert.equal(r.shots.length, 128);
  assert.equal(r.summary.goals, r.shots.filter(s => s.is_goal).length);
  assert.ok(Math.abs(r.summary.xg_statsbomb - r.shots.reduce((a, s) => a + s.statsbomb_xg, 0)) < 0.05);
});

test('outils : bilan PSG contre OM', () => {
  const r = agent.tools.team_results({ team: 'PSG', opponent: 'OM' });
  assert.equal(r.team, 'Paris Saint-Germain');
  assert.deepEqual([r.summary.matches, r.summary.wins, r.summary.draws, r.summary.losses], [4, 3, 1, 0]);
});

test('outils : xG de la grille cohérent avec la géométrie', () => {
  const near = agent.tools.predict_xg({ x: 114, y: 40 }).xg;
  const far = agent.tools.predict_xg({ x: 95, y: 40 }).xg;
  const head = agent.tools.predict_xg({ x: 114, y: 40, body_part: 'Head' }).xg;
  const crowded = agent.tools.predict_xg({ x: 114, y: 40, defenders_in_cone: 2 }).xg;
  assert.ok(near > far, 'plus près = plus de xG');
  assert.ok(head < near, 'tête < pied');
  assert.ok(crowded < near, 'défenseurs = moins de xG');
  assert.equal(agent.tools.predict_xg({ x: 108, y: 40, shot_type: 'Penalty' }).xg, DATA.xgGrid.penalty);
});

test('run_sql : liste fermée de requêtes, SQL équivalent affiché', () => {
  const r = agent.tools.run_sql({ template: 'count_shots', competition: 'Euro 2024', body_part: 'Head', goals_only: true });
  assert.equal(r.rows[0].n, 18);
  assert.match(r.query, /^SELECT COUNT\(\*\) AS n FROM v_shots WHERE/);
  assert.ok(agent.tools.run_sql({ template: 'DROP TABLE' }).error);
});

test('comparaison de deux joueurs', () => {
  const r = agent.ask('Compare Messi et Mbappé à la Coupe du monde 2022');
  assert.equal(r.intent, 'compare');
  assert.ok(r.answer.includes('Lionel Messi') && r.answer.includes('Kylian Mbappé'));
  assert.ok(r.verification.ok);
});

// ---- vérificateur : mêmes cas que tests/test_verifier.py
test('vérificateur : chiffre inventé détecté', () => {
  const out = [{ rows: [{ goals: 8, xg_statsbomb: 4.23 }] }];
  const ok = FA.verifyAnswer('Mbappé : 8 buts pour 4,23 xG.', out, '');
  assert.ok(ok.ok);
  const bad = FA.verifyAnswer('Mbappé : 9 buts pour 4,23 xG.', out, '');
  assert.equal(bad.ok, false);
  assert.deepEqual(bad.unsupported, ['9']);
});

test('vérificateur : déductions, pourcentages, années et petits entiers', () => {
  const out = [{ summary: { goals: 27, xg_statsbomb: 23.3, shots: 128 } }];
  const r = FA.verifyAnswer('En 2023, 27 buts pour 23,3 xG, soit +3,7 et 21,1 % de réussite, en 2 matchs.', out, '');
  assert.ok(r.ok, JSON.stringify(r));
  assert.ok(r.derived.includes('3,7'));
  assert.ok(r.derived.includes('21,1 %'));
  assert.ok(!r.checked.includes('2023'));
});

test('vérificateur : nombres français (espaces fines, virgules)', () => {
  assert.deepEqual(FA.parseNumber('1\u202f304'), [1304, 0, false]);
  assert.deepEqual(FA.parseNumber('13,87'), [13.87, 2, false]);
  assert.deepEqual(FA.parseNumber('72 %'), [72, 0, true]);
});

test('toutes les réponses des suggestions passent la vérification', () => {
  for (const q of ['Montre la carte des tirs de Mbappé en Ligue 1 2022/2023', 'Meilleur buteur du PSG en 21/22 ?', 'France - Argentine',
                   'Quel xG pour un tir de la tête à 10 mètres ?', 'Kylian Mbappé']) {
    const r = agent.ask(q);
    assert.ok(r.answer.length > 10, q);
    assert.ok(r.verification.ok, q + ' : ' + r.verification.unsupported);
  }
});
