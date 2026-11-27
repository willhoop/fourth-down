"""The one configuration block.

Everything that changes over time lives here: the seasons used, the rule era,
the hold-out split, and the modelling knobs. A new season or a new kickoff rule
is a single edit here followed by `py engine/fit_models.py`.
"""

CONFIG = {
    # ---- engine version (must equal the newest CHANGELOG entry) ----
    "version": "1.4.11",

    # ---- data ----
    # nflverse play-by-play, one parquet per season, from
    # https://github.com/nflverse/nflverse-data/releases/tag/pbp
    "seasons": list(range(2014, 2026)),
    "raw_dir": "data/raw",
    # raw_dir is filled by engine/download_data.py inside a GitHub runner (the
    # "Rebuild model" and "Weekly calls" workflows). Nothing is kept on the owner's PC.
    "pbp_url": "https://github.com/nflverse/nflverse-data/releases/download/pbp/play_by_play_{season}.parquet",

    # Validation: fit on these seasons, score on the rest. The shipped model is
    # then refit on every season.
    "holdout_seasons": [2024, 2025],

    # ---- rule era ----
    # Rules that change the value of a score (kickoff touchback spot, dynamic
    # kickoff) are measured from this season only. 2025 = touchback at the 35.
    "rules_season": 2025,
    # Touchdown = 6, then the scoring team takes the extra point or the 2-point
    # try, whichever gives it the better win chance. Rates are measured from
    # these seasons on (the PAT moved to the 15 in 2015).
    "touchdown_points": 6,
    "try_seasons_from": 2015,
    # Overtime: a tie at the end of regulation is worth 0.5 plus the better
    # team's edge, fit on every overtime game in the data (ties count 0.5).
    # Since 2022 (playoffs) and 2025 (regular season) both teams get the ball,
    # so the coin toss no longer decides much; team strength still does.
    # 4th & 1 precision (Lopez 2020, tracking data 2017-19): teams that went
    # were 0.70 yd from the line, teams that kicked 0.98 yd; the average
    # recorded "1" is about 0.85 yd. "Inches" and "a full yard" in the app,
    # and the grader's correction for this selection, shift the distance the
    # conversion model sees by (true distance - 0.85).
    "short_yardage": {"mean_true": 0.85, "went": 0.70, "kicked": 0.98,
                      "inches": 0.35, "full_yard": 1.0},
    # Missed field goal: ball goes to the opponent at the spot of the kick
    # (line of scrimmage + 7), or their 20 if that is closer to their goal.
    "fg_snap_to_spot": 7,
    "fg_distance_add": 17,       # kick distance = yardline_100 + 17
    "missed_fg_min_spot": 20,
    # Longest attempt in the 2014-2025 data (70 yd). The make curve is not
    # trusted past the data, so longer kicks are "out of range".
    "fg_max_distance": 70,
    "fg_long_from": 55,          # past this distance the make curve bends down faster (hinge term, 1.4.0)
    "ot_max_possessions": 12,    # playoff overtime cannot end in a tie: value up to this many possessions
    # Fair-catch kick (NFL Rule 11-4-3): after a fair catch the receiving team
    # may try a free-kick field goal from the catch spot (place or drop kick,
    # no rush, kick distance = spot + 10). If time expires during the punt, it is
    # an untimed down. The engine lets the opponent take it when this many
    # seconds or fewer remain after the punt (about one play's worth).
    "fair_catch_kick_window": 10,
    # "Clock running" (Call tab option): seconds from the 3rd-down snap to the
    # 4th-down snap with the clock running, last 3 minutes of a half, 2023-2025
    # (n = 654): 25th percentile (hurry) and 75th (burn). Median outside: 40 s.
    "presnap_runoff": [7, 38],
    # With the team-strength factor off, "an even matchup" means equal teams, so
    # the home team still gets home-field advantage: the average betting line for
    # the home team since this season (it has shrunk from ~2.5 to ~1.75 points).
    # Without it, a line of 0 at home would mean the home team is the weaker one.
    "home_edge_seasons_from": 2021,
    # A call whose margin is under this many WP points is shown as a toss-up.
    "tossup_margin": 0.01,

    # ---- win-probability model (gradient-boosted trees) ----
    "wp_trees": {
        "max_iter": 250,
        "learning_rate": 0.08,
        "max_leaf_nodes": 31,
        "min_samples_leaf": 200,
        "l2_regularization": 1.0,
    },

    # ---- kicker effect (empirical Bayes shrinkage) ----
    # Candidate prior SDs (accuracy, range) on the logit scale; the fit picks
    # the pair with the best hold-out log loss. (0, 0) = no kicker effect.
    "kicker_prior_grid": [[sa, sb] for sa in (0.0, 0.1, 0.2, 0.3, 0.4, 0.6)
                          for sb in (0.0, 0.05, 0.1, 0.2, 0.3)],
    # Replacement level (nflWAR rule, Yurko et al. 2019): in each season, rank
    # kickers by attempts; kicks by anyone outside the top 32 form one pooled
    # replacement curve. The fringe-career rule is kept as a sensitivity check.
    "replacement": {"rank_cutoff": 32},
    "replacement_fringe": {"max_attempts": 50, "first_season_min": 2015, "last_season_max": 2024},
    # Kickers listed in the app: at least this many attempts in these seasons.
    "kicker_list_seasons": [2024, 2025],
    "kicker_list_min_attempts": 10,
    "kicker_grade_min_attempts": 30,

    # ---- weather / stadium ----
    "precip_words": ["rain", "snow", "shower", "drizzle", "sleet", "flurr", "storm"],
    # Stadiums at high altitude (feet above sea level).
    "altitude_stadiums": {
        "DEN_HOME": 5280,    # Denver home games
        "Azteca": 7350,      # Estadio Azteca, Mexico City
    },
    "cold_threshold_f": 50,  # temperature below this counts as cold

    # ---- punt / gain distributions ----
    "quantiles": 20,         # points used to summarise each outcome distribution
    "togo_buckets": [1, 2, 4, 7, 11, 100],   # left edges: 1, 2-3, 4-6, 7-10, 11+
    "punt_bin_width": 5,     # yardline bins for punt results

    # ---- coach grading ----
    # Decisions graded: every 4th down called by a current head coach in these
    # seasons. 2026 is out of sample for the model (fit on `seasons`).
    "grade_seasons": list(range(2014, 2027)),
    "current_season": 2026,
    # Weekly game: plays to put in that week's five whatever the usual rules
    # say (engine/weekly.py quiz()). Match: game, team, yards to go, coach's
    # call; several matches -> the latest in the game. Optional "qtr" narrows it.
    "quiz_pins": [
        {"game_id": "2026_12_PHI_DAL", "team": "DAL", "togo": 1, "call": "go"},
    ],
    # The source misspells one name; display the correct one.
    "coach_aliases": {"Klint Kubliak": "Klint Kubiak"},
    # "Recent" view of the coach grades: only calls from this season on, so a
    # long career is not judged by an earlier era's norms. 2021: coaches' go
    # rates had settled at ~20-24% (13% through 2017), the 17-game season began,
    # and a coach has ~300 graded calls by now, enough for a stable grade.
    "recent_from": 2021,
    # No letter grade below this many games as head coach in the data.
    "grade_min_games": 17,
    # The graded engine uses every factor: the coach knows his kicker, the
    # weather and the matchup.
    "grade_toggles": {"weather": True, "stadium": True, "spread": True, "kicker": True},
    "bootstrap_draws": 2000,      # resamples of a coach's calls for his CI
    # Whole-pipeline bootstrap (engine/bootstrap.py): replicate models, each
    # refit on games resampled with replacement.
    "bootstrap_models": 20,
    "bootstrap_seed": 2026,
    # A call counts as a confident mistake only when at least this share of
    # replicates rank another option above the coach's.
    "confident_share": 0.9,

    # ---- prospect theory (engine/fit_prospect.py) ----
    # Fits coaches' calls to prospect theory (Tversky & Kahneman 1992) with the
    # engine as the "computer", after Whittaker (2026). Each option is a gamble
    # measured from the punt's WP (the field goal's when there is no punt), in
    # units of 5 WP points. Overtime is left out.
    "prospect": {
        "seasons": list(range(2014, 2027)),
        "unit_wp": 0.05,
        "holdout": [2024, 2025],       # scored, never fit, in the hold-out test
        "eras": [[2014, 2017], [2018, 2021], [2022, 2025]],
        "bootstrap_reps": 100,         # game-resampled refits for the league CI
        "seed": 2026,
        "min_decisions": 100,          # fewer: shown, marked "few calls"
        "lab_lambda": 2.25,            # Tversky & Kahneman (1992) median
    },

    # ---- heatmap ----
    "map_max_togo": 15,
}
