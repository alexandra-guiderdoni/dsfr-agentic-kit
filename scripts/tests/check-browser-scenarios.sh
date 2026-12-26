#!/usr/bin/env bash
# Régression : sans Playwright, le mode requis échoue et le mode optionnel
# avertit. Un scénario sauté ne doit jamais passer pour un scénario réussi.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
WORKSPACE="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
RUNNER="$WORKSPACE/scripts/check-browser-scenarios.sh"

failures=0
ok() { printf '[OK] %s\n' "$*"; }
fail() { printf '[FAIL] %s\n' "$*" >&2; failures=$((failures + 1)); }

[[ -f "$RUNNER" ]] || { printf '[FAIL] exécutant absent : %s\n' "$RUNNER" >&2; exit 1; }

sandbox="$(mktemp -d)"
trap 'rm -rf "$sandbox"' EXIT
mkdir -p "$sandbox/home"

# Playwright rendu introuvable : HOME vide (pas de cache ~/.npm/_npx),
# aucune variable de résolution, aucun node_modules sur le chemin.
sans_playwright() {
  env -u PLAYWRIGHT_PACKAGE_DIR -u NODE_PATH HOME="$sandbox/home" \
    DSFR_OFFICIAL_CACHE_DIR="$sandbox/cache" "$@"
}

rc=0
sortie="$(sans_playwright bash "$RUNNER" --mode required 2>&1)" || rc=$?
if [[ "$rc" -ne 0 ]] && grep -q '^FAIL ' <<<"$sortie" && ! grep -q '^PASS ' <<<"$sortie"; then
  ok "mode requis sans Playwright : échec (code $rc), aucun PASS"
else
  fail "mode requis sans Playwright : attendu un échec sans PASS, obtenu code $rc"
  printf '%s\n' "$sortie" >&2
fi
attendus="$(grep -c '^FAIL .*SKIPPED' <<<"$sortie" || true)"
if [[ "$attendus" -eq 5 ]]; then
  ok "mode requis : les 5 scénarios requis sont signalés comme sautés interdits"
else
  fail "mode requis : 5 scénarios FAIL SKIPPED attendus, $attendus trouvés"
fi

rc=0
sortie="$(sans_playwright bash "$RUNNER" --mode optional 2>&1)" || rc=$?
if [[ "$rc" -eq 0 ]] && [[ "$(grep -c '^SKIPPED ' <<<"$sortie" || true)" -eq 5 ]]; then
  ok "mode optionnel sans Playwright : code 0, 5 SKIPPED motivés"
else
  fail "mode optionnel sans Playwright : attendu code 0 et 5 SKIPPED, obtenu code $rc"
  printf '%s\n' "$sortie" >&2
fi

rc=0
bash "$RUNNER" --mode inconnu >/dev/null 2>&1 || rc=$?
if [[ "$rc" -eq 2 ]]; then
  ok "mode inconnu refusé (code 2)"
else
  fail "mode inconnu : code 2 attendu, obtenu $rc"
fi

[[ "$failures" -eq 0 ]] || exit 1
printf '[OK] scénarios navigateur : régressions mode requis et optionnel\n'
