"""Question generators for numerical and logical reasoning.

Everything here is plain code: the data, the correct answer, the wrong options and the worked
solution are all computed. No AI is involved. Standard library only.

Each generator is  g(rng, level, params=None) -> spec.  With params=None it samples its own numbers
from rng; with params given it just computes (this is how the self-test checks hand-typed cases).
A question is fully described by its id, e.g. "num:pct_change:48213:2" (kind:generator:seed:level),
so the same question can always be rebuilt.
"""
import itertools
import random
from fractions import Fraction as F
from math import gcd

# ---------------------------------------------------------------- formatting helpers


def rnd(x, dp=0):
    """Round half up (exact, using fractions)."""
    x = F(x)
    n = x * F(10) ** dp
    r = int((abs(n) + F(1, 2)) // 1)
    return F(-r if x < 0 else r) / F(10) ** dp


def fnum(x, dp=0):
    v = rnd(x, dp)
    s = f"{abs(float(v)):,.{dp}f}"
    return ("-" if v < 0 else "") + s


def plain(x, dp=1):
    s = fnum(x, dp)
    return s.rstrip("0").rstrip(".") if "." in s else s


def pct(x):
    s = fnum(x, 1)
    return (s[:-2] if s.endswith(".0") else s) + "%"


def cur(x, sym="£"):
    v = rnd(x, 2)
    return sym + fnum(v, 0 if v.denominator == 1 else 2)


def ppt(x):
    s = plain(x, 1)
    return s + (" percentage point" if s in ("1", "-1") else " percentage points")


def is_tie(x, dp=0):
    n = abs(F(x) * F(10) ** dp)
    return n - (n // 1) == F(1, 2)


def numfill(c, fmt):
    c = F(c)

    def f(rng):
        return fmt(c * F(rng.choice([70, 75, 80, 85, 90, 110, 115, 120, 125, 130, 150]), 100) + (0 if c else rng.randint(1, 9)))
    return f


def mc(rng, correct, wrongs, fill, count=5):
    """Build the option list. wrongs = [(text, why)], tried in order; fill(rng) invents extras."""
    seen = {correct}
    pool = []
    for s, why in wrongs:
        if s not in seen:
            seen.add(s)
            pool.append((s, why))
    tries = 0
    while len(pool) < count - 1 and tries < 300:
        tries += 1
        s = fill(rng)
        if s not in seen:
            seen.add(s)
            pool.append((s, "a near miss"))
    opts = [(correct, None)] + pool[:count - 1]
    rng.shuffle(opts)
    texts = [o for o, _ in opts]
    return texts, texts.index(correct), [(o, w) for o, w in opts if w and w != "a near miss"]


def table(title, cols, rows, note=""):
    return {"kind": "table", "title": title, "cols": cols, "rows": rows, "note": note}


FIRMS = ["Alder", "Brightwell", "Corvane", "Delmar", "Eastgate", "Fenwick", "Garland", "Hollis", "Ivor", "Juniper"]
REGIONS = ["North West", "South East", "Midlands", "Scotland", "Wales", "London", "Yorkshire", "East of England"]
DEPTS = ["Finance", "Operations", "Marketing", "Legal", "HR", "IT", "Policy", "Research"]
ITEMS = ["Laptops", "Desks", "Printers", "Monitors", "Chairs", "Phones", "Servers", "Licences"]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
PRODUCTS = ["Savings", "Mortgages", "Insurance", "Loans", "Pensions", "Cards"]

# ---------------------------------------------------------------- numerical generators


def g_pct_change(rng, d, p=None):
    if p is None:
        names = rng.sample(FIRMS, 4)
        while True:
            old = rng.choice([80, 120, 160, 200, 240, 250, 320, 400, 450, 500, 640, 800])
            pc = rng.choice([5, 10, 15, 20, 25, 30, 40, 50] if d == 1 else [4, 6, 8, 12, 15, 18, 22, 35, 45])
            new = F(old) * (100 + rng.choice([1, -1]) * pc) / 100
            if new.denominator == 1:
                break
        rows = [[names[0], old, int(new)]]
        for nm in names[1:]:
            a = rng.randrange(60, 900, 10)
            rows.append([nm, a, a + rng.randrange(-40, 80, 5)])
        p = {"rows": rows, "y0": rng.randint(2018, 2022)}
    name, old, new = p["rows"][0]
    y0 = p["y0"]
    ch = F(new - old, old) * 100
    return dict(
        skill="Percentage change", stem="The table shows annual revenue for four companies.",
        data=table("Annual revenue (£m)", ["Company", str(y0), str(y0 + 1)],
                   [[r[0], fnum(r[1]), fnum(r[2])] for r in p["rows"]]),
        question=f"By what percentage did {name}'s revenue change between {y0} and {y0 + 1}?",
        correct=pct(ch),
        wrongs=[(pct(F(new - old, new) * 100), "divided the change by the new figure instead of the original"),
                (pct(F(new * 100, old)), "gave the new figure as a percentage of the old one (that is 100% plus the change)"),
                (pct(-ch), "got the direction of the change the wrong way round"),
                (pct(F(new - old)), "treated the change in £m as a percentage")],
        fill=numfill(ch, pct),
        steps=[f"Change = {fnum(new)} - {fnum(old)} = {fnum(new - old)} (£m).",
               f"Percentage change = change ÷ original × 100 = {fnum(new - old)} ÷ {fnum(old)} × 100 = {pct(ch)}.",
               "Always divide by the starting value, not the finishing value."],
        params=p)


def g_share(rng, d, p=None):
    if p is None:
        total = rng.choice([100, 125, 200, 250, 500, 1000])
        k = 4 if d == 1 else 5
        units = total // 5
        cuts = sorted(rng.sample(range(1, units), k - 1))
        parts = [(b - a) * 5 for a, b in zip([0] + cuts, cuts + [units])]
        p = {"regions": rng.sample(REGIONS, k), "units": parts, "target": rng.randrange(k)}
    parts, t = p["units"], p["target"]
    total, part, k = sum(parts), parts[t], len(parts)
    share = F(part * 100, total)
    other = max(parts) if part != max(parts) else min(parts)
    return dict(
        skill="Shares and proportions", stem=f"The table shows units sold (in thousands) in {k} regions.",
        data=table("Units sold (thousands)", ["Region", "Units"], [[r, fnum(u)] for r, u in zip(p["regions"], parts)]),
        question=f"What percentage of total sales was made in {p['regions'][t]}?",
        correct=pct(share),
        wrongs=[(pct(F(part * 100, total - part)), "compared the region with the rest instead of with the total"),
                (pct(100 - share), "found the share of everything except this region"),
                (pct(F(part * 100 * k, total)), "compared the region with the average region"),
                (pct(F(part * 100, other)), "compared the region with another region")],
        fill=numfill(share, pct),
        steps=[f"Total = {' + '.join(fnum(u) for u in parts)} = {fnum(total)} thousand.",
               f"Share = {fnum(part)} ÷ {fnum(total)} × 100 = {pct(share)}."],
        params=p)


def g_ratio(rng, d, p=None):
    if p is None:
        while True:
            x, y = rng.randint(2, 9), rng.randint(2, 9)
            if x != y and gcd(x, y) == 1:
                break
        g = rng.randint(2, 12) if d == 1 else rng.randint(3, 15)
        p = {"depts": rng.sample(DEPTS, 4), "a": x * g, "b": y * g, "others": [rng.randrange(20, 120) for _ in range(2)]}
    a, b, o = p["a"], p["b"], p["others"]
    g = gcd(a, b)
    x, y = a // g, b // g
    go = gcd(a, o[0])
    dp = p["depts"]
    return dict(
        skill="Ratios", stem="The table shows the number of staff in four departments.",
        data=table("Staff by department", ["Department", "Staff"],
                   [[dp[0], str(a)], [dp[1], str(b)], [dp[2], str(o[0])], [dp[3], str(o[1])]]),
        question=f"What is the ratio of {dp[0]} staff to {dp[1]} staff, in its simplest form?",
        correct=f"{x}:{y}",
        wrongs=[(f"{y}:{x}", "reversed the order of the ratio"),
                (f"{x}:{x + y}", "compared one department with the combined total of the two"),
                (f"{a}:{b}", "did not simplify"),
                (f"{a // go}:{o[0] // go}", "used the wrong row of the table"),
                (f"{x + y}:{y}", "added the parts on one side only")],
        fill=lambda r: f"{r.randint(1, 9)}:{r.randint(1, 9)}",
        steps=[f"{dp[0]} : {dp[1]} = {a} : {b}.", f"The highest common factor of {a} and {b} is {g}.",
               f"Divide both by {g}: {x}:{y}."],
        params=p)


def g_currency(rng, d, p=None):
    if p is None:
        sym, cname = rng.choice([("€", "euros"), ("$", "US dollars")])
        rate = rng.choice(["1.17", "1.25", "1.30", "1.15", "1.20", "1.18", "1.27", "1.35"])
        if d == 1 or rng.random() < 0.5:
            names = rng.sample(ITEMS, 3)
            p = {"mode": "to_foreign", "sym": sym, "cname": cname, "rate": rate,
                 "items": [[n, rng.randint(5, 120), rng.randint(2, 40)] for n in names], "target": rng.randrange(3)}
        else:
            p = {"mode": "to_gbp", "sym": sym, "cname": cname, "rate": rate,
                 "lines": [[n, rng.randint(40, 900)] for n in rng.sample(ITEMS, 3)]}
    r, sym = F(p["rate"]), p["sym"]
    note = f"Exchange rate: £1 = {sym}{p['rate']}"
    if p["mode"] == "to_foreign":
        name, price, qty = p["items"][p["target"]]
        val = F(price * qty) * r
        return dict(
            skill="Currency conversion", stem=note,
            data=table("Supplier price list", ["Item", "Unit price (£)", "Quantity ordered"],
                       [[n, cur(pr), str(q)] for n, pr, q in p["items"]], note),
            question=f"What is the total cost, in {p['cname']}, of the {name} order?",
            correct=cur(val, sym),
            wrongs=[(cur(F(price * qty) / r, sym), "divided by the rate instead of multiplying"),
                    (cur(price * r, sym), "converted one unit and forgot the quantity"),
                    (cur(price * qty, sym), "did not convert the currency"),
                    (cur(sum(i[1] * i[2] for i in p["items"]) * r, sym), "added up every row of the table")],
            fill=numfill(val, lambda v: cur(v, sym)),
            steps=[f"Cost in pounds = {price} × {qty} = {cur(price * qty)}.",
                   f"Pounds to {p['cname']}: multiply by the rate ({p['rate']}).",
                   f"{cur(price * qty)} × {p['rate']} = {cur(val, sym)}."],
            params=p)
    gb = [g for _, g in p["lines"]]
    total_f = sum(F(g) * r for g in gb)
    return dict(
        skill="Currency conversion", stem=note,
        data=table("Supplier invoice", ["Line", f"Amount ({p['cname']})"],
                   [[n, cur(F(g) * r, sym)] for n, g in p["lines"]], note),
        question="What is the total of the invoice in pounds (£)?",
        correct=cur(sum(gb)),
        wrongs=[(cur(total_f * r), "multiplied by the rate instead of dividing"),
                (cur(total_f), "did not convert the currency"),
                (cur(sum(gb[:-1])), "left out the last line"),
                (cur(total_f / r / r), "divided by the rate twice")],
        fill=numfill(sum(gb), cur),
        steps=[f"Invoice total = {' + '.join(cur(F(g) * r, sym) for g in gb)} = {cur(total_f, sym)}.",
               f"Foreign currency to pounds: divide by the rate. {cur(total_f, sym)} ÷ {p['rate']} = {cur(sum(gb))}."],
        params=p)


def g_compound(rng, d, p=None):
    if p is None:
        while True:
            P = rng.choice([1000, 2000, 2500, 4000, 5000, 8000, 10000])
            rates = rng.sample([2, 3, 4, 5, 6] if d > 1 else [2, 4, 5, 10], 3)
            n = rng.choice([2, 3] if d == 1 else [2, 3, 4])
            t = rng.randrange(3)
            if not is_tie(F(P) * F(100 + rates[t], 100) ** n, 0):
                break
        p = {"P": P, "n": n, "accts": [[f"{rng.choice(FIRMS)} {s}", r] for s, r in zip(["Saver", "Bond", "ISA"], rates)], "target": t}
    P, n = p["P"], p["n"]
    nm, r = p["accts"][p["target"]]
    val = F(P) * F(100 + r, 100) ** n
    f0 = lambda x: cur(rnd(x, 0))
    steps, v = [], F(P)
    for i in range(1, n + 1):
        v = v * F(100 + r, 100)
        steps.append(f"Year {i}: × {1 + r / 100:g} = {cur(rnd(v, 2))}.")
    return dict(
        skill="Compound growth", stem="The table shows three savings accounts. Interest is added once a year and then earns interest itself.",
        data=table("Savings accounts", ["Account", "Annual interest rate"], [[a, f"{rr}%"] for a, rr in p["accts"]]),
        question=f"{cur(P)} is paid into the {nm} account and left for {n} years. What is it worth at the end (to the nearest £)?",
        correct=f0(val),
        wrongs=[(f0(F(P) * (1 + F(r * n, 100))), "used simple interest (the same £ amount each year)"),
                (f0(F(P) * F(100 + r, 100) ** (n + 1)), "compounded for one year too many"),
                (f0(F(P) * F(100 + r, 100) ** (n - 1)), "compounded for one year too few"),
                (f0(val - P), "gave only the interest earned, not the total value")],
        fill=numfill(val, f0),
        steps=steps + [f"Value after {n} years = {f0(val)} (rounded to the nearest £)."],
        params=p)


def g_bar_mean(rng, d, p=None):
    if p is None:
        s = rng.randrange(0, 8)
        p = {"labels": MONTHS[s:s + 5], "values": [rng.randrange(20, 100, 5) for _ in range(5)],
             "variant": "mean" if d == 1 else rng.choice(["mean", "mean_ex_low"])}
    v = p["values"]
    fmt = lambda x: "£" + plain(x, 2) + "k"
    srt = sorted(v)
    if p["variant"] == "mean":
        val = F(sum(v), 5)
        q = "What was the mean monthly sales figure over the five months?"
        wrongs = [(fmt(srt[2]), "gave the median instead of the mean"),
                  (fmt(F(srt[0] + srt[-1], 2)), "gave the midpoint of the highest and lowest months"),
                  (fmt(F(sum(v), 4)), "divided by 4 instead of 5"),
                  (fmt(sum(v)), "gave the total instead of the mean")]
        steps = [f"Total = {' + '.join(str(x) for x in v)} = {sum(v)}.", f"Mean = {sum(v)} ÷ 5 = {fmt(val)}."]
    else:
        val = F(sum(v) - srt[0], 4)
        q = "What was the mean monthly sales figure if the lowest month is left out?"
        wrongs = [(fmt(F(sum(v), 5)), "included the lowest month"),
                  (fmt(F(sum(v) - srt[-1], 4)), "left out the highest month instead"),
                  (fmt(srt[2]), "gave the median"),
                  (fmt(F(sum(v) - srt[0], 5)), "divided by 5 after removing a month")]
        steps = [f"Leave out the lowest ({srt[0]}): total = {sum(v) - srt[0]}.", f"Mean = {sum(v) - srt[0]} ÷ 4 = {fmt(val)}."]
    return dict(
        skill="Charts and averages", stem="The chart shows monthly sales in £ thousand.",
        data={"kind": "bar", "title": "Monthly sales (£k)", "unit": "£k", "labels": p["labels"], "series": [{"name": "Sales", "values": v}]},
        question=q, correct=fmt(val), wrongs=wrongs, fill=numfill(val, fmt), steps=steps, params=p)


def g_margin(rng, d, p=None):
    if p is None:
        rows = []
        for nm in rng.sample(PRODUCTS, 3):
            R = rng.choice([100, 125, 200, 250, 500, 1000])
            profit = rng.randint(R // 10, R * 45 // 100)
            rows.append([nm, R, R - profit])
        p = {"rows": rows, "target": rng.randrange(3)}
    nm, R, C = p["rows"][p["target"]]
    m = F((R - C) * 100, R)
    tot = sum(r[1] for r in p["rows"])
    return dict(
        skill="Margins and profit", stem="The table shows revenue and costs for three product lines (£ thousand).",
        data=table("Product lines (£k)", ["Product", "Revenue", "Costs"], [[r[0], fnum(r[1]), fnum(r[2])] for r in p["rows"]]),
        question=f"What was the profit margin (profit as a percentage of revenue) on {nm}?",
        correct=pct(m),
        wrongs=[(pct(F((R - C) * 100, C)), "gave the mark-up (profit as a percentage of costs)"),
                (pct(F(C * 100, R)), "gave costs as a percentage of revenue"),
                (pct(F(R - C)), "treated the profit in £k as a percentage"),
                (pct(F((R - C) * 100, tot)), "divided by the total revenue of all three products")],
        fill=numfill(m, pct),
        steps=[f"Profit = {fnum(R)} - {fnum(C)} = {fnum(R - C)} (£k).",
               f"Margin = profit ÷ revenue × 100 = {fnum(R - C)} ÷ {fnum(R)} × 100 = {pct(m)}."],
        params=p)


def g_reverse_pct(rng, d, p=None):
    if p is None:
        mode = rng.choice(["discount", "vat", "increase"])
        if mode == "discount":
            pc, O = rng.choice([10, 15, 20, 25, 30, 40]), rng.randrange(40, 401, 20)
        elif mode == "vat":
            pc, O = 20, rng.randrange(20, 401, 5)
        else:
            pc, O = rng.choice([3, 4, 5, 6, 8]), rng.randrange(20000, 40001, 500)
        f = F(100 - pc, 100) if mode == "discount" else F(100 + pc, 100)
        p = {"mode": mode, "pct": pc, "O": O, "name": rng.choice(["jacket", "desk lamp", "coat", "monitor", "backpack"]),
             "others": [[n, rng.randrange(20, 300, 5)] for n in rng.sample(ITEMS, 2)]}
    mode, pc, O = p["mode"], p["pct"], p["O"]
    f = F(100 - pc, 100) if mode == "discount" else F(100 + pc, 100)
    S = O * f
    flat = S + pc if mode == "discount" else S - pc
    if mode == "discount":
        q, title = f"The {p['name']} is in a sale with {pc}% off and now costs {cur(S)}. What was the original price?", "Sale prices"
    elif mode == "vat":
        q, title = f"The {p['name']} costs {cur(S)} including VAT at 20%. What is the price before VAT?", "Prices including VAT"
    else:
        q, title = f"After a {pc}% pay rise a trainee earns {cur(S)} a year. What was the salary before the rise?", "Salaries after rises"
    rows = [[p["name"].capitalize(), cur(S)]] + [[n, cur(s)] for n, s in p["others"]]
    return dict(
        skill="Reverse percentages", stem="Read the figure for the item named in the question.",
        data=table(title, ["Item", "Amount now"], rows), question=q, correct=cur(O),
        wrongs=[(cur(S * (2 - f)), "applied the percentage to the new price instead of the original"),
                (cur(S * f), "applied the percentage change a second time"),
                (cur(flat), "treated the percentage as a flat amount in pounds")],
        fill=numfill(O, cur),
        steps=[f"The price now is {fnum(f * 100)}% of the original, because original × {float(f):g} = {cur(S)}.",
               f"Original = {cur(S)} ÷ {float(f):g} = {cur(O)}.",
               "Check: the percentage always applies to the ORIGINAL price, so you must divide, not subtract."],
        params=p)


def g_line_gap(rng, d, p=None):
    def gaps(A, B, mode):
        return [abs(a - b) for a, b in zip(A, B)] if mode == "abs" else [F(a - b, b) for a, b in zip(A, B)]
    if p is None:
        names = list(rng.choice([("Exports", "Imports"), ("Income", "Spending"), ("Receipts", "Payments")]))
        y0 = rng.randint(2012, 2018)
        while True:
            A = [rng.randrange(40, 130, 2) for _ in range(6)]
            B = [rng.randrange(40, 130, 2) for _ in range(6)]
            mode = "abs" if d < 2 else rng.choice(["abs", "ratio"])
            g = gaps(A, B, mode)
            if g.count(max(g)) == 1 and max(g) > 0:
                break
        p = {"years": list(range(y0, y0 + 6)), "names": names, "A": A, "B": B, "mode": mode}
    A, B, mode, years = p["A"], p["B"], p["mode"], p["years"]
    g = gaps(A, B, mode)
    best = g.index(max(g))
    absg = [abs(a - b) for a, b in zip(A, B)]
    order = sorted(range(6), key=lambda i: -g[i])
    wrongs = []
    if mode == "ratio" and absg.index(max(absg)) != best:
        wrongs.append((str(years[absg.index(max(absg))]), "this year has the biggest gap in £bn, but the question asks for the biggest percentage difference"))
    desc = (lambda i: f"the gap was only {absg[i]}") if mode == "abs" else (lambda i: f"{names_pct(A[i], B[i])} difference")
    wrongs += [(str(years[i]), desc(i)) for i in order if i != best]
    n1, n2 = p["names"]
    if mode == "abs":
        q = f"In which year was the gap between {n1} and {n2} the largest?"
        steps = [f"{years[i]}: |{A[i]} - {B[i]}| = {absg[i]}" for i in range(6)]
    else:
        q = f"In which year was {n1} the highest percentage above {n2}?"
        steps = [f"{years[i]}: ({A[i]} - {B[i]}) ÷ {B[i]} × 100 = {pct(F((A[i] - B[i]) * 100, B[i]))}" for i in range(6)]
    return dict(
        skill="Reading charts", stem="The chart shows two series over six years (£bn).",
        data={"kind": "line", "title": f"{n1} and {n2} (£bn)", "unit": "£bn", "labels": [str(y) for y in years],
              "series": [{"name": n1, "values": A}, {"name": n2, "values": B}]},
        question=q, correct=str(years[best]), wrongs=wrongs, fill=lambda r: str(r.choice(years)),
        steps=steps + [f"The largest is in {years[best]}."], params=p)


def names_pct(a, b):
    return pct(F((a - b) * 100, b))


def g_weighted(rng, d, p=None):
    if p is None:
        tot = rng.choice([20, 25, 50, 100])
        a, b = sorted(rng.sample(range(2, tot - 1), 2))
        p = {"depts": rng.sample(DEPTS, 3), "staff": [a, b - a, tot - b], "avg": [rng.randint(24, 70) for _ in range(3)]}
    w, v = p["staff"], p["avg"]
    val = F(sum(x * y for x, y in zip(w, v)) * 1000, sum(w))
    big = v[w.index(max(w))]
    return dict(
        skill="Weighted averages", stem="The table shows the headcount and average salary of three departments.",
        data=table("Departments", ["Department", "Staff", "Average salary (£000)"],
                   [[n, str(a), str(b)] for n, a, b in zip(p["depts"], w, v)]),
        question="What is the average salary across all three departments combined?",
        correct=cur(val),
        wrongs=[(cur(rnd(F(sum(v), 3) * 1000, 0)), "took the simple mean of the three averages and ignored department sizes"),
                (cur(big * 1000), "used the average of the largest department only"),
                (cur(rnd(F(max(v) + min(v), 2) * 1000, 0)), "took the midpoint of the highest and lowest averages")],
        fill=numfill(val, lambda x: cur(rnd(x, 0))),
        steps=[f"Total pay = {' + '.join(f'{a} × {b}' for a, b in zip(w, v))} = {sum(x * y for x, y in zip(w, v))} (£000).",
               f"Total staff = {sum(w)}.", f"Average = {sum(x * y for x, y in zip(w, v))} ÷ {sum(w)} = £{fnum(val / 1000, 3).rstrip('0').rstrip('.')}k = {cur(val)}."],
        params=p)


def g_pp_change(rng, d, p=None):
    if p is None:
        rows = []
        for nm in rng.sample(FIRMS, 3):
            o = rng.randint(12, 60)
            n = o + rng.choice([-1, 1]) * rng.randint(2, 9)
            rows.append([nm, o, n])
        p = {"rows": rows, "target": rng.randrange(3), "y0": rng.randint(2015, 2021), "label": rng.choice(["Market share", "Customer satisfaction", "Approval rating"])}
    nm, o, n = p["rows"][p["target"]]
    diff = n - o
    y0 = p["y0"]
    return dict(
        skill="Percentage points", stem=f"The table shows {p['label'].lower()} (%) in two years.",
        data=table(f"{p['label']} (%)", ["Organisation", str(y0), str(y0 + 1)], [[r[0], f"{r[1]}%", f"{r[2]}%"] for r in p["rows"]]),
        question=f"By how much did {nm}'s {p['label'].lower()} change between {y0} and {y0 + 1}?",
        correct=ppt(diff),
        wrongs=[(pct(F(diff * 100, o)), "gave the relative (percentage) change instead of the change in points"),
                (ppt(-diff), "got the direction wrong"),
                (pct(F(diff * 100, n)), "divided by the new figure"),
                (pct(F(diff)), "wrote the change in points as a percentage")],
        fill=lambda r: ppt(r.randint(-15, 15)),
        steps=[f"Change in points = {n} - {o} = {diff}.",
               f"That is {ppt(diff)}. As a relative change it would be {diff} ÷ {o} × 100 = {pct(F(diff * 100, o))}.",
               "Example: a fall from 20% to 15% is 5 percentage points, but a 25% relative fall. Check which one the question asks for."],
        params=p)


def g_real_terms(rng, d, p=None):
    if p is None:
        while True:
            B = rng.choice([50, 100, 120, 200, 250, 400])
            g, i = rng.randint(2, 9), rng.randint(1, 8)
            real = F(100 * (g - i), 100 + i)
            if g != i and not is_tie(real, 1) and fnum(real, 1) != fnum(F(g - i), 1):
                break
        p = {"dept": rng.choice(["Transport", "Education", "Housing", "Health", "Justice"]), "B": B, "g": g, "i": i,
             "others": [[x, v, v + rng.randrange(-10, 20)] for x, v in zip(rng.sample(["Defence", "Culture", "Energy", "Trade"], 2), [rng.randrange(20, 90, 5) for _ in range(2)])]}
    B, g, i = p["B"], p["g"], p["i"]
    real = F(100 * (g - i), 100 + i)
    b1 = F(B * (100 + g), 100)
    return dict(
        skill="Real-terms change", stem=f"Prices rose by {i}% over the year (inflation).",
        data=table("Department budgets (£bn)", ["Department", "Last year", "This year"],
                   [[p["dept"], fnum(B), plain(b1, 2)]] + [[n, fnum(a), fnum(b)] for n, a, b in p["others"]]),
        question=f"By what percentage did the {p['dept']} budget change in real terms (to 1 decimal place)?",
        correct=pct(real),
        wrongs=[(pct(F(g - i)), "subtracted inflation from the cash growth rate (only roughly right)"),
                (pct(F(g)), "gave the cash (nominal) growth and ignored inflation"),
                (pct(F(100 * (g - i), 100 + g)), "divided by the wrong price index"),
                (pct(F(g + i)), "added inflation instead of removing it")],
        fill=numfill(real, pct),
        steps=[f"Cash growth = ({plain(b1, 2)} - {B}) ÷ {B} = {g}%.",
               f"Real growth = (1 + {g / 100:g}) ÷ (1 + {i / 100:g}) - 1 = {float(F(100 + g, 100 + i)):.4f} - 1.",
               f"= {pct(real)}. Subtracting the percentages gives {pct(F(g - i))}, which is close but not exact."],
        params=p)


def g_per_head(rng, d, p=None):
    if p is None:
        def one():
            while True:
                h, pop = rng.randrange(200, 3050, 50), rng.choice([100, 125, 200, 250, 400, 500, 800, 1000, 1250])
                if (h * pop) % 100 == 0:
                    return pop, plain(F(h * pop, 1000), 1)
        got = [one() for _ in range(3)]
        p = {"regions": rng.sample(REGIONS, 3), "pop_k": [g[0] for g in got], "spend_m": [g[1] for g in got], "target": rng.randrange(3)}
    t = p["target"]
    ph = [F(F(s) * 1000, pk) for s, pk in zip(p["spend_m"], p["pop_k"])]
    h = ph[t]
    others = [x for j, x in enumerate(ph) if j != t]
    return dict(
        skill="Rates and per-head figures", stem="The table shows spending and population for three regions.",
        data=table("Regional spending", ["Region", "Spending (£m)", "Population (thousands)"],
                   [[r, s, fnum(pk)] for r, s, pk in zip(p["regions"], p["spend_m"], p["pop_k"])]),
        question=f"How much was spent per person in {p['regions'][t]}?",
        correct=cur(h),
        wrongs=[(cur(h * 10), "slipped a power of ten (too many zeros)"), (cur(h / 10), "slipped a power of ten (too few zeros)"),
                (cur(others[0]), "read the wrong row"), (cur(others[1]), "read the wrong row")],
        fill=numfill(h, cur),
        steps=[f"£{p['spend_m'][t]}m = £{fnum(F(p['spend_m'][t]) * 1000000)}; population = {fnum(p['pop_k'][t] * 1000)} people.",
               f"Per person = {fnum(F(p['spend_m'][t]) * 1000000)} ÷ {fnum(p['pop_k'][t] * 1000)} = {cur(h)}.",
               "Tip: £m ÷ thousands gives £ thousands per person, so multiply by 1,000."],
        params=p)


def g_basket(rng, d, p=None):
    if p is None:
        p = {"mode": "disc" if d == 1 else rng.choice(["disc", "disc_vat"]),
             "items": [[n, rng.randint(1, 12), rng.randrange(5, 90, 5)] for n in rng.sample(ITEMS, 3)],
             "disc": rng.choice([5, 10, 15, 20, 25])}
    tot = sum(q * pr for _, q, pr in p["items"])
    dd = p["disc"]
    after = F(tot * (100 - dd), 100)
    if p["mode"] == "disc":
        val = after
        wrongs = [(cur(tot - dd), "took off the discount as £ instead of a percentage"), (cur(tot), "forgot the discount"),
                  (cur(F(tot * dd, 100)), "gave the size of the discount, not the amount payable"),
                  (cur(F(tot * (100 + dd), 100)), "added the percentage instead of taking it off")]
        txt = f"A {dd}% discount is taken off the order total."
        steps = [f"Order total = {' + '.join(f'{q} × {pr}' for _, q, pr in p['items'])} = {cur(tot)}.",
                 f"Discount = {dd}% of {cur(tot)} = {cur(F(tot * dd, 100))}.", f"Payable = {cur(tot)} - {cur(F(tot * dd, 100))} = {cur(after)}."]
    else:
        val = after * F(6, 5)
        wrongs = [(cur(after), "forgot the VAT"), (cur(F(tot * 6, 5)), "forgot the discount"),
                  (cur(F(tot * (100 - dd + 20), 100)), "added +20% and -discount together instead of one after the other"),
                  (cur(after + 20), "added VAT as £20")]
        txt = f"A {dd}% discount is taken off the order total, then VAT at 20% is added."
        steps = [f"Order total = {cur(tot)}.", f"After {dd}% off: {cur(tot)} × {1 - dd / 100:g} = {cur(after)}.",
                 f"Add 20% VAT: {cur(after)} × 1.2 = {cur(val)}."]
    return dict(
        skill="Discounts and VAT", stem=txt,
        data=table("Order", ["Item", "Quantity", "Unit price (£)"], [[n, str(q), cur(pr)] for n, q, pr in p["items"]], txt),
        question="What is the total amount payable?", correct=cur(val), wrongs=wrongs, fill=numfill(val, cur), steps=steps, params=p)


# ---------------------------------------------------------------- logical generators


def series_terms(p, n):
    t = p["type"]
    if t == "arith":
        return [p["a"] + p["s"] * i for i in range(n)]
    if t == "geo":
        return [p["a"] * p["r"] ** i for i in range(n)]
    if t == "square":
        return [(i + 1) ** 2 + p["k"] for i in range(n)]
    if t == "altadd":
        out = [p["a"]]
        for i in range(n - 1):
            out.append(out[-1] + (p["s1"] if i % 2 == 0 else p["s2"]))
        return out
    if t == "growdiff":
        out = [p["a"]]
        for i in range(n - 1):
            out.append(out[-1] + p["d"] + p["inc"] * i)
        return out
    out = [p["a"], p["b"]]
    while len(out) < n:
        out.append(out[-1] + out[-2])
    return out[:n]


def g_series(rng, d, p=None):
    if p is None:
        t = rng.choice(["arith", "geo", "square"] if d == 1 else ["altadd", "growdiff", "arith", "geo", "square"] if d == 2 else ["fib", "growdiff", "altadd"])
        p = {"type": t, "a": rng.randint(1, 12), "s": rng.randint(2, 9), "r": rng.choice([2, 3]), "k": rng.randint(0, 6),
             "s1": rng.randint(2, 9), "s2": rng.randint(-4, 5), "d": rng.randint(1, 4), "inc": rng.randint(1, 3), "b": rng.randint(1, 9)}
        if t == "geo":
            p["a"] = rng.randint(1, 5)
    t = series_terms(p, 7)
    shown, nxt = t[:6], t[6]
    g_ = p.get
    rule = {"arith": lambda: f"add {g_('s')} each time", "geo": lambda: f"multiply by {g_('r')} each time",
            "square": lambda: f"the square numbers 1, 4, 9, 16... plus {g_('k')}",
            "altadd": lambda: f"alternately add {g_('s1')} and {g_('s2')}",
            "growdiff": lambda: f"the differences grow by {g_('inc')} each time ({g_('d')}, {g_('d') + g_('inc')}, ...)",
            "fib": lambda: "each term is the sum of the two before it"}[p["type"]]()
    return dict(
        skill="Number series", secs=60, stem="What is the next number in the series?\n" + ",  ".join(str(x) for x in shown) + ",  ?",
        data=None, question="Choose the number that continues the series.",
        correct=fnum(nxt),
        wrongs=[(fnum(shown[-1] + (shown[-1] - shown[-2])), "repeated the last difference without checking whether the pattern changes"),
                (fnum(nxt + 1), "off by one"), (fnum(nxt - 1), "off by one"), (fnum(shown[-1] * 2), "doubled the last term")],
        fill=lambda r: fnum(nxt + r.randint(-12, 12)),
        steps=["Look at the differences or ratios between neighbouring terms.", f"The rule is: {rule}.",
               f"Applying it to {shown[-1]} gives {nxt}.",
               "Terms 1 to 6: " + ", ".join(str(x) for x in shown) + f"; term 7 = {nxt}."],
        params=p)


NOUNS = ["analysts", "economists", "auditors", "advisers", "clerks", "managers", "researchers", "engineers", "traders", "lawyers"]
KINDS = ("all", "none", "some", "somenot")


def stmt_text(kind, x, y, terms):
    X, Y = terms[x], terms[y]
    return {"all": f"All {X} are {Y}", "none": f"No {X} are {Y}", "some": f"Some {X} are {Y}", "somenot": f"Some {X} are not {Y}"}[kind]


def holds(kind, x, y, model):
    inx = lambda m: (m >> x) & 1
    iny = lambda m: (m >> y) & 1
    if kind == "all":
        return all((not inx(m)) or iny(m) for m in model)
    if kind == "none":
        return not any(inx(m) and iny(m) for m in model)
    if kind == "some":
        return any(inx(m) and iny(m) for m in model)
    return any(inx(m) and not iny(m) for m in model)


MODELS = [[m for m in range(8) if bits >> m & 1] for bits in range(1, 256)]


def evaluate(prem, concl):
    ok = [mod for mod in MODELS if all(holds(k, x, y, mod) for k, x, y in prem)]
    if not ok:
        return None, None, None
    yes = [mod for mod in ok if holds(concl[0], concl[1], concl[2], mod)]
    no = [mod for mod in ok if not holds(concl[0], concl[1], concl[2], mod)]
    res = "True" if not no else "False" if not yes else "Cannot say"
    return res, (min(yes, key=len) if yes else None), (min(no, key=len) if no else None)


def world_text(model, terms):
    parts = []
    for m in model:
        ins = [terms[i] for i in range(3) if m >> i & 1]
        parts.append("an item that is in " + " and ".join(ins) if ins else "an item that is in none of the three groups")
    return "; ".join(parts)


def g_deduction(rng, d, p=None):
    if p is None:
        want = rng.choice(["True", "False", "Cannot say"])
        for _ in range(600):
            terms = rng.sample(NOUNS, 3)
            prem = [[rng.choice(KINDS), 0, 1], [rng.choice(KINDS), 1, 2]]
            if d >= 2:
                for pr in prem:
                    if rng.random() < 0.5:
                        pr[1], pr[2] = pr[2], pr[1]
            concl = [rng.choice(KINDS), 0, 2] if rng.random() < 0.5 else [rng.choice(KINDS), 2, 0]
            res = evaluate(prem, concl)[0]
            if res == want:
                break
        p = {"terms": terms, "prem": prem, "concl": concl}
    res, yes, no = evaluate(p["prem"], p["concl"])
    terms = p["terms"]
    steps = ["Treat the statements as true whatever you know about the real world."]
    if res == "Cannot say":
        steps += ["There are two ways the groups could overlap that both fit the statements:",
                  f"World 1 (conclusion true): {world_text(yes, terms)}.", f"World 2 (conclusion false): {world_text(no, terms)}.",
                  "Because both worlds fit, the conclusion is not forced either way: Cannot say."]
    else:
        steps += [f"We checked all 255 ways the three groups could overlap. In every one that fits the statements, the conclusion is {'true' if res == 'True' else 'false'}.",
                  "So it is " + ("definitely true." if res == "True" else "definitely false.")]
    steps.append("Reminder: 'Some' means at least one; 'All X are Y' does not say any X exist.")
    return dict(
        skill="Deductive logic", secs=60,
        stem="Assume the statements are true.\n" + "\n".join("• " + stmt_text(k, x, y, terms) + "." for k, x, y in p["prem"]),
        data=None, question="Conclusion: " + stmt_text(*p["concl"], terms) + ".\nIs the conclusion True, False, or Cannot say?",
        options=["True", "False", "Cannot say"], correct=res, steps=steps, params=p)


ATTRS = [("older", "younger", "oldest", "youngest"), ("taller", "shorter", "tallest", "shortest"), ("faster", "slower", "fastest", "slowest")]
PEOPLE = ["Amira", "Ben", "Chloe", "Dev", "Elena", "Femi", "Grace", "Alex"]
ORD = ["", "second", "third", "fourth"]


def ordering_outcomes(names, clues, k):
    outs = set()
    for perm in itertools.permutations(names):
        pos = {n: i for i, n in enumerate(perm)}
        if all(pos[a] < pos[b] for a, b in clues):
            outs.add(perm[k])
    return outs


def g_ordering(rng, d, p=None):
    if p is None:
        n = 4 if d == 1 else 5
        names = rng.sample(PEOPLE, n)
        perm = names[:]
        rng.shuffle(perm)
        k = rng.randrange(n)
        pairs = [(perm[i], perm[j]) for i in range(n) for j in range(i + 1, n)]
        rng.shuffle(pairs)
        clues = []
        for pr in pairs:
            clues.append(list(pr))
            if len(ordering_outcomes(names, clues, k)) == 1:
                break
        if rng.random() < 0.25 and len(clues) >= 3:
            clues = clues[:-1]
        p = {"names": sorted(names), "clues": clues, "k": k, "attr": rng.randrange(3), "flip": [rng.random() < 0.5 for _ in range(12)]}
    names, clues, k = p["names"], p["clues"], p["k"]
    more, less, sup, inf = ATTRS[p.get("attr", 0)]
    flip = p.get("flip") or [False] * 12
    lines = []
    for i, (a, b) in enumerate(clues):
        lines.append(f"• {a} is {more} than {b}." if not flip[i % 12] else f"• {b} is {less} than {a}.")
    outs = ordering_outcomes(names, clues, k)
    correct = list(outs)[0] if len(outs) == 1 else "Cannot be determined"
    what = sup if k == 0 else inf if k == len(names) - 1 else f"{ORD[k]} {sup}"
    steps = ["Turn each clue into a chain, writing the one with more of the quality on the left: " + ", ".join(f"{a} > {b}" for a, b in clues) + "."]
    steps.append(f"Only {correct} can be in that position in every ordering that fits all the clues." if len(outs) == 1
                 else f"At least {len(outs)} different people could be in that position ({', '.join(sorted(outs))}) and still satisfy every clue, so it cannot be determined.")
    return dict(
        skill="Ordering and ranking", secs=60, stem="Read the clues.\n" + "\n".join(lines), data=None,
        question=f"Who is the {what}?", options=names + ["Cannot be determined"], correct=correct, steps=steps, params=p)


WORDS = ["BANK", "LOAN", "TAX", "FUND", "RATE", "BOND", "AUDIT", "TRADE", "SHARE", "MARKET", "BUDGET", "POLICY", "VOTE", "LAW", "CLAIM", "ASSET"]


def caesar(word, shifts):
    return "".join(chr((ord(c) - 65 + shifts[i % len(shifts)]) % 26 + 65) for i, c in enumerate(word))


def g_code(rng, d, p=None):
    if p is None:
        a = rng.randint(1, 5)
        shifts = [a] if d == 1 else [a, rng.choice([x for x in range(-4, 6) if x not in (0, a)])]
        w1, w2 = rng.sample(WORDS, 2)
        p = {"word": w2, "example": w1, "shifts": shifts}
    sh = p["shifts"]
    wrongs = [(caesar(p["word"], [sh[0]]), "used only the first shift for every letter"),
              (caesar(p["word"], [-s for s in sh]), "shifted in the wrong direction"),
              (caesar(p["word"], [s + 1 for s in sh]), "counted one place too far"),
              (caesar(p["word"], sh[::-1] if len(sh) > 1 else [sh[0] - 1]), "applied the shifts in the wrong order" if len(sh) > 1 else "counted one place too few")]
    shift_txt = " then ".join(f"{s:+d}" for s in sh)
    return dict(
        skill="Codes and patterns", secs=60,
        stem=f"In a code, {p['example']} is written as {caesar(p['example'], sh)}.", data=None,
        question=f"How is {p['word']} written in the same code?", correct=caesar(p["word"], sh), wrongs=wrongs,
        fill=lambda r: caesar(p["word"], [r.randint(-6, 6) or 1]),
        steps=[f"Compare {p['example']} with {caesar(p['example'], sh)}: each letter moves along the alphabet by {shift_txt} (repeating).",
               f"Apply the same moves to {p['word']}: {caesar(p['word'], sh)}."], params=p)


GENS = {
    "pct_change": g_pct_change, "share": g_share, "ratio": g_ratio, "currency": g_currency, "compound": g_compound,
    "bar_mean": g_bar_mean, "margin": g_margin, "reverse_pct": g_reverse_pct, "line_gap": g_line_gap,
    "weighted": g_weighted, "pp_change": g_pp_change, "real_terms": g_real_terms, "per_head": g_per_head, "basket": g_basket,
    "series": g_series, "deduction": g_deduction, "ordering": g_ordering, "code": g_code,
}
KIND_OF = {g: ("logical" if g in ("series", "deduction", "ordering", "code") else "numerical") for g in GENS}
PREFIX = {"numerical": "num", "logical": "log"}
LABELS = {"pct_change": "Percentage change", "share": "Shares and proportions", "ratio": "Ratios", "currency": "Currency conversion",
          "compound": "Compound growth", "bar_mean": "Charts and averages", "margin": "Margins and profit",
          "reverse_pct": "Reverse percentages", "line_gap": "Reading charts", "weighted": "Weighted averages",
          "pp_change": "Percentage points", "real_terms": "Real-terms change", "per_head": "Rates and per-head figures",
          "basket": "Discounts and VAT", "series": "Number series", "deduction": "Deductive logic",
          "ordering": "Ordering and ranking", "code": "Codes and patterns"}


def gens_of(kind):
    return [g for g in GENS if KIND_OF[g] == kind]


def generate(name, seed, level=1):
    """Build one full question (with answer and explanation) from a generator name, seed and level."""
    level = max(1, min(3, int(level)))
    rng = random.Random(f"{name}|{seed}|{level}")
    spec = GENS[name](rng, level)
    kind = KIND_OF[name]
    if "options" in spec:
        opts = list(spec["options"])
        ans, notes = opts.index(spec["correct"]), []
    else:
        opts, ans, notes = mc(rng, spec["correct"], spec["wrongs"], spec["fill"])
    expl = list(spec["steps"])
    if notes:
        expl.append("Why the other options are tempting:")
        expl += [f"• {o}: {w}." for o, w in notes]
    return {"id": f"{PREFIX[kind]}:{name}:{seed}:{level}", "type": kind, "gen": name, "skill": spec["skill"], "level": level,
            "secs": spec.get("secs", 75 if level < 3 else 90), "stem": spec["stem"], "data": spec.get("data"),
            "question": spec["question"], "options": opts, "answer": ans, "explanation": expl,
            "meta": {"gen": name, "params": spec["params"], "correct": spec["correct"]}}


def question_from_id(qid):
    pre, name, seed, level = qid.split(":")
    if name not in GENS:
        raise KeyError(qid)
    return generate(name, int(seed), int(level))


def random_ids(kind, n, rng, level, only=None):
    names = [only] if only in GENS else gens_of(kind)
    order = []
    while len(order) < n:
        block = names[:]
        rng.shuffle(block)
        order += block
    return [f"{PREFIX[kind]}:{g}:{rng.randrange(10 ** 6)}:{level}" for g in order[:n]]


def public(q):
    return {k: v for k, v in q.items() if k not in ("answer", "explanation", "meta", "scores")}
