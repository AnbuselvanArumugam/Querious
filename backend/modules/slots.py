"""A firm limit on how many session processes run at once."""

import threading
import time
from collections.abc import Callable

from modules.errors import AppError


class Slots:
    WAIT_SECONDS = 20

    def __init__(self, count: int, free_one: Callable[[], None]):
        self._free = threading.Semaphore(count)
        self._free_one = free_one  # asks an idle session to give up its slot

    def take(self):
        deadline = time.monotonic() + self.WAIT_SECONDS
        while not self._free.acquire(blocking=False):
            self._free_one()
            if self._free.acquire(timeout=0.1):
                return
            if time.monotonic() > deadline:
                raise AppError("server_busy", "The server is busy with other sessions.",
                               "Wait a moment, then try again.", 503)

    def give_back(self):
        self._free.release()
