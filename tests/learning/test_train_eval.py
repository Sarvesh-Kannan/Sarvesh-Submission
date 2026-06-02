from app.learning.train_eval import run_experiment


def test_experiment_reports_curve_and_improvement(tmp_path):
    res = run_experiment(n_train=8, n_holdout=4, seed=3,
                         metrics_dir=tmp_path / "metrics")
    curve = res["curve"]                     # list of {"k":int,"avg_edit_distance":float}
    assert curve[0]["k"] == 0
    assert len(curve) == 9                    # k = 0..8
    # learning helps: after training on all, burden is below the no-learning baseline
    assert res["after"] <= res["before"]
    assert res["after"] < res["before"]       # strictly improves on this synthetic policy
    # monotonic non-increasing (more data never increases burden here)
    dists = [pt["avg_edit_distance"] for pt in curve]
    assert all(dists[i + 1] <= dists[i] + 1e-9 for i in range(len(dists) - 1))
    # artifacts written
    assert (tmp_path / "metrics" / "curve.csv").exists()
    assert (tmp_path / "metrics" / "summary.json").exists()


def test_safety_preserved_after_learning(tmp_path):
    # The held-out submissions after learning must still contain every MISSING flag
    res = run_experiment(n_train=6, n_holdout=3, seed=5,
                         metrics_dir=tmp_path / "m")
    assert res["safety_flags_preserved"] is True
