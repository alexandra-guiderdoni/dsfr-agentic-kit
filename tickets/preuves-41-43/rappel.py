"""Rejeu avant/après et correction dans le même onglet avec données synthétiques."""

import mimetypes
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

root = Path(__file__).parent.resolve()
dist = (Path(os.environ["DSFR_OFFICIAL_PACKAGE_DIR"]) / "dist").resolve()
if not (dist / "dsfr.min.css").is_file():
    raise SystemExit("Ressources DSFR absentes")
if len(sys.argv) != 2 or sys.argv[1] not in ("avant", "apres"):
    raise SystemExit("Argument attendu : avant ou apres")


def test(b, version, missing):
    ctx = b.new_context(
        offline=True,
        service_workers="block",
        locale="fr-FR",
        viewport={"width": 1200, "height": 920},
    )

    def route(r):
        q = urlsplit(r.request.url)
        if q.netloc != "exemple.invalid" or r.request.method != "GET":
            return r.abort()
        if q.path == "/page.html":
            return r.fulfill(
                path=root / (version + ".html.txt"),
                content_type="text/html; charset=utf-8",
            )
        if q.path.startswith("/dsfr/dist/"):
            f = (dist / q.path[11:]).resolve()
            if dist in f.parents and f.is_file():
                return r.fulfill(
                    path=f,
                    content_type=mimetypes.guess_type(f.name)[0]
                    or "application/octet-stream",
                )
        r.abort()

    ctx.route("**/*", route)
    p = ctx.new_page()
    p.set_default_timeout(3000)
    p.goto("https://exemple.invalid/page.html")
    p.wait_for_timeout(300)
    if not p.evaluate(
        'Array.from(document.styleSheets).some(s=>s.href?.includes("dsfr.min.css"))'
    ):
        raise RuntimeError("CSS DSFR indisponible")
    keys = p.keyboard
    field = p.locator("#" + missing)

    def reach(selector):
        for _ in range(35):
            if p.evaluate("s=>document.activeElement.matches(s)", selector):
                return
            keys.press("Tab")
        raise AssertionError("Cible inaccessible")

    def send():
        reach("#rappel-form button[type=submit]")
        keys.press("Enter")
        p.wait_for_timeout(350)

    values = {"nom": "Exemple", "telephone": "0000000000"}
    other = "nom" if missing == "telephone" else "telephone"
    reach("#" + other)
    keys.type(values[other])
    reach("#creneau-matin")
    keys.press("Space")
    send()

    def confirmed():
        return p.locator("#confirmation").is_visible()

    def preserved():
        return (
            p.locator("#" + other).input_value() == values[other]
            and p.locator("#creneau-matin").is_checked()
        )

    if missing == "telephone" and os.environ.get("CAPTURES"):
        p.screenshot(path=str(Path(os.environ["CAPTURES"]) / (version + ".png")))
    proof = {
        "rejet": not confirmed(),
        "focus": field.evaluate("e=>e===document.activeElement"),
        "message": field.evaluate(
            """e=>e.getAttribute('aria-invalid')=='true'&&!!document.getElementById(e.getAttribute('aria-describedby'))?.getClientRects().length && !!document.getElementById(e.getAttribute('aria-describedby'))?.innerText.trim()"""
        ),
        "conservation": preserved(),
    }
    reach("#" + missing)
    keys.type(values[missing])
    send()
    proof["correction"] = (
        confirmed()
        and preserved()
        and not p.locator(
            "#rappel-form [aria-invalid=true],#rappel-form .fr-error-text"
        ).count()
    )
    reach("#" + missing)
    keys.press("ControlOrMeta+a")
    keys.press("Backspace")
    send()
    proof["reprise"] = not confirmed() and preserved()
    print(version, missing, "OK" if all(proof.values()) else "ÉCHEC", proof, flush=True)
    ctx.close()
    return all(proof.values())


with sync_playwright() as pw:
    b = pw.chromium.launch()
    checks = [test(b, sys.argv[1], name) for name in ["telephone", "nom"]]
    b.close()
    sys.exit(0 if all(checks) else 1)
