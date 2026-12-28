# SPDX-License-Identifier: GPL-3.0-or-later
"""The reason and the log a failed stage names (seen 2026-12-24: the screen named a stdout.txt that was never made)."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

SPEC = importlib.util.spec_from_file_location('stage_failure', Path(__file__).parents[1] / 'core/stage_failure.py')
SF = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SF)


class StageFailure(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.job = Path(tmp.name)
        self.sd = self.job / 's1'
        self.sd.mkdir()

    def record(self, **row):
        (self.sd / 'session_failure.json').write_text(json.dumps(row), encoding='utf-8')

    def test_a_solver_that_ended_before_the_job_says_its_own_reason(self):
        self.record(process_code=1, receipt=None, status={'phase': 'poisoned', 'message': 'wrong engine'})
        self.assertEqual(SF.reason(self.sd), (1, 'wrong engine'))
        self.assertEqual(SF.log_path(self.sd, self.job), str(self.sd / 'session_failure.json'))

    def test_the_jobs_own_message_comes_first(self):
        self.record(process_code=1, receipt={'message': 'job'}, status={'message': 'solver'})
        self.assertEqual(SF.reason(self.sd), (1, 'job'))

    def test_a_running_status_without_a_message_gives_no_reason(self):
        self.record(process_code=3221225477, receipt=None, status={'phase': 'running'})
        self.assertEqual(SF.reason(self.sd), (3221225477, None))

    def test_nothing_or_a_broken_record(self):
        self.assertEqual(SF.reason(self.sd), (None, None))
        self.assertEqual(SF.log_path(self.sd, self.job), self.sd)
        for text in ('{', '[]', '{"receipt": "x"}'):
            (self.sd / 'session_failure.json').write_text(text, encoding='utf-8')
            self.assertEqual(SF.reason(self.sd), (None, None))

    def test_the_log_named_has_something_in_it(self):
        (self.sd / 'stdout.txt').write_text('')
        (self.job / 'solver_stdout.txt').write_text('trace')
        self.assertEqual(SF.log_path(self.sd, self.job), str(self.job / 'solver_stdout.txt'))
        (self.sd / 'stdout.txt').write_text('trace')
        self.assertEqual(SF.log_path(self.sd, self.job), str(self.sd / 'stdout.txt'))


if __name__ == '__main__':
    unittest.main()
