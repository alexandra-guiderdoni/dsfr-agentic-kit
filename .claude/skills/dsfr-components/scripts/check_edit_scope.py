#!/usr/bin/env python3
"""Contrôle qu'une retouche de page.json reste dans le périmètre demandé.

Compare le document avant et après la retouche, liste chaque valeur modifiée,
ajoutée ou supprimée sous forme de pointeur JSON (RFC 6901), et échoue si un
changement sort des chemins autorisés par --allow. Un chemin autorisé couvre
aussi tout ce qu'il contient.

Ce contrôle est en lecture seule et complète generate_assembled_page.py
--check sans le remplacer : il ne dit rien de la validité de la page, de sa
conformité DSFR ou RGAA, ni de la qualité de la retouche demandée.

Les listes sont comparées position par position : insérer, retirer ou déplacer
un élément décale les suivants. Pour ces retouches, autoriser la liste parente.

Codes de sortie : 0 dans le périmètre, 1 hors périmètre, 2 erreur d'usage.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

MISSING = object()
PREVIEW_LIMIT = 120


class UsageError(Exception):
    """Entrée inexploitable : le contrôle ne peut pas conclure."""


def reject_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"clé en double : {key!r}")
        result[key] = value
    return result


def reject_constant(name: str) -> Any:
    raise ValueError(f"constante non JSON : {name}")


def load(path: Path) -> Any:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise UsageError(
            f"lecture impossible de {path} : {exc.strerror or exc}"
        ) from exc
    except UnicodeDecodeError as exc:
        raise UsageError(f"{path} n'est pas en UTF-8 : {exc}") from exc
    try:
        return json.loads(
            text, object_pairs_hook=reject_duplicates, parse_constant=reject_constant
        )
    except ValueError as exc:
        raise UsageError(f"JSON invalide dans {path} : {exc}") from exc


def escape(token: str) -> str:
    return token.replace("~", "~0").replace("/", "~1")


def parse_pointer(pointer: str) -> tuple[str, ...]:
    if pointer == "":
        return ()
    if not pointer.startswith("/"):
        raise UsageError(
            f"pointeur JSON invalide (doit commencer par « / ») : {pointer!r}"
        )
    tokens = []
    for raw in pointer[1:].split("/"):
        rest = raw.replace("~0", "").replace("~1", "")
        if "~" in rest:
            raise UsageError(
                f"échappement invalide dans le pointeur JSON {pointer!r} (seuls ~0 et ~1 existent)"
            )
        tokens.append(raw.replace("~1", "/").replace("~0", "~"))
    return tuple(tokens)


def format_pointer(tokens: tuple[str, ...]) -> str:
    return "".join("/" + escape(token) for token in tokens)


def resolve(document: Any, tokens: tuple[str, ...]) -> bool:
    node = document
    for token in tokens:
        if isinstance(node, dict) and token in node:
            node = node[token]
        elif (
            isinstance(node, list)
            and token.isdigit()
            and (token == "0" or not token.startswith("0"))
            and int(token) < len(node)
        ):
            node = node[int(token)]
        else:
            return False
    return True


def same_scalar(left: Any, right: Any) -> bool:
    # True == 1 et 1 == 1.0 en Python : un changement de type JSON compte.
    return type(left) is type(right) and left == right


def diff(
    before: Any, after: Any, path: tuple[str, ...] = ()
) -> list[tuple[tuple[str, ...], Any, Any]]:
    if isinstance(before, dict) and isinstance(after, dict):
        changes = []
        for key in before:
            changes += diff(before[key], after.get(key, MISSING), (*path, key))
        for key in after:
            if key not in before:
                changes.append(((*path, key), MISSING, after[key]))
        return changes
    if isinstance(before, list) and isinstance(after, list):
        changes = []
        for index in range(max(len(before), len(after))):
            left = before[index] if index < len(before) else MISSING
            right = after[index] if index < len(after) else MISSING
            if left is MISSING or right is MISSING:
                changes.append(((*path, str(index)), left, right))
            else:
                changes += diff(left, right, (*path, str(index)))
        return changes
    if (
        after is MISSING
        or isinstance(before, (dict, list))
        or isinstance(after, (dict, list))
    ):
        return [(path, before, after)]
    return [] if same_scalar(before, after) else [(path, before, after)]


def is_within(path: tuple[str, ...], allowed: list[tuple[str, ...]]) -> bool:
    return any(path[: len(prefix)] == prefix for prefix in allowed)


def preview(value: Any) -> str:
    if value is MISSING:
        return "(absent)"
    text = json.dumps(value, ensure_ascii=False)
    return text if len(text) <= PREVIEW_LIMIT else text[: PREVIEW_LIMIT - 1] + "…"


def describe(change: tuple[tuple[str, ...], Any, Any]) -> str:
    path, left, right = change
    pointer = format_pointer(path) or "(document entier)"
    return f"{pointer} : {preview(left)} -> {preview(right)}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Vérifie qu'une retouche de page.json ne modifie que les chemins autorisés "
            "(pointeurs JSON RFC 6901). Lecture seule ; ne remplace pas "
            "generate_assembled_page.py --check."
        )
    )
    parser.add_argument(
        "--before", required=True, type=Path, help="page.json avant la retouche"
    )
    parser.add_argument(
        "--after", required=True, type=Path, help="page.json après la retouche"
    )
    parser.add_argument(
        "--allow",
        action="append",
        default=[],
        metavar="POINTEUR",
        help="chemin autorisé à changer, avec son contenu (répétable), par exemple /sections/5/submit_label",
    )
    args = parser.parse_args(argv)

    try:
        before = load(args.before)
        after = load(args.after)
        allowed = []
        for pointer in args.allow:
            tokens = parse_pointer(pointer)
            if not resolve(before, tokens) and not resolve(after, tokens):
                raise UsageError(
                    f"chemin autorisé introuvable avant comme après la retouche : {pointer}"
                )
            allowed.append(tokens)
    except UsageError as exc:
        print(f"[ERREUR] {exc}", file=sys.stderr)
        return 2

    changes = diff(before, after)
    if not changes:
        print("[OK] aucune modification entre les deux pages")
        return 0

    inside = [change for change in changes if is_within(change[0], allowed)]
    outside = [change for change in changes if not is_within(change[0], allowed)]
    for change in inside:
        print(f"  dans le périmètre : {describe(change)}")
    for change in outside:
        print(f"  hors périmètre : {describe(change)}")
    if outside:
        print(f"[FAIL] {len(outside)} changement(s) hors périmètre sur {len(changes)}")
        return 1
    print(f"[OK] retouche dans le périmètre : {len(changes)} changement(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
