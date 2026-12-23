"""Isolate geometry unit tests. CLI and authorization tests use the actual reservation."""
from contextlib import ExitStack
from unittest.mock import patch


def setUpModule():
    global stack
    stack = ExitStack()
    stack.enter_context(patch("guard.require_inputs"))
    stack.enter_context(patch("guard.require_layout"))


def tearDownModule():
    stack.close()
