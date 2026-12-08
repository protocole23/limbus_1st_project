import json

from validation.validate import CASES_DIR, run


def test_wiki_examples_and_self_check_pass():
    rep = run([CASES_DIR / "wiki_examples.json"])
    assert rep.results and all(r.ok for r in rep.results), [r for r in rep.results if not r.ok]


def test_observed_case_format_runs(tmp_path):
    data = json.loads((CASES_DIR / "observed_example.json").read_text(encoding="utf-8"))
    for c in data["cases"]:
        c.pop("example", None)
    f = tmp_path / "obs.json"
    f.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    rep = run([f], include_self_check=False)
    kinds = {r.kind for r in rep.results}
    assert kinds == {"clash_forecast", "damage"}
    assert rep.calibration and rep.calibration["n"] == 1


def test_eval_suites_save_and_compare(tmp_path):
    from agent.policy import make_greedy, make_random
    from evaluation.performance import compare_files, run_suites, save_results
    suites = {"거울": {"scenario": "mirror"}, "실제적": {"scenario": "encounter"}}
    res = run_suites({"계산기 탐욕": make_greedy, "무작위": make_random}, episodes=12, suites=suites,
                     workers=1, verbose=False)
    f = tmp_path / "r.json"
    save_results(res, f)
    lines = compare_files(f, f)
    assert any("+0.0%p" in x for x in lines)
    r = res["suites"]["거울"]["reports"]["계산기 탐욕"]
    assert 0 <= r.win_ci[0] <= r.win_rate <= r.win_ci[1] <= 1


def test_parallel_matches_serial():
    from agent.policy import make_random
    from evaluation.performance import evaluate_parallel
    a = evaluate_parallel({"scenario": "mirror"}, make_random, 40, seed=3, workers=1)
    b = evaluate_parallel({"scenario": "mirror"}, make_random, 40, seed=3, workers=2)
    assert [(e.seed, e.result, e.turns) for e in a] == [(e.seed, e.result, e.turns) for e in b]
