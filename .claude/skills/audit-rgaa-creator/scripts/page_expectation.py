"""Détecter une page rendue qui ne correspond pas à l'URL de l'échantillon."""

import hashlib
import re
from html.parser import HTMLParser
from pathlib import Path


class _Identity(HTMLParser):
    """Relève le titre du document, le premier h1 et le DOM sans script ni style."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.h1 = ""
        self._open: str | None = None
        self._seen_h1 = False
        self._skip = 0
        self.skeleton: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self._skip += 1
        if self._skip:
            return
        self.skeleton.append(f"<{tag}>")
        if tag == "title" and not self.title:
            self._open = "title"
        elif tag == "h1" and not self._seen_h1:
            self._open, self._seen_h1 = "h1", True

    def handle_endtag(self, tag):
        if tag in {"script", "style"} and self._skip:
            self._skip -= 1
        if self._open == tag:
            self._open = None

    def handle_data(self, data):
        if self._skip:
            return
        text = re.sub(r"\s+", " ", data).strip()
        if not text:
            return
        self.skeleton.append(text)
        if self._open == "title":
            self.title = f"{self.title} {text}".strip()
        elif self._open == "h1":
            self.h1 = f"{self.h1} {text}".strip()


def observe_rendered_page(capture_dir: Path) -> dict | None:
    """Titre, premier h1 et empreinte de DOM du premier HTML rendu, ou None."""
    files = sorted(capture_dir.rglob("*-rendered.html"))
    if not files:
        return None
    parser = _Identity()
    parser.feed(files[0].read_text(encoding="utf-8", errors="replace"))
    digest = hashlib.sha256("\n".join(parser.skeleton).encode("utf-8")).hexdigest()
    return {"title": parser.title, "h1": parser.h1, "dom_fingerprint": digest}


def expectation_mismatch(expect: str, observed: dict | None) -> str | None:
    """Motif explicite si le repère attendu est absent du titre et du h1."""
    if observed is None:
        return f"Page attendue « {expect} » non vérifiable : aucun HTML rendu capturé."
    needle = expect.casefold()
    if needle in observed["title"].casefold() or needle in observed["h1"].casefold():
        return None
    return (
        f"Page rendue différente de celle attendue : « {expect} » absent du titre "
        f"(« {observed['title']} ») et du premier h1 (« {observed['h1']} »)."
    )


def duplicate_dom_warnings(fingerprints: dict[str, str]) -> list[str]:
    """Un avertissement par groupe de pages dont l'empreinte de DOM est identique."""
    groups: dict[str, list[str]] = {}
    for page_id, digest in fingerprints.items():
        groups.setdefault(digest, []).append(page_id)
    return [
        f"Pages au DOM identique ({', '.join(sorted(ids))}) : l'URL de l'échantillon "
        "n'affiche peut-être pas la page visée."
        for ids in groups.values()
        if len(ids) > 1
    ]
