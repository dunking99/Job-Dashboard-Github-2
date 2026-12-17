"""Passwords for job-site accounts, kept ONLY in the macOS Keychain (never in a file or a log).

Each account is one Keychain item: service  job-apply-<platform>-<tenant>   account  <email>
  e.g. job-apply-workday-barclays / alex@...    (open "Keychain Access" and search "job-apply" to see them)

  python keychain.py list                          the job-apply items (names only, never passwords)
  python keychain.py set PLATFORM TENANT [EMAIL]    type a password you already use for that site (hidden input)
  python keychain.py delete PLATFORM TENANT [EMAIL]

The password is passed to `security` through its standard input (security -i), so it never shows in the process list.
"""
import getpass
import json
import re
import secrets
import string
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent


def service(platform, tenant):
    clean = lambda s: re.sub(r"[^a-z0-9.]+", "-", (s or "").lower()).strip("-")
    return f"job-apply-{clean(platform)}-{clean(tenant)}"


def _q(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def _find(platform, tenant, email):
    p = subprocess.run(["security", "find-generic-password", "-s", service(platform, tenant), "-a", email, "-w"],
                       capture_output=True, text=True)
    return p.stdout.rstrip("\n") if p.returncode == 0 and p.stdout else None


def shared(email):
    """The one password Alex uses for every job-site account (Keychain item job-apply-shared-all), or None."""
    return _find("shared", "all", email)


def get(platform, tenant, email):
    """The password saved for this exact site (so: an account exists there), or None."""
    return _find(platform, tenant, email)


def put(platform, tenant, email, password):
    """Save (or replace) the password. Returns True when the Keychain accepted it."""
    cmd = f"add-generic-password -U -s {_q(service(platform, tenant))} -a {_q(email)} -l {_q(service(platform, tenant))} -w {_q(password)}\n"
    p = subprocess.run(["security", "-i"], input=cmd, capture_output=True, text=True)
    return p.returncode == 0 and get(platform, tenant, email) == password


def delete(platform, tenant, email):
    p = subprocess.run(["security", "delete-generic-password", "-s", service(platform, tenant), "-a", email], capture_output=True, text=True)
    return p.returncode == 0


def new_password(n=20, email=None):
    """The shared password when one is saved for this email, else a random one that meets the usual rules."""
    if email and shared(email):
        return shared(email)
    sym = "!#%*+-=?@^_"
    while True:
        pw = "".join(secrets.choice(string.ascii_letters + string.digits + sym) for _ in range(n))
        if (any(c.islower() for c in pw) and any(c.isupper() for c in pw) and any(c.isdigit() for c in pw)
                and any(c in sym for c in pw)):
            return pw


def list_items():
    p = subprocess.run(["security", "dump-keychain"], capture_output=True, text=True)
    out, cur = [], {}
    for line in p.stdout.splitlines():
        m = re.search(r'"(svce|acct)"<blob>="([^"]*)"', line)
        if m:
            cur[m.group(1)] = m.group(2)
        if line.startswith("keychain:"):
            if cur.get("svce", "").startswith("job-apply-"):
                out.append((cur["svce"], cur.get("acct", "")))
            cur = {}
    if cur.get("svce", "").startswith("job-apply-"):
        out.append((cur["svce"], cur.get("acct", "")))
    return sorted(set(out))


def my_email():
    try:
        return json.load(open(HERE / "applicant.json")).get("email") or ""
    except Exception:
        return ""


def main():
    a = sys.argv[1:]
    if not a or a[0] not in ("list", "set", "delete"):
        sys.exit(__doc__)
    if a[0] == "list":
        items = list_items()
        for s, acct in items:
            print(f"{s:50} {acct}")
        print(f"{len(items)} job-apply passwords in the Keychain.")
        return
    if len(a) < 3:
        sys.exit(__doc__)
    cmd = a[0]
    rest = a[1:]
    if "@" in rest[-1]:
        email = rest[-1]
        tenant = rest[-2]
        platform = " ".join(rest[:-2])
    else:
        email = my_email()
        tenant = rest[-1]
        platform = " ".join(rest[:-1])

    if not email:
        sys.exit("No email given and applicant.json has none.")
    if cmd == "set":
        pw = getpass.getpass(f"Password for {email} at {platform} / {tenant} (hidden): ")
        if not pw:
            sys.exit("Nothing typed: not saved.")
        print("Saved in the Keychain." if put(platform, tenant, email, pw) else "The Keychain refused it.")
    else:
        print("Deleted." if delete(platform, tenant, email) else "Not found.")


if __name__ == "__main__":
    main()
