"""Fix-loop iteration 52 tests — Semantle live-payload sourcing +
Worldle dual-capital capital mode + populousCities recovery
(RESEARCH-2026-12-06-solvers.md).

SEMANTLE: the derived answer came from the vendored static list
(SECRET_WORDS[idx] in frontend_data semantle-words.ts), whose rotation
diverged NON-UNIFORMLY from the live server: typed word == list word
on all 7 days 2026-11-30..12-06, only idx 1766 ('citizen', Dec-1)
matched the server's secret. Offline backtest against the game's OWN
payload (server.semantle.com/semantle/game/<n>/en — the exact call
the game client makes, main.js getGame):

    game 1765: list='terrorism' payload='hand'    agree=False
    game 1766: list='citizen'   payload='citizen' agree=True
    game 1767: list='hardly'    payload='ocean'   agree=False
    game 1768: list='climate'   payload='flower'  agree=False
    game 1769: list='space'     payload='pillow'  agree=False
    game 1770: list='proud'     payload='clock'   agree=False
    game 1771: list='teenage'   payload='car'     agree=False

Fix: answers.semantle fetches the secret from that payload (the
game's own data), keeps words[idx] as cross-check, and defers
(SystemExit -> run_one's honest defer record) when the payload is
unavailable. solve_semantle also score-probes the typed answer guess
like a probe, so the record shows whether it registered + its score.

WORLDLE CAPITAL (dual-capital days: LK/MY/NL): two stacked defects.
(A) _worldle_capital_pick_pin_target returned None when 2+ right-*
    dots existed ("ambiguous") — the Dec-6 board had right-476
    (Amsterdam) + right-478 (The Hague), the two capitals' indices
    in the game's cities.json (rows carry an explicit `index`
    field: Amsterdam 476, The Hague 478 — verified live). Fix: pick
    the right-* dot whose suffix == the current capital's cities.json
    index (answers.worldle_all_modes now carries it); fallback =
    nearest right dot; a wrong-* dot is NEVER returned while a
    right-* dot exists.
(B) _s_worldle_play_capital's per-capital loop RETURNED after pin
    #1, so pin #2 was never attempted and n_pin could never reach
    len(caps)==2. Fix: a landed pin continues the loop; the function
    returns "attempted" only after the loop.

WORLDLE POPULOUSCITIES (Dec-3 shape): chips/slots probed ONCE and
every drag used frozen coordinates; per-drag verification was the
leaf-text-within-60px proxy (passed while the game's own fill state
stayed incomplete); the Guess-enablement was read exactly once and
the mode failed immediately. Fix: re-probe before each drag, poll
the Guess button's enablement after the drags, and do ONE recovery
re-drag pass for the cities whose drop didn't take (proxy-failing
cities; if the proxy passes for all yet Guess stays disabled, every
city is a candidate). Drag mechanics themselves are unchanged.

All tests are synthetic/local: no network, no browser.
"""
import inspect
import sys
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent))

import answers as A
import runner as R


# ------------------------------------------------------------ semantle

_PAYLOADS = {1765: "hand", 1766: "citizen", 1767: "ocean",
             1768: "flower", 1769: "pillow", 1770: "clock",
             1771: "car"}


class _Resp:
    def __init__(self, payload=None, ok=True):
        self._payload = payload
        self.ok = ok
        self.status_code = 200 if ok else 503

    def json(self):
        return self._payload


def _fake_get_factory(mapping):
    def _get(url, timeout=None, headers=None):
        for n, word in mapping.items():
            if f"/semantle/game/{n}/" in url:
                return _Resp({"secretWord": word,
                              "similarityClosest": 50.0})
        return _Resp(None, ok=False)
    return _get


class TestSemantleLivePayloadIter52(unittest.TestCase):
    def test_payload_secret_wins_over_diverged_list(self):
        # 2026-11-30 = game 1765: list says 'terrorism' (the typed
        # word that LOST); the game's own payload says 'hand'.
        with mock.patch("requests.get",
                        side_effect=_fake_get_factory(_PAYLOADS)):
            got = A.semantle(date(2026, 11, 30))
        self.assertEqual(got["answer"], "hand")
        self.assertEqual(got["puzzle"], 1765)
        self.assertEqual(got.get("via"), "live-payload")
        self.assertEqual(got.get("list_word"), "terrorism")

    def test_payload_agreement_day_unchanged(self):
        # 2026-12-01 = game 1766: the ONE day the list still matched.
        with mock.patch("requests.get",
                        side_effect=_fake_get_factory(_PAYLOADS)):
            got = A.semantle(date(2026, 12, 1))
        self.assertEqual(got["answer"], "citizen")
        self.assertEqual(got.get("list_word"), "citizen")

    def test_today_uses_payload_not_list(self):
        # 2026-12-06 = game 1771: list 'teenage' lost this morning;
        # the payload's secret is 'car'.
        with mock.patch("requests.get",
                        side_effect=_fake_get_factory(_PAYLOADS)):
            got = A.semantle(date(2026, 12, 6))
        self.assertEqual(got["answer"], "car")

    def test_payload_unavailable_defers(self):
        # No authoritative source -> SystemExit (run_one turns it
        # into the honest defer record); NEVER fall back to typing
        # the unverified list word.
        with mock.patch("requests.get",
                        side_effect=_fake_get_factory({})):
            with self.assertRaises(SystemExit):
                A.semantle(date(2026, 12, 6))

    def test_payload_network_error_defers(self):
        with mock.patch("requests.get",
                        side_effect=ConnectionError("down")):
            with self.assertRaises(SystemExit):
                A.semantle(date(2026, 12, 6))

    def test_payload_missing_secret_word_defers(self):
        with mock.patch("requests.get",
                        return_value=_Resp({"similarityClosest": 1.0})):
            with self.assertRaises(SystemExit):
                A.semantle(date(2026, 12, 6))

    def test_answer_guess_is_score_probed(self):
        # The answer guess must get the same acceptance/score
        # readback the probes get (RESEARCH §1 fix 3): the source of
        # solve_semantle must call _semantic_guess_accepted on the
        # answer path and record the answer's score.
        src = inspect.getsource(R.solve_semantle)
        ans_block = src[src.index("# Answer last"):]
        self.assertIn("_semantic_guess_accepted", ans_block)
        self.assertIn("answer_score", ans_block)


# ------------------------------------------------------ capital picker

def _dot(x, y, **kw):
    base = {"x": float(x), "y": float(y), "r": 8.0, "fill": "blue",
            "cls": "", "id": "", "data": {}, "title": "", "aria": "",
            "label": "", "label_dist": None, "parent_text": "",
            "parent_data": {}, "group_title": "", "sibling_text": "",
            "overlay_label": "", "grandparent_text": "",
            "grandparent_title": "", "grandparent_data": {},
            "text": "", "tag": "circle"}
    base.update(kw)
    return base


def _dec6_probe():
    # The REAL Dec-6 dot set (run 47576734224 job log): two right
    # dots (the two NL capitals' cities.json indices) + 3 wrong.
    dots = [_dot(919, 435, id="right-476"),
            _dot(869, 474, id="right-478"),
            _dot(1094, 286, id="wrong-0"),
            _dot(882, 516, id="wrong-1"),
            _dot(990, 577, id="wrong-2")]
    return {"found": True, "dots": dots, "n_paths": 0, "n_dots": 5,
            "in_fill": False, "corrected": None}


class TestCapitalPickerDualCapitalIter52(unittest.TestCase):
    FIT_AMS = (932.3, 440.9)   # Dec-6 Amsterdam fit point (log)
    FIT_HAGUE = (880.0, 480.0)

    def test_first_capital_picks_its_index_dot(self):
        got = R._worldle_capital_pick_pin_target(
            _dec6_probe(), self.FIT_AMS, "Amsterdam", cap_index=476)
        self.assertIsNotNone(got)
        self.assertEqual(got["method"], "dot-id-right")
        self.assertEqual((got["x"], got["y"]), (919.0, 435.0))

    def test_second_capital_picks_its_index_dot(self):
        got = R._worldle_capital_pick_pin_target(
            _dec6_probe(), self.FIT_HAGUE, "The Hague", cap_index=478)
        self.assertIsNotNone(got)
        self.assertEqual(got["method"], "dot-id-right")
        self.assertEqual((got["x"], got["y"]), (869.0, 474.0))

    def test_index_beats_proximity(self):
        # Even with the fit point nearer the OTHER capital's dot,
        # the index-named dot wins (no coin-flip by distance).
        got = R._worldle_capital_pick_pin_target(
            _dec6_probe(), self.FIT_HAGUE, "Amsterdam", cap_index=476)
        self.assertEqual((got["x"], got["y"]), (919.0, 435.0))

    def test_no_index_falls_back_to_nearest_right(self):
        got = R._worldle_capital_pick_pin_target(
            _dec6_probe(), self.FIT_AMS, "Amsterdam")
        self.assertIsNotNone(got)
        self.assertEqual(got["method"], "dot-id-right")
        self.assertEqual((got["x"], got["y"]), (919.0, 435.0))

    def test_never_returns_wrong_dot(self):
        # Fit point sits ON wrong-0; with right dots present the
        # answer must still be a right dot.
        got = R._worldle_capital_pick_pin_target(
            _dec6_probe(), (1094.0, 286.0), "Amsterdam",
            cap_index=478)
        self.assertEqual((got["x"], got["y"]), (869.0, 474.0))

    def test_single_right_day_unchanged(self):
        dots = [_dot(1044.0, 631.0, id="right-124"),
                _dot(949.0, 618.0, id="wrong-0")]
        probe = {"found": True, "dots": dots, "n_paths": 0,
                 "n_dots": 2, "in_fill": False, "corrected": None}
        got = R._worldle_capital_pick_pin_target(
            probe, (1031.3, 651.9), "Ottawa", cap_index=124)
        self.assertEqual(got["method"], "dot-id-right")
        self.assertEqual((got["x"], got["y"]), (1044.0, 631.0))

    def test_answers_capitals_carry_cities_index(self):
        # answers.worldle_all_modes must surface the cities.json
        # `index` on each capital (the picker disambiguator).
        src = inspect.getsource(A.worldle_all_modes)
        self.assertIn('"index"', src)


# ------------------------------------------------------- capital loop

class _FakeMouse:
    def __init__(self):
        self.clicks = []

    def click(self, x, y):
        self.clicks.append((float(x), float(y)))

    def move(self, x, y, steps=None):
        pass

    def down(self):
        pass

    def up(self):
        pass


class _FakeKeyboard:
    def press(self, *a, **k):
        pass


class _FakePage:
    def __init__(self, evaluate=None):
        self.mouse = _FakeMouse()
        self.keyboard = _FakeKeyboard()
        self._evaluate = evaluate or (lambda js, arg=None: None)
        self._qp_gid = "worldle"
        self.url = ""
        self.calls = []

    def evaluate(self, js, arg=None):
        self.calls.append(js)
        return self._evaluate(js, arg)

    def wait_for_timeout(self, ms):
        pass

    def query_selector(self, sel):
        return None

    def query_selector_all(self, sel):
        return []


_PATCHED = ("_idle_drift", "_settle", "_type_country_guess",
            "_s_worldle_submit_guarded", "_s_worldle_day_guesses",
            "_worldle_capital_activate_pinpoint",
            "_worldle_capital_pinpoint_probe",
            "_worldle_capital_probe_diagnostics",
            "_worldle_capital_click_dot_element",
            "_worldle_pin_probe",
            "_worldle_capital_dot_attempt_summary")


class TestCapitalTwoCapitalLoopIter52(unittest.TestCase):
    def test_both_capitals_pinned_in_order(self):
        logs = []
        orig_dbg = R._dbg
        R._dbg = lambda gid, msg: logs.append(f"[{gid}] {msg}")
        saved = {n: getattr(R, n) for n in _PATCHED}
        clicks = []
        try:
            R._idle_drift = lambda page: None
            R._settle = lambda page, base=0: None
            R._type_country_guess = lambda p1, p2, name: (True, "picked")
            submits = {"n": 0}

            def _submit(*a, **k):
                submits["n"] += 1
            R._s_worldle_submit_guarded = _submit

            def _guesses(page, key, ds):
                store = [{"question": 0, "name": "Amsterdam"}]
                if submits["n"] >= 2:
                    store.append({"question": 1,
                                  "name": "right-476"})
                if submits["n"] >= 3:
                    store.append({"question": 1,
                                  "name": "right-478"})
                return store
            R._s_worldle_day_guesses = _guesses
            R._worldle_capital_activate_pinpoint = \
                lambda page, gid: (True, "active")
            R._worldle_capital_probe_diagnostics = lambda page: {}
            R._worldle_capital_dot_attempt_summary = \
                lambda *a: "summary"

            def _probe(page, px, py):
                return {"found": True,
                        "dots": _dec6_probe()["dots"],
                        "n_paths": 29, "n_dots": 5,
                        "in_fill": False, "corrected": None}
            R._worldle_capital_pinpoint_probe = _probe

            def _click_el(page, px, py, name):
                clicks.append((float(px), float(py), name))
                return {"clicked": True, "tag": "circle",
                        "id": "right"}
            R._worldle_capital_click_dot_element = _click_el
            R._worldle_pin_probe = lambda page, px, py: {
                "markers": 5, "sig": "sig", "topTag": "CIRCLE",
                "topCls": "", "inMap": True}
            page = _FakePage(
                lambda js, arg=None:
                "can you guess where is it? Next round"
                if "document.body.innerText" in js else
                {"tag": "TEUTEUF-GEO-MAP", "cls": "", "viewBox": "",
                 "bbox": {"x": 800, "y": 200, "w": 500, "h": 400},
                 "dataset": {"minLon": 3.0, "maxLon": 8.0,
                             "minLat": 50.5, "maxLat": 53.5},
                 "aspect": 1.25, "outerHTML": ""})
            day = {"date": "2026-12-06",
                   "capital": {"name": "Amsterdam",
                               "lat": 52.3730796, "lon": 4.8924534,
                               "index": 476},
                   "capitals": [
                       {"name": "Amsterdam", "lat": 52.3730796,
                        "lon": 4.8924534, "index": 476},
                       {"name": "The Hague", "lat": 52.0705,
                        "lon": 4.3007, "index": 478}],
                   "bounds": {"minLon": 3.0, "maxLon": 8.0,
                              "minLat": 50.5, "maxLat": 53.5}}
            got = R._s_worldle_play_capital(page, "worldle", day)
        finally:
            R._dbg = orig_dbg
            for _n, _fn in saved.items():
                setattr(R, _n, _fn)
        self.assertIsNotNone(got)
        self.assertEqual(got[0], "attempted")
        # BOTH capitals pinned, in prompt order, on THEIR dots.
        self.assertEqual(len(clicks), 2)
        self.assertEqual(clicks[0][:2], (919.0, 435.0))
        self.assertEqual(clicks[1][:2], (869.0, 474.0))
        self.assertIn("2/2", got[2])


# --------------------------------------------------------- populous

class TestPopulousRecoveryIter52(unittest.TestCase):
    WANT = ["Doha", "Al Rayyan", "Umm Salal", "Al Wakrah"]

    def _probe_dict(self, shift=0.0):
        chips = [{"name": n, "x": 100.0 + 50 * i + shift,
                  "y": 900.0} for i, n in enumerate(self.WANT)]
        slots = [{"rank": i + 1, "label": f"{i + 1}. 1M",
                  "x": 500.0, "y": 200.0 + 100 * i, "pill": True}
                 for i in range(4)]
        return {"chips": chips, "slots": slots}

    def test_poll_guess_enabled_eventually(self):
        seq = iter([True, True, False])
        page = _FakePage(lambda js, arg=None: next(seq, False))
        self.assertTrue(R._worldle_populous_poll_guess_enabled(
            page, tries=5, wait_ms=0))

    def test_poll_guess_enabled_stays_disabled(self):
        page = _FakePage(lambda js, arg=None: True)
        self.assertFalse(R._worldle_populous_poll_guess_enabled(
            page, tries=3, wait_ms=0))

    def test_poll_guess_enabled_unreadable_is_not_enabled(self):
        page = _FakePage(lambda js, arg=None: None)
        self.assertFalse(R._worldle_populous_poll_guess_enabled(
            page, tries=2, wait_ms=0))

    def test_recovery_targets_proxy_failures_only(self):
        page = _FakePage()
        contains = {"Doha": True, "Al Rayyan": True,
                    "Umm Salal": False, "Al Wakrah": True}
        targets = R._worldle_populous_recovery_targets(
            page, self.WANT, self._probe_dict(),
            contains_fn=lambda p, s, n: contains[n])
        self.assertEqual(targets, ["Umm Salal"])

    def test_recovery_targets_all_when_proxy_passes_but_disabled(self):
        # The Dec-3 shape: every proxy passed, the game's fill
        # state still incomplete -> every city is a candidate.
        page = _FakePage()
        targets = R._worldle_populous_recovery_targets(
            page, self.WANT, self._probe_dict(),
            contains_fn=lambda p, s, n: True)
        self.assertEqual(targets, list(self.WANT))

    def test_play_recovers_from_first_drop_miss(self):
        # Simulated Dec-3: all drags report placed (proxy), Guess
        # stays disabled; the recovery re-drag pass registers the
        # missed drop and Guess enables.
        logs = []
        orig_dbg = R._dbg
        R._dbg = lambda gid, msg: logs.append(f"[{gid}] {msg}")
        names = ("_worldle_populous_probe", "_worldle_populous_drag",
                 "_worldle_populous_slot_contains",
                 "_worldle_populous_guess_disabled",
                 "_s_worldle_submit_guarded", "_settle",
                 "_s_worldle_dom_dump")
        saved = {n: getattr(R, n) for n in names}
        state = {"probe_calls": 0, "drag_calls": [],
                 "recovered": False, "submitted": False}
        try:
            def _probe(page, want):
                state["probe_calls"] += 1
                return self._probe_dict()
            R._worldle_populous_probe = _probe

            def _drag(page, gid, chip, slot, name):
                state["drag_calls"].append(name)
                if len(state["drag_calls"]) > 4:
                    state["recovered"] = True
                return True  # proxy always says placed (Dec-3)
            R._worldle_populous_drag = _drag
            R._worldle_populous_slot_contains = \
                lambda page, slot, name: True
            R._worldle_populous_guess_disabled = \
                lambda page: not state["recovered"]
            R._s_worldle_submit_guarded = \
                lambda *a, **k: state.update(submitted=True)
            R._settle = lambda page, base=0: None
            R._s_worldle_dom_dump = lambda *a, **k: "dump"
            page = _FakePage(
                lambda js, arg=None:
                "organise the 4 most populated cities"
                if "document.body.innerText" in js else None)
            day = {"date": "2026-12-03",
                   "populous": [{"name": n} for n in self.WANT]}
            got = R._s_worldle_play_populous(page, "worldle", day)
        finally:
            R._dbg = orig_dbg
            for _n, _fn in saved.items():
                setattr(R, _n, _fn)
        self.assertEqual(got[0], "attempted")
        self.assertTrue(state["submitted"])
        # 4 first-pass drags + a recovery pass; probe re-ran
        # (initial + per-drag re-probes + recovery probe).
        self.assertGreater(len(state["drag_calls"]), 4)
        self.assertGreater(state["probe_calls"], 1)


if __name__ == "__main__":
    unittest.main()
