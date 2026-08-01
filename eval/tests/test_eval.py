from policy_eval import __version__


def test_eval_version_is_exposed() -> None:
    # Bumped from the M0 skeleton (0.0.0) now that the two-tier harness + gate spine land.
    assert __version__ == "0.1.0"
