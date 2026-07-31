import policy_schema
from policy_api import __version__


def test_api_version_is_exposed() -> None:
    assert __version__ == "0.0.0"


def test_api_can_import_shared_schema() -> None:
    # Proves the uv workspace cross-package dependency (api -> schema) resolves.
    assert policy_schema.__version__ == "0.0.0"
