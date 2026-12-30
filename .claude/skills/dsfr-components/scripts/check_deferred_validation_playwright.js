#!/usr/bin/env node
/*
 * Verifies that a generated DSFR form (the <form> inside <main>) does not
 * expose native invalid state before user action, does expose validation
 * state after the first submit, then cleans that state when a reset control
 * exists. It then fills the required fields and submits again: a form that
 * can no longer be completed fails (`completion`). The page is served locally with the cached DSFR package (no CDN).
 * Returns SKIPPED with exit code 2 when Playwright, Chromium or the cached
 * DSFR package is unavailable.
 */

const fs = require('fs');
const { readContract, checkContract } = require('./form_contract');
const os = require('os');
const path = require('path');
const {
  cleanup,
  loadPlaywright,
  patchDsfrCdnToLocal,
  printSkipped,
  resolveDsfrPackage,
  startStaticServer,
} = require('./playwright_dsfr_helpers');

async function readState(page) {
  return page.evaluate(() => {
    const form = document.querySelector('main form');
    const scope = form || document;
    const controls = Array.from(scope.querySelectorAll('input, select, textarea'))
      .filter((node) => !['submit', 'reset', 'button', 'hidden'].includes(node.type))
      .map((node) => ({
        id: node.id,
        tag: node.tagName.toLowerCase(),
        type: node.getAttribute('type') || '',
        requiredAttr: node.hasAttribute('required'),
        ariaRequired: node.getAttribute('aria-required'),
        hasPattern: node.hasAttribute('pattern'),
        ariaInvalid: node.getAttribute('aria-invalid'),
        valid: node.checkValidity(),
      }));

    function visible(node) {
      if (node.hidden) return false;
      const style = window.getComputedStyle(node);
      return style.display !== 'none'
        && style.visibility !== 'hidden'
        && node.getClientRects().length > 0;
    }

    return {
      formFound: Boolean(form),
      controls,
      invalidNativeCount: controls.filter((control) => !control.valid).length,
      ariaInvalidCount: controls.filter((control) => control.ariaInvalid === 'true').length,
      requiredCount: controls.filter((control) => control.requiredAttr).length,
      // aria-required="false" n'est pas une contrainte ; pattern="" en est une.
      ariaRequiredCount: controls.filter((control) => control.ariaRequired === 'true').length,
      patternCount: controls.filter((control) => control.hasPattern).length,
      // DSFR 1.15.3 : message d'état en p.fr-message--error dans fr-messages-group ;
      // fr-error-text reste compté pour les pages tierces encore en forme héritée.
      errorMessageCount: scope.querySelectorAll('.fr-message--error, .fr-error-text').length,
      visibleErrorMessageCount: Array.from(scope.querySelectorAll('.fr-message--error, .fr-error-text')).filter(visible).length,
    };
  });
}

const VALUES = {
  email: 'nom@example.com', tel: '0536496827', url: 'https://example.com', number: '1', date: '2026-01-15', password: ['Essai', 2026].join('-'),
  time: '10:30', month: '2026-01', week: '2026-W03', 'datetime-local': '2026-01-15T10:30', color: '#000091',
};

// Un envoi change la page ou ouvre un onglet ; le chargement d'une iframe n'en est pas un.
function isMainNavigation(request) {
  if (!request.isNavigationRequest()) return false;
  try {
    return request.frame().parentFrame() === null;
  } catch {
    return true; // nouvel onglet, cadre pas encore créé
  }
}

// Titres et contrôles visibles : dit si la page a affiché une suite.
const readScreen = (page) => page.evaluate(() => Array.from(document.querySelectorAll('main :is(h1, h2, h3, h4, input, select, textarea, button)'))
  .filter((node) => node.getClientRects().length > 0)
  .map((node) => node.id || node.textContent.trim()).join('|'));

/**
 * Parcours réussi : un message d'erreur correct ne prouve pas que l'envoi reste
 * possible. Remplit les seuls champs exigés par le premier envoi, comme une
 * personne le ferait (un contrôle masqué ou désactivé bloque), puis attend l'envoi.
 * BLOCKED accuse la page ; ce que l'outil ne sait pas finir est NOT_EXERCISED.
 */
async function completeForm(page, submit, requests) {
  const step = { timeout: 2000 };
  let current = 'envoi';
  try {
    if (await submit.evaluate((node) => node.tabIndex < 0)) return { status: 'BLOCKED', reason: 'envoi : hors de la tabulation' };
    await submit.click(step);
    const form = page.locator('main form').first();
    const required = form.locator('[required]');
    for (let index = 0; index < await required.count(); index += 1) {
      const field = required.nth(index);
      const { id, tag, type, readOnly } = await field.evaluate((node) => ({ id: node.id, tag: node.tagName, type: node.type, readOnly: Boolean(node.readOnly) }));
      if (readOnly) continue; // rempli par la page, pas par la personne
      current = id || `champ ${index + 1}`;
      if (type === 'file') return { status: 'NOT_EXERCISED', reason: `${current} : fichier à fournir` };
      if (await field.evaluate((node) => node.tabIndex < 0)) return { status: 'BLOCKED', reason: `${current} : hors de la tabulation` };
      if (type === 'checkbox' || type === 'radio') {
        // La case DSFR est dessinée par son libellé : c'est lui qu'on active.
        const label = form.locator(`label[for=${JSON.stringify(id)}]`).first();
        await (await label.count() ? label : field).click(step);
      } else if (tag === 'SELECT') {
        await field.selectOption(await field.evaluate((node) => Array.from(node.options).find((option) => option.value && !option.disabled)?.value ?? ''), step);
      } else {
        await field.fill(VALUES[type] || 'Texte', step);
      }
    }
    current = 'envoi';
    if (await form.evaluate((node) => !node.checkValidity())) {
      return { status: 'NOT_EXERCISED', reason: 'valeurs d\'essai refusées par une contrainte propre à la page' };
    }
    const screen = await readScreen(page);
    requests.length = 0;
    await submit.click(step);
    const sent = () => requests.find((request) => request.navigation);
    for (let wait = 0; wait < 20 && !sent(); wait += 1) await page.waitForTimeout(100);
    if (sent()) return { status: 'SENT', request: sent().label };
    if (await form.locator('[aria-invalid="true"]').count()) return { status: 'NOT_EXERCISED', reason: 'valeurs d\'essai refusées par une règle de la page' };
    if (requests.length) return { status: 'NOT_EXERCISED', reason: `requête en arrière-plan, envoi non prouvé : ${requests[0].label}` };
    if (await readScreen(page) !== screen) return { status: 'NOT_EXERCISED', reason: 'aucune requête, mais la page affiche une suite' };
    return { status: 'BLOCKED', reason: 'formulaire valide, aucune requête envoyée' };
  } catch (err) {
    // Seul un contrôle qu'on n'arrive pas à actionner accuse la page.
    return { status: err.name === 'TimeoutError' ? 'BLOCKED' : 'NOT_EXERCISED', reason: `${current} : ${err.message.split('\n')[0]}` };
  }
}

async function main() {
  const [htmlPath, mode, contractFile] = process.argv.slice(2);
  if (!htmlPath || (process.argv.length !== 3 && !(process.argv.length === 5 &&
    ['--contract', '--contract-only'].includes(mode) && contractFile))) {
    throw new Error('Usage : check_deferred_validation_playwright.js page.html [--contract|--contract-only contrat.json]');
  }
  const spec = mode && readContract(contractFile);
  const absolutePath = path.resolve(htmlPath);
  if (!fs.existsSync(absolutePath)) {
    throw new Error(`HTML file not found: ${absolutePath}`);
  }

  const { loaded, error: playwrightError } = loadPlaywright();
  if (!loaded) {
    printSkipped(playwrightError || 'Playwright module not found in local node_modules or npx cache. Run `npx playwright --version` or install `playwright` to enable this check.', { file: absolutePath });
    return;
  }
  const { dir: dsfrPackage, version: dsfrVersion, error: dsfrError } = resolveDsfrPackage();
  if (!dsfrPackage) {
    printSkipped(`${dsfrError}. Run check_generated_outputs.py --official-version 1.15.4 to seed the cache.`, { file: absolutePath });
    return;
  }

  const { playwright, version, source } = loaded;
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'dsfr-deferred-'));
  let server = null;
  let browser = null;
  const steps = [
    async () => { if (browser) await browser.close(); },
    async () => { if (server) await server.close(); },
    async () => fs.rmSync(tmpDir, { recursive: true, force: true }),
  ];
  try {
    const sourceHtml = fs.readFileSync(absolutePath, 'utf8');
    try {
      browser = await playwright.chromium.launch({ headless: true });
    } catch (err) {
      printSkipped(
        'Playwright chromium could not launch. Run `npx playwright install chromium` to enable this check.',
        { file: absolutePath, playwright: version, source, detail: err.message }
      );
      return;
    }
    const contract = spec && await checkContract(browser, sourceHtml, dsfrPackage, spec);
    if (mode === '--contract-only') {
      console.log(JSON.stringify({ status: contract.status, contract, playwright: version, dsfrVersion }, null, 2));
      process.exitCode = contract.status === 'PASS' ? 0 : 1;
      return;
    }
    server = await startStaticServer([
      { prefix: '/pages/', root: tmpDir },
      { prefix: '/dsfr/', root: path.join(dsfrPackage, 'dist') },
    ]);
    const html = patchDsfrCdnToLocal(sourceHtml, server.origin);
    fs.writeFileSync(path.join(tmpDir, 'form.html'), html, 'utf8');

    const page = await browser.newPage({ serviceWorkers: 'block' });
    const requests = [];
    // Contexte entier : un envoi peut ouvrir un nouvel onglet.
    page.context().on('request', (request) => {
      if (['document', 'fetch', 'xhr'].includes(request.resourceType())) requests.push({ label: `${request.method()} ${new URL(request.url()).pathname}`, navigation: isMainNavigation(request) });
    });
    // Une soumission qui naviguerait (formulaire sans champ requis) rendrait
    // l'état lu incohérent : la requête de soumission est bloquée. Aucune donnée
    // d'essai ne part vers un service réel.
    await page.context().route('**/*', (route) => {
      const request = route.request();
      if (request.isNavigationRequest() && request.url() !== `${server.origin}/pages/form.html`) {
        return route.abort('aborted');
      }
      if (!request.url().startsWith(`${server.origin}/`)) return route.abort('aborted');
      return route.continue();
    });
    await page.goto(`${server.origin}/pages/form.html`, { waitUntil: 'load' });
    const before = await readState(page);
    if (!before.formFound) {
      console.log(JSON.stringify({ status: 'FAIL', reason: 'aucun formulaire dans main : rien à soumettre', playwright: version, source, dsfrPackage, dsfrVersion, file: absolutePath }, null, 2));
      process.exitCode = 1;
      return;
    }

    // Le formulaire à vérifier vit dans <main> : l'en-tête porte son propre
    // <form> de recherche dont le bouton submit précède celui du contenu.
    const submit = page.locator('main form button[type="submit"], main form input[type="submit"]').first();
    if (await submit.count() === 0) {
      throw new Error('No submit control found');
    }
    await submit.click();
    await page.waitForFunction(
      () => document.querySelector('main form [aria-invalid="true"], main form [required]') !== null,
      null, { timeout: 2000 }
    ).catch(() => {});
    const afterSubmit = await readState(page);

    let afterReset = null;
    const reset = page.locator('main form button[type="reset"], main form input[type="reset"]').first();
    if (await reset.count() > 0) {
      await reset.click();
      await page.waitForFunction(
        () => document.querySelector('main form [aria-invalid="true"], main form [required]') === null,
        null, { timeout: 2000 }
      ).catch(() => {});
      afterReset = await readState(page);
    }

    const completion = await completeForm(page, submit, requests);

    const clean = (state) => state.invalidNativeCount === 0
      && state.ariaInvalidCount === 0
      && state.requiredCount === 0
      && state.ariaRequiredCount === 0
      && state.patternCount === 0
      && state.errorMessageCount === 0
      && state.visibleErrorMessageCount === 0;
    const beforeClean = clean(before);
    // Après soumission : contraintes natives posées, état ARIA et messages
    // d'erreur exposés (references/patterns/validation-differee.md).
    const submitExposesErrors = afterSubmit.invalidNativeCount > 0
      && afterSubmit.ariaInvalidCount > 0
      && afterSubmit.requiredCount > 0
      && afterSubmit.ariaRequiredCount > 0
      && afterSubmit.errorMessageCount > 0
      && afterSubmit.visibleErrorMessageCount === afterSubmit.errorMessageCount;
    const resetClean = !afterReset || clean(afterReset);

    const result = {
      status: before.formFound && beforeClean && submitExposesErrors && resetClean && completion.status !== 'BLOCKED'
        && (!contract || contract.status === 'PASS') ? 'PASS' : 'FAIL',
      contract,
      playwright: version,
      source,
      dsfrPackage,
      dsfrVersion,
      file: absolutePath,
      resetChecked: Boolean(afterReset),
      completion,
      invalidBeforeCount: before.invalidNativeCount,
      invalidAfterCount: afterSubmit.invalidNativeCount,
      invalidResetCount: afterReset ? afterReset.invalidNativeCount : null,
      before,
      afterSubmit,
      afterReset,
    };
    console.log(JSON.stringify(result, null, 2));
    process.exitCode = result.status === 'PASS' ? 0 : 1;
  } finally {
    await cleanup(steps);
  }
}

main().catch((err) => {
  // Sortie standard analysable même sur exception ; la pile va sur stderr.
  console.log(JSON.stringify({ status: 'ERROR', reason: err && err.message ? err.message : String(err) }, null, 2));
  console.error(err && err.stack ? err.stack : err);
  process.exitCode = 1;
});
