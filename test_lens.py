"""Offline regression tests for retrieval, review checkpoints and generation."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import lens


INCIDENT = "Kafka consumer lag is rising on the orders topic."
CASES = Path(__file__).with_name("eval_cases.json")


class LensTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "test.db"
        lens.initialize(self.path)
        self.db = lens.connect(self.path)
        self.addCleanup(lambda: self.db.close())

    def reopen(self):
        self.db.close()
        lens.initialize(self.path)
        self.db = lens.connect(self.path)

    def test_retrieval_corpus(self):
        cases = json.loads(CASES.read_text(encoding="utf-8"))
        self.assertEqual(len(cases), 18)
        self.assertEqual(sum(c["expected"] is None for c in cases), 6)
        for case in cases:
            with self.subTest(question=case["question"]):
                passages = lens.retrieve(self.db, case["question"])
                if case["expected"] is None:
                    self.assertEqual(passages, [])
                else:
                    self.assertEqual([p["section"] for p in passages],
                                     ["Symptoms", "Checks", "Escalation"])
                    self.assertEqual({p["id"] for p in passages}, {case["expected"]})

    def test_resume_from_each_checkpoint_and_preserve_snapshots(self):
        match = lens.ask(self.db, INCIDENT, skill="handoff")
        key = match["id"]
        self.assertEqual(match["status"], "evidence")
        self.reopen()
        self.assertEqual(lens.get(self.db, key), match)
        draft = lens.generate(self.db, key)
        self.assertEqual(draft["status"], "pending")
        self.assertIn("[RB-101]", draft["answer"])
        self.reopen()
        self.assertEqual(lens.get(self.db, key), draft)
        edited = "Reviewed incident report.\n" + draft["answer"]
        final = lens.review(self.db, key, "approved", edited)
        self.reopen()
        self.assertEqual(final["status"], "approved")
        self.assertEqual(final["answer"], edited)
        self.assertEqual(lens.history(self.db), [final])
        events = self.db.execute("SELECT snapshot FROM events WHERE draft_id=? ORDER BY rowid", (key,))
        self.assertEqual([json.loads(row["snapshot"]) for row in events], [match, draft, final])
        with self.assertRaises(ValueError):
            lens.review(self.db, key, "rejected")

    def test_reject_evidence_or_pending_draft_only_once(self):
        for stage in ("evidence", "pending"):
            with self.subTest(stage=stage):
                key = lens.ask(self.db, INCIDENT)["id"]
                if stage == "pending":
                    lens.generate(self.db, key)
                rejected = lens.review(self.db, key, "rejected")
                self.assertEqual(rejected["status"], "rejected")
                with self.assertRaises(ValueError):
                    lens.generate(self.db, key)
                with self.assertRaises(ValueError):
                    lens.review(self.db, key, "approved")
                self.assertEqual(lens.get(self.db, key), rejected)

    def test_illegal_transitions(self):
        key = lens.ask(self.db, INCIDENT)["id"]
        with self.assertRaises(ValueError):
            lens.review(self.db, key, "approved", "Premature [RB-101]")
        draft = lens.generate(self.db, key)
        with self.assertRaises(ValueError):
            lens.generate(self.db, key)
        with self.assertRaises(ValueError):
            lens.review(self.db, key, "published")
        self.assertEqual(lens.get(self.db, key), draft)

    def test_unmatched_request_cannot_be_generated_or_reviewed(self):
        item = lens.ask(self.db, "How do I tune a piano?")
        self.assertEqual(item["status"], "unmatched")
        self.assertEqual(item["sources"], [])
        with self.assertRaises(ValueError):
            lens.generate(self.db, item["id"])
        for decision in ("approved", "rejected"):
            with self.assertRaises(ValueError):
                lens.review(self.db, item["id"], decision)

    def test_approval_requires_exact_source_citations(self):
        key = lens.ask(self.db, INCIDENT)["id"]
        draft = lens.generate(self.db, key)
        for edit in ("No reference.", "Wrong [RB-106]", "Mixed [RB-101] [RB-102]"):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                lens.review(self.db, key, "approved", edit)
        self.assertEqual(lens.get(self.db, key), draft)
        final = lens.review(self.db, key, "approved", "Check the lag trend [RB-101].")
        self.assertEqual(final["status"], "approved")

    @patch.object(lens, "local_json")
    def test_model_uses_requested_skill_and_only_reorders_approved_checks(self, local):
        summary = "The report describes growing lag in the orders stream."
        local.side_effect = [
            {"models": [{"name": "demo"}]},
            {"response": json.dumps({"summary": summary, "first_check": 2})},
        ]
        evidence = lens.ask(self.db, INCIDENT, model="demo", skill="briefing")
        self.assertEqual(local.call_count, 1)
        draft = lens.generate(self.db, evidence["id"])
        endpoint, request = local.call_args.args
        self.assertEqual(endpoint, "/api/generate")
        self.assertIn(lens.load_skills()["briefing"]["instructions"], request["system"])
        self.assertEqual(json.loads(request["prompt"])["passages"], evidence["sources"])
        self.assertEqual(draft["mode"], "ollama")
        self.assertIn(summary, draft["answer"])
        self.assertIn("[RB-101]", draft["answer"])
        checks = evidence["sources"][1]["text"].splitlines()
        positions = [draft["answer"].index(check) for check in checks]
        self.assertEqual(positions.index(min(positions)), 1)
        self.assertIn(evidence["sources"][2]["text"], draft["answer"])

    @patch.object(lens, "local_models", return_value=["demo"])
    def test_failed_or_invalid_generation_falls_back_to_original_checks(self, _models):
        baseline = lens.generate(self.db, lens.ask(self.db, INCIDENT)["id"])
        failures = [
            OSError("offline"),
            {"response": "invalid JSON"},
            {"response": json.dumps({"summary": "Invented [RB-999]", "first_check": 1})},
            {"response": json.dumps({"summary": "Bad index.", "first_check": 99})},
            {"response": json.dumps({"summary": "Boolean index.", "first_check": True})},
        ]
        for failure in failures:
            with self.subTest(failure=failure), patch.object(lens, "local_json", side_effect=[failure]):
                key = lens.ask(self.db, INCIDENT, model="demo")["id"]
                draft = lens.generate(self.db, key)
                self.assertEqual(draft["mode"], "extractive")
                self.assertTrue(draft["warning"])
                self.assertEqual(draft["answer"], baseline["answer"])
                self.assertEqual(draft["status"], "pending")


if __name__ == "__main__":
    unittest.main()
