"""Small, process-local caches for immutable, shared course inputs only."""

import threading
import time
from collections import OrderedDict


class RecentResults:
    def __init__(self, seconds=30, limit=128):
        self.seconds = seconds
        self.limit = limit
        self.lock = threading.Lock()
        self.items = OrderedDict()

    def get(self, key):
        with self.lock:
            now = time.monotonic()
            while self.items and next(iter(self.items.values()))[0] <= now:
                self.items.popitem(last=False)
            entry = self.items.get(key)
            return entry[1] if entry else None

    def put(self, key, result):
        with self.lock:
            self.items[key] = (time.monotonic() + self.seconds, result)
            self.items.move_to_end(key)
            while len(self.items) > self.limit:
                self.items.popitem(last=False)
