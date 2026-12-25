#!/usr/bin/env python3
"""Capturer le DOM rendu de chaque page à des largeurs de fenêtre données.

Utilisé par la phase ``validator`` pour les largeurs que la capture AY11 ne
couvre pas : les scripts du DSFR modifient le DOM selon la largeur.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

try:
    from playwright.async_api import async_playwright
except ImportError as exc:
    raise SystemExit(
        "Playwright est absent de l’environnement Python sélectionné"
    ) from exc

from browser_launch import browser_launch_options
from navigation import goto_checked
from observation_state import require_page_state


async def main(runtime_path: Path) -> int:
    config = json.loads(runtime_path.read_text(encoding="utf-8"))
    root = Path(config["_campaign_root"]).resolve()
    timeout = int(config.get("browser", {}).get("timeout_seconds", 30)) * 1000
    wait = int(config.get("browser", {}).get("wait_ms", 900))
    failures = []
    async with async_playwright() as p:
        browser = await p.chromium.launch(**browser_launch_options(config))
        for job in config["_dom_jobs"]:
            info, width = job["page"], int(job["width"])
            context = await browser.new_context(
                viewport={"width": width, "height": 720}, locale="fr-FR"
            )
            try:
                page = await context.new_page()
                await goto_checked(page, info["url"], timeout)
                await page.wait_for_timeout(wait)
                await require_page_state(page, info, root, "validator", f"w{width}")
                target = root / job["output"]
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(await page.content(), encoding="utf-8")
                print(f"{info['id']} {width} OK")
            except Exception as exc:  # noqa: BLE001 - Playwright varie selon le moteur ; échec reçu par largeur
                failures.append({"page": info["id"], "width": width, "error": str(exc)})
                print(f"{info['id']} {width} ECHEC: {exc}", file=sys.stderr)
            finally:
                await context.close()
        await browser.close()
    return 1 if failures else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: rendered_dom.py VALIDATOR-RUNTIME.JSON")
    raise SystemExit(asyncio.run(main(Path(sys.argv[1]).resolve())))
