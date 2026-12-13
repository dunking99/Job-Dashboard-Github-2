"""
=====================================================================
PIECE 3.2  -  CHAPTER 3: TAILORING
REQUIREMENT: one place that talks to a language model, with call counting
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python llm_adapter.py --demo     |     python llm_adapter.py --selftest
Depends on: nothing
=====================================================================
"""

import datetime
import json
import os
import re
import sqlite3
import sys
import time
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
ENV_FILE = HERE / ".env"          # keys live here, next to this file, never in code
USAGE_DB = HERE / "llm_usage.sqlite"
LOG_FILE = HERE / "llm_calls.log"

DEFAULT_DAILY_LIMIT = 100
TIMEOUT_SECONDS = 60
RETRY_WAIT_SECONDS = 2

# Settings are read ONLY from these names. No provider, URL, model or key is
# written anywhere in this file.
SETTING_NAMES = ["LLM_PROVIDER", "LLM_BASE_URL", "LLM_MODEL", "LLM_API_KEY", "LLM_DAILY_CALL_LIMIT"]

# Test hook: if this is set, it is used instead of requests.post, so the
# self-test can run with no network at all.
_http_post = None


class LLMConfigError(RuntimeError):
    """A setting is missing or wrong. The message says which one and where."""


class QuotaReached(RuntimeError):
    """The daily call limit has been reached. Nothing was sent."""


class BadModelReply(RuntimeError):
    """The model would not give back usable JSON after one retry."""


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
def _read_env_file(path):
    """Very small .env reader: KEY=VALUE lines, # comments, optional quotes."""
    out = {}
    p = Path(path)
    if not p.exists():
        return out
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        val = val.strip().strip('"').strip("'")
        if key.strip():
            out[key.strip()] = val
    return out


def _collect_settings(environ=None):
    """Real environment variables win; the .env file fills the gaps."""
    env = dict(os.environ if environ is None else environ)
    for key, val in _read_env_file(ENV_FILE).items():
        env.setdefault(key, val)
    limit = env.get("LLM_DAILY_CALL_LIMIT", "")
    try:
        limit_int = int(limit) if str(limit).strip() else DEFAULT_DAILY_LIMIT
    except ValueError:
        raise LLMConfigError("LLM_DAILY_CALL_LIMIT is '%s' but it must be a whole number. "
                             "Put it in the .env file next to llm_adapter.py." % limit)
    return {
        "provider": str(env.get("LLM_PROVIDER", "")).strip().lower(),
        "base_url": str(env.get("LLM_BASE_URL", "")).strip(),
        "model": str(env.get("LLM_MODEL", "")).strip(),
        "api_key": str(env.get("LLM_API_KEY", "")).strip(),
        "daily_limit": limit_int,
    }


_SETTINGS_CACHE = None


def get_settings():
    global _SETTINGS_CACHE
    if _SETTINGS_CACHE is None:
        _SETTINGS_CACHE = _collect_settings()
    return _SETTINGS_CACHE


def reset_settings():
    """Forget the cache (used after the .env file changes, and by the self-test)."""
    global _SETTINGS_CACHE
    _SETTINGS_CACHE = None


def check_settings(s=None):
    """Raise a clear error if a needed setting is missing."""
    s = s or get_settings()
    where = "the .env file next to llm_adapter.py, or as a Windows environment variable"
    if s["provider"] == "":
        raise LLMConfigError("LLM_PROVIDER is not set. Set it to 'fake' or 'openai_compatible' in %s." % where)
    if s["provider"] not in ("fake", "openai_compatible"):
        raise LLMConfigError("LLM_PROVIDER is '%s' but it must be 'fake' or 'openai_compatible' (see %s)."
                             % (s["provider"], where))
    if s["provider"] == "openai_compatible":
        for name, val in [("LLM_BASE_URL", s["base_url"]), ("LLM_MODEL", s["model"]), ("LLM_API_KEY", s["api_key"])]:
            if not val:
                raise LLMConfigError("%s is not set. Put it in %s. Without it this piece cannot call the model."
                                     % (name, where))
    return s


# ---------------------------------------------------------------------------
# Call counting and logging
# ---------------------------------------------------------------------------
def _connect():
    conn = sqlite3.connect(str(USAGE_DB))
    conn.execute("CREATE TABLE IF NOT EXISTS llm_calls(day TEXT PRIMARY KEY, calls INTEGER)")
    conn.commit()
    return conn


def calls_today(conn=None):
    conn = conn or _connect()
    row = conn.execute("SELECT calls FROM llm_calls WHERE day = ?", (_today(),)).fetchone()
    conn.close()
    return int(row[0]) if row else 0


def _today():
    return datetime.date.today().isoformat()


def _bump_today(conn):
    n = calls_today(conn)
    conn.execute("INSERT INTO llm_calls(day, calls) VALUES(?, ?) "
                 "ON CONFLICT(day) DO UPDATE SET calls = ?", (_today(), n + 1, n + 1))
    conn.commit()
    return n + 1


def _guard_quota(conn, limit):
    """Stop BEFORE calling the outside service if today's limit is used up."""
    used = calls_today(conn)
    remaining = max(0, limit - used)
    if used >= limit:
        raise QuotaReached("Daily LLM call limit reached (%d of %d used today, %s). "
                           "Raise LLM_DAILY_CALL_LIMIT in the .env file or wait for tomorrow."
                           % (used, limit, _today()))
    return remaining


def _log(ok, chars_in, chars_out, detail):
    """One line per call. Never the prompt text (it may contain personal details),
    never the key. Only sizes and whether it worked."""
    line = "%s | ok=%s | chars_in=%d | chars_out=%d | %s\n" % (
        datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "yes" if ok else "no",
        chars_in, chars_out, detail)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as fh:
            fh.write(line)
    except OSError:
        pass  # logging must never stop the work


# ---------------------------------------------------------------------------
# The one function other pieces use
# ---------------------------------------------------------------------------
def generate(prompt, system="", max_tokens=1200):
    """Return the model's text. Raises LLMConfigError / QuotaReached on problems."""
    s = check_settings()
    conn = _connect()
    remaining = _guard_quota(conn, s["daily_limit"])
    try:
        if s["provider"] == "fake":
            text = "FAKE REPLY: " + prompt[:80]
            _log(True, len(prompt), len(text), "provider=fake")
            return text

        # provider 'openai_compatible': a plain chat-completions style HTTP call
        url = s["base_url"].rstrip("/") + "/chat/completions"
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        payload = {"model": s["model"], "messages": messages, "max_tokens": max_tokens, "temperature": 0.2}
        headers = {"Content-Type": "application/json", "Authorization": "Bearer " + s["api_key"]}
        post = _http_post or requests.post

        attempts = 0
        last_error = ""
        while attempts < 3:
            attempts += 1
            try:
                resp = post(url, headers=headers, json=payload, timeout=TIMEOUT_SECONDS)
                status = getattr(resp, "status_code", 200)
                if status in (429, 500, 502, 503, 504) and attempts < 3:
                    last_error = "http %s" % status
                    time.sleep(RETRY_WAIT_SECONDS * attempts)   # wait, then try again
                    continue
                if status >= 400:
                    raise RuntimeError("the model service returned http %s" % status)
                data = resp.json()
                text = data["choices"][0]["message"]["content"]
                _bump_today(conn)
                _log(True, len(prompt), len(text), "attempts=%d remaining_after=%d"
                     % (attempts, max(0, remaining - 1)))
                print("llm_adapter: %d call(s) used today, %d left before the limit."
                      % (calls_today(conn), max(0, s["daily_limit"] - calls_today(conn))))
                return text
            except Exception as exc:
                if attempts >= 3:
                    _log(False, len(prompt), 0, "attempts=%d last_error=%s" % (attempts, str(exc)[:120]))
                    raise RuntimeError("LLM call failed after %d attempt(s): %s" % (attempts, exc))
                last_error = str(exc)[:120]
                time.sleep(RETRY_WAIT_SECONDS * attempts)
        raise RuntimeError("LLM call failed: " + last_error)
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# JSON helper
# ---------------------------------------------------------------------------
def _extract_json_object(text):
    """Pull the first balanced {...} out of messy model text. Returns None if none."""
    if not text:
        return None
    start = text.find("{")
    while start != -1:
        depth, in_str, esc = 0, False, False
        for i in range(start, len(text)):
            ch = text[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    blob = text[start:i + 1]
                    try:
                        return json.loads(blob)
                    except ValueError:
                        break
        start = text.find("{", start + 1)
    return None


def generate_json(prompt, system="", schema_keys=()):
    """Ask for JSON, pull the first object out, check the keys, retry once."""
    ask = prompt + "\n\nReply with ONE JSON object only, with exactly these keys: " \
          + ", ".join(schema_keys) + "."
    reply = generate(ask, system)
    obj = _extract_json_object(reply)
    if not isinstance(obj, dict) or not all(k in obj for k in schema_keys):
        bad = reply[:400]
        reply2 = generate("Your last reply was not valid JSON. Here is what you sent:\n" + bad
                          + "\n\nTry again. " + ask, system)
        obj = _extract_json_object(reply2)
        if not isinstance(obj, dict) or not all(k in obj for k in schema_keys):
            raise BadModelReply("the model did not return a JSON object with the keys: "
                                + ", ".join(schema_keys))
    return obj


# ---------------------------------------------------------------------------
# Demo and self-test
# ---------------------------------------------------------------------------
def demo():
    print("PIECE 3.2 - demo (uses provider 'fake', no network, no key)")
    os.environ["LLM_PROVIDER"] = "fake"
    reset_settings()
    s = get_settings()
    print("Settings found: provider=%s, daily limit=%d" % (s["provider"], s["daily_limit"]))
    out = generate("Write one sentence about Excel skills.")
    print("Reply:", out)
    print("Calls used today: %d" % calls_today())
    print("Calls so far this process logged in %s" % LOG_FILE.name)
    print("If you had a real service you would set LLM_PROVIDER, LLM_BASE_URL, LLM_MODEL and "
          "LLM_API_KEY in a .env file next to this file. Nothing is written in the code.")


class _FakeResponse:
    """Stands in for a requests.Response, so tests need no network."""

    def __init__(self, status=200, content=""):
        self.status_code = status
        self._content = content

    def json(self):
        return {"choices": [{"message": {"content": self._content}}]}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError("http %s" % self.status_code)


def selftest():
    global _http_post, USAGE_DB, LOG_FILE
    tmp = HERE / "_p32_tmp"
    tmp.mkdir(exist_ok=True)
    saved_db, saved_log = USAGE_DB, LOG_FILE
    USAGE_DB = tmp / "llm_usage.sqlite"
    LOG_FILE = tmp / "llm_calls.log"
    real_sleep = time.sleep
    time.sleep = lambda s: None
    saved_env = {k: os.environ.get(k) for k in SETTING_NAMES}
    try:
        for k in SETTING_NAMES:
            os.environ.pop(k, None)
        reset_settings()

        # 1 + 2: a missing setting must name itself, not fail mysteriously
        os.environ["LLM_PROVIDER"] = "openai_compatible"
        os.environ["LLM_BASE_URL"] = "https://example.invalid/v1"
        os.environ["LLM_MODEL"] = "test-model"
        reset_settings()
        try:
            generate("hello")
            raise AssertionError("check 1: missing LLM_API_KEY should raise")
        except LLMConfigError as exc:
            assert "LLM_API_KEY" in str(exc), "check 1: error should name LLM_API_KEY, got: %s" % exc
        # 3: unknown provider
        os.environ["LLM_PROVIDER"] = "magic_provider"
        reset_settings()
        try:
            generate("hello")
            raise AssertionError("check 2: unknown provider should raise")
        except LLMConfigError:
            pass
        # 4: quota stop, before any network call
        os.environ["LLM_PROVIDER"] = "openai_compatible"
        os.environ["LLM_API_KEY"] = "test-key-123"
        os.environ["LLM_DAILY_CALL_LIMIT"] = "1"
        reset_settings()
        conn = sqlite3.connect(str(USAGE_DB))
        conn.execute("CREATE TABLE IF NOT EXISTS llm_calls(day TEXT PRIMARY KEY, calls INTEGER)")
        conn.execute("INSERT OR REPLACE INTO llm_calls(day, calls) VALUES(?, 1)", (_today(),))
        conn.commit(); conn.close()
        calls = {"n": 0}

        def fake_post(url, headers=None, json=None, timeout=None):
            calls["n"] += 1
            return _FakeResponse(200, "should never be reached")

        _http_post = fake_post
        try:
            generate("hello")
            raise AssertionError("check 3: quota should stop the call")
        except QuotaReached:
            pass
        assert calls["n"] == 0, "check 3b: no HTTP call should be made once the quota is used"
        # 5: fake provider works and echoes a marker plus the first 80 characters
        os.environ["LLM_PROVIDER"] = "fake"
        os.environ["LLM_DAILY_CALL_LIMIT"] = "100"
        reset_settings()
        out = generate("ABCDEFGH" * 20)
        assert out.startswith("FAKE REPLY: "), "check 4: fake provider marker missing"
        assert out.count("A") >= 8, "check 4b: fake reply should echo the prompt start"
        # 6: call counting
        assert calls_today() >= 1, "check 5: call count not written"
        # 7: JSON extraction from messy text
        messy = "Here you go:\n```json\n{\"a\": 1, \"b\": \"two\"}\n```\nHope that helps."
        got = _extract_json_object(messy)
        assert got == {"a": 1, "b": "two"}, "check 6: JSON not extracted, got %r" % got
        # 8: retry once when the first reply is not usable JSON
        replies = ["sorry, I cannot do that", "{\"text\": \"ok\", \"fact_ids\": [\"exp1.f1\"]}"]
        _http_post = lambda url, headers=None, json=None, timeout=None: _FakeResponse(200, replies.pop(0))
        os.environ["LLM_PROVIDER"] = "openai_compatible"
        os.environ["LLM_DAILY_CALL_LIMIT"] = "100"
        reset_settings()
        obj = generate_json("do a thing", "", ["text", "fact_ids"])
        assert obj == {"text": "ok", "fact_ids": ["exp1.f1"]}, "check 7: retry did not recover"
        assert len(replies) == 0, "check 7b: exactly one retry should have been used"
        # 9: BadModelReply after the retry also fails
        _http_post = lambda url, headers=None, json=None, timeout=None: _FakeResponse(200, "not json at all")
        try:
            generate_json("do a thing", "", ["text"])
            raise AssertionError("check 8: BadModelReply expected")
        except BadModelReply:
            pass
        # 10: retries on a 429 then succeeds
        codes = [429, 200]
        _http_post = lambda url, headers=None, json=None, timeout=None: _FakeResponse(
            codes.pop(0), "{\"text\": \"fine\"}")
        assert generate_json("x", "", ["text"])["text"] == "fine", "check 9: 429 retry failed"
        assert codes == [], "check 9b: should have retried after the 429"
        # 11: the key must never reach the log file
        log_text = LOG_FILE.read_text(encoding="utf-8") if LOG_FILE.exists() else ""
        assert "test-key-123" not in log_text, "check 10: the key leaked into the log"
        assert len(log_text) > 0, "check 10b: nothing was logged"
        # 12: the key must not appear in any error text either
        try:
            _http_post = lambda url, headers=None, json=None, timeout=None: _FakeResponse(500, "")
            generate("x")
            raise AssertionError("check 11: a failing service should raise")
        except RuntimeError as exc:
            assert "test-key-123" not in str(exc), "check 11b: the key leaked into an error message"
        print("SELFTEST PASSED")
    finally:
        time.sleep = real_sleep
        _http_post = None
        USAGE_DB, LOG_FILE = saved_db, saved_log
        for k, v in saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        reset_settings()


if __name__ == "__main__":
    if "--demo" in sys.argv:
        demo()
    elif "--selftest" in sys.argv:
        selftest()
    else:
        print(__doc__)
        print("Use --demo or --selftest. This piece has no page.")
