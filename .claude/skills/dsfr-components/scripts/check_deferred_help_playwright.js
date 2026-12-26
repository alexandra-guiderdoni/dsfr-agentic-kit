#!/usr/bin/env node
/**
 * Validation différée : l'aide reliée à un champ par aria-describedby le reste au
 * repos, en erreur, après correction et après réinitialisation (issue #44).
 *
 * Le script de generate_page.py est exercé tel quel sur une page de synthèse. Les
 * deux témoins défectueux (référence remplacée, message cité deux fois) doivent
 * être refusés : sinon l'oracle ne voit rien et le contrôle échoue.
 *
 * Il lit des relations ARIA dans Chromium, jamais une annonce de lecteur d'écran.
 */
const {
  cleanup, loadPlaywright, printSkipped, runPython,
} = require('./playwright_dsfr_helpers');

const FIELDS = ['courriel', 'motdepasse', 'dossier', 'accord'];
const HELP = { courriel: 'Format attendu : nom@example.com', motdepasse: '12 caractères minimum' };
const VALID = { courriel: 'nom@example.com', motdepasse: ['Un', 'essai', 1].join('-'), dossier: 'A-12' };

const BODY = `
<div class="fr-input-group">
  <label class="fr-label" for="courriel">Courriel</label>
  <input class="fr-input" type="email" id="courriel" aria-describedby="courriel-aide">
  <p class="fr-hint-text" id="courriel-aide">${HELP.courriel}</p>
</div>
<div class="fr-password">
  <label class="fr-label" for="motdepasse">Mot de passe</label>
  <input class="fr-input" type="password" id="motdepasse" aria-describedby="motdepasse-messages">
  <div class="fr-messages-group" id="motdepasse-messages" aria-live="polite"><p class="fr-message fr-message--info">${HELP.motdepasse}</p></div>
</div>
<div class="fr-input-group">
  <label class="fr-label" for="dossier">Dossier</label>
  <input class="fr-input" type="text" id="dossier" aria-describedby="dossier-messages">
  <div class="fr-messages-group" id="dossier-messages" aria-live="polite"></div>
</div>
<div class="fr-checkbox-group">
  <input type="checkbox" id="accord">
  <label class="fr-label" for="accord">Accord</label>
</div>`;

function pageWith(script) {
  return `<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><title>Aide</title></head><body><main>
<form id="f" novalidate>${BODY}<button type="submit">Envoyer</button><button type="reset">Effacer</button>${script}</form></main></body></html>`;
}

function replaceOnce(text, pattern, replacement) {
  const next = text.replace(pattern, () => replacement);
  if (next === text) throw new Error(`témoin défectueux non fabriqué, motif absent : ${pattern}`);
  return next;
}

/** Témoins défectueux : seul le corps de linkError change. */
function defective(script, body) {
  return replaceOnce(script, /function linkError\(field, err, shown\) \{[\s\S]*?\n {22}\}\n/, `function linkError(field, err, shown) { ${body} }\n`);
}
const REPLACES = "if (shown) field.setAttribute('aria-describedby', errorId(field)); else field.removeAttribute('aria-describedby');";
const DOUBLES = "var refs = (field.getAttribute('aria-describedby') || '').split(/\\s+/).filter(function (r) { return r && r !== errorId(field); }); if (shown) refs.push(errorId(field)); if (refs.length) field.setAttribute('aria-describedby', refs.join(' ')); else field.removeAttribute('aria-describedby');";

const read = (page) => page.evaluate((ids) => Object.fromEntries(ids.map((id) => {
  const refs = (document.getElementById(id).getAttribute('aria-describedby') || '').split(/\s+/).filter(Boolean);
  const targets = refs.map((ref) => document.getElementById(ref));
  const error = document.getElementById(`${id}-error`);
  return [id, {
    refs,
    missing: refs.filter((_ref, index) => !targets[index]),
    text: targets.map((node) => (node ? node.textContent.replace(/\s+/g, ' ').trim() : '')).join(' ').trim(),
    errorDescribed: error ? targets.filter((node) => node && node.contains(error)).length : 0,
    errorPresent: Boolean(error),
  }];
})), FIELDS);

function issuesFor(state, facts, rest, invalid) {
  const issues = [];
  for (const id of FIELDS) {
    const fact = facts[id];
    const say = (text) => issues.push(`${state} / ${id} : ${text}`);
    if (fact.missing.length) say(`référence sans cible ${fact.missing.join(', ')}`);
    if (HELP[id] && !fact.text.includes(HELP[id])) say('aide perdue');
    for (const ref of rest[id].refs) if (!fact.refs.includes(ref)) say(`référence de repos perdue ${ref}`);
    if (invalid.includes(id)) {
      if (!fact.errorPresent) say("message d'erreur absent");
      else if (fact.errorDescribed !== 1) say(`message d'erreur relié ${fact.errorDescribed} fois`);
    } else {
      if (fact.errorPresent) say("message d'erreur restant");
      if (fact.refs.join(' ') !== rest[id].refs.join(' ')) say(`références différentes du repos : ${fact.refs.join(' ')}`);
    }
  }
  return issues;
}

async function run(browser, script) {
  const page = await browser.newPage();
  try {
    await page.setContent(pageWith(script));
    const rest = await read(page);
    const issues = issuesFor('repos', rest, rest, []);
    const step = async (state, invalid) => issues.push(...issuesFor(state, await read(page), rest, invalid));
    await page.click('button[type="submit"]');
    await step('envoi vide', FIELDS);
    await page.fill('#courriel', 'abc');
    await step('format invalide', FIELDS);
    for (const [id, value] of Object.entries(VALID)) await page.fill(`#${id}`, value);
    await page.check('#accord');
    await step('correction', []);
    await page.fill('#courriel', '');
    await step('nouvelle erreur', ['courriel']);
    await page.click('button[type="reset"]');
    await step('réinitialisation', []);
    return issues;
  } finally {
    await page.close();
  }
}

async function main() {
  const { loaded, error } = loadPlaywright();
  if (!loaded) return printSkipped(error || 'Playwright module not found');
  const generated = runPython(['-c', `import sys; sys.path.insert(0, sys.argv[1]); import generate_page as g; print(g.generate_deferred_validation_script("f", ${JSON.stringify(FIELDS)}))`, __dirname]);
  if (generated.skip) return printSkipped(generated.error);
  if (!generated.ok) throw new Error(generated.error);
  let browser;
  try {
    browser = await loaded.playwright.chromium.launch({ headless: true });
  } catch (err) {
    return printSkipped('Playwright chromium could not launch.', { detail: err.message });
  }
  try {
    const current = await run(browser, generated.stdout);
    const result = { status: 'FAIL', current };
    if (current.length === 0) {
      result.replaced = await run(browser, defective(generated.stdout, REPLACES));
      result.doubled = await run(browser, defective(generated.stdout, DOUBLES));
      const seen = result.replaced.some((issue) => issue.includes('aide perdue'))
        && result.doubled.some((issue) => issue.includes('relié 2 fois'));
      if (seen) result.status = 'PASS';
      else result.reason = 'un témoin défectueux est accepté';
    }
    console.log(JSON.stringify(result, null, 2));
    process.exitCode = result.status === 'PASS' ? 0 : 1;
  } finally {
    await cleanup([() => browser.close()]);
  }
  return undefined;
}

main().catch((err) => {
  console.log(JSON.stringify({ status: 'ERROR', reason: err.message }, null, 2));
  process.exitCode = 1;
});
