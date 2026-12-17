"""MCP server that sits between the model and `browse`. Standard library only.

The model gets the tools in TOOLS, on one tab. It can fill, click Apply / Next / Sign in and so on, but click() refuses
what looks like the final Submit. It never sees the password: fill_password types it in from the Keychain.
opencode starts this file (run.py tells it how). Settings come from the environment: AGENTFILL_URL, AGENTFILL_TAB,
AGENTFILL_LOG, AGENTFILL_CV, AGENTFILL_CLOSE=1 to close the tab at the end (otherwise it stays open for Alex), and
AGENTFILL_MODE=backup when browse has taken over and only a few of these tools are still needed.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

URL = os.environ["AGENTFILL_URL"]
TAB = os.environ["AGENTFILL_TAB"]
LOG = os.environ["AGENTFILL_LOG"]
CV = os.environ.get("AGENTFILL_CV", "")
CLOSE = os.environ.get("AGENTFILL_CLOSE") == "1"
BACKUP = os.environ.get("AGENTFILL_MODE") == "backup"
BROWSE = os.path.expanduser("~/.local/bin/browse")


class Browse:
    """A client for `browse mcp` over stdio."""

    def __init__(self):
        self.p = subprocess.Popen([BROWSE, "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, text=True)
        self.n = 0
        self.request("initialize", {"protocolVersion": "2024-11-05", "capabilities": {},
                                    "clientInfo": {"name": "agentfill", "version": "1"}})
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def send(self, message):
        self.p.stdin.write(json.dumps(message) + "\n")
        self.p.stdin.flush()

    def request(self, method, params):
        self.n += 1
        self.send({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params})
        for line in self.p.stdout:
            reply = json.loads(line)
            if reply.get("id") == self.n and "method" not in reply:
                if "error" in reply:
                    raise RuntimeError(reply["error"].get("message", str(reply["error"])))
                return reply["result"]
        raise RuntimeError("browse stopped answering")

    def tool(self, name, args, raw=False):
        result = self.request("tools/call", {"name": name, "arguments": args})
        if raw and not result.get("isError"):
            return result.get("content", [])
        text = "\n".join(c.get("text", "") for c in result.get("content", []))
        if result.get("isError"):
            raise RuntimeError(text)
        return text

    def js(self, body):
        """Run our own code in our tab. The body must return a string starting with @@."""
        text = self.tool("execute", {"tab": TAB, "code": body, "timeoutMs": 30000})
        at = text.find("@@")
        if at < 0:
            raise RuntimeError("unexpected reply from browse: " + text[:500])
        return json.JSONDecoder().raw_decode(text[at + 2:].replace('\\"', '"') if text[at + 2:].startswith('{\\"')
                                             else text[at + 2:])[0]


READ = r"""
const scan = (root, start) => {
  const doc = root.ownerDocument, out = [];
  const clean = t => (t || '').replace(/\s+/g, ' ').trim();
  const named = e => clean((e.getAttribute('aria-labelledby') || '').split(' ')
    .map(id => (id && doc.getElementById(id) || {}).innerText || '').join(' '));
  doc.querySelectorAll('[data-agentfill]').forEach(e => e.removeAttribute('data-agentfill'));
  const all = 'input, textarea, select, button, a[href], [role=button], [role=combobox], [role=option], [role=radio], [role=checkbox], [contenteditable=true]';
  for (const e of doc.querySelectorAll(all)) {
    // File boxes are usually hidden behind a styled button, so they are listed even when not visible.
    if (e.type === 'hidden' || (e.type !== 'file' && !e.getClientRects().length)) continue;
    if (e.getAttribute('aria-hidden') === 'true') continue;
    const n = start + out.length;
    e.setAttribute('data-agentfill', n);
    const label = named(e) || (e.labels && e.labels[0] && e.labels[0].innerText) || e.getAttribute('aria-label')
      || e.innerText || e.placeholder || e.name || e.id || '';
    const item = {n, tag: e.tagName.toLowerCase(), type: e.type || '', label: clean(label).slice(0, 300)};
    const role = e.getAttribute('role');
    if (role) item.role = role;
    if (e.required || e.getAttribute('aria-required') === 'true') item.required = true;
    if (e.type === 'checkbox' || e.type === 'radio') item.checked = e.checked;
    else if (e.type === 'file') item.value = [...e.files].map(f => f.name).join(', ');
    else if (e.tagName === 'SELECT') {
      item.value = e.selectedOptions[0] ? clean(e.selectedOptions[0].text) : '';
      item.options = [...e.options].slice(0, 300).map(o => clean(o.text));
    }
    else if (role === 'combobox') {
      // A searchable dropdown keeps its choice beside the input, not in it.
      const box = e.tagName === 'INPUT' ? e.closest('[class*="control"]') : e;
      item.value = clean(box && box.innerText);
      if (item.value === 'Select...') item.value = '';
    }
    else if (e.type === 'password') item.value = e.value ? '(filled)' : '';
    else if (['INPUT', 'TEXTAREA'].includes(e.tagName)) item.value = e.value;
    out.push(item);
  }
  return {text: (doc.body ? doc.body.innerText : '').slice(0, 15000), controls: out};
};
const data = await page.evaluate(`(${scan})(document.documentElement, 0)`);
data.url = page.url();
data.title = await page.title();
// Application forms are often embedded in the employer's own page, in an iframe.
const frames = await page.evaluate(() => [...document.querySelectorAll('iframe')].map((f, i) => {
  f.removeAttribute('data-agentfill-frame');
  const r = f.getBoundingClientRect();
  if (r.width < 100 || r.height < 50) return null;
  f.setAttribute('data-agentfill-frame', i);
  return i;
}).filter(i => i !== null).slice(0, 8));
for (const i of frames) {
  try {
    const inner = await page.locator(`iframe[data-agentfill-frame="${i}"] >> frame >> html`)
      .evaluate((root, a) => (0, eval)('(' + a[0] + ')')(root, a[1]), [String(scan), data.controls.length], {timeout: 4000});
    inner.controls.forEach(c => c.frame = i);
    data.controls.push(...inner.controls);
    if (inner.text.trim()) data.text += '\n\n[embedded form]\n' + inner.text;
  } catch (e) {}
}
return '@@' + JSON.stringify(data);
"""

GONE = """
if (!(await loc.count())) return '@@' + JSON.stringify({ok: false, error: 'no control with that number; call read_page again'});
"""

# Refused in code: what looks like the button that sends the application. Apply on an advert, Next and Sign in are fine.
CLICK = r"""
const why = await loc.evaluate(e => {
  const b = e.closest('button, input, a, [role=button]') || e;
  if (b.tagName === 'A') b.target = '_self';  // Apply links often open a new tab, which we would not be in
  if (['checkbox', 'radio'].includes(e.type) || ['option', 'radio', 'checkbox'].includes(e.getAttribute('role'))) return '';
  const words = [b.innerText, b.value, b.getAttribute('aria-label'), b.title].join(' ').replace(/\s+/g, ' ');
  const shown = [...e.ownerDocument.querySelectorAll('input, textarea, select')]
    .filter(x => x.getClientRects().length && !['hidden', 'submit', 'button', 'search'].includes(x.type));
  if (shown.some(x => x.type === 'password')) return '';  // a sign in or create account page
  const no = 'refused: this looks like the button that sends the application. If the form is done, call finish. If you are sure it only moves to another step, call stuck.';
  if (/\b(submit|send)\b/i.test(words) || /\b(complete|finish|confirm)\b.*\bapplication\b/i.test(words)) return no;
  if (/\bapply\b/i.test(words)) return shown.length < 3 ? '' : no;
  const step = /\b(next|continue|sign ?in|log ?in|create|register|sign ?up|save|back|previous|add|upload|attach|search|verify|accept|agree|ok|start|proceed)\b/i;
  return b.form && (b.type === 'submit' || b.type === 'image') && !step.test(words) ? no : '';
});
if (why) return '@@' + JSON.stringify({ok: false, error: why});
await loc.click({timeout: 10000});
await new Promise(r => setTimeout(r, 800));
return '@@' + JSON.stringify({ok: true});
"""

TYPE = r"""
if ((await loc.getAttribute('role')) === 'combobox') return '@@' + JSON.stringify({ok: false, error: 'this is a dropdown: use select_option'});
if ((await loc.getAttribute('type')) === 'password') return '@@' + JSON.stringify({ok: false, error: 'this is a password box: use fill_password'});
await loc.fill(%s, {timeout: 10000});
return '@@' + JSON.stringify({ok: true, value: await loc.inputValue()});
"""

PASSWORD = r"""
if ((await loc.getAttribute('type')) !== 'password') return '@@' + JSON.stringify({ok: false, error: 'that control is not a password box'});
await loc.fill(%s, {timeout: 10000});
return '@@' + JSON.stringify({ok: true});
"""

SELECT = r"""
const want = %s;
const done = o => '@@' + JSON.stringify(o);
const kind = await loc.evaluate(e => e.tagName === 'SELECT' ? 'select' : e.getAttribute('role') === 'combobox' ? (e.tagName === 'INPUT' ? 'search' : 'custom') : '');
if (!kind) return done({ok: false, error: 'that control is not a dropdown'});
if (kind === 'select') { await loc.selectOption({label: want}, {timeout: 10000}); return done({ok: true}); }
const read = () => loc.evaluate(e => [...e.ownerDocument.querySelectorAll('[role=option]')]
  .filter(o => o.getClientRects().length).map(o => o.innerText.replace(/\s+/g, ' ').trim()));
if (kind === 'search') await loc.evaluate(e => e.scrollIntoView({block: 'center'}));
await loc.click({timeout: 10000});
if (kind === 'search') { await loc.fill(want, {timeout: 10000}); }
// Some dropdowns search online, so keep looking for a few seconds before saying there is no match.
let all = [], i = -1;
const w = want.toLowerCase();
for (let t = 0; t < 15 && i < 0; t++) {
  await new Promise(r => setTimeout(r, 300));
  all = await read();
  const low = all.map(x => x.toLowerCase());
  i = low.indexOf(w);
  if (i < 0) i = low.findIndex(x => x.startsWith(w));
}
if (i < 0) {
  if (kind === 'search') { await loc.fill(''); await new Promise(r => setTimeout(r, 500)); all = await read(); }
  return done({ok: false, error: 'no option matches. Call select_option again with one of these', options: all.slice(0, 80)});
}
await loc.evaluate((e, k) => {
  [...e.ownerDocument.querySelectorAll('[role=option]')].filter(o => o.getClientRects().length)[k].setAttribute('data-agentfill-pick', '1');
}, i);
await page.locator(prefix + '[data-agentfill-pick]').click({timeout: 10000});
try { await loc.evaluate(e => e.ownerDocument.querySelectorAll('[data-agentfill-pick]').forEach(o => o.removeAttribute('data-agentfill-pick'))); } catch (e) {}
return done({ok: true, chosen: all[i]});
"""

UPLOAD = r"""
if ((await loc.getAttribute('type')) !== 'file') return '@@' + JSON.stringify({ok: false, error: 'that control is not a file box'});
await loc.setInputFiles(%s);
return '@@' + JSON.stringify({ok: true});
"""

SCROLL = r"""
await loc.evaluate(e => e.scrollIntoView({block: 'center'}));
return '@@' + JSON.stringify({ok: true});
"""


def schema(**props):
    return {"type": "object", "properties": props, "required": list(props)}


TEXT = {"type": "string"}
NUMBER = {"type": "integer", "description": "the control's n from read_page"}
TOOLS = [
    {"name": "open_page", "description": "Open the job link in a new browser tab.", "inputSchema": schema()},
    {"name": "read_page", "description": "Read the open page: title, text, and every control with its number n. "
     "Numbers change when the page changes, so read again after opening a dropdown.", "inputSchema": schema()},
    {"name": "click", "description": "Click one control: radio button, checkbox, button, link, a custom dropdown, "
     "or one option in an open custom dropdown.", "inputSchema": schema(n=NUMBER)},
    {"name": "type_text", "description": "Put text into one text box, replacing what is there.", "inputSchema": schema(n=NUMBER, text={"type": "string"})},
    {"name": "select_option", "description": "Choose an option in any dropdown: a <select>, or a control with role "
     "combobox. Give the option's text. If nothing matches you get the real options back.", "inputSchema": schema(n=NUMBER, option={"type": "string"})},
    {"name": "upload_cv", "description": "Attach Alex's CV to a file box (a control with type file).",
     "inputSchema": schema(n=NUMBER)},
    {"name": "screenshot", "description": "See the page as a picture, scrolled so control n is in the middle. Use it "
     "when the text doesn't explain the page, a question seems to be missing, or something won't work.",
     "inputSchema": schema(n=NUMBER)},
    {"name": "fill_password", "description": "Type Alex's job-site password into a password box, to sign in or create "
     "an account. You don't need to know the password. Also use it for a 'confirm password' box.", "inputSchema": schema(n=NUMBER)},
    {"name": "wait_for_hugo", "description": "Ask Alex to do something only they can do (a captcha, a code sent to their "
     "email or phone, a required question you can't answer that blocks Next) and wait until they have moved the page on. "
     "Then read_page and carry on.", "inputSchema": schema(message=TEXT)},
    {"name": "stuck", "description": "Call this if the page needs something your tools can't do: a control that isn't in "
     "read_page, or one that keeps failing and blocks you. A more capable set of browser tools takes over. Stop after calling it.",
     "inputSchema": schema(reason=TEXT)},
    {"name": "finish", "description": "Call this last: you are on the last page, everything you can fill is filled, and "
     "only Submit is left for Alex.", "inputSchema": schema()},
]
if BACKUP:
    TOOLS = [t for t in TOOLS if t["name"] in ("read_page", "upload_cv", "fill_password", "wait_for_hugo", "finish")]

browse = None
is_open = BACKUP  # the backup run is handed a tab that is already open
failures = {}  # (tool, control number) -> times it has failed
frames = {}  # control number -> the iframe it is in


def log(**entry):
    with open(LOG, "a") as f:
        f.write(json.dumps({"time": time.strftime("%H:%M:%S"), **entry}) + "\n")


def read():
    page = browse.js(READ)
    frames.clear()
    for c in page["controls"]:
        if "frame" in c:
            frames[c["n"]] = c.pop("frame")
    return page


def on(n, script):
    """Run a script with `loc` set to control n, wherever it is (main page or an iframe)."""
    n = int(n)
    prefix = f'iframe[data-agentfill-frame="{frames[n]}"] >> frame >> ' if n in frames else ""
    selector = prefix + f'[data-agentfill="{n}"]'
    head = f"const prefix = {json.dumps(prefix)};\nconst loc = page.locator({json.dumps(selector)});"
    return browse.js(head + GONE + script)


def password():
    test = os.environ.get("AGENTFILL_TEST_PASSWORD")
    if test:
        return test
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apply"))
    import keychain
    return keychain.shared(keychain.my_email())


def wait_for_hugo(message):
    print(f"waiting for Alex: {message}", file=sys.stderr, flush=True)
    subprocess.run(["osascript", "-e", "on run a", "-e",
                    'display notification (item 1 of a) with title "Auto-fill needs you" sound name "Glass"',
                    "-e", "end run", message[:200]], capture_output=True, timeout=10)

    def shape():
        page = read()
        return page["url"], [(c["tag"], c["type"], c["label"]) for c in page["controls"]]

    before = shape()
    for _ in range(80):  # about 4 minutes
        time.sleep(3)
        try:
            if shape() != before:
                time.sleep(1)
                return {"ok": True, "note": "the page has changed. Call read_page."}
        except RuntimeError:
            pass  # mid-navigation
    return {"ok": False, "error": "Alex hasn't done it after 4 minutes. Call finish and say what is waiting for them."}


def call(name, args):
    global browse, is_open
    browse = browse or Browse()
    if name == "open_page":
        if not is_open:
            browse.tool("tabs", {"action": "new", "id": TAB, "url": URL, "keepOpen": not CLOSE})
            is_open = True
        return {"ok": True}
    if not is_open:
        return {"ok": False, "error": "call open_page first"}
    if name == "read_page":
        return read()
    if name == "click":
        return on(args["n"], CLICK)
    if name == "type_text":
        return on(args["n"], TYPE % json.dumps(str(args["text"])))
    if name == "select_option":
        return on(args["n"], SELECT % json.dumps(str(args["option"])))
    if name == "fill_password":
        secret = password()
        if not secret:
            return {"ok": False, "error": "no password is saved in the Keychain. Use wait_for_hugo."}
        try:
            return on(args["n"], PASSWORD % json.dumps(secret))
        except Exception as e:  # an error from browse could quote the code, which holds the password
            raise RuntimeError(str(e).replace(json.dumps(secret), "***").replace(secret, "***")) from None
    if name == "upload_cv":
        # browse only attaches files from the temp folder, so the browser gets a copy, under the CV's own name.
        with tempfile.TemporaryDirectory() as folder:
            copy = shutil.copy(CV, os.path.realpath(folder))
            return on(args["n"], UPLOAD % json.dumps(copy))
    if name == "screenshot":
        if "n" in args:
            on(args["n"], SCROLL)
        return [c for c in browse.tool("screenshot", {"tab": TAB}, raw=True) if c.get("type") == "image"]
    if name == "wait_for_hugo":
        return wait_for_hugo(str(args["message"]))
    if name == "stuck":
        log(stuck=str(args["reason"]))
        return {"ok": True, "note": "handing over. Stop now."}
    if name == "finish":
        # What the page really holds, read by us, so run.py doesn't have to take the model's word for it.
        log(final=read())
        if CLOSE:
            browse.tool("tabs", {"action": "close", "tab": TAB})
            is_open = False
        return {"ok": True}
    return {"ok": False, "error": "unknown tool"}


def main():
    for line in sys.stdin:
        msg = json.loads(line)
        method, mid = msg.get("method"), msg.get("id")
        if mid is None:
            continue
        if method == "initialize":
            result = {"protocolVersion": msg["params"].get("protocolVersion", "2024-11-05"),
                      "capabilities": {"tools": {}}, "serverInfo": {"name": "agentfill", "version": "1"}}
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            name, args = msg["params"]["name"], msg["params"].get("arguments") or {}
            key = (name, args.get("n"))
            if failures.get(key, 0) >= 3:
                out = {"ok": False, "error": "this has failed 3 times. Leave this box blank and move on to the next one."}
            else:
                try:
                    out = call(name, args)
                except Exception as e:
                    out = {"ok": False, "error": f"{type(e).__name__}: {e}"}
                if isinstance(out, dict) and out.get("ok") is False:
                    failures[key] = failures.get(key, 0) + 1
            if isinstance(out, list) and out:  # a screenshot
                log(tool=name, args=args, ok=True, error=None)
                result = {"content": out}
            else:
                out = out or {"ok": False, "error": "browse returned no image"}
                log(tool=name, args=args, ok=out.get("ok", True), error=out.get("error"))
                result = {"content": [{"type": "text", "text": json.dumps(out)}]}
        else:
            result = {}
        print(json.dumps({"jsonrpc": "2.0", "id": mid, "result": result}), flush=True)


if __name__ == "__main__":
    main()
