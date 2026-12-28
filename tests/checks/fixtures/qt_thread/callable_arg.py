"""TA-10 [callable_arg] (audit discovery (iv)): the first argument of a `.list(` call is a
function of `variety/core/thumbs.py`, bare or inside `functools.partial`. A bound method and
a lambda are one hit each. Never imported."""

import functools

from variety.core import thumbs as core_thumbs


class Window:
    def read_rows(self):
        return []

    def bad_method(self, loader):
        loader.list(self.read_rows)  # hit: loader.list

    def bad_lambda(self, loader):
        loader.list(lambda: [])  # hit: loader.list

    def good(self, loader, folder):
        loader.list(functools.partial(core_thumbs.list_downloads, folder))
