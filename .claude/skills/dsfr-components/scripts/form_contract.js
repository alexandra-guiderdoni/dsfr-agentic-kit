// Le contrat vient de la demande, jamais du HTML que l’on cherche à vérifier.
const fs = require('node:fs');
const path = require('node:path');
const { contentType, patchDsfrCdnToLocal, resolveUnder } = require('./playwright_dsfr_helpers');

class ContractError extends Error {}

function ensure(ok, message) {
  if (!ok) throw new ContractError(message);
}

function readContract(file) {
  const spec = JSON.parse(fs.readFileSync(file, 'utf8'));
  const object = value => value && typeof value === 'object' && !Array.isArray(value);
  const text = value => typeof value === 'string' && value.trim();
  const validId = id => /^[a-zA-Z][a-zA-Z0-9_-]*$/.test(id);
  ensure(object(spec) && Object.keys(spec).every(key =>
    ['baseURL', 'fill', 'required', 'post', 'confirmation'].includes(key)), 'Contrat inconnu');
  const base = new URL(spec.baseURL);
  ensure(['http:', 'https:'].includes(base.protocol) && !base.username && !base.password && !base.hash,
    'URL de page HTTP ou HTTPS attendue');
  ensure(object(spec.fill) && Object.keys(spec.fill).length &&
    Object.entries(spec.fill).every(([id, value]) => validId(id) && (value === true || text(value))),
    'Saisies manquantes ou incorrectes');
  ensure(Array.isArray(spec.required) && spec.required.every(id => typeof id === 'string' && Object.hasOwn(spec.fill, id))
    && new Set(spec.required).size === spec.required.length, 'Liste de champs obligatoires incorrecte');
  ensure(Object.hasOwn(spec, 'post') !== Object.hasOwn(spec, 'confirmation'), 'Un seul résultat attendu');
  if (Object.hasOwn(spec, 'post')) {
    const post = spec.post;
    ensure(object(post) && Object.keys(post).length === 2 && text(post.url) && object(post.fields)
      && Object.keys(post.fields).length && Object.values(post.fields).every(value => typeof value === 'string'),
      'Destination ou données du POST incorrectes');
    const target = new URL(post.url, base);
    ensure(['http:', 'https:'].includes(target.protocol) && !target.username && !target.password && !target.hash,
      'Destination HTTP ou HTTPS attendue');
    post.url = target.href;
  } else {
    ensure(text(spec.confirmation), 'Texte de confirmation attendu');
  }
  spec.baseURL = base.href;
  return spec;
}

function checkPost(requests, post) {
  ensure(requests.length === 1, 'nombre de requêtes incorrect (' + requests.length + ')');
  const [request] = requests;
  ensure(request !== null, 'connexion WebSocket inattendue');
  ensure(request.method() === 'POST', 'méthode incorrecte');
  ensure(request.url() === post.url, 'destination incorrecte');
  const mime = request.headers()['content-type'] || '';
  ensure(mime.split(';')[0].trim().toLowerCase() === 'application/x-www-form-urlencoded', 'encodage incorrect');
  const data = new URLSearchParams(request.postData() || '');
  const fields = Object.entries(post.fields);
  ensure(data.size === fields.length && fields.every(([key, value]) =>
    data.getAll(key).length === 1 && data.get(key) === value), 'données incorrectes');
}

// Aucun accès au réseau. Seules la page initiale et les ressources DSFR
// locales sont servies. Même un nouvel onglet reste dans ce contexte.
async function openForm(context, html, base, dist, requests) {
  const page = await context.newPage();
  const origin = new URL(base).origin;
  let first = true;
  await context.routeWebSocket('**/*', socket => {
    requests.push(null);
    return socket.close();
  });
  await context.route('**/*', route => {
    const request = route.request();
    const url = new URL(request.url());
    if (first && url.href === base && request.isNavigationRequest()) {
      first = false;
      return route.fulfill({ contentType: 'text/html; charset=utf-8', body: patchDsfrCdnToLocal(html, origin) });
    }
    if (['document', 'fetch', 'xhr', 'ping'].includes(request.resourceType())) {
      requests.push(request);
      return route.fulfill({ status: 204 });
    }
    if (request.method() === 'GET' && url.origin === origin && url.pathname.startsWith('/dsfr/')) {
      const file = resolveUnder(dist, url.pathname.replace(/^\/dsfr\/(dist\/)?/, ''));
      if (file && fs.statSync(file).isFile()) return route.fulfill({ path: file, contentType: contentType(file) });
    }
    requests.push(request);
    return route.abort();
  });
  page.setDefaultTimeout(3000);
  await page.goto(base);
  return page;
}

async function reach(page, control) {
  ensure(await control.count() === 1, 'commande absente ou ambiguë');
  for (let i = 0; i < 60; i++) {
    const key = await control.evaluate(el => {
      const active = document.activeElement;
      if (active === el) return null;
      if (el.type === 'radio' && el.name && active.type === 'radio' &&
          active.form === el.form && active.name === el.name) return 'ArrowDown';
      return 'Tab';
    });
    if (!key) return;
    await page.keyboard.press(key);
  }
  throw new ContractError('commande inaccessible au clavier');
}

async function enter(page, field, value) {
  await reach(page, field);
  const type = await field.evaluate(el => el.type);
  if (type === 'radio' || type === 'checkbox') {
    ensure(value === true, 'choix attendu');
    if (!await field.isChecked()) await page.keyboard.press('Space');
  } else {
    ensure(typeof value === 'string', 'texte attendu');
    if (type === 'select-one') {
      // Sur macOS, les flèches ouvrent la liste sans changer le choix.
      await page.keyboard.type(value);
      ensure(await field.evaluate((el, text) => el.selectedOptions[0]?.text.trim() === text, value),
        'option inaccessible par saisie du libellé');
      return;
    }
    ensure(['text', 'tel', 'email', 'textarea', 'url', 'search', 'number'].includes(type),
      'type de champ non pris en charge');
    await page.keyboard.press('ControlOrMeta+a');
    await page.keyboard.type(value);
  }
}

// Vérifier aussi ce qui a réellement été saisi. Un champ prérempli ou un
// bouton radio déjà coché ne peut pas faire office de témoin d’omission.
async function verifyValues(form, spec, missing) {
  for (const [id, value] of Object.entries(spec.fill)) {
    const actual = await form.locator('#' + id).evaluate(el => {
      if (el.type === 'radio' && el.name && !el.checked) {
        const selected = [...el.form.elements].some(peer =>
          peer.type === 'radio' && peer.name === el.name && peer.checked);
        return selected ? 'autre choix' : false;
      }
      if (el.type === 'checkbox' || el.type === 'radio') return el.checked;
      if (el.type === 'select-one') return el.value ? el.selectedOptions[0].text.trim() : '';
      return el.value;
    });
    ensure(id === missing ? actual === '' || actual === false : actual === value, 'saisie inattendue pour ' + id);
  }
}

async function feedback(field) {
  return field.evaluate(el => {
    const scope = el.closest('fieldset, .fr-input-group, .fr-select-group, .fr-checkbox-group') || el.parentElement;
    const messages = [...scope.querySelectorAll('.fr-message--error, .fr-error-text, [role=alert]')]
      .filter(node => node.getClientRects().length && getComputedStyle(node).visibility === 'visible')
      .map(node => node.innerText.trim()).filter(Boolean);
    const focus = document.activeElement;
    const sameGroup = el.type === 'radio' && el.name && focus.type === 'radio'
      && focus.form === el.form && el.name === focus.name;
    return {
      invalid: el.getAttribute('aria-invalid') === 'true',
      native: el.matches(':invalid') && (focus === el || sameGroup),
      messages,
    };
  });
}

async function exercise(browser, html, dist, spec, missing) {
  const context = await browser.newContext({ offline: true, serviceWorkers: 'block', locale: 'fr-FR' });
  try {
    const requests = [];
    const page = await openForm(context, html, spec.baseURL, dist, requests);
    const form = page.locator('main form').first();
    const field = id => form.locator('#' + id);
    const submit = form.locator('button[type=submit], button:not([type]), input[type=submit]').first();
    const confirmed = async () => Boolean(spec.confirmation &&
      await page.getByText(spec.confirmation, { exact: true }).filter({ visible: true }).count());
    async function send(omitted) {
      await reach(page, submit);
      await verifyValues(form, spec, omitted);
      ensure(!requests.length && !await confirmed(), 'envoi ou confirmation avant validation');
      const before = omitted && await feedback(field(omitted));
      await page.keyboard.press('Enter');
      await page.waitForTimeout(700);
      return before;
    }
    for (const [id, value] of Object.entries(spec.fill)) {
      if (id !== missing) await enter(page, field(id), value);
    }
    if (missing) {
      const before = await send(missing);
      ensure(!requests.length, 'envoi incomplet');
      ensure(!await confirmed(), 'confirmation indue');
      await verifyValues(form, spec, missing);
      const after = await feedback(field(missing));
      ensure(after.native || (after.invalid && !before.invalid) ||
        after.messages.some(text => !before.messages.includes(text)), 'refus du champ non observable');
      await enter(page, field(missing), spec.fill[missing]);
    }
    await send(null);
    if (spec.post) checkPost(requests, spec.post);
    else {
      ensure(!requests.length, 'requête inattendue');
      ensure(await confirmed(), 'confirmation absente');
    }
  } finally {
    await context.close();
  }
}

async function checkContract(browser, html, dsfr, spec) {
  const checks = [];
  for (const missing of [null, ...spec.required]) {
    try {
      await exercise(browser, html, path.join(dsfr, 'dist'), spec, missing);
      checks.push({ missing, status: 'PASS' });
    } catch (error) {
      // Ne publier ni corps de requête, ni URL ni valeur de formulaire.
      checks.push({ missing, status: 'FAIL', reason: error instanceof ContractError ? error.message : 'exécution impossible dans le navigateur' });
    }
  }
  return { status: checks.every(check => check.status === 'PASS') ? 'PASS' : 'FAIL', checks };
}

module.exports = { readContract, checkContract };
