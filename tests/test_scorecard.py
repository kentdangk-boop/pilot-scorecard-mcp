import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from pilot_scorecard.scorecard import Pilot, Settings, evaluate, seats_vs_api
from pilot_scorecard import store


def pilot(**kw):
    base = dict(name="p", team="t", metric="m", better_when="Lower",
                baseline=[10, 11, 9, 10, 10, 11, 9, 10], weekly=[], security="Approved",
                pilot_users=10, active_users=8, hours_saved_per_month=10,
                loaded_cost_per_hour=100, ai_cost_per_month=200, setup_cost=1600)
    base.update(kw)
    return Pilot(**base)


class EvaluateTests(unittest.TestCase):
    def test_clear_improvement_scales(self):
        r = evaluate(pilot(weekly=[6, 6, 5, 6]))
        self.assertEqual(r["effect_real"], "Yes")
        self.assertEqual(r["recommendation"], "Scale")
        self.assertEqual(r["payback_months"], 2.0)   # 1600 / (1000 - 200)

    def test_noise_is_not_an_effect(self):
        r = evaluate(pilot(weekly=[9.5, 10.5, 9.8]))
        self.assertEqual(r["weeks_beyond_noise"], 0)
        self.assertEqual(r["recommendation"], "Running")

    def test_wrong_direction_does_not_count(self):
        r = evaluate(pilot(weekly=[15, 15, 15, 15]))   # metric got worse
        self.assertEqual(r["weeks_beyond_noise"], 0)

    def test_higher_is_better(self):
        r = evaluate(pilot(better_when="Higher", weekly=[14, 14, 15]))
        self.assertEqual(r["effect_real"], "Yes")

    def test_two_good_weeks_not_enough(self):
        r = evaluate(pilot(weekly=[6, 6, 10]))
        self.assertEqual(r["effect_real"], "Not yet")

    def test_stop_after_six_flat_weeks_even_without_security(self):
        r = evaluate(pilot(security="Pending", weekly=[10] * 6))
        self.assertEqual(r["recommendation"], "Stop")

    def test_security_hold_before_scale(self):
        r = evaluate(pilot(security="Pending", weekly=[6, 6, 6]))
        self.assertEqual(r["recommendation"], "Hold: security")

    def test_low_adoption_means_fix(self):
        r = evaluate(pilot(active_users=2, weekly=[6, 6, 6]))
        self.assertEqual(r["recommendation"], "Fix: adoption")

    def test_negative_saving_means_fix_cost_and_no_payback(self):
        r = evaluate(pilot(ai_cost_per_month=5000, weekly=[6, 6, 6]))
        self.assertEqual(r["recommendation"], "Fix: cost")
        self.assertIsNone(r["payback_months"])

    def test_needs_two_baseline_weeks(self):
        with self.assertRaises(ValueError):
            evaluate(pilot(baseline=[10]))

    def test_zero_pilot_users_safe(self):
        self.assertEqual(evaluate(pilot(pilot_users=0, active_users=0))["adoption_pct"], 0.0)

    def test_settings_change_band(self):
        wide = evaluate(pilot(weekly=[8.5, 8.5, 8.5]), Settings(noise_sd=3))
        narrow = evaluate(pilot(weekly=[8.5, 8.5, 8.5]), Settings(noise_sd=1))
        self.assertEqual(wide["effect_real"], "Not yet")
        self.assertEqual(narrow["effect_real"], "Yes")


class SeatsVsApiTests(unittest.TestCase):
    def test_cache_flips_engineers_to_api(self):
        r = seats_vs_api(100, "claude-sonnet-5-5", 8, 52, 5, "premium")
        self.assertEqual(r["api_cost_per_person_usd"], 71.2)
        self.assertEqual(r["cheaper_option"], "API")
        self.assertEqual(r["group_cost_cheaper_usd"], 7120.0)

    def test_heavy_opus_prefers_seats(self):
        r = seats_vs_api(30, "claude-opus-5-5", 10, 40, 5, "premium")
        self.assertEqual(r["cheaper_option"], "Seats")
        self.assertEqual(r["group_cost_cheaper_usd"], 3750.0)

    def test_unknown_model_rejected(self):
        with self.assertRaises(ValueError):
            seats_vs_api(1, "gpt-2", 1, 0, 1)

    def test_case_insensitive(self):
        self.assertEqual(seats_vs_api(1, "Claude-Haiku-5-5", 1, 0, 0.2, "Standard")["cheaper_option"], "API")


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.path = Path(self.tmp) / "pilots.json"
        shutil.copy(store.DEFAULT_PATH, self.path)
        os.environ["PILOT_SCORECARD_DATA"] = str(self.path)

    def tearDown(self):
        os.environ.pop("PILOT_SCORECARD_DATA", None)
        shutil.rmtree(self.tmp)

    def test_partial_name_match(self):
        pilots, _ = store.load()
        self.assertEqual(store.find(pilots, "triage").name, "Support ticket triage agent")

    def test_ambiguous_name_rejected(self):
        pilots, _ = store.load()
        with self.assertRaises(ValueError):
            store.find(pilots, "a")

    def test_round_trip(self):
        pilots, s = store.load()
        pilots[0].weekly.append(20)
        store.save(pilots, s)
        self.assertEqual(json.loads(self.path.read_text())["pilots"][0]["weekly"][-1], 20)


if __name__ == "__main__":
    unittest.main()
