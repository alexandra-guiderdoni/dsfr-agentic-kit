#!/usr/bin/env bash
# Exécute l'inventaire des scénarios navigateur DSFR et rend un verdict par
# scénario : PASS, SKIPPED ou FAIL.
#
#   --mode optional (défaut, poste local) : un scénario qui sort SKIPPED
#     (code 2, prérequis absent) reste un avertissement motivé.
#   --mode required (CI) : un SKIPPED fait échouer l'exécution ; seul un PASS
#     prouve qu'un scénario requis a réellement tourné.
#
# Hors inventaire : les contrôles navigateur Python d'audit-rgaa-creator
# dépendent d'AY11, outil externe ; ils restent optionnels et hors CI.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1

MODE="optional"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --mode)
      MODE="${2:-}"
      shift 2 || { printf '[FAIL] --mode attend une valeur\n' >&2; exit 2; }
      ;;
    -h|--help)
      printf 'Usage : %s [--mode optional|required]\n' "${BASH_SOURCE[0]}"
      exit 0
      ;;
    *)
      printf '[FAIL] argument inattendu : %s\n' "$1" >&2
      exit 2
      ;;
  esac
done
case "$MODE" in
  optional|required) ;;
  *) printf '[FAIL] --mode doit valoir optional ou required, reçu : %s\n' "$MODE" >&2; exit 2 ;;
esac

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRIPTS="$ROOT/.claude/skills/dsfr-components/scripts"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

python3 -B "$SCRIPTS/generate_page.py" --type form --title "Validation navigateur" >"$WORK/form.html"

# En mode optionnel, un runtime DSFR non chargé reste un saut motivé, comme
# documenté dans evals/local-validation.md. En mode requis, c'est un échec.
if [[ "$MODE" == "optional" ]]; then
  export DSFR_INTERACTIVE_SKIP_ON_RUNTIME_LOAD=1
else
  unset DSFR_INTERACTIVE_SKIP_ON_RUNTIME_LOAD
fi

# Inventaire : nom|statut|script|argument. Statut : requis ou optionnel.
SCENARIOS=(
  "deferred-validation|requis|check_deferred_validation_playwright.js|$WORK/form.html"
  "form-contract|requis|$ROOT/scripts/tests/check-form-contract.js|"
  "deferred-help|requis|check_deferred_help_playwright.js|"
  "interactive-components|requis|check_interactive_components_playwright.js|"
  "header-navigation|requis|check_header_navigation_playwright.js|"
  "rendez-vous|requis|check_behavior_playwright.js|rendez-vous"
  "tri|requis|check_behavior_playwright.js|tri"
  "justificatif|requis|check_behavior_playwright.js|justificatif"
  "generated-pages|requis|check_generated_pages_playwright.js|"
)

failures=0
for entry in "${SCENARIOS[@]}"; do
  IFS='|' read -r name status script arg <<<"$entry"
  [[ "$script" = /* ]] || script="$SCRIPTS/$script"
  log="$WORK/$name.log"
  rc=0
  if [[ -n "$arg" ]]; then
    node "$script" "$arg" >"$log" 2>&1 || rc=$?
  else
    node "$script" >"$log" 2>&1 || rc=$?
  fi
  reason="$(sed -n 's/^ *"reason": *"\(.*\)",\{0,1\}$/\1/p' "$log" | head -1)"
  if [[ "$rc" -eq 0 ]]; then
    printf 'PASS %s (%s)\n' "$name" "$status"
  elif [[ "$rc" -eq 2 && ( "$MODE" == "optional" || "$status" == "optionnel" ) ]]; then
    printf 'SKIPPED %s (%s) : %s\n' "$name" "$status" "${reason:-motif non fourni}"
  elif [[ "$rc" -eq 2 ]]; then
    printf 'FAIL %s (%s) : SKIPPED interdit en mode requis : %s\n' "$name" "$status" "${reason:-motif non fourni}"
    failures=$((failures + 1))
  else
    printf 'FAIL %s (%s) : code %s\n' "$name" "$status" "$rc"
    tail -n 20 "$log" | sed 's/^/  | /'
    failures=$((failures + 1))
  fi
done

if [[ "$failures" -gt 0 ]]; then
  printf '[FAIL] scénarios navigateur (%s) : %s échec(s)\n' "$MODE" "$failures" >&2
  exit 1
fi
printf '[OK] scénarios navigateur (%s)\n' "$MODE"
