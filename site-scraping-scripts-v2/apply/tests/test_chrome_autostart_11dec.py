"""The apply Chrome starts by itself when it is needed (11 Dec). Nothing here starts a real Chrome."""
import sys
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE), str(HERE.parent)]

import apply  # noqa: E402


class _Popen:
    calls = []

    def __init__(self, args, **kw):
        _Popen.calls.append(args)


def _run(cdp, alive_answers, wait=5):
    _Popen.calls = []
    answers = iter(alive_answers)
    with patch.object(apply, "cdp_alive", side_effect=lambda c=None: next(answers, alive_answers[-1])), \
         patch.object(apply.subprocess, "Popen", _Popen), \
         patch.object(apply.sys, "platform", "darwin"), \
         patch.object(apply.time, "sleep", lambda s: None), \
         patch.object(apply, "ensure_window", lambda c: True):
        return apply.ensure_apply_chrome(cdp, wait=wait), list(_Popen.calls)


def test_apply_chrome_is_started_when_it_is_not_running():
    ok, calls = _run(apply.CDP, [False, False, True])
    assert ok is True
    assert len(calls) == 1, calls
    cmd = calls[0]
    assert "--remote-debugging-port=9224" in cmd
    assert f"--user-data-dir={apply.CHROME_PROFILE}" in cmd


def test_apply_chrome_is_left_alone_when_already_running():
    ok, calls = _run(apply.CDP, [True])
    assert ok is True and calls == []


def test_a_chrome_on_another_port_is_never_started():
    ok, calls = _run("http://127.0.0.1:9240", [False])
    assert ok is False and calls == []


def test_gives_up_when_chrome_never_answers():
    ok, calls = _run(apply.CDP, [False], wait=0.3)
    assert ok is False and len(calls) == 1
