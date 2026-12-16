"""Run: python3 -m unittest discover tests"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "skills", "ci-speed-audit", "scripts")
FIXTURES = os.path.join(ROOT, "tests", "fixtures")
sys.path.insert(0, SCRIPTS)

import ci_timings  # noqa: E402
import shard_sim  # noqa: E402


def fixture(name):
    return os.path.join(FIXTURES, name)


class CiTimingsTest(unittest.TestCase):
    def test_vitest_github_actions_log(self):
        totals, _ = ci_timings.load([fixture("vitest-gha.log")])
        self.assertEqual(set(totals), {"src/db/migrations.test.ts", "src/api/users.test.ts",
                                       "src/lib/money.test.ts", "src/db/reports.test.ts"})
        self.assertAlmostEqual(totals["src/db/migrations.test.ts"], 61.234)
        self.assertAlmostEqual(totals["src/lib/money.test.ts"], 0.012)  # ANSI colours stripped
        self.assertAlmostEqual(totals["src/db/reports.test.ts"], 2.5)  # seconds unit, failed file

    def test_jest_log_only_timed_files(self):
        totals, _ = ci_timings.load([fixture("jest.log")])
        self.assertEqual(totals, {"src/a.test.js": 5.123, "src/b.test.js": 12.5})

    def test_pytest_durations_sum_per_file_with_setup_share(self):
        totals, setup = ci_timings.load([fixture("pytest.log")])
        self.assertAlmostEqual(totals["tests/test_db.py"], 2.6)
        self.assertAlmostEqual(setup["tests/test_db.py"], 2.0)
        self.assertAlmostEqual(totals["tests/test_api.py"], 1.0)

    def test_go_text_skips_cached(self):
        totals, _ = ci_timings.load([fixture("go.log")])
        self.assertEqual(totals, {"example.com/app/store": 3.21, "example.com/app/api": 1.5})

    def test_go_json_uses_package_elapsed(self):
        totals, _ = ci_timings.load([fixture("go-json.log")])
        self.assertEqual(totals, {"example.com/app/store": 3.5})

    def test_json_report(self):
        totals, _ = ci_timings.load([fixture("vitest-report.json")])
        self.assertEqual(totals, {"/repo/src/a.test.ts": 3.0, "/repo/src/b.test.ts": 0.5})

    def test_junit_xml_by_file_then_classname(self):
        totals, _ = ci_timings.load([fixture("junit.xml")])
        self.assertEqual(totals, {"com.app.OrderTest": 2.0, "./spec/user_spec.rb": 3.0})

    def test_cli_json_output_feeds_shard_sim(self):
        out = subprocess.run([sys.executable, os.path.join(SCRIPTS, "ci_timings.py"),
                              fixture("vitest-gha.log"), "--json"], capture_output=True, text=True, check=True)
        data = json.loads(out.stdout)
        self.assertEqual(next(iter(data)), "src/db/migrations.test.ts")  # slowest first


class ShardSimTest(unittest.TestCase):
    TIMINGS = {"a": 10.0, "b": 9.0, "c": 6.0, "d": 5.0, "e": 4.0, "f": 2.0}

    def test_balanced_split_keeps_every_file_once(self):
        shards = shard_sim.balanced(self.TIMINGS, 3)
        self.assertEqual(sorted(n for s in shards for n in s), sorted(self.TIMINGS))
        loads = shard_sim.shard_loads(shards, self.TIMINGS)
        self.assertEqual(max(loads), 13.0)  # 36s over 3 shards; 12 is impossible here, 13 is optimal

    def test_balanced_beats_or_ties_naive(self):
        for count in range(1, 6):
            bal = max(shard_sim.shard_loads(shard_sim.balanced(self.TIMINGS, count), self.TIMINGS))
            nai = max(shard_sim.shard_loads(shard_sim.naive(self.TIMINGS, count), self.TIMINGS))
            self.assertLessEqual(bal, nai)

    def test_overhead_grows_billed_minutes(self):
        one = shard_sim.summarize([36.0], overhead=60, workers=1)
        four = shard_sim.summarize([9.0, 9.0, 9.0, 9.0], overhead=60, workers=1)
        self.assertLess(four["wall_s"], one["wall_s"])
        self.assertGreater(four["billed_min"], one["billed_min"])

    def test_cli_runs_with_lists(self):
        with tempfile.TemporaryDirectory() as tmp:
            timings = os.path.join(tmp, "t.json")
            with open(timings, "w") as handle:
                json.dump(self.TIMINGS, handle)
            lists = []
            for index, names in enumerate([["a", "b"], ["c", "d", "e", "f"]]):
                path = os.path.join(tmp, f"s{index}.txt")
                with open(path, "w") as handle:
                    handle.write("\n".join(names))
                lists.append(path)
            out = subprocess.run([sys.executable, os.path.join(SCRIPTS, "shard_sim.py"), timings,
                                  "--lists", *lists, "--overhead", "0"], capture_output=True, text=True, check=True)
            self.assertIn("shard 1:      19s", out.stdout)
            self.assertIn("balanced split of the same files", out.stdout)


if __name__ == "__main__":
    unittest.main()
