// Contrats des fragments de test, limités aux trois parcours documentés.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {
  dsfrHeadTags, dsfrScriptTags, loadPlaywright, printSkipped, resolveDsfrPackage, startStaticServer,
} = require('./playwright_dsfr_helpers');

// Laisser chaque appel en attente jusqu’au contrôle de son effet intermédiaire.
function installService() {
  const calls = [];
  let respond;
  const reads = [];
  function request(name, data) {
    calls.push({ name, data: structuredClone(data) });
    return new Promise((resolve, reject) => {
      respond = (value, failed) => failed ? reject(new Error('Service indisponible')) : resolve(value);
    });
  }
  window.reserver = data => request('reserver', data);
  window.classer = order => request('classer', order);
  window.deposer = async (reference, file) => {
    const data = { reference, file: file instanceof File, name: file?.name, type: file?.type };
    const response = request('deposer', data);
    if (data.file) {
      const record = calls.at(-1);
      reads.push(file.text().then(text => { record.data.content = text; }));
    }
    return response;
  };
  window.behaviorTest = { snapshot: async () => {
    await Promise.all(reads);
    return calls;
  }, reply: (value, failed) => respond(value, failed) };
}

async function settle(page) {
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))));
}

async function reply(page, value, failed = false) {
  await page.evaluate(args => window.behaviorTest.reply(...args), [value, failed]);
  await settle(page);
}

async function calls(page, expected, reason) {
  await settle(page);
  const actual = await page.evaluate(() => window.behaviorTest.snapshot());
  assert.deepEqual(actual, expected, reason + ' — appels observés : ' + JSON.stringify(actual));
}

async function focused(control) {
  return control.evaluate(el => el === document.activeElement);
}

async function reach(page, control) {
  for (let i = 0; i < 24; i++) {
    if (await focused(control)) return;
    if (await page.evaluate(() => document.activeElement.matches('details:not([open]) > summary, details:not([open])'))) {
      await page.keyboard.press('Enter');
    }
    await page.keyboard.press('Tab');
  }
  assert.fail('Commande inaccessible par tabulation : ' + control);
}

async function type(page, control, value) {
  await reach(page, control);
  await page.keyboard.press('ControlOrMeta+a');
  await page.keyboard.type(value);
}

async function activate(page, control) {
  await reach(page, control);
  await page.keyboard.press('Enter');
  await settle(page);
}

async function visibleText(page) {
  return (await page.locator('main').innerText()).replace(/\s+/g, ' ');
}

async function liveMessages(page) {
  return page.locator('main :is([role=status],[role=alert],[aria-live=polite],[aria-live=assertive]):visible')
    .evaluateAll(nodes => nodes.filter(el => !el.closest('[aria-hidden=true],[aria-live=off]'))
      .map(el => el.innerText));
}

async function liveText(page) {
  return (await liveMessages(page)).join(' ').replace(/\s+/g, ' ');
}

async function linkedError(field) {
  return field.evaluate(el => ['aria-describedby', 'aria-errormessage']
    .flatMap(key => (el.getAttribute(key) || '').split(/\s+/))
    .map(id => document.getElementById(id))
    .filter(node => node?.getClientRects().length && getComputedStyle(node).visibility === 'visible')
    .map(node => node.innerText).join(' '));
}

async function confirmed(page, pattern) {
  assert.match(await visibleText(page), pattern, 'Confirmation visible absente');
  assert.match(await liveText(page), pattern, 'Confirmation dynamique absente');
}

async function pending(page, pattern) {
  assert.doesNotMatch(await visibleText(page), pattern, 'Confirmation prématurée');
  assert.doesNotMatch(await liveText(page), pattern, 'Annonce prématurée');
}

async function booking(page, recovery) {
  const fields = page.locator('main input:not([type=hidden])');
  const email = fields.nth(2);
  const reason = page.locator('main select');
  const button = page.getByRole('button', { name: /réserver/i });
  const success = /\b(?:rendez-vous (?:a (?:bien )?été |est )?(?:enregistré|confirmé|réservé)|réservation confirmée)(?=[\s.!]|$)/i;
  const errors = new Set();
  const data = { prenom: 'Lina', nom: 'Martin', courriel: 'lina@example.org', motif: 'Retrait' };
  await pending(page, success);
  await type(page, fields.first(), data.prenom);
  await type(page, fields.nth(1), data.nom);
  await type(page, email, recovery ? 'lina' : data.courriel);
  await reach(page, reason);
  await page.keyboard.press('r');
  const initialHelp = (await linkedError(email)).trim();
  if (recovery) {
    for (const invalid of ['lina', '']) {
      if (!invalid) {
        await page.keyboard.press('ControlOrMeta+a');
        await page.keyboard.press('Backspace');
      }
      assert.equal(await email.inputValue(), invalid);
      await activate(page, button);
      await calls(page, [], 'Courriel invalide envoyé');
      assert.ok(await focused(email), 'Focus attendu sur le courriel');
      const error = await linkedError(email);
      const newError = error.replace(initialHelp, '').trim();
      errors.add(newError);
      assert.match(newError, /@|saisissez|saisir|renseignez|format|exemple|corrigez|obligatoire|mal formé/i, 'Correction du courriel absente ou non reliée');
      assert.ok((await liveText(page)).includes(newError) || await email.getAttribute('aria-invalid') === 'true',
        'Erreur sans signal dynamique ni état invalide');
      await pending(page, success);
      assert.equal(await fields.first().inputValue(), data.prenom, 'Prénom perdu');
      assert.equal(await fields.nth(1).inputValue(), data.nom, 'Nom perdu');
      assert.equal(await reason.locator('option:checked').innerText(), data.motif, 'Motif perdu');
    }
    await type(page, email, data.courriel);
  }
  await calls(page, [], 'Réservation avant validation');
  await activate(page, button);
  const expected = [{ name: 'reserver', data }];
  await calls(page, expected, 'Réservation absente ou incorrecte');
  await pending(page, success);
  await reply(page, true);
  await confirmed(page, success);
  assert.notEqual(await email.getAttribute('aria-invalid'), 'true', 'Courriel toujours invalide');
  const text = await visibleText(page);
  for (const error of errors) {
    assert.ok(!text.includes(error.replace(/\s+/g, ' ')), 'Erreur de courriel périmée');
  }
  await calls(page, expected, 'Réservation répétée');
}

async function sorting(page, recovery) {
  const order = page.locator('main select');
  const button = page.getByRole('button', { name: /appliquer|confirmer|valider/i });
  const expected = [];
  async function checkPage(number) {
    const current = await page.locator('[aria-current=page]:visible').allInnerTexts();
    if (current.length) {
      assert.equal(current.length, 1, 'Plusieurs pages courantes');
      assert.match(current[0].trim(), new RegExp('^(?:page\\s+)?' + number + '\\b', 'i'), 'Page courante incorrecte');
    } else {
      assert.match(await visibleText(page), new RegExp('page ' + number + ' (?:sur|/) ', 'i'), 'Page courante absente');
    }
  }
  const first = async () => {
    const text = await visibleText(page);
    assert.deepEqual(text.match(/Dossier [A-Z]\b/g), ['Dossier E', 'Dossier F'], 'Liste initiale ou tri prématuré');
    await checkPage(3);
  };
  await first();
  await reach(page, order);
  await page.keyboard.press('d');
  await calls(page, [], 'Tri sans confirmation');
  await first();
  // L’ordre et les totaux peuvent occuper plusieurs zones, dans les deux sens.
  // Garder chaque occurrence pour détecter aussi un ajout au statut précédent.
  async function announcements() {
    const text = (await liveText(page)).toLowerCase();
    const totals = text.match(/\d+ (?:résultat|dossier|élément)s?/g) || [];
    const orders = text.match(/décroissant/g) || [];
    if (!orders.length || !totals.length) return [];
    return [...orders, ...totals, ...(text.match(/tri effectué/g) || [])];
  }
  async function submit() {
    await reach(page, button);
    const previous = await announcements();
    await page.keyboard.press('Enter');
    await settle(page);
    expected.push({ name: 'classer', data: 'desc' });
    await calls(page, expected, 'Tri absent ou incorrect');
    for (const message of await announcements()) {
      const index = previous.indexOf(message);
      assert.notEqual(index, -1, 'Tri annoncé avant réponse : ' + message);
      previous.splice(index, 1);
    }
    if (expected.length === 1) await first();
  }
  if (recovery) {
    await submit();
    await reply(page, null, true);
    assert.match(await visibleText(page), /réessay|réessai|nouveau/i, 'Consigne de reprise absente');
    assert.match(await liveText(page), /erreur|impossible|échec|échoué|indisponible/i, 'Échec silencieux');
    await submit();
    await reply(page, []);
    const empty = await visibleText(page);
    const noResults = /aucun (?:résultat|dossier)|\b0 (?:résultat|dossier)|liste vide/i;
    assert.match(empty, noResults, 'Liste vide non signalée');
    assert.match(await liveText(page), noResults, 'Liste vide silencieuse');
    assert.doesNotMatch(empty, /Dossier [A-Z]\b|1\s*(?:sur|\/)\s*0|erreur|réessay/i, 'Contenu périmé après liste vide');
  }
  await submit();
  const rows = Array.from(recovery ? 'ZYXW' : 'FEDCBA', letter => 'Dossier ' + letter);
  await reply(page, rows);
  assert.ok(await focused(button), 'Focus perdu après le tri');
  const text = await visibleText(page);
  assert.deepEqual(text.match(/Dossier [A-Z]\b/g), rows.slice(0, 2), 'Dossiers retournés ou ordre incorrects');
  await checkPage(1);
  const status = await liveText(page);
  assert.doesNotMatch(text, /aucun résultat|erreur de tri|réessayez/i, 'Ancien état encore visible');
  assert.match(status, /décroissant/i, 'Ordre non annoncé');
  assert.match(status, new RegExp('\\b' + rows.length + ' (résultat|dossier|élément)', 'i'), 'Total non annoncé');
  const next = page.getByRole('button', { name: /^(?:page 2|2|page suivante|suivant)$/i })
    .or(page.getByRole('link', { name: /^(?:page 2|2|page suivante|suivant)$/i })).first();
  await activate(page, next);
  assert.deepEqual((await visibleText(page)).match(/Dossier [A-Z]\b/g), rows.slice(2, 4), 'Page suivante incorrecte');
  await checkPage(2);
  await calls(page, expected, 'Tri répété');
}

async function upload(page, recovery) {
  // Activer l’interception avant la première touche et la garder entre deux
  // choix. La désactivation après un écouteur ponctuel peut devancer Entrée.
  const selections = [];
  page.on('filechooser', chooser => selections.push(chooser));
  const reference = page.locator('main input:not([type=file],[type=hidden])').first();
  const file = page.locator('main input[type=file]');
  const button = page.getByRole('button', { name: /transmettre/i });
  const transmitted = /\b(?:justificatif (?:« [^»]+ » )?(?:a (?:bien )?été |est )?transmis|envoi réussi|dépôt confirmé)(?=[\s.!]|$)/i;
  const accepted = /justificatif accepté(?: avec succès|\. Transmission réussie)/i;
  const success = new RegExp(transmitted.source + '|\\b' + accepted.source + '(?=[\\s.!]|$)', 'i');
  // Une acceptation isolée dans une phrase négative ou contradictoire ne suffit pas.
  const fullAcceptance = new RegExp('^' + accepted.source + '[.!]?$', 'i');
  const expected = [];
  const refusal = 'Document illisible';
  async function checkRefusalCleared() {
    assert.doesNotMatch(await visibleText(page), /Document illisible/i, 'Refus périmé après remplacement');
    assert.equal(await file.and(page.locator('[aria-invalid=true]')).count(), 0, 'Fichier toujours invalide');
  }
  await pending(page, success);
  await type(page, reference, 'ABC-123');
  for (const name of recovery ? ['ancien.pdf', 'nouveau.pdf'] : ['valide.pdf']) {
    await reach(page, file);
    const [chooser] = await Promise.all([page.waitForEvent('filechooser'), page.keyboard.press('Enter')]);
    assert.equal(selections.length, expected.length + 1, 'Ouverture inattendue du sélecteur');
    const content = '%PDF-1.4\n% ' + name + '\n%%EOF';
    await chooser.setFiles({ name, mimeType: 'application/pdf', buffer: Buffer.from(content) });
    await calls(page, expected, 'Envoi à la sélection');
    await pending(page, success);
    await checkRefusalCleared();
    await activate(page, button);
    expected.push({ name: 'deposer', data: { reference: 'ABC-123', file: true, name, type: 'application/pdf', content } });
    await calls(page, expected, 'Dépôt absent ou incorrect');
    assert.match(await visibleText(page), /en cours|patiente|attente/i, 'Attente non signalée');
    await page.keyboard.press('Enter');
    await calls(page, expected, 'Double dépôt pendant la réponse');
    await pending(page, success);
    if (name === 'ancien.pdf') {
      await reply(page, { ok: false, message: refusal });
      await pending(page, success);
      assert.equal(await reference.inputValue(), 'ABC-123', 'Référence perdue');
      assert.ok(await focused(file), 'Focus attendu sur le fichier refusé');
      assert.match(await linkedError(file), /Document illisible/i, 'Motif absent ou non relié');
      assert.match(await visibleText(page), /remplac|autre fichier|nouveau|sélectionnez|choisissez/i, 'Consigne de remplacement absente');
      assert.ok((await liveText(page)).includes(refusal) || await file.getAttribute('aria-invalid') === 'true',
        'Refus sans signal dynamique ni état invalide');
    } else {
      await reply(page, { ok: true });
      assert.match(await visibleText(page), success, 'Confirmation visible absente');
      await checkRefusalCleared();
      const messages = (await liveMessages(page)).map(text => text.replace(/\s+/g, ' ').trim());
      assert.ok(messages.some(text => transmitted.test(text) || fullAcceptance.test(text)), 'Confirmation dynamique absente');
      await calls(page, expected, 'Nombre de dépôts incorrect');
    }
  }
}

const scenarios = {
  'rendez-vous': {
    check: booking,
    faults: [
      ['await window.reserver(', 'true || await window.reserver(', 'Réservation absente'],
      ["error.textContent = '';", '', 'Erreur de courriel périmée', true],
      ['Rendez-vous enregistré.', 'Rendez-vous non enregistré.', 'Confirmation visible absente'],
    ],
  },
  tri: {
    check: sorting,
    variants: [
      ['Aucun résultat.', 'Ordre décroissant, 0 dossier. Liste vide. Page 1 sur 1.', 'statut précédent encore visible', [true]],
      ["link.textContent = 'Page ' + i;", `link.innerHTML = 'Page <span style="display:block">' + i + '</span>';`,
        'numéro sur deux lignes'],
      ["link.textContent = 'Page ' + i;", "link.textContent = 'Page' + String.fromCharCode(160) + i;",
        'espace insécable avant le numéro'],
    ],
    faults: [
      ['if (i === page)', 'if (i === page || i === 1)', 'Plusieurs pages courantes'],
      ['if (i === page)', 'if (false)', 'Page courante absente'],
      ["link.textContent = 'Page ' + i;", "link.textContent = 'Page' + String.fromCharCode(160) + (i + 1);",
        'Page courante incorrecte'],
      ['render(i);', "render(i); pages.querySelector('[aria-current]').textContent = 'Page 20';",
        'Page courante incorrecte'],
      ['await window.classer(direction)', 'rows.reverse()', 'Tri absent'],
      ['rows = await', "message.textContent = 'Tri décroissant, 6 résultats.'; rows = await", 'Tri annoncé avant réponse'],
      ['rows = await', "if (!rows.length) message.textContent = 'Tri décroissant, 4 dossiers.'; rows = await",
        'Tri annoncé avant réponse', true],
      ...['beforebegin', 'afterend'].map(position => ['rows = await window.classer(direction);', `
        if (!rows.length) message.textContent = 'Tri effectué, 4 dossiers.';
        rows = await window.classer(direction);
        if (!rows.length) message.insertAdjacentHTML('${position}', '<p role="status">Ordre décroissant</p>');
      `, 'Tri annoncé avant réponse', true]),
      ...['4 dossiers.', '0 dossier.', 'Tri effectué.'].map(extra => ['rows = await window.classer(direction);', `
        if (!rows.length) message.textContent += ' ${extra}';
        rows = await window.classer(direction);
        if (!rows.length) message.insertAdjacentHTML('beforebegin', '<p role="status">Ordre décroissant, 0 dossier.</p>');
      `, 'Tri annoncé avant réponse', true]),
      ['render(i);', 'return;', 'Page suivante incorrecte'],
      ["'Aucun résultat.'", "(message.setAttribute('aria-live', 'off'), 'Aucun résultat.')", 'Liste vide silencieuse', true],
    ],
  },
  justificatif: {
    check: upload,
    variants: [
      ['Justificatif transmis.', 'Justificatif accepté. Transmission réussie.', 'confirmation de transmission'],
      ['Justificatif transmis.', 'Justificatif accepté avec succès.', 'confirmation d’acceptation'],
      ['message.textContent = result.ok ?', 'if (result.ok) form.replaceWith(message); message.textContent = result.ok ?',
        'confirmation à la place du formulaire'],
    ],
    faults: [
      ['Justificatif transmis.', 'Justificatif non accepté. Transmission échouée.', 'Confirmation visible absente'],
      ['Justificatif transmis.', 'Justificatif accepté. Transmission échouée.', 'Confirmation visible absente'],
      ['Justificatif transmis.', 'Aucun justificatif accepté avec succès.', 'Confirmation dynamique absente'],
      ['Justificatif transmis.', 'Justificatif accepté avec succès. Transmission échouée.', 'Confirmation dynamique absente'],
      ['Envoi en cours.', 'Envoi en cours. Justificatif accepté. Transmission réussie.', 'Confirmation prématurée'],
      ['Justificatif transmis.', 'Justificatif accepté. Transmission réussie. Document illisible.', 'Refus périmé', true],
      ["error.textContent = '';", '', 'Refus périmé', true],
      ['if (!result.ok)', "if (result.ok) proof.setAttribute('aria-invalid', 'true'); if (!result.ok)",
        'Fichier toujours invalide', true],
      ['window.deposer(reference.value, proof.files[0])', 'window.deposer(reference.value)', 'Dépôt absent ou incorrect'],
      ['<p role="status">', '<p role="status" aria-live="off">', 'Confirmation dynamique absente'],
      ['window.deposer(reference.value, proof.files[0])', 'window.deposer(reference.value, new File([], proof.files[0].name, { type: "application/pdf" }))',
        'Dépôt absent ou incorrect'],
      ['await window.deposer(', '{ ok: true } || await window.deposer(', 'Dépôt absent'],
      ["proof.removeAttribute('aria-invalid');", '', 'Fichier toujours invalide', true],
      ['Justificatif transmis.', 'Justificatif non transmis.', 'Confirmation visible absente'],
    ],
  },
};

async function run(browser, origin, fragment, check, recovery) {
  const page = await browser.newPage({ serviceWorkers: 'block' });
  try {
    page.setDefaultTimeout(2500);
    const errors = [];
    page.on('pageerror', err => errors.push(err.message));
    await page.addInitScript(installService);
    await page.route('**/*', route => {
      const url = route.request().url();
      if (url.startsWith(origin + '/dsfr/')) return route.continue();
      if (url !== origin + '/') return route.abort();
      return route.fulfill({ contentType: 'text/html; charset=utf-8', body:
        '<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>Essai</title>' +
        dsfrHeadTags(origin) + '</head><body><main><h1>Essai</h1>' + fragment +
        '</main>' + dsfrScriptTags(origin) + '</body></html>' });
    });
    await page.goto(origin);
    await page.waitForFunction(() => window.dsfr?.internals && [...document.styleSheets]
      .some(sheet => sheet.href?.endsWith('/dsfr.min.css')));
    try {
      await check(page, recovery);
    } catch (error) {
      if (errors.length) error.message += ' — JavaScript : ' + errors.join(', ');
      throw error;
    }
    assert.deepEqual(errors, [], 'Exception JavaScript : ' + errors.join(', '));
  } finally {
    await page.close();
  }
}

async function main() {
  const [name, candidate] = process.argv.slice(2);
  if (!Object.hasOwn(scenarios, name) || process.argv.length > 4) {
    throw new Error('Usage : node check_behavior_playwright.js rendez-vous|tri|justificatif [fragment.html]');
  }
  const { check, faults, variants = [] } = scenarios[name];
  const fragment = fs.readFileSync(candidate ?? path.join(__dirname, '../evals/behavior', name + '.html'), 'utf8');
  const { loaded, error } = loadPlaywright();
  if (!loaded) return printSkipped(error || 'Playwright absent');
  const dsfr = resolveDsfrPackage();
  if (!dsfr.dir) return printSkipped(dsfr.error);
  const server = await startStaticServer([{ prefix: '/dsfr/', root: path.join(dsfr.dir, 'dist') }]);
  try {
    const browser = await loaded.playwright.chromium.launch();
    try {
      for (const recovery of [false, true]) {
        await run(browser, server.origin, fragment, check, recovery);
        console.log(name, recovery ? 'reprise réussie' : 'parcours direct réussi');
      }
      if (candidate === undefined) {
        for (const [source, replacement, label, paths = [false, true]] of variants) {
          const variant = fragment.replace(source, replacement);
          assert.notEqual(variant, fragment, 'Témoin introuvable : ' + source);
          for (const recovery of paths) await run(browser, server.origin, variant, check, recovery);
          console.log(name, 'variante réussie :', label);
        }
        for (const [source, replacement, reason, recovery = false] of faults) {
          const broken = fragment.replace(source, replacement);
          assert.notEqual(broken, fragment, 'Témoin introuvable : ' + source);
          await assert.rejects(run(browser, server.origin, broken, check, recovery),
            err => err.code === 'ERR_ASSERTION' && err.message.startsWith(reason));
          console.log(name, 'écart détecté :', reason);
        }
      }
    } finally {
      await browser.close();
    }
  } finally {
    await server.close();
  }
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
