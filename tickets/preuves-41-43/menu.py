"""Contrôler le nom, le clavier et la préservation du menu DSFR hors ligne."""

import os
from pathlib import Path

from playwright.sync_api import sync_playwright

dist = Path(os.environ["DSFR_OFFICIAL_PACKAGE_DIR"]) / "dist"
css = (dist / "dsfr.min.css").read_text()
js = (dist / "dsfr.module.min.js").read_text()
original = Path(__file__).with_name("menu.html.txt").read_text()
label = ' aria-labelledby="header-menu-button"'


def exercise(context, html, name):
    page = context.new_page()
    page.set_default_timeout(4000)
    page.set_content(
        f'<!doctype html><html lang="fr" data-fr-scheme="light"><head><meta charset="utf-8"><title>Menu</title><style>{css}</style></head><body>{html}</body></html>'
    )
    menu = page.locator("#header-menu")
    before = menu.get_attribute("aria-labelledby")
    page.add_script_tag(content=js, type="module")
    page.wait_for_function("()=>!!window.dsfr?.internals")
    page.wait_for_timeout(600)
    for _ in range(12):
        page.keyboard.press("Tab")
        if page.evaluate("document.activeElement.id") == "header-menu-button":
            break
    else:
        raise RuntimeError("Bouton inaccessible")
    page.keyboard.press("Enter")
    page.wait_for_timeout(650)
    dialog = page.get_by_role("dialog", name="Menu", exact=True)
    dialog.wait_for(state="visible")
    if dialog.get_attribute("id") != "header-menu" or not dialog.evaluate(
        "e=>e.contains(document.activeElement)"
    ):
        raise RuntimeError("Dialogue ou focus inattendu")
    after = menu.get_attribute("aria-labelledby")
    if after != "header-menu-button":
        raise RuntimeError("Nom du menu non rattaché au bouton")
    snapshot = page.screenshot()
    if os.environ.get("CAPTURES"):
        (Path(os.environ["CAPTURES"]) / f"menu-{name}.png").write_bytes(snapshot)
    page.keyboard.press("Escape")
    dialog.wait_for(state="hidden")
    page.wait_for_timeout(500)
    if page.evaluate("document.activeElement.id") != "header-menu-button":
        raise RuntimeError("Focus non restitué")
    print(name, before, after, "dialogue Menu, focus restitué")
    page.close()
    return snapshot


if __name__ == "__main__":
    if original.count(label) != 1:
        raise SystemExit("Témoin inattendu")
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(
            viewport={"width": 390, "height": 810},
            offline=True,
            service_workers="block",
        )
        baseline = exercise(context, original, "origine")
        changed = exercise(context, original.replace(label, ""), "norme")
        restored = exercise(context, original, "dsfr")
        if not baseline == changed == restored:
            raise SystemExit("Rendus différents, comparer les captures")
        browser.close()
