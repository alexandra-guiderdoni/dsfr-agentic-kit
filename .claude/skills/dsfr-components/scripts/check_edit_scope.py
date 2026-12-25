#!/usr/bin/env python3
"""Contrôle qu'une retouche de page.json reste dans le périmètre demandé.

Compare le document avant et après la retouche, liste chaque valeur modifiée,
ajoutée ou supprimée sous forme de pointeur JSON (RFC 6901), et échoue si un
changement sort des chemins autorisés par --allow. Un chemin autorisé couvre
aussi tout ce qu'il contient ; le document entier ("") ne peut pas l'être.

Les nombres sont comparés tels qu'ils sont écrits : 1, 1.0 et 1e0 sont trois
valeurs différentes, comme 0.0 et -0.0.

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
import re
import sys
from pathlib import Path
from typing import Any

MISSING = object()
PREVIEW_LIMIT = 120
ARRAY_INDEX = re.compile(r"0|[1-9][0-9]*", re.ASCII)


class UsageError(Exception):
    """Entrée inexploitable : le contrôle ne peut pas conclure."""


class JsonNumber(str):
    """Nombre JSON conservé sous sa forme écrite, sans conversion flottante."""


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
            text,
            object_pairs_hook=reject_duplicates,
            parse_constant=reject_constant,
            parse_int=JsonNumber,
            parse_float=JsonNumber,
        )
    except RecursionError as exc:
        raise UsageError(f"JSON trop profondément imbriqué dans {path}") from exc
    except ValueError as exc:
        raise UsageError(f"JSON invalide dans {path} : {exc}") from exc


def escape(token: str) -> str:
    return token.replace("~", "~0").replace("/", "~1")


def parse_pointer(pointer: str) -> tuple[str, ...]:
    if pointer == "":
        raise UsageError(
            'autoriser le document entier (--allow "") désactiverait le contrôle'
        )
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


def list_index(token: str, size: int) -> int | None:
    # Indice RFC 6901 : chiffres ASCII sans zéro de tête, comparé sans int()
    # géant ; « - » désigne une position qui n'existe pas encore.
    if not ARRAY_INDEX.fullmatch(token) or len(token) > len(str(size)):
        return None
    index = int(token)
    return index if index < size else None


def resolve(document: Any, tokens: tuple[str, ...]) -> bool:
    node = document
    for token in tokens:
        if isinstance(node, dict) and token in node:
            node = node[token]
        elif (
            isinstance(node, list)
            and (index := list_index(token, len(node))) is not None
        ):
            node = node[index]
        else:
            return False
    return True


def same_scalar(left: Any, right: Any) -> bool:
    # Un changement de type JSON compte : "1" (chaîne) n'est pas 1 (nombre).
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


def render(value: Any) -> str:
    if isinstance(value, JsonNumber):
        return str(value)
    if isinstance(value, dict):
        return (
            "{"
            + ", ".join(
                f"{json.dumps(key, ensure_ascii=False)}: {render(item)}"
                for key, item in value.items()
            )
            + "}"
        )
    if isinstance(value, list):
        return "[" + ", ".join(render(item) for item in value) + "]"
    return json.dumps(value, ensure_ascii=False)


def preview(value: Any) -> str:
    if value is MISSING:
        return "(absent)"
    text = render(value)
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
        help=(
            "chemin autorisé à changer, avec son contenu (répétable), par exemple "
            "/sections/5/submit_label ; le document entier est refusé"
        ),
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
        changes = diff(before, after)
        inside = [change for change in changes if is_within(change[0], allowed)]
        outside = [change for change in changes if not is_within(change[0], allowed)]
        lines = [f"  dans le périmètre : {describe(change)}" for change in inside]
        lines += [f"  hors périmètre : {describe(change)}" for change in outside]
    except RecursionError:
        print(
            "[ERREUR] document trop profondément imbriqué pour être comparé",
            file=sys.stderr,
        )
        return 2
    except UsageError as exc:
        print(f"[ERREUR] {exc}", file=sys.stderr)
        return 2

    if not changes:
        print("[OK] aucune modification entre les deux pages")
        return 0
    print("\n".join(lines))
    if outside:
        print(f"[FAIL] {len(outside)} changement(s) hors périmètre sur {len(changes)}")
        return 1
    print(f"[OK] retouche dans le périmètre : {len(changes)} changement(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
