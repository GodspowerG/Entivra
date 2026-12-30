"""Per-username login attempts for a single API process."""
from collections import Counter, OrderedDict, deque
from math import ceil
from threading import Lock
from time import monotonic


class LoginGuard:
    def __init__(self, *, clock=monotonic, capacity=10000):
        self.clock = clock
        self.capacity = capacity
        self.failures = OrderedDict()
        self.pending = Counter()
        self.lock = Lock()

    def begin(self, username: str) -> int:
        """Reserve a slot before verification, or return seconds to wait."""
        with self.lock:
            cutoff = self.clock() - 60
            while self.failures and next(iter(self.failures.values()))[-1] <= cutoff:
                self.failures.popitem(last=False)
            times = self.failures.get(username)
            if times:
                while times[0] <= cutoff:
                    times.popleft()
            # Count concurrent checks without holding the lock during hashing.
            if self.pending[username] + (len(times) if times else 0) >= 5:
                return 1 if not times else max(1, ceil(times[0] - cutoff))
            if not times and username not in self.pending:
                if len(self.failures) + len(self.pending) >= self.capacity:
                    return 1
            self.pending[username] += 1
            return 0

    def finish(self, username: str, authenticated: bool | None):
        """Release the reservation. Internal errors do not count as failures."""
        with self.lock:
            self.pending[username] -= 1
            if not self.pending[username]:
                del self.pending[username]
            if authenticated is True:
                self.failures.pop(username, None)
            elif authenticated is False:
                self.failures.setdefault(username, deque()).append(self.clock())
                self.failures.move_to_end(username)
