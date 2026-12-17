// Wires the apply-page design to one real job. The desk (apply/desk.py, canvas_page) sets window.JOB first.
// Buttons that change things are not run here: they send a message to the desk page, which clicks its own real buttons.
(() => {
  const J = window.JOB;
  const all = (sel) => document.querySelectorAll(sel);
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  // Title and company in the hero and in every design card
  all(".product, .jt").forEach((el) => { el.textContent = J.title; });

  // Closing countdown: the list rows, the hero picture's own text, the due line and its three-day strip
  const dl = J.daysLeft;
  const label = dl === null ? "No closing date" : dl < 0 ? "Closed" : dl === 0 ? "Closes today" : dl + (dl === 1 ? " day" : " days") + " left";
  const countHtml = dl !== null && dl > 0 ? "<em>" + dl + "</em> " + (dl === 1 ? "day" : "days") + " left" : label;
  const closeText = dl === null ? "" : (dl < 0 ? "Closed " : "Closes ") + J.closes;
  all(".offer, .due").forEach((el) => {
    const b = el.querySelector("b");
    const span = el.querySelector("span");
    if (b) b.innerHTML = countHtml;
    if (span) span.textContent = closeText;
  });
  // The hero picture is an SVG with its own text
  all("svg.art").forEach((svg) => {
    const big = svg.querySelector("text.big");
    if (big) big.textContent = label;
    svg.querySelectorAll("g.when text:not(.big)").forEach((t) => { t.textContent = J.closesShort; });
    svg.setAttribute("aria-label", label + ". Closing date: " + J.closesShort + ".");
  });
  all(".flaps").forEach((f) => { f.setAttribute("aria-label", J.title + ". " + J.company + ". " + label + ". Closing date: " + J.closes + "."); });
  // The three-day strip: today, the closing day, and tomorrow only when it is the day in between
  const longDay = (d) => d.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" });
  all(".due ol.days").forEach((ol) => {
    if (dl === null || dl < 0 || !J.closesIso) { ol.hidden = true; return; }
    const now = new Date();
    const end = new Date(J.closesIso + "T12:00:00");
    const tomorrow = new Date(now); tomorrow.setDate(tomorrow.getDate() + 1);
    const put = (li, d, cap) => {
      li.querySelector("small").textContent = d.toLocaleDateString("en-GB", { weekday: "short" });
      li.querySelector("strong").textContent = String(d.getDate());
      li.querySelector("span").textContent = cap;
    };
    const lis = ol.querySelectorAll("li");
    if (lis.length === 3) {
      put(lis[0], now, "Today");
      if (dl === 1) put(lis[1], end, ""); else if (dl >= 2) put(lis[1], tomorrow, ""); else put(lis[1], now, "");
      put(lis[2], end, "Closes");
    }
    ol.setAttribute("aria-label", "Today is " + longDay(now) + ". Closes " + longDay(end) + ".");
  });

  // Company, and the two tags: the design has no real type or sector for a job, so those lines are hidden
  const initials = (name) => {
    const words = String(name).split(/\s+/).filter((x) => /[A-Za-z0-9]/.test(x[0] || ""));
    if (words.length === 1) return words[0].slice(0, 4).toUpperCase();
    return words.slice(0, 3).map((x) => x[0]).join("").toUpperCase();
  };
  const setLabel = (li, text) => {
    const icon = li.querySelector(":scope > span");
    li.textContent = "";
    if (icon) li.appendChild(icon);
    li.append(text);
  };
  all(".jt, .product").forEach((el) => {
    const ul = el.nextElementSibling;
    if (!ul || ul.tagName !== "UL") return;
    const lis = ul.querySelectorAll(":scope > li");
    if (lis[0]) setLabel(lis[0], J.company);
    [1, 2].forEach((i) => { if (lis[i] && !lis[i].classList.contains("offer")) lis[i].hidden = true; });
  });
  all(".co").forEach((co) => {
    co.querySelectorAll(".tag").forEach((t) => t.remove());
    if (co.firstChild && co.firstChild.nodeType === 3) co.firstChild.nodeValue = J.company;
  });
  all(".tile img").forEach((img) => {
    const box = document.createElement("span");
    box.textContent = initials(J.company);
    box.setAttribute("style", "display:flex;align-items:center;justify-content:center;width:100%;height:100%;font:800 22px/1 Figtree,sans-serif;color:#0b2350;letter-spacing:.02em");
    img.replaceWith(box);
  });

  // Facts row: location, salary, site, platform, score
  // Salary shows the figures only: "£25,000 – £27,000 Yearly" becomes "£25,000-£27,000"
  const salaryText = (s) => String(s).replace(/\s*[–—-]\s*/g, "-").replace(/\s*(?:\/|\bper\b|\ba\b)?\s*(?:yearly|annually|year|annum|p\.?a\.?)\s*$/i, "");
  all(".facts .f").forEach((row) => {
    const label = row.querySelector("dt");
    const value = row.querySelector("dd");
    if (!label || !value) return;
    const what = label.textContent.trim();
    if (what === "Location" || what === "Site" || what === "Form" || what === "Salary") {
      // The design turns these into pick-lists and shortens the salary after fonts load. Its own option lists do not hold
      // real values and the desk has nothing to save from these, so they show as plain text, set once the design's script has run.
      const text = what === "Location" ? J.location : what === "Site" ? J.site : what === "Salary" ? salaryText(J.salary) : J.platform;
      if (what === "Location") row.classList.add("loc");
      // Long locations are cut with "…" in the CSS; the full text shows on hover
      document.fonts.ready.then(() => { value.textContent = text; value.title = text; });
    }
    else if (what === "Score") {
      // Not scored: a dash in place of the score; the button still says "Not scored" to screen readers
      const span = value.querySelector("span");
      const btn = value.querySelector("button");
      if (J.score === null) {
        if (span) span.textContent = "\u2014";
        if (btn) btn.setAttribute("aria-label", "Not scored");
      } else if (span) span.textContent = J.score + " / 100";
    }
  });

  // Row sizing: each box is as wide as its text plus padding. Location takes what is left and is cut with "…".
  // When everything fits with room to spare, every box grows by the same percentage, so the padding grows evenly.
  const row = document.querySelector(".toprow > .hero > .facts");
  const fitFacts = () => {
    if (!row) return;
    const cells = [...row.querySelectorAll(":scope > .f")];
    const loc = row.querySelector(":scope > .f.loc");
    cells.forEach((c) => { c.style.width = ""; });
    const natural = cells.map((c) => c.getBoundingClientRect().width);
    const cs = getComputedStyle(row);
    const room = row.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
    const total = natural.reduce((a, w) => a + w, 0);
    if (total <= room) {
      const k = room / total;
      cells.forEach((c, i) => { c.style.width = natural[i] * k + "px"; });
    } else if (loc) {
      const others = natural.reduce((a, w, i) => (cells[i] === loc ? a : a + w), 0);
      loc.style.width = Math.max(0, room - others) + "px";
    }
  };
  document.fonts.ready.then(fitFacts);
  if (row) new ResizeObserver(fitFacts).observe(row);

  // Why it scored: the list behind the score button
  const pop = document.getElementById("score-pop");
  if (pop) {
    const rows = J.reasons.map(([pts, text]) => {
      const cls = pts > 0 ? "sp-up" : pts < 0 ? "sp-down" : "sp-zero";
      const sign = pts > 0 ? "+" : pts < 0 ? "−" : "";
      return `<li class="${cls}"><b>${sign}${Math.abs(pts)}</b><span>${esc(text)}</span></li>`;
    });
    if (J.score === null) rows.push('<li class="sp-zero"><span>No reasons stored.</span></li>');
    else rows.push(`<li class="sp-total"><b>${J.score}</b><span>Total out of 100</span></li>`);
    const ul = pop.querySelector("ul");
    if (ul) ul.innerHTML = rows.join("");
  }

  // The advert: the design moves it into the Job Description pane (an iframe), so that frame's body is replaced.
  // Its <head> (styles) is kept as the design wrote it.
  const advertFrame = document.querySelector(".blank iframe");
  if (advertFrame) {
    const paras = (J.description || "").split(/\n+/).map((p) => p.trim()).filter(Boolean);
    // A short line with no full stop ("The Role", "Requirements") is a heading; everything else is a paragraph
    const isHeading = (p) => p.length <= 60 && !/[.!?:;,]$/.test(p);
    const body = paras.length
      ? paras.map((p) => (isHeading(p) ? `<h3>${esc(p)}</h3>` : `<p>${esc(p)}</p>`)).join("")
      : "<p>No description stored for this job. Open the job advert.</p>";
    const sd = advertFrame.getAttribute("srcdoc") || "";
    const head = sd.slice(0, sd.indexOf("<body>") + "<body>".length);
    advertFrame.setAttribute("srcdoc", head + `<article class="advert"><h2>Job description</h2>${body}</article></body></html>`);
  }

  // The tailored CV, read live from the desk
  all("#p-cv .sheet iframe").forEach((f) => {
    f.removeAttribute("srcdoc");
    f.setAttribute("src", J.cvUrl);
  });
  all("a.dl").forEach((a) => { a.setAttribute("href", J.pdfUrl); });

  // Links to the real apply page and the At a glance page
  if (J.applyUrl) all('a[href*="viewdetails"]').forEach((a) => { a.setAttribute("href", J.applyUrl); });
  all('a[href*="/fill?key="]').forEach((a) => { a.setAttribute("href", J.fillUrl); });

  // Saved status and notes
  all('select[aria-label="Status"]').forEach((s) => { s.value = J.status; });
  all("input.notes, .np textarea").forEach((n) => { n.value = J.notes; });

  // Cover letter status shown on the document checklist
  const cl = document.getElementById("st-cl");
  if (cl) cl.textContent = J.cover;

  // Auto-Fill and Save: sent to the desk, ahead of the design's own demo handler.
  // Submitted: the design's own toggle still runs; only switching it on is sent (the desk writes a dated record).
  window.addEventListener("click", (e) => {
    const b = e.target.closest && e.target.closest("button");
    if (!b) return;
    const label = b.textContent.trim();
    if (label === "Submitted") {
      if (b.getAttribute("aria-pressed") === "false") window.parent.postMessage({ type: "canvas", act: "submitted" }, location.origin);
      return;
    }
    let act = null;
    if (label === "Auto-Fill") act = "autofill";
    else if (label === "Save" || label === "Save status") act = "save";
    if (!act) return;
    e.preventDefault();
    e.stopPropagation();
    const msg = { type: "canvas", act };
    if (act === "save") {
      let box = b;
      while (box && !box.querySelector("select")) box = box.parentElement;
      const sel = box && box.querySelector("select");
      const notes = document.querySelector(".track input.notes, .np textarea");
      msg.status = sel ? sel.value : "";
      msg.notes = notes ? notes.value : "";
    }
    window.parent.postMessage(msg, location.origin);
  }, true);
})();
