#!/usr/bin/env python3
"""Régressions de check_edit_scope.py (issue #39).

Une retouche de page.json doit rester dans le périmètre demandé : le contrôle
compare la page avant et après, et échoue en nommant chaque changement hors des
chemins autorisés. Les cas réels partent de la fixture « Demande de
rendez-vous » ; les cas de bord utilisent de petits documents construits ici.
"""

from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

WORKSPACE = Path(
    os.environ.get("AGENTIC_DESIGN_WORKSPACE") or Path(__file__).resolve().parents[2]
)
SKILL_DIR = WORKSPACE / ".claude/skills/dsfr-components"
SCRIPT = SKILL_DIR / "scripts/check_edit_scope.py"
FIXTURE = SKILL_DIR / "examples/assembled/demarche-rendez-vous/page.json"

SUBMIT = "/sections/5/submit_label"
LEGEND = "/sections/5/fields/0/config/legend"


class EditScopeTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.page = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def write(self, name: str, data: object) -> Path:
        path = self.dir / name
        path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return path

    def write_raw(self, name: str, text: str) -> Path:
        path = self.dir / name
        path.write_text(text, encoding="utf-8")
        return path

    def run_check(
        self, before: Path, after: Path, *allow: str
    ) -> subprocess.CompletedProcess[str]:
        args = [
            sys.executable,
            "-B",
            str(SCRIPT),
            "--before",
            str(before),
            "--after",
            str(after),
        ]
        for pointer in allow:
            args += ["--allow", pointer]
        return subprocess.run(args, capture_output=True, text=True, check=False)

    def targeted(self) -> dict:
        page = copy.deepcopy(self.page)
        page["sections"][5]["submit_label"] = "Vérifier ma demande"
        return page

    # --- Cas de l'issue, sur la fixture réelle ---------------------------------

    def test_fixture_paths_still_hold_the_expected_texts(self) -> None:
        section = self.page["sections"][5]
        self.assertEqual(section["submit_label"], "Envoyer la demande")
        self.assertEqual(
            section["fields"][0]["config"]["legend"], "Identité du demandeur"
        )

    def test_targeted_edit_passes(self) -> None:
        result = self.run_check(
            self.write("a.json", self.page),
            self.write("b.json", self.targeted()),
            SUBMIT,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("[OK]", result.stdout)
        self.assertIn(SUBMIT, result.stdout)

    def test_out_of_scope_edit_fails_and_names_the_legend(self) -> None:
        drifted = self.targeted()
        drifted["sections"][5]["fields"][0]["config"]["legend"] = "Vos coordonnées"
        result = self.run_check(
            self.write("a.json", self.page), self.write("b.json", drifted), SUBMIT
        )
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("[FAIL]", result.stdout)
        self.assertIn(LEGEND, result.stdout)
        self.assertIn("Identité du demandeur", result.stdout)
        self.assertIn("Vos coordonnées", result.stdout)
        # La retouche autorisée reste listée comme telle, pas comme une faute.
        out_of_scope = [
            line
            for line in result.stdout.splitlines()
            if "hors périmètre" in line and SUBMIT in line
        ]
        self.assertEqual(out_of_scope, [])

    def test_identical_pages_pass_with_no_change(self) -> None:
        result = self.run_check(
            self.write("a.json", self.page), self.write("b.json", self.page), SUBMIT
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("aucune modification", result.stdout)

    def test_any_change_fails_without_allowed_path(self) -> None:
        result = self.run_check(
            self.write("a.json", self.page), self.write("b.json", self.targeted())
        )
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(SUBMIT, result.stdout)

    def test_allowed_prefix_covers_its_subtree_only(self) -> None:
        drifted = self.targeted()
        drifted["sections"][5]["fields"][0]["config"]["legend"] = "Vos coordonnées"
        before = self.write("a.json", self.page)
        after = self.write("b.json", drifted)
        self.assertEqual(self.run_check(before, after, "/sections/5").returncode, 0)
        # Un préfixe textuel n'est pas un ancêtre : /sections/5 n'autorise pas /sections/50.
        many = {"sections": [0] * 51}
        changed = copy.deepcopy(many)
        changed["sections"][50] = 1
        result = self.run_check(
            self.write("c.json", many), self.write("d.json", changed), "/sections/5"
        )
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("/sections/50", result.stdout)

    # --- Nature des changements -------------------------------------------------

    def test_added_and_removed_keys_are_reported(self) -> None:
        before = {"a": 1, "b": 2}
        after = {"a": 1, "c": 3}
        result = self.run_check(
            self.write("a.json", before), self.write("b.json", after)
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("/b", result.stdout)
        self.assertIn("/c", result.stdout)

    def test_list_length_change_is_reported(self) -> None:
        result = self.run_check(
            self.write("a.json", {"l": [1, 2]}), self.write("b.json", {"l": [1, 2, 3]})
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("/l/2", result.stdout)

    def test_type_change_with_equal_python_value_is_reported(self) -> None:
        # En Python, True == 1 et 1 == 1.0 : le contrôle doit pourtant les distinguer.
        for old, new in ((1, True), (1, 1.0), (0, False)):
            with self.subTest(old=old, new=new):
                result = self.run_check(
                    self.write("a.json", {"v": old}), self.write("b.json", {"v": new})
                )
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn("/v", result.stdout)

    def test_number_literal_change_is_reported_even_if_floats_compare_equal(
        self,
    ) -> None:
        # Le fichier change même quand les flottants Python sont égaux après lecture.
        for old, new in (
            ("1e400", "1e401"),
            ("0.0", "-0.0"),
            ("0.1", "0.10000000000000001"),
            ("1.0", "1.0000000000000000001"),
        ):
            with self.subTest(old=old, new=new):
                a = self.write_raw("a.json", '{"v": ' + old + "}")
                b = self.write_raw("b.json", '{"v": ' + new + "}")
                result = self.run_check(a, b)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn(f"/v : {old} -> {new}", result.stdout)

    def test_identical_number_literals_are_not_a_change(self) -> None:
        text = '{"v": 1e400, "w": -0.0, "x": 12345678901234567890123}'
        result = self.run_check(
            self.write_raw("a.json", text), self.write_raw("b.json", text)
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("aucune modification", result.stdout)

    def test_pointer_escaping_follows_rfc_6901(self) -> None:
        before = {"a/b": 1, "m~n": 1}
        after = {"a/b": 2, "m~n": 2}
        a, b = self.write("a.json", before), self.write("b.json", after)
        result = self.run_check(a, b, "/a~1b", "/m~0n")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        result = self.run_check(a, b, "/a~1b")
        self.assertEqual(result.returncode, 1)
        self.assertIn("/m~0n", result.stdout)

    # --- Erreurs d'usage : code 2, jamais un succès ------------------------------

    def test_allowed_path_absent_from_both_pages_is_a_usage_error(self) -> None:
        result = self.run_check(
            self.write("a.json", self.page),
            self.write("b.json", self.targeted()),
            "/sections/5/submit_lable",
        )
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("submit_lable", result.stderr)

    def test_root_pointer_is_refused_because_it_disables_the_check(self) -> None:
        result = self.run_check(
            self.write("a.json", self.page), self.write("b.json", self.targeted()), ""
        )
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertNotIn("[OK]", result.stdout)

    def test_malformed_pointer_is_a_usage_error(self) -> None:
        a = self.write("a.json", self.page)
        for pointer in (
            "sections/5",
            "/a~2b",
            "/sections/²",
            "/sections/⑤",
            "/sections/-",
            "/sections/05",
            "/sections/" + "9" * 5000,
        ):
            with self.subTest(pointer=pointer[:40]):
                result = self.run_check(a, a, pointer)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)

    def test_unreadable_or_invalid_json_is_a_usage_error(self) -> None:
        good = self.write("a.json", self.page)
        cases = {
            "absent": self.dir / "absent.json",
            "syntaxe": self.write_raw("bad.json", '{"a": '),
            "doublon": self.write_raw("dup.json", '{"a": 1, "a": 2}'),
            "nan": self.write_raw("nan.json", '{"a": NaN}'),
            "imbrication extrême": self.write_raw(
                "deep.json", "[" * 100_000 + "]" * 100_000
            ),
            "imbrication profonde": self.write_raw(
                "deep3000.json", "[" * 3000 + "]" * 3000
            ),
        }
        for label, path in cases.items():
            with self.subTest(cas=label):
                result = self.run_check(good, path)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertNotIn("[OK]", result.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=1)
