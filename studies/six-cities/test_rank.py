"""Rebuild the published six-city study without fetching source data."""

import csv
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
PUBLISHED = HERE.parent.parent / "docs" / "six-cities"


class RankReproductionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.study = Path(self.tmp.name) / "studies" / "six-cities"
        self.site = Path(self.tmp.name) / "docs" / "six-cities"
        self.study.mkdir(parents=True)
        self.site.mkdir(parents=True)
        for name in ("rank.py", "anchors.csv", "notes.json"):
            shutil.copy(HERE / name, self.study)
        shutil.copytree(HERE / "data", self.study / "data")

    def run_rank(self):
        env = {**os.environ, "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"}
        return subprocess.run(
            [sys.executable, "rank.py"], cwd=self.study, env=env,
            capture_output=True, text=True, timeout=120,
        )

    def assert_published(self):
        result = self.run_rank()
        self.assertEqual(result.returncode, 0, result.stderr)
        for name in ("study.json", "profiles.csv"):
            self.assertEqual((self.site / name).read_bytes(), (PUBLISHED / name).read_bytes(), name)

    def edit_rows(self, city, edit):
        path = self.study / "data" / (city + ".csv")
        with path.open(newline="") as f:
            reader = csv.DictReader(f)
            fields, rows = reader.fieldnames, list(reader)
        edit(rows)
        with path.open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)

    def test_rebuild_and_shuffle_preserve_published_artifacts(self):
        self.assert_published()
        self.edit_rows("Tokyo", random.Random(17).shuffle)
        self.assert_published()

    def test_duplicate_input_key_fails_before_publishing(self):
        def duplicate(rows):
            rows[1] = rows[0].copy()
        self.edit_rows("London", duplicate)
        result = self.run_rank()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("duplicate profile/variant", result.stderr)
        self.assertFalse((self.site / "study.json").exists())

    def test_zero_variance_feature_fails_before_publishing(self):
        def flatten(rows):
            for row in rows:
                if row["variant"] == "base":
                    row["food"] = "10"
        for city in ("NewYork", "London", "Paris", "Berlin", "Tokyo", "Barcelona"):
            self.edit_rows(city, flatten)
        result = self.run_rank()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("zero variance", result.stderr)
        self.assertFalse((self.site / "study.json").exists())


if __name__ == "__main__":
    unittest.main()
