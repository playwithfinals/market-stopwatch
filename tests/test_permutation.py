import numpy as np

from stopwatch.curves import detect_p, null_false_alarm_rate, permutation_pvalues


def test_permutation_p_is_small_when_release_clearly_stands_out():
    """TOY: every release has 10x the activity of its twins at every horizon."""
    X = np.zeros((20, 3, 2))
    X[:, 0, :] = 10.0
    X[:, 1:, :] = 1.0
    out = permutation_pvalues(X, n_perm=1000, seed=0)
    assert out["n_events"] == 20 and max(out["p"]) < 0.01


def test_permutation_p_is_large_when_all_three_days_look_alike():
    rng = np.random.default_rng(3)
    X = rng.poisson(20, size=(30, 3, 2)).astype(float)  # TOY: exchangeable by construction
    out = permutation_pvalues(X, n_perm=2000, seed=1)
    assert min(out["p"]) > 0.02


def test_permutation_null_is_calibrated():
    """Over many exchangeable TOY datasets, p <= 0.05 should happen about 5% of the time."""
    rng = np.random.default_rng(7)
    hits = 0
    for k in range(200):
        X = rng.poisson(15, size=(25, 3, 1)).astype(float)
        hits += permutation_pvalues(X, n_perm=199, seed=k)["p"][0] <= 0.05
    assert 0.01 <= hits / 200 <= 0.12


def test_detect_p_needs_a_run():
    hz = [1, 10, 100, 1000]
    assert detect_p([0.5, 0.01, 0.02, 0.03], hz, 3) == 10
    assert detect_p([0.01, 0.5, 0.01, 0.01], hz, 3) is None


def test_null_false_alarm_rate_is_small_for_exchangeable_days_and_empty_input_is_safe():
    """TOY: three exchangeable days per release (no news effect at all)."""
    rng = np.random.default_rng(11)
    X = rng.poisson(30, size=(30, 3, 5)).astype(float)
    out = null_false_alarm_rate(X, [1, 10, 100, 1000, 10000], 3, n_sims=60, n_boot=100, seed=0)
    assert out["n_events"] == 30 and 0.0 <= out["rate"] <= 0.25
    assert null_false_alarm_rate(np.empty((0, 3, 5)), [1] * 5, 3, 5, 10, 0) == {
        "n_events": 0,
        "rate": None,
    }
