#!/usr/bin/env bash
set -euo pipefail

# Périmètre des retouches de page.json (issue #39) : lance les régressions
# `test_check_edit_scope.py` avec `python3 -B`, sans écrire de `__pycache__`
# dans le paquet, et échoue si un test échoue.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKSPACE="${1:-$(cd "$SCRIPT_DIR/../.." && pwd)}"
tests="$WORKSPACE/scripts/tests/test_check_edit_scope.py"
[[ -f "$tests" ]] || { printf '[FAIL] tests du périmètre des retouches absents : %s\n' "$tests" >&2; exit 1; }

if AGENTIC_DESIGN_WORKSPACE="$WORKSPACE" PYTHONDONTWRITEBYTECODE=1 python3 -B "$tests" 2>&1 | tail -4; then
  printf '[OK] périmètre des retouches de page.json : changement ciblé accepté, dérive nommée, erreurs en code 2\n'
else
  printf '[FAIL] périmètre des retouches de page.json\n' >&2
  exit 1
fi
