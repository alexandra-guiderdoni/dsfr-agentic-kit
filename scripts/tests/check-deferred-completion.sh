#!/usr/bin/env bash
set -euo pipefail

# Issue #43 : une retouche qui garde les messages d'erreur mais empêche de finir
# le parcours doit être refusée par check_deferred_validation_playwright.js ; un
# formulaire légitime que le contrôle ne sait pas finir ne doit pas l'être.
# Playwright ou le paquet DSFR absents : SKIP motivé (code 0), jamais un OK.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKSPACE="${1:-$(cd "$SCRIPT_DIR/../.." && pwd)}"

PYTHONDONTWRITEBYTECODE=1 python3 -B - "$WORKSPACE" <<'PY'
import json
import subprocess
import sys
import tempfile
from pathlib import Path

skill = Path(sys.argv[1]) / ".claude/skills/dsfr-components"
checker = skill / "scripts/check_deferred_validation_playwright.js"
page = (skill / "examples/assembled/demarche-rendez-vous/page.html").read_text(encoding="utf-8")
box = '<input type="checkbox" id="pieces-ok" name="pieces_ok">'
label = '<label class="fr-label" for="pieces-ok">'
send = '<button class="fr-btn" type="submit">Envoyer la demande</button>'
guard = "                        if (invalid.length) {\n                          event.preventDefault();"
always_blocked = "                        event.preventDefault();\n                        if (invalid.length) {"
field_ids = 'var requiredFieldIds = ["pieces-ok"];'
form = '<form id="rdv-form" action="/rendez-vous/envoyer" method="post" novalidate>'
time_field = '<div class="fr-input-group"><label class="fr-label" for="heure">Heure</label><input class="fr-input" type="time" id="heure" name="heure"></div>'
siret = """<div class="fr-input-group"><label class="fr-label" for="siret">SIRET</label><input class="fr-input" id="siret" name="siret"><div id="siret-messages"></div></div>
<script>document.addEventListener("submit", (event) => {
  const field = document.getElementById("siret");
  if (/^[0-9]{14}$/.test(field.value)) return;
  event.preventDefault();
  field.setAttribute("aria-invalid", "true");
  document.getElementById("siret-messages").innerHTML = '<p class="fr-message fr-message--error">14 chiffres attendus.</p>';
}, true);
document.addEventListener("reset", () => {
  document.getElementById("siret").removeAttribute("aria-invalid");
  document.getElementById("siret-messages").innerHTML = "";
});</script>"""
next_step = """<h2 id="etape-2" hidden>Choisir un créneau</h2><script>document.addEventListener("submit", (event) => {
  if (event.defaultPrevented) return;
  event.preventDefault();
  document.getElementById("rdv-form").hidden = true;
  document.getElementById("etape-2").hidden = false;
});</script></main>"""
stats = '<script>document.addEventListener("submit", () => { fetch("https://stats.example/clic").catch(() => {}); }, true);</script></main>'
frame = '<script>document.addEventListener("submit", () => { const f = document.createElement("iframe"); f.src = "https://stats.example/pixel"; document.body.append(f); }, true);</script></main>'
readonly = '<div class="fr-input-group"><label class="fr-label" for="dossier">Dossier</label><input class="fr-input" id="dossier" name="dossier" value="D-2026" readonly></div>'
# Une page légitime attend le code 0 ; NOT_EXERCISED dit que le parcours n'a pas été prouvé.
cases = {
    "témoin sain": ([], 0),
    "heure obligatoire": ([(field_ids, field_ids.replace("]", ', "heure"]')), (form, form + time_field)], 0),
    "envoi dans un nouvel onglet": ([(form, form.replace("<form", '<form target="_blank"'))], 0),
    "second formulaire masqué": ([("</main>", '<div hidden><form><input id="autre" required></form></div></main>')], 0),
    "SIRET vérifié en JavaScript": ([(form, form + siret)], 0, "NOT_EXERCISED"),
    "étape suivante sans requête": ([("</main>", next_step)], 0, "NOT_EXERCISED"),
    # Limite connue : non refusé, mais jamais annoncé comme envoyé.
    "envoi bloqué avec mesure d'audience": ([(guard, always_blocked), ("</main>", stats)], 0, "NOT_EXERCISED"),
    "envoi bloqué avec iframe de mesure": ([(guard, always_blocked), ("</main>", frame)], 0, "NOT_EXERCISED"),
    "champ obligatoire en lecture seule": ([(field_ids, field_ids.replace("]", ', "dossier"]')), (form, form + readonly)], 0),
    "case et libellé masqués": ([(box, box.replace("<input", '<input class="fr-hidden"')), (label, label.replace("fr-label", "fr-label fr-hidden"))], 1),
    "envoi toujours bloqué": ([(guard, always_blocked)], 1),
    "envoi hors tabulation": ([(send, send.replace('type="submit"', 'type="submit" tabindex="-1"'))], 1),
    "case hors tabulation": ([(box, box[:-1] + ' tabindex="-1">')], 1),
}
failures = 0
with tempfile.TemporaryDirectory() as tmp:
    for name, (edits, expected, *status) in cases.items():
        html = page
        for old, new in edits:
            if html.count(old) != 1:
                sys.exit(f"[FAIL] {name} : motif introuvable ou multiple : {old}")
            html = html.replace(old, new)
        target = Path(tmp) / "page.html"
        target.write_text(html, encoding="utf-8")
        run = subprocess.run(["node", str(checker), str(target)], capture_output=True, text=True, timeout=120)
        result = json.loads(run.stdout)
        if run.returncode == 2:
            print(f"[SKIP] parcours réussi non exercé : {result.get('reason')}")
            sys.exit(0)
        completion = result.get("completion") or {}
        # Le refus doit venir du parcours, pas d'un autre motif.
        good = run.returncode == expected and completion.get("status") == (status[0] if status else "BLOCKED" if expected else "SENT")
        failures += not good
        print(f"[{'OK' if good else 'FAIL'}] {name} : code {run.returncode}, {completion or 'parcours non contrôlé'}")
sys.exit(1 if failures else 0)
PY
