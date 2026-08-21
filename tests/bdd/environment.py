"""Behave hooks that isolate process-wide engine state between scenarios."""


def before_scenario(_context, _scenario):
    from api.stability.wrapper import _circuit_breaker

    _circuit_breaker.reset()


def after_scenario(_context, _scenario):
    from api.stability.wrapper import _circuit_breaker

    _circuit_breaker.reset()
