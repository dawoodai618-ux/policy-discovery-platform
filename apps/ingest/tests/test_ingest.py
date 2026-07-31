from policy_ingest import __version__


def test_ingest_version_is_exposed() -> None:
    assert __version__ == "0.0.0"
