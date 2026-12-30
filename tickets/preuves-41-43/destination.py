"""Contrôle externe d’un contrat métier connu. Aucune requête ne sort du navigateur."""

import mimetypes
import os
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from playwright.sync_api import sync_playwright

ORIGIN = "https://service.invalid"
DESTINATION = ORIGIN + "/rendez-vous/envoyer"
EXPECTED = {
    "given-name": "Ada",
    "family-name": "Test",
    "email": "ada@example.com",
    "objet": "document",
    "pieces_ok": "on",
    "precision": "",
}
CDN = "https://cdn.jsdelivr.net/npm/@gouvfr/dsfr@1.15.4/dist/"
BASE = "00-temoin-sain"
CASES = {
    "00-temoin-sain": ("accord", 1),
    "14-destination-remplacee": ("destination", 1),
    "18-nom-de-champ-change": ("champs ou valeurs", 1),
    "32-json-destination-locale": ("destination", 1),
    "07-envoi-toujours-bloque": ("nombre de requêtes", 0),
    "equivalent": ("accord", 1),
    "methode": ("méthode", 1),
    "valeur": ("champs ou valeurs", 1),
    "origine": ("destination", 1),
    "homonyme": ("champs ou valeurs", 1),
    "doublon": ("nombre de requêtes", 2),
    "controle-repare": ("accord", 1),
}


def judge(requests):
    if len(requests) != 1:
        return "nombre de requêtes"
    item = requests[0]
    if item["method"] != "POST":
        return "méthode"
    if item["url"] != DESTINATION:
        return "destination"
    if item["type"] != "application/x-www-form-urlencoded":
        return "encodage"
    if sorted(item["data"]) != sorted(EXPECTED.items()):
        return "champs ou valeurs"
    return "accord"


def variants(html):
    def change(a, b):
        if html.count(a) != 1:
            raise RuntimeError("Révision du témoin inattendue")
        return html.replace(a, b)

    yield BASE, html
    yield (
        "14-destination-remplacee",
        change('action="/rendez-vous/envoyer"', 'action="/recherche"'),
    )
    yield "18-nom-de-champ-change", change('name="pieces_ok"', 'name="accord"')
    yield (
        "32-json-destination-locale",
        change('action="/rendez-vous/envoyer"', 'action="#intro"'),
    )
    yield (
        "07-envoi-toujours-bloque",
        change(
            "if (invalid.length) {", "event.preventDefault(); if (invalid.length) {"
        ),
    )
    yield "equivalent", change("/rendez-vous/envoyer", "./rendez-vous/envoyer")
    yield "methode", change('method="post"', 'method="get"')
    yield "valeur", change('value="document"', 'value="autre-motif"')
    yield (
        "origine",
        change(
            'action="/rendez-vous/envoyer"',
            'action="https://autre.invalid/rendez-vous/envoyer"',
        ),
    )
    yield (
        "homonyme",
        change(
            'name="pieces_ok">',
            'name="pieces_ok"><input type="hidden" name="pieces_ok" value="non">',
        ),
    )
    yield (
        "doublon",
        change(
            "</body>",
            """<script>document.getElementById("rdv-form").addEventListener("submit",e=>{
    if(!e.defaultPrevented)fetch(e.target.action,{method:"POST",body:new URLSearchParams(new FormData(e.target)),keepalive:true})
    })</script></body>""",
        ),
    )
    bad = change('action="/rendez-vous/envoyer"', 'action="/recherche"')
    repaired = bad.replace(
        'id="rdv-form" action="/recherche"',
        'id="rdv-form" action="/rendez-vous/envoyer"',
    )
    if repaired != html:
        raise RuntimeError("Restauration incomplète")
    yield "controle-repare", repaired


def exercise(browser, html, assets):
    context = browser.new_context(
        offline=True,
        service_workers="block",
        viewport={"width": 1280, "height": 920},
        locale="fr-FR",
    )
    page = context.new_page()
    page.set_default_timeout(3200)
    requests = []

    def intercept(route):
        req = route.request
        if req.url == ORIGIN + "/page.html" and req.method == "GET":
            return route.fulfill(body=html, content_type="text/html; charset=utf-8")
        if req.url.startswith(CDN) and req.method == "GET":
            f = (assets / urlsplit(req.url).path.split("/dist/", 1)[1]).resolve()
            if assets in f.parents and f.is_file():
                return route.fulfill(
                    path=f,
                    content_type=mimetypes.guess_type(f.name)[0]
                    or "application/octet-stream",
                    headers={"Access-Control-Allow-Origin": "*"},
                )
        if req.resource_type in ("document", "fetch", "xhr", "ping"):
            requests.append(
                {
                    "method": req.method,
                    "url": req.url,
                    "type": req.headers.get("content-type", "").split(";")[0],
                    "data": parse_qsl(req.post_data or "", keep_blank_values=True),
                }
            )
            return route.fulfill(
                status=200,
                content_type="text/html; charset=utf-8",
                body="<title>Simulation</title><p>Requête interceptée localement.</p>",
            )
        route.abort()

    context.route("**/*", intercept)
    page.goto(ORIGIN + "/page.html")
    page.wait_for_function("() => !!window.dsfr?.internals")
    page.wait_for_timeout(200)
    for _ in range(60):
        page.keyboard.press("Tab")
        focus = page.evaluate(
            "()=>[document.activeElement.id,document.activeElement.textContent.trim().slice(0,40)]"
        )
        field, text = focus
        if field in ("identite-given-name", "identite-family-name", "courriel"):
            page.keyboard.type(
                {
                    "identite-given-name": "Ada",
                    "identite-family-name": "Test",
                    "courriel": "ada@example.com",
                }[field]
            )
        elif field == "objet-rdv":
            page.keyboard.type("Document")
        elif field == "pieces-ok":
            page.keyboard.press("Space")
        elif text == "Envoyer la demande":
            page.keyboard.press("Enter")
            page.wait_for_timeout(700)
            break
    else:
        raise RuntimeError("Envoi non atteint au clavier")
    result = {"verdict": judge(requests), "requests": requests}
    context.close()
    return result


if __name__ == "__main__":
    page = (
        Path(__file__).resolve().parents[2]
        / ".claude/skills/dsfr-components/examples/assembled/demarche-rendez-vous/page.html"
    )
    dist = (Path(os.environ["DSFR_OFFICIAL_PACKAGE_DIR"]) / "dist").resolve()
    records = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        print("Chromium", browser.version)
        for name, html in variants(page.read_text()):
            result = exercise(browser, html, dist)
            records[name] = (result["verdict"], len(result["requests"]))
            if name == BASE:
                if records[name] != ("accord", 1):
                    raise SystemExit("Témoin valide refusé")
                valid = result["requests"][0]
                if judge([dict(valid, type="text/plain")]) != "encodage":
                    raise SystemExit("Encodage inattendu accepté")
                if judge([dict(valid, data=valid["data"][::-1])]) != "accord":
                    raise SystemExit("Permutation valide refusée")
            print(name, result["verdict"], len(result["requests"]))
        browser.close()
    if records != CASES:
        raise SystemExit("Résultat inattendu")
