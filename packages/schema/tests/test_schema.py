from policy_schema import __version__


def test_schema_version_is_exposed() -> None:
    assert __version__ == "0.0.0"
