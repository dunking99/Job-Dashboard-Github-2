"""The shared page (static/) has {{gaps}}; sites/<site>.html holds what goes in each one."""
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent


def render(site, name):
    """static/<name> with this site's parts filled in, as text."""
    bits = re.split(r"^<!--slot (\w+)-->\n", (HERE / "sites" / f"{site}.html").read_text(encoding="utf-8"), flags=re.M)
    slots = dict(zip(bits[1::2], bits[2::2]), site=site)
    return re.sub(r"\{\{(\w+)\}\}", lambda m: slots[m.group(1)], (HERE / "static" / name).read_text(encoding="utf-8"))
