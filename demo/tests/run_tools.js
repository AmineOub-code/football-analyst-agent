// Exécute des appels d'outils JavaScript et imprime les résultats en JSON (utilisé par le test de parité Python).
// Usage : node demo/tests/run_tools.js <football-agent-data.js> <cas.json>
'use strict';
const path = require('path');
const fs = require('fs');
const FA = require(path.join(__dirname, '..', 'football-agent.js'));
const data = require(path.resolve(process.argv[2]));
const cases = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
const agent = FA.createAgent(data);
const out = cases.map(([name, args]) => agent.tools[name](args));
process.stdout.write(JSON.stringify(out));
