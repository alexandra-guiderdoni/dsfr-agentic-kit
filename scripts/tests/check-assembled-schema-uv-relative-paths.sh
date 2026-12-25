#!/usr/bin/env bash
set -euo pipefail

# Issue #35 : sans jsonschema, check_assembled_page_schema.py se relance via
# `uv run` avec cwd=WORKSPACE. Un chemin relatif donné par l'appelant doit
# rester valide après cette relance.
#
# Le faux `uv` reproduit la relance sans réseau : il garde le répertoire
# courant fixé par le script et exécute un Python qui dispose de jsonschema.
# Le premier appel se fait avec `python3 -S`, donc sans site-packages ni
# jsonschema, ce qui force le chemin de relance.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKSPACE="$(cd "$SCRIPT_DIR/../.." && pwd)"
SKILL_DIR="$WORKSPACE/.claude/skills/dsfr-components"
CHECK="$SKILL_DIR/scripts/check_assembled_page_schema.py"

real_python="$(command -v python3)"
if ! "$real_python" -c 'import jsonschema' >/dev/null 2>&1; then
  printf '[SKIP] jsonschema absent de python3 : la relance simulée ne peut pas aboutir\n'
  exit 0
fi
if "$real_python" -S -c 'import jsonschema' >/dev/null 2>&1; then
  printf '[SKIP] jsonschema importable sans site-packages : relance non déclenchable\n'
  exit 0
fi

tmp="$(mktemp -d "${TMPDIR:-/tmp}/schema-uv.XXXXXX")"
trap 'rm -rf "$tmp"' EXIT INT TERM
mkdir -p "$tmp/bin"
# Faux uv : `uv run --quiet --with <spec> python <script> <args...>`.
cat > "$tmp/bin/uv" <<EOF
#!/usr/bin/env bash
printf '%s\n' "\$PWD" > "$tmp/uv-cwd"
printf '%s\n' "\$@" > "$tmp/uv-args"
shift 4
[[ "\$1" == python ]] || { echo "faux uv : commande inattendue" >&2; exit 97; }
shift
exec "$real_python" "\$@"
EOF
chmod +x "$tmp/bin/uv"

echecs=0
set +e
sortie="$(cd "$SKILL_DIR" && PATH="$tmp/bin:$PATH" UV_CACHE_DIR="$tmp/cache" \
  "$real_python" -S "$CHECK" --examples-dir examples/assembled --schema-only 2>&1)"
rc=$?
set -e

if [[ ! -f "$tmp/uv-args" ]]; then
  printf '%s\n' "$sortie" >&2
  printf '[FAIL] relance via uv non déclenchée\n' >&2
  exit 1
fi
if [[ "$rc" -eq 0 ]] && grep -q '^PASS assembled page schema: examples=' <<<"$sortie" \
  && ! grep -q 'examples dir missing' <<<"$sortie"; then
  printf '[OK] chemin relatif depuis le skill conservé après la relance via uv\n'
else
  printf '%s\n' "$sortie" | tail -4 >&2
  printf '[FAIL] chemin relatif perdu après la relance via uv (exit %s, cwd de la relance : %s)\n' "$rc" "$(cat "$tmp/uv-cwd")" >&2
  echecs=$((echecs + 1))
fi
if grep -qx -- '--schema-only' "$tmp/uv-args"; then
  printf '[OK] option --schema-only transmise à la relance\n'
else
  printf '[FAIL] option --schema-only perdue à la relance\n' >&2
  echecs=$((echecs + 1))
fi

(( echecs == 0 )) || exit 1
printf '[OK] schéma des pages assemblées : relance via uv sans jsonschema\n'
