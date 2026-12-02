# SPDX-License-Identifier: GPL-3.0-or-later
"""Real message implementation and the same final report boundary in small tests."""
import importlib
from pathlib import Path
import sys
import types


def load_messages(root=None):
    root = Path(root or Path(__file__).resolve().parents[1])
    name = '_ac9_message_fixture'
    if name not in sys.modules:
        package = types.ModuleType(name)
        package.__path__ = [str(root)]
        sys.modules[name] = package
    return importlib.import_module(name + '.messages')


def report_sink(messages, entries, *, text_only=False):
    def report(kinds, value):
        text = messages.render(value, report=True)
        entries.append(text if text_only else (kinds, text))
    return report
