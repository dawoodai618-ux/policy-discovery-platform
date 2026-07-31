from policy_eval import __version__


def test_eval_version_is_exposed() -> None:
    assert __version__ == "0.0.0"
