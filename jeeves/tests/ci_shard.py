"""In-process shard for build-jeeves. Keeps the runner command line short."""
import os


def pytest_collection_modifyitems(config, items):
    mod = int(os.environ.get("JEEVES_PYTEST_SHARD_MOD", "1") or "1")
    if mod <= 1:
        return
    shard = int(os.environ.get("JEEVES_PYTEST_SHARD", "0"))
    items[:] = [item for i, item in enumerate(items) if i % mod == shard]
