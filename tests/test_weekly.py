"""The weekly page data (app/weekly.js) is well formed and ordered."""
import json
import os

from conftest import ROOT


def load_weekly():
    text = open(os.path.join(ROOT, "app", "weekly.js"), encoding="utf-8").read()
    start = text.index("const WEEKLY = ") + len("const WEEKLY = ")
    return json.loads(text[start:text.index(";\nif (typeof module")])


def test_weekly_shape_and_order():
    w = load_weekly()
    weeks = [x["week"] for x in w["weeks"]]
    assert weeks == sorted(weeks, reverse=True)          # newest week first
    for wk in w["weeks"]:
        costs = [c["cost"] for c in wk["worst"]]
        assert costs == sorted(costs, reverse=True)       # costliest first
        assert all(c["confidence"] >= 0.9 for c in wk["worst"])
        assert all(c["coach_call"] != c["engine_call"] for c in wk["worst"])
        assert all(c["coach_call"] == "go" and c["engine_call"] == "go" and c["edge"] >= 0.03 for c in wk["best"])
        # kicking was a real option on every "gutsy" call
        assert all(max(v for k, v in c["wp"].items() if k != "go" and v is not None) >= 0.10 for c in wk["best"])
        # a pick-six is never "converted"
        assert not any(c["converted"] and "INTERCEPTED" in c["what_happened"] for c in wk["best"])


def test_site_has_no_emoji():
    """The app pages carry no emoji (pictographs U+1F000 and up, or U+2600-27BF)."""
    for name in ("index.html", "engine.js", "live.js"):
        text = open(os.path.join(ROOT, "app", name), encoding="utf-8").read()
        bad = [c for c in text if ord(c) >= 0x1F000 or 0x2600 <= ord(c) <= 0x27BF]
        assert not bad, f"{name}: {bad[:5]}"


def test_game_grades_follow_the_rule():
    """A+ exactly when a team made no confident mistakes in the game; a team with
    a confident mistake can never get A+; every grade is a known letter."""
    w = load_weekly()
    assert w["games"], "no games graded"
    for g in w["games"]:
        for tm in (g["away"], g["home"]):
            assert tm["grade"] in {"A+", "A", "B", "C", "D", "F"}
            assert (tm["grade"] == "A+") == (tm["mistakes"] == 0)
            assert tm["calls"] == len(tm["list"])
            assert tm["mistakes"] == sum(c["confident_mistake"] for c in tm["list"])


def test_weekly_game_has_one_answer_per_play():
    """The weekly game: at most 5 plays a week, no repeats; each answer is the
    option with the highest win chance, and only available options count."""
    w = load_weekly()
    assert any(wk["quiz"] for wk in w["weeks"]), "no week has a game"
    for wk in w["weeks"]:
        q = wk["quiz"]
        assert len(q) <= 5
        assert len({x["situation"] + x["team"] for x in q}) == len(q)
        for x in q:
            wp = {k: v for k, v in x["wp"].items() if v is not None}
            assert x["engine_call"] == max(wp, key=wp.get)
            assert x["coach_call"] in ("go", "fg", "punt")
            assert x["situation"].count(" · ") == 2 and "4th & " in x["situation"]


def weekly_rules():
    """The QUIZ_* constants and bins() from the shipped engine/weekly.py, read
    without importing it (importing pulls in scikit-learn, which CI does not install)."""
    import ast
    src = open(os.path.join(ROOT, "engine", "weekly.py"), encoding="utf-8").read()
    keep = [n for n in ast.parse(src).body
            if (isinstance(n, ast.Assign) and any(isinstance(x, ast.Name) and x.id.startswith("QUIZ") or
                                                  isinstance(x, ast.Tuple) and any(getattr(e, "id", "").startswith("QUIZ") for e in x.elts)
                                                  for x in n.targets))
            or (isinstance(n, ast.FunctionDef) and n.name == "bins")]
    ns = {}
    exec(compile(ast.Module(body=keep, type_ignores=[]), "weekly_rules", "exec"), ns)
    return type("Rules", (), ns)


def test_weekly_game_skips_obvious_calls():
    """Read the rule from the shipped engine/weekly.py: no pick is a spot where
    QUIZ_OBVIOUS or more of past coaches already made the engine's call (checked on
    the newest week; a thin week may fall back to obvious ones), at most QUIZ_SAME_CALL picks share an answer, and
    at most one pick per team."""
    weekly = weekly_rules()
    w = load_weekly()
    for wk in w["weeks"]:
        q = wk["quiz"]
        shares = [x["league_share"] for x in q]
        assert all(0 <= s <= 1 for s in shares)
        if not q:
            continue                                     # a week still being played has no game
        calls = [x["engine_call"] for x in q]
        assert max(calls.count(c) for c in set(calls)) <= max(s for _, _, s, _ in weekly.QUIZ_PASSES)
        teams = [x["team"] + x["opp"] for x in q]
        assert len(set(teams)) == len(teams)
    newest = next(wk for wk in w["weeks"] if wk["quiz"])
    assert sum(x["league_share"] < weekly.QUIZ_OBVIOUS for x in newest["quiz"]) >= 3   # most picks pass the strict rule


def test_coach_share_bins_by_hand():
    """4th & 1 at the opponent 15 -> togo bin 0 (1 yard), zone bin 0 (1-20).
    4th & 7 at own 30 (yardline_100 70) -> togo bin 3 (7-10), zone bin 3 (61-80)."""
    weekly = weekly_rules()
    assert weekly.bins(1, 15) == (0, 0)
    assert weekly.bins(7, 70) == (3, 3)
    assert weekly.bins(11, 99) == (4, 4)


def test_weekly_game_skips_decided_games_and_limits_bold_calls():
    """Every pick has a best option inside QUIZ_WP_RANGE (the game is not
    decided), and no week has more bold picks than the loosest pass allows: go from the team's
    own side of the field with 4+ yards to go ("at <own team> N")."""
    rules = weekly_rules()
    lo, hi = rules.QUIZ_WP_RANGE
    for wk in load_weekly()["weeks"]:
        bold = 0
        for x in wk["quiz"]:
            if x.get("pinned"):
                continue                                 # a pin (CONFIG["quiz_pins"]) skips the rules
            best = max(v for v in x["wp"].values() if v is not None)
            assert lo <= best <= hi, (wk["week"], x["situation"])
            togo = int(x["situation"].split("4th & ")[1].split(" ")[0])
            bold += x["engine_call"] == "go" and (" at " + x["team"] + " ") in x["situation"] and togo >= 4
        assert bold <= max(b for _, b, _, _ in rules.QUIZ_PASSES), wk["week"]


def test_weekly_game_carries_the_real_score():
    """The score shown is the real one: offense score minus defense score equals
    the situation's up/down/tied text."""
    for wk in load_weekly()["weeks"]:
        for x in wk["quiz"]:
            a, b = x["score"]
            sc = x["situation"].split(" " + chr(183) + " ")[1]
            want = "tied" if a == b else (f"{x['team']} up {a - b}" if a > b else f"{x['team']} down {b - a}")
            assert sc == want, (sc, want)


def test_quiz_pin_takes_the_latest_matching_play():
    """CONFIG["quiz_pins"]: game, team, yards to go and the coach's call pick the
    play; with two matches the later one (higher play_id) wins; "qtr" narrows it.
    Rows by hand: 10 and 30 match; 20 is a punt; 40 is the other team."""
    import ast
    import pandas as pd
    src = open(os.path.join(ROOT, "engine", "weekly.py"), encoding="utf-8").read()
    fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "pinned")
    g = pd.DataFrame({"game_id": ["G"] * 4, "posteam": ["DAL", "DAL", "DAL", "PHI"],
                      "ydstogo": [1, 1, 1, 1], "choice": ["go", "punt", "go", "go"],
                      "qtr": [1, 2, 4, 4], "play_id": [10, 20, 30, 40]}, index=[5, 6, 7, 8])
    for pin, want in [({"game_id": "G", "team": "DAL", "togo": 1, "call": "go"}, [7]),
                      ({"game_id": "G", "team": "DAL", "togo": 1, "call": "go", "qtr": 1}, [5]),
                      ({"game_id": "G", "team": "DAL", "togo": 2, "call": "go"}, []),
                      ({"game_id": "X", "team": "DAL", "togo": 1, "call": "go"}, [])]:
        ns = {"CONFIG": {"quiz_pins": [pin]}}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), "pinned", "exec"), ns)
        assert ns["pinned"](g) == want, pin


def test_every_finished_week_has_five_plays():
    """A week has no game until every game is played (shown Tuesday), then five plays."""
    weeks = load_weekly()["weeks"]
    assert all(len(w["quiz"]) in (0, 5) for w in weeks)
    assert all(len(w["quiz"]) == 5 for w in weeks[1:])


def test_week_in_progress_does_not_hide_finished_weeks():
    """1.4.9 bug: the newest week has no plays until Tuesday, and the app showed
    "No game this week yet" for the whole Play tab because it checked only
    weeks[0]. The empty message must depend on the playable weeks."""
    html = open(os.path.join(ROOT, "app", "index.html"), encoding="utf-8").read()
    start = html.index("// ---------- the weekly game")
    block = html[start:html.index("No game this week yet", start)]
    assert "weeks[0].quiz" not in block
    assert "if (!playable.length)" in block
    data = load_weekly()
    assert any(len(w["quiz"]) == 5 for w in data["weeks"])
