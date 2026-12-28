# SPDX-License-Identifier: GPL-3.0-or-later
"""What a stage that left no run_log.json wrote about its end: the reason, and a file that is really there to read."""
import json
import os


def reason(sd):
    """(process code, message) from the kept solver's session_failure.json; (None, None) without one. The message is
    the job's own, or the solver's when it ended before it took the job (then there is no stdout.txt at all)."""
    try:
        with open(os.path.join(sd, 'session_failure.json'), encoding='utf-8') as f:
            row = json.load(f)
        code = row.get('process_code')
        for part in ('receipt', 'status'):
            message = (row.get(part) or {}).get('message')
            if message:
                return code, str(message)
        return code, None
    except (OSError, ValueError, AttributeError):
        return None, None


def log_path(sd, job_dir):
    """The file to name in a failure line: the first one with something in it, else the stage's folder."""
    for path in (os.path.join(sd, 'stdout.txt'), os.path.join(sd, 'session_failure.json'),
                 os.path.join(job_dir, 'solver_stdout.txt')):
        try:
            if os.path.getsize(path):
                return path
        except OSError:
            pass
    return sd
