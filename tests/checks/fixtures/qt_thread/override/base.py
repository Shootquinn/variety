"""TA-10 [override], module 1 of 2: a `threading.Thread` target calls `self.check()`. The
subclass of `sub.py` overrides `check`. The target also calls `self._gather()`, a base method
whose body is `raise NotImplementedError`: it is a worker function (S19; a subclass that
does not override it runs the base body on the thread). Never imported."""

import threading


class Base:
    def begin(self):
        threading.Thread(target=self._check_all).start()

    def _check_all(self):
        self._gather()
        return self.check()

    def check(self):
        return True

    def _gather(self):
        raise NotImplementedError()
