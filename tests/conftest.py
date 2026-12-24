"""Keep import-time schema setup out of the user's database, including collection."""

import os
from tempfile import TemporaryDirectory

_collection_store = TemporaryDirectory(prefix="atlas-pytest-")
os.environ["ATLAS_DATA"] = _collection_store.name


def pytest_unconfigure(config):
    _collection_store.cleanup()
