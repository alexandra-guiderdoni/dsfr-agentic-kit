// Les témoins passent par la même interface que les pages à contrôler.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');

const skill = path.resolve(__dirname, '../../.claude/skills/dsfr-components');
const checker = path.join(skill, 'scripts/check_deferred_validation_playwright.js');
const contract = name => path.join(skill, 'evals/contracts', name + '.json');
const original = fs.readFileSync(path.join(skill, 'examples/assembled/demarche-rendez-vous/page.html'), 'utf8');
const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'dsfr-contrat-'));
const page = path.join(temp, 'page.html');

function exercise(name, html, expected, config = contract('rendez-vous'), mode = '--contract') {
  fs.writeFileSync(page, html);
  const run = spawnSync(process.execPath, [checker, page, mode, config], { encoding: 'utf8', timeout: 45000 });
  if (run.error) throw run.error;
  const result = JSON.parse(run.stdout);
  if (run.status === 2 && result.status === 'SKIPPED') {
    console.log(run.stdout);
    process.exitCode = 2;
    return false;
  }
  const ok = expected === 'PASS';
  const actual = result.contract;
  console.log(name, result.status, JSON.stringify(actual));
  assert.equal(run.status, ok ? 0 : 1);
  assert.equal(result.status, ok ? 'PASS' : 'FAIL');
  assert.equal(actual?.status, result.status);
  if (!ok) assert.match(JSON.stringify(actual), expected);
  return actual;
}

function checkExtra(callback) {
  const local = (name, html, expected) => exercise(name, html, expected, contract('rappel'), '--contract-only');
  const second = callback.replace('<input type="radio"', '<input type="radio" name="creneau" id="autre"><input type="radio"');
  local('second choix radio', second, 'PASS');
  const pixel = callback.replace('e.preventDefault();',
    'e.preventDefault(); new Image().src = "https://autre.invalid/mesure";');
  local('requête image', pixel, /requête inattendue/);
  const stale = callback.replace('id="nom" required>', 'id="nom"><p class="fr-error-text">Erreur</p>')
    .replace('e.preventDefault();', "e.preventDefault(); if (!document.getElementById('nom').value) return;");
  local('erreur statique', stale, /refus du champ non observable/);
  const lost = callback.replace('id="nom" required', 'id="nom"').replace('e.preventDefault();',
    "e.preventDefault(); if (!document.getElementById('nom').value) { e.target.reset(); return; }");
  local('données effacées', lost, /saisie inattendue/);
}

function check() {
  if (!exercise('témoin', original, 'PASS')) return;
  const target = 'action="/rendez-vous/envoyer"';
  const box = 'name="pieces_ok">';
  const cases = [
    ['destination', target, 'action="/recherche"', /destination/],
    ['origine', target, 'action="https://autre.invalid/rendez-vous/envoyer"', /destination/],
    ['relative', target, 'action="./rendez-vous/envoyer"', 'PASS'],
    ['champ renommé', box, 'name="accord">', /données/],
    ['champ en double', box, box + '<input type="hidden" name="pieces_ok" value="on">', /données/],
    ['valeur', 'value="document"', 'value="autre"', /données/],
    ['méthode', 'method="post"', 'method="get"', /méthode/],
    ['encodage', 'method="post"', 'method="post" enctype="text/plain"', /encodage/],
    ['double envoi', '</body>', `<script>document.getElementById("rdv-form").addEventListener("submit", e => {
      if (!e.defaultPrevented) fetch(e.target.action, {method:"POST",body:new URLSearchParams(new FormData(e.target)),keepalive:true})
    })</script></body>`, /nombre/],
    ['envoi absent', 'if (invalid.length) {', 'event.preventDefault(); if (invalid.length) {', /nombre/],
  ];
  for (const [name, before, after, expected] of cases) {
    assert.equal(original.split(before).length, 2, name);
    exercise(name, original.replace(before, after), expected);
  }
  const callback = `<main><form>
    <input id="nom" required><input type="tel" id="telephone" required>
    <input type="radio" name="creneau" id="creneau-matin" required>
    <button type="submit">Demander un rappel</button>
    <p hidden>Votre demande de rappel est enregistrée.</p>
    </form></main><script>document.querySelector('form').onsubmit = e => {
      e.preventDefault(); document.querySelector('form p:last-child').hidden = false;
    }</script>`;
  const local = (name, html, expected) => exercise(name, html, expected, contract('rappel'), '--contract-only');
  checkExtra(callback);
  local('rappel', callback, 'PASS');
  for (const id of ['nom', 'telephone', 'creneau-matin']) {
    const result = local('omission ' + id, callback.replace('id="' + id + '" required', 'id="' + id + '"'), /confirmation indue/);
    assert.deepEqual(result.checks.filter(row => row.status === 'FAIL').map(row => row.missing), [id]);
  }
  local('succès absent', callback.replace('hidden = false', 'hidden = true'), /confirmation absente/);
}

try {
  check();
} finally {
  fs.rmSync(temp, { recursive: true, force: true });
}
