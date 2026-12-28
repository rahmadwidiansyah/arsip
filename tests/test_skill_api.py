import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from src import skills_store
from src.app import app

ORIGINAL_SKILL = (
    "---\n"
    "name: arsip-tvri-extractor\n"
    "description: Skill uji ekstraksi\n"
    "---\n\n"
    "# Aturan\n"
    "Gunakan aturan bawaan.\n"
)


class SkillApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.active = root / "skills" / "arsip_tvri_extractor.md"
        self.active.parent.mkdir(parents=True)
        self.active.write_text(ORIGINAL_SKILL, encoding="utf-8")
        self.default = root / "skills" / "defaults" / self.active.name
        self.default.parent.mkdir(parents=True)
        self.default.write_text(ORIGINAL_SKILL, encoding="utf-8")

        self.patch_active = patch.object(skills_store, "SKILL_FILE", self.active)
        self.patch_default = patch.object(skills_store, "DEFAULT_SKILL_FILE", self.default)
        self.patch_active.start()
        self.patch_default.start()
        self.client = TestClient(app)

    def tearDown(self):
        self.patch_default.stop()
        self.patch_active.stop()
        self.tmp.cleanup()

    def test_get_skill_returns_content_and_description(self):
        res = self.client.get("/api/skill")
        self.assertEqual(res.status_code, 200)
        skill = res.json()["skill"]
        self.assertEqual(skill["content"], ORIGINAL_SKILL)
        self.assertEqual(skill["description"], "Skill uji ekstraksi")
        self.assertEqual(skill["filename"], self.active.name)

    def test_save_skill_updates_file(self):
        updated = ORIGINAL_SKILL + "\nAturan tambahan.\n"
        res = self.client.put("/api/skill", json={"content": updated})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(self.active.read_text(encoding="utf-8"), updated)
        self.assertEqual(self.client.get("/api/skill").json()["skill"]["content"], updated)

    def test_empty_skill_is_rejected(self):
        res = self.client.put("/api/skill", json={"content": "   "})
        self.assertEqual(res.status_code, 400)
        self.assertEqual(self.active.read_text(encoding="utf-8"), ORIGINAL_SKILL)

    def test_reset_restores_default_content(self):
        self.client.put("/api/skill", json={"content": "Aturan yang diubah.\n"})
        res = self.client.post("/api/skill/reset")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(self.active.read_text(encoding="utf-8"), ORIGINAL_SKILL)

    def test_missing_default_copy_is_recreated_from_active_file(self):
        self.default.unlink()
        res = self.client.get("/api/skill")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(self.default.read_text(encoding="utf-8"), ORIGINAL_SKILL)


if __name__ == "__main__":
    unittest.main()
