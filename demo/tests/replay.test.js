// Tests de la démo sur les exécutions réelles publiées. Lancement : node --test demo/tests/*.test.js
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const demo = path.join(__dirname, '..');
const { search, tabulate, verdict } = require(path.join(demo, 'football-replay.js'));
const DATA = require(path.join(demo, 'football-replay-data.js'));

test('toutes les questions des deux jeux sont publiées, pour chaque modèle', () => {
  assert.ok(DATA.runs.length >= 2);
  for (const run of DATA.runs) {
    assert.equal(run.results.length, run.meta.set === 'holdout' ? 16 : 40);
    assert.match(run.meta.run_url, /github\.com\/.+\/actions\/runs\/\d+/);
  }
});

test('le score affiché est bien celui des exécutions affichées', () => {
  for (const { results, summary } of DATA.runs) {
    assert.equal(results.filter(r => r.outcome === 'juste').length, summary.with_check.correct);
    assert.equal(results.filter(r => verdict(r)[1] === 'bad').length, summary.with_check.wrong_silent);
  }
});

test('au moins deux échecs sont commentés', () => {
  const failures = DATA.runs.flatMap(run => run.results).filter(r => r.comment && r.outcome !== 'juste');
  assert.ok(failures.length >= 2);
});

test('la recherche retrouve une question enregistrée, même mal accentuée', () => {
  const ids = q => search(DATA.runs[0].results, q).map(r => r.id);
  assert.deepEqual(ids('Combien de buts Haaland a marqué ?'), ['haaland_absent']);
  assert.deepEqual(ids('mbappe euro 2020'), ['mbappe_euro_2020']);
  assert.deepEqual(ids('taille de Messi'), ['messi_height']);
});

test('une question non enregistrée ne donne aucune réponse', () => {
  for (const q of ['Combien de buts Haaland a marqué en 2019 ?', 'Meilleur gardien de la Bundesliga ?', '???', 'le de la']) {
    assert.deepEqual(search(DATA.runs[0].results, q), [], q);
  }
});

test('un résultat SQL devient un tableau, les lignes masquées sont annoncées', () => {
  const { tables, fields } = tabulate({ query: 'SELECT 1', columns: ['n'], rows: [{ n: 1 }, { n: 2 }], rows_hidden: 5, row_count: 7 });
  assert.deepEqual(tables, [{ name: 'rows', columns: ['n'], rows: [[1], [2]], hidden: 5 }]);
  assert.deepEqual(fields, [['row_count', 7]]);
  assert.deepEqual(tabulate({ rows: [{ goals: 8, xg: 4.23 }] }), { fields: [['goals', 8], ['xg', 4.23]], tables: [] });
});

test('la démo ne fait aucun appel réseau', () => {
  const code = fs.readFileSync(path.join(demo, 'football-replay.js'), 'utf8');
  assert.doesNotMatch(code, /fetch\(|XMLHttpRequest|WebSocket|sendBeacon|import\(/);
});
