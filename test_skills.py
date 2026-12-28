import unittest
from unittest.mock import patch

import skills


class SkillTests(unittest.TestCase):
    def test_packaged_skills(self):
        catalog = skills.load_skills()
        self.assertEqual(list(catalog), ["triage", "handoff", "briefing"])
        for key, entry in catalog.items():
            with self.subTest(skill=key):
                self.assertEqual(set(entry), {"id", "title", "description", "instructions"})
                self.assertEqual(key, entry["id"])
                self.assertTrue(all(isinstance(v, str) and v.strip() for v in entry.values()))
                for field in ("## Inputs", "## Constraints", "## Review checklist",
                              "summary", "one sentence", "320", "first_check", "one-based"):
                    self.assertIn(field, entry["instructions"])
        for field in ("title", "description", "instructions"):
            self.assertEqual(len({item[field] for item in catalog.values()}), 3)

    def test_offline_openings_are_distinct_and_name_the_runbook(self):
        openings = {skills.offline_intro(key, "  Database\nlatency  ")
                    for key in skills.load_skills()}
        self.assertEqual(len(openings), 3)
        for sentence in openings:
            self.assertIn('"Database latency"', sentence)
            self.assertTrue(sentence.endswith("."))
            self.assertNotIn("\n", sentence)

    def test_invalid_offline_inputs(self):
        for key, title in (("other", "Sample"), ("triage", ""), ("briefing", None)):
            with self.subTest(key=key, title=title), self.assertRaises(ValueError):
                skills.offline_intro(key, title)

    def test_bad_metadata_and_empty_body_are_rejected(self):
        header = "---\nname: triage\ntitle: Triage\ndescription: Inspect\n---\n"
        for invalid in (header, "No metadata", header.replace("triage", "other") + "Body",
                        header.replace("name: triage", "name: triage\nname: triage") + "Body",
                        header.replace("title: Triage", "title: ") + "Body"):
            with self.subTest(text=invalid), patch.object(skills.Path, "read_text", return_value=invalid):
                with self.assertRaises(ValueError):
                    skills.load_skills()


if __name__ == "__main__":
    unittest.main()
