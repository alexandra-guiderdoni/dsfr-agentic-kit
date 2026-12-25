"""Régressions des tickets kit #17 et #16 sur des campagnes jetables."""

import http.server
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / ".claude/skills/audit-rgaa-creator/scripts"
sys.path.insert(0, str(SCRIPTS))
from audit_campaign import write_validator_receipt
from collection_identity import write_binding
from engine_coverage import generate_engine_coverage
from probe_matrix import (
    classify_payload,
    criterion_sources,
    load_campaign_summaries,
    load_validator,
)
import validator_results
from validator_results import validator_result


class ValidatorResultTests(unittest.TestCase):
    def test_transport_or_missing_document_is_not_a_success(self):
        for payload in (
            None,
            [],
            {},
            {"messages": None},
            {"messages": ["invalid"]},
            {"messages": [{}]},
            {"messages": [{"type": "garbage"}]},
            {"messages": [{"type": "error"}]},
            {
                "messages": [
                    {"type": "non-document-error", "message": "Forbidden host."}
                ]
            },
        ):
            with self.subTest(payload=payload):
                result = validator_result(payload)
                self.assertFalse(result["executed"])
                self.assertIsNone(result["errors"])

    def test_syntax_error_and_empty_valid_response_are_executed(self):
        self.assertTrue(validator_result({"messages": []})["executed"])
        result = validator_result(
            {"messages": [{"type": "error", "message": "Bad markup"}]}
        )
        self.assertTrue(result["executed"])
        self.assertEqual(1, result["errors"])

    def test_unexecuted_validator_does_not_instrument_the_criterion(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "validateur-w3c").mkdir()
            (root / "validateur-w3c/P01.json").write_text(
                json.dumps({"messages": [{"type": "non-document-error"}]})
            )
            aggregate = {"validator": load_validator(root)}
            result = criterion_sources(aggregate, "8.2")
            self.assertEqual(["P01"], result["validator_unexecuted_pages"])
            self.assertFalse(result["instrumente"])
            self.assertNotIn("validateur", result["sources"])

    def test_legacy_receipt_is_archived_without_rewriting_its_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory)
            old = b'{"messages":[]}\n\n'
            (destination / "P01.json").write_bytes(old)
            receipt = write_validator_receipt(
                destination, "P01", {"messages": [{"type": "non-document-error"}]}
            )
            self.assertEqual(old, (destination / "P01/attempt-001.json").read_bytes())
            self.assertEqual("attempt-002.json", receipt.name)


class ValidatorWidthMergeTests(unittest.TestCase):
    def test_error_at_one_width_keeps_its_width_and_counts(self):
        error = {"type": "error", "message": "Bad ARIA", "extract": "<div>"}
        merged = validator_results.merge_width_payloads(
            {1280: {"messages": []}, 320: {"messages": [error, dict(error)]}}
        )
        result = validator_result(merged)
        self.assertTrue(result["executed"])
        self.assertEqual(2, result["errors"])
        self.assertEqual([[320], [320]], [m["widths"] for m in merged["messages"]])

    def test_same_error_at_every_width_is_counted_once(self):
        error = {"type": "error", "message": "Bad markup", "extract": "<p>"}
        merged = validator_results.merge_width_payloads(
            {1280: {"messages": [error]}, 320: {"messages": [error]}}
        )
        self.assertEqual(1, validator_result(merged)["errors"])
        self.assertEqual([1280, 320], merged["messages"][0]["widths"])

    def test_unexecuted_width_makes_the_page_not_collected(self):
        merged = validator_results.merge_width_payloads(
            {1280: {"messages": []}, 320: {"execution_failure": "dom_rendu_absent"}}
        )
        self.assertFalse(validator_result(merged)["executed"])


class ValidatorCampaignTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="kit-validator-")
        self.root = Path(self.tmp.name) / "campaign"
        initialized = self.cli(
            "init",
            "https://example.test/",
            "--output",
            self.root,
            "--page",
            "https://example.test/::Accueil::homepage",
        )
        self.assertEqual(0, initialized.returncode, initialized.stderr)
        self.config = self.root / "campaign.yaml"
        config = yaml.safe_load(self.config.read_text())
        self.payload = self.root / "fake-validator-response.txt"
        script = self.root / "fake-validator.py"
        script.write_text(
            "from pathlib import Path\nprint(Path(__file__).with_name('fake-validator-response.txt').read_text())\n"
        )
        config["validator"] = {
            "command": f"{sys.executable} {script}",
            "delay_seconds": 0,
            "widths": [1280],
        }
        self.config.write_text(yaml.safe_dump(config, allow_unicode=True))
        replanned = self.cli("replan", self.config)
        self.assertEqual(0, replanned.returncode, replanned.stderr)
        capture = self.root / "captures-ay11/P01/attempt-001"
        capture.mkdir(parents=True)
        (capture / "fixture-rendered.html").write_text(
            "<!doctype html><html lang='fr'><title>Test</title><p>Fixture</p></html>"
        )

    def tearDown(self):
        self.tmp.cleanup()

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPTS / "audit_campaign.py"), *map(str, args)],
            check=False,
            capture_output=True,
            text=True,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            timeout=30,
        )

    def run_validator(self, payload):
        self.payload.write_text(
            payload if isinstance(payload, str) else json.dumps(payload)
        )
        result = self.cli("run", self.config, "--only", "validator")
        state = json.loads((self.root / ".creator/state.json").read_text())
        return result, state

    def test_forbidden_host_is_partial_without_an_html_error(self):
        result, state = self.run_validator(
            {"messages": [{"type": "non-document-error", "message": "Forbidden host."}]}
        )
        self.assertEqual(4, result.returncode, result.stderr)
        self.assertEqual("PARTIEL", state["phases"]["validator"]["status"])
        self.assertFalse(state["pages"]["P01"]["validator"]["executed"])
        self.assertIsNone(state["pages"]["P01"]["validator"]["erreurs"])

    def test_malformed_or_missing_document_is_partial(self):
        for payload in (
            "not JSON",
            {},
            {"messages": [{}]},
            {"messages": [{"type": "garbage"}]},
        ):
            with self.subTest(payload=payload):
                result, state = self.run_validator(payload)
                self.assertEqual(4, result.returncode, result.stderr)
                self.assertEqual("PARTIEL", state["phases"]["validator"]["status"])

    def test_actual_syntax_error_remains_a_collected_result(self):
        result, state = self.run_validator(
            {"messages": [{"type": "error", "message": "Invalid HTML"}]}
        )
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(1, state["pages"]["P01"]["validator"]["erreurs"])
        self.assertTrue(state["pages"]["P01"]["validator"]["executed"])

    def test_missing_local_binary_is_receipted_as_partial(self):
        config = yaml.safe_load(self.config.read_text())
        config["validator"]["command"] = "/nonexistent/kit-test-validator"
        self.config.write_text(yaml.safe_dump(config, allow_unicode=True))
        self.assertEqual(0, self.cli("replan", self.config).returncode)
        result, state = self.run_validator({"messages": []})
        self.assertEqual(4, result.returncode, result.stderr)
        self.assertFalse(state["pages"]["P01"]["validator"]["executed"])

    def test_default_widths_keep_the_legacy_1280_result(self):
        config = yaml.safe_load(self.config.read_text())
        del config["validator"]["widths"]
        self.config.write_text(yaml.safe_dump(config, allow_unicode=True))
        self.assertEqual(0, self.cli("replan", self.config).returncode)
        result, state = self.run_validator(
            {"messages": [{"type": "error", "message": "Invalid HTML"}]}
        )
        page = state["pages"]["P01"]["validator"]
        self.assertEqual([1280, 320], [entry["width"] for entry in page["widths"]])
        first = page["widths"][0]
        self.assertEqual("dom_rendu_validateur_local", first["source"])
        self.assertEqual(1, first["errors"])
        self.assertEqual("dom_rendu_validateur_local", page["source"])
        for key in ("criterion", "executed", "erreurs", "avertissements", "receipt"):
            self.assertIn(key, page)
        receipt = json.loads((self.root / first["receipt"]).read_text())
        self.assertEqual(1280, receipt["width"])
        self.assertTrue((self.root / "validateur-w3c/P01.json").is_file())

    def test_successful_retry_preserves_the_initial_failure(self):
        result, first = self.run_validator(
            {"messages": [{"type": "non-document-error"}]}
        )
        self.assertEqual(4, result.returncode)
        archived = self.root / first["pages"]["P01"]["validator"]["receipt"]
        original = archived.read_bytes()
        result, second = self.run_validator({"messages": []})
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("OK", second["phases"]["validator"]["status"])
        self.assertEqual(original, archived.read_bytes())
        self.assertNotEqual(
            str(archived.relative_to(self.root)),
            second["pages"]["P01"]["validator"]["receipt"],
        )


WIDTH_DEPENDENT_PAGE = b"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Fixture</title></head>
<body><main><h1>Fixture</h1><div id="modal"><p id="titre">Menu</p></div></main>
<script>if (window.innerWidth < 992) document.getElementById("modal").setAttribute("aria-labelledby", "titre");</script>
</body></html>"""


class _WidthPageHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(WIDTH_DEPENDENT_PAGE)

    def log_message(self, format, *args):
        return


def _chromium_unavailable():
    if not importlib.util.find_spec("playwright"):
        return "Playwright Python absent : DOM rendu par largeur non capturable"
    from playwright.sync_api import sync_playwright

    try:
        with sync_playwright() as pw:
            pw.chromium.launch(headless=True).close()
    except Exception as exc:  # navigateur non installé
        return f"Chromium Playwright non lançable : {type(exc).__name__}"
    return None


class ValidatorWidthsBrowserTests(unittest.TestCase):
    """Régression kit #26 : DOM valide à 1280 px, invalide à 320 px."""

    def setUp(self):
        if not shutil.which("vnu"):
            self.skipTest("vnu absent du PATH : validation réelle impossible")
        reason = _chromium_unavailable()
        if reason:
            self.skipTest(reason)
        self.server = http.server.ThreadingHTTPServer(
            ("127.0.0.1", 0), _WidthPageHandler
        )
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.tmp = tempfile.TemporaryDirectory(prefix="kit-widths-")
        self.root = Path(self.tmp.name) / "campaign"
        url = f"http://127.0.0.1:{self.server.server_port}/"
        initialized = ValidatorCampaignTests.cli(
            self, "init", url, "--output", self.root, "--page", f"{url}::Accueil::homepage"
        )
        self.assertEqual(0, initialized.returncode, initialized.stderr)
        self.config = self.root / "campaign.yaml"
        config = yaml.safe_load(self.config.read_text())
        config["validator"] = {"command": "vnu", "delay_seconds": 0}
        config.setdefault("browser", {})["wait_ms"] = 0
        self.config.write_text(yaml.safe_dump(config, allow_unicode=True))
        self.assertEqual(0, ValidatorCampaignTests.cli(self, "replan", self.config).returncode)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.tmp.cleanup()

    def test_error_present_only_at_320_is_reported_with_its_width(self):
        result = ValidatorCampaignTests.cli(self, "run", self.config, "--only", "validator")
        state = json.loads((self.root / ".creator/state.json").read_text())
        page = state["pages"]["P01"]["validator"]
        by_width = {entry["width"]: entry for entry in page["widths"]}
        self.assertEqual({1280, 320}, set(by_width), result.stderr)
        self.assertTrue(by_width[1280]["executed"], by_width[1280])
        self.assertEqual(0, by_width[1280]["errors"])
        self.assertEqual(1, by_width[320]["errors"])
        self.assertEqual(1, page["erreurs"])
        self.assertEqual(0, result.returncode, result.stderr)
        merged = json.loads((self.root / "validateur-w3c/P01.json").read_text())
        errors = [m for m in merged["messages"] if m["type"] == "error"]
        self.assertEqual([[320]], [m["widths"] for m in errors])
        self.assertIn("aria-labelledby", errors[0]["message"])
        receipt = json.loads((self.root / by_width[320]["receipt"]).read_text())
        self.assertEqual(320, receipt["width"])
        aggregate = load_validator(self.root)["8.2"]
        self.assertEqual(1, aggregate["errors"])
        self.assertTrue(any("320 px" in sample for sample in aggregate["samples"]))


class EngineCoverageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="kit-coverage-")
        self.root = Path(self.tmp.name)
        self.capture = self.root / "captures-ay11/P01/attempt-001"
        self.attempt = self.root / "collectes-ay11/P01/attempt-001"
        self.capture.mkdir(parents=True)
        (self.attempt / "sondes").mkdir(parents=True)
        self.html = self.capture / "fixture-rendered.html"
        self.html.write_text("<button disabled>Action</button>")
        self.browser = self.capture / "fixture-browser-collection.json"
        self.browser.write_text("{}")
        self.raw = self.capture / "fixture-axe-core-raw.json"
        self.raw.write_text(
            json.dumps(
                {
                    "violations": [
                        {"id": "label", "tags": ["RGAA-11.1.1"], "nodes": [{}]}
                    ]
                }
            )
        )
        self.axe = self.capture / "fixture-axe-core-collection.json"
        self.axe.write_text(
            json.dumps(
                {
                    "kind": "ay11_tool_evidence_collection",
                    "tool_name": "axe-core",
                    "rules": [{"outcome": "violations", "rgaa_mappings": ["11.1.1"]}],
                }
            )
        )
        self.probe = self.attempt / "sondes/accessible-name-11.1.json"
        self.probe.write_text(
            json.dumps(
                {
                    "collection_status": "partially_collected",
                    "results": [
                        {
                            "severity": "fail",
                            "is_disabled": True,
                            "selector": "button",
                            "rgaa_candidates": ["11.1"],
                        }
                    ],
                    "test_collection": {"11.1.1": "not_collected"},
                }
            )
        )
        (self.attempt / "rgaa-collected-plan.json").write_text(
            json.dumps(
                {
                    "proof_contract": {
                        "tests": [
                            {"test_id": "11.1.1", "collection_status": "not_collected"}
                        ]
                    },
                }
            )
        )
        self.state = {
            "pages": {
                "P01": {
                    "capture_dir": str(self.capture.relative_to(self.root)),
                    "collect_dir": str(self.attempt.relative_to(self.root)),
                }
            }
        }
        (self.root / ".creator").mkdir()
        (self.attempt / "sondes-resume.json").write_text(
            json.dumps(
                {
                    "call_count": 1,
                    "criteria": {
                        "11.1": {
                            "signal_count": 1,
                            "inspected_count": 1,
                            "probes": ["accessible-name"],
                        }
                    },
                }
            )
        )
        self.save_state()
        write_binding(
            self.root,
            self.attempt,
            "P01",
            [self.html, self.browser, self.axe, self.raw],
        )

    def save_state(self):
        (self.root / ".creator/state.json").write_text(json.dumps(self.state))

    def tearDown(self):
        self.tmp.cleanup()

    def test_native_subdirectory_and_axe_count_provenance_only(self):
        result = generate_engine_coverage(self.root)
        self.assertEqual(1, result["summary"]["rgaa_pages_with_axe_core"])
        self.assertEqual(1, result["summary"]["rgaa_tests_with_ay11_probe"])
        aggregate = load_campaign_summaries(self.root)
        self.assertEqual(1, aggregate["call_count"])
        self.assertIn("11.1", aggregate["axe"])
        self.assertEqual(0, result["summary"]["rgaa_tests_collected_by_ay11"])
        candidate = result["ay11_review_candidates"][0]
        self.assertTrue(candidate["is_disabled"])
        self.assertEqual("A_REVOIR", candidate["decision_status"])
        self.assertEqual(
            1, classify_payload(json.loads(self.probe.read_text()))["signal_count"]
        )

    def test_capture_change_does_not_consume_previous_evidence(self):
        self.state["pages"]["P01"]["capture_dir"] = "captures-ay11/P01/attempt-002"
        self.save_state()
        result = generate_engine_coverage(self.root)
        self.assertEqual(
            "capture_mismatch", result["ay11_collection_provenance"][0]["status"]
        )
        self.assertEqual(0, result["summary"]["rgaa_pages_with_axe_core"])
        self.assertEqual(0, result["summary"]["rgaa_tests_with_ay11_probe"])
        aggregate = load_campaign_summaries(self.root)
        self.assertEqual(0, aggregate["call_count"])
        self.assertEqual({}, aggregate["collect_html"])
        self.assertEqual({}, aggregate["axe"])

    def test_changed_input_or_unselected_collection_is_explicit(self):
        self.html.write_text("changed")
        result = generate_engine_coverage(self.root)
        self.assertEqual(
            "artifact_mismatch", result["ay11_collection_provenance"][0]["status"]
        )
        self.state["pages"]["P01"]["collect_dir"] = "collectes-ay11/P01/attempt-002"
        self.save_state()
        result = generate_engine_coverage(self.root)
        self.assertEqual(
            "collection_not_selected", result["ay11_collection_provenance"][0]["status"]
        )

    def test_legacy_artifacts_remain_visible_without_current_state_credit(self):
        (self.attempt / "source-identity.json").unlink()
        result = generate_engine_coverage(self.root)
        self.assertEqual(
            "identity_unknown", result["ay11_collection_provenance"][0]["status"]
        )
        self.assertEqual(1, len(result["ay11_discovered_probes"]))
        self.assertEqual(1, len(result["ay11_discovered_axe"]))
        self.assertEqual(0, result["summary"]["rgaa_tests_with_ay11_probe"])

    def test_duplicate_candidates_keep_both_sources_and_a_shared_key(self):
        duplicate = self.probe.with_name("duplicate.json")
        duplicate.write_bytes(self.probe.read_bytes())
        write_binding(
            self.root,
            self.attempt,
            "P01",
            [self.html, self.browser, self.axe, self.raw],
        )
        candidates = generate_engine_coverage(self.root)["ay11_review_candidates"]
        self.assertEqual(2, len(candidates))
        self.assertEqual(candidates[0]["candidate_key"], candidates[1]["candidate_key"])
        self.assertNotEqual(candidates[0]["source"], candidates[1]["source"])


if __name__ == "__main__":
    unittest.main()
