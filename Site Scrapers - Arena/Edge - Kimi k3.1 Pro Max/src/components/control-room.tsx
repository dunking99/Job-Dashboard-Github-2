"use client";

import { useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from "react";
import {
  buildCommand, configFor, connectors, contractColumns, requestEstimate, validateConfig,
  type Connector, type RunConfig
} from "@/lib/connectors";

export type SavedPlan = {
  id: string;
  connectorSlug: string;
  label: string;
  config: RunConfig;
  command: string;
  createdAt: string;
};

function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return <label className="field"><span>{label}</span>{children}{hint && <small>{hint}</small>}</label>;
}

function ConnectorMark({ connector }: { connector: Connector }) {
  return <span className={`connector-mark mark-${connector.slug}`} aria-hidden="true">
    <span>{connector.pack}</span><i /><i /><i />
  </span>;
}

export default function ControlRoom({ initialPlans }: { initialPlans: SavedPlan[] }) {
  const [selectedSlug, setSelectedSlug] = useState("workable");
  const [configs, setConfigs] = useState<Record<string, RunConfig>>(() =>
    Object.fromEntries(connectors.map((connector) => [connector.slug, configFor(connector)])));
  const [plans, setPlans] = useState(initialPlans);
  const [filter, setFilter] = useState("all");
  const [query, setQuery] = useState("");
  const [expanded, setExpanded] = useState<string | null>("workable");
  const [planLabel, setPlanLabel] = useState("Starling Bank weekly feed");
  const [saving, setSaving] = useState(false);
  const [toast, setToast] = useState("");
  const heroRef = useRef<HTMLElement>(null);
  const sceneRef = useRef<HTMLElement>(null);
  const plannerRef = useRef<HTMLElement>(null);
  const toastTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const selected = connectors.find((item) => item.slug === selectedSlug) ?? connectors[0];
  const config = configs[selected.slug];
  const validation = validateConfig(selected, config);
  const command = useMemo(() => {
    try { return buildCommand(selected, config); } catch { return "# Complete the highlighted configuration first"; }
  }, [selected, config]);
  const totalChecks = connectors.reduce((sum, item) => sum + item.checks, 0);
  const visible = connectors.filter((item) => {
    const kindMatch = filter === "all" || item.kind === filter;
    const haystack = `${item.name} ${item.tagline} ${item.capabilities.join(" ")}`.toLowerCase();
    return kindMatch && haystack.includes(query.toLowerCase());
  });

  useEffect(() => {
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let scheduled = false;
    const update = () => {
      scheduled = false;
      if (heroRef.current) {
        const rect = heroRef.current.getBoundingClientRect();
        const progress = reduced ? 0 : Math.max(0, Math.min(1, -rect.top / Math.max(rect.height * 0.85, 1)));
        heroRef.current.style.setProperty("--hero-progress", String(progress));
      }
      if (sceneRef.current) {
        const rect = sceneRef.current.getBoundingClientRect();
        const raw = (window.innerHeight * 0.82 - rect.top) / Math.max(rect.height * 0.75, 1);
        const progress = reduced ? 0.72 : Math.max(0, Math.min(1, raw));
        sceneRef.current.style.setProperty("--scene-progress", String(progress));
      }
    };
    const onScroll = () => {
      if (!scheduled) { scheduled = true; window.requestAnimationFrame(update); }
    };
    update();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);
    return () => {
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
    };
  }, []);

  function notify(message: string) {
    setToast(message);
    if (toastTimer.current) clearTimeout(toastTimer.current);
    toastTimer.current = setTimeout(() => setToast(""), 3600);
  }

  function choose(slug: string, goToPlanner = false) {
    setSelectedSlug(slug);
    if (goToPlanner) setTimeout(() => plannerRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 30);
  }

  function update(key: keyof RunConfig, value: string) {
    setConfigs((current) => ({ ...current, [selected.slug]: { ...current[selected.slug], [key]: value } }));
  }

  async function copyCommand() {
    if (validation) return;
    try {
      await navigator.clipboard.writeText(command);
      notify("Command copied to the clipboard.");
    } catch {
      notify("Clipboard access is unavailable; select the command text manually.");
    }
  }

  async function savePlan() {
    if (validation || saving) return;
    setSaving(true);
    try {
      const response = await fetch("/api/plans", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ connectorSlug: selected.slug, label: planLabel, config })
      });
      const data = await response.json() as { plan?: SavedPlan; error?: string };
      if (!response.ok || !data.plan) throw new Error(data.error || "Could not save this plan.");
      setPlans((current) => [data.plan as SavedPlan, ...current]);
      notify("Run plan saved to PostgreSQL.");
    } catch (error) {
      notify(error instanceof Error ? error.message : "Could not save this plan.");
    } finally {
      setSaving(false);
    }
  }

  async function deletePlan(id: string) {
    const response = await fetch(`/api/plans/${id}`, { method: "DELETE" });
    if (!response.ok) { notify("The plan could not be deleted."); return; }
    setPlans((current) => current.filter((plan) => plan.id !== id));
    notify("Saved plan deleted.");
  }

  function loadPlan(plan: SavedPlan) {
    setConfigs((current) => ({ ...current, [plan.connectorSlug]: { ...plan.config } }));
    setPlanLabel(plan.label);
    choose(plan.connectorSlug, true);
    notify("Saved configuration loaded into the planner.");
  }

  function exportPlan() {
    if (validation) return;
    const body = [
      "# PersonalJobFinder run plan", `# ${planLabel || selected.name}`,
      `# Run from connectors/${selected.slug}; common.py belongs in the parent folder.`,
      `python ${selected.file} --selftest`, command, ""
    ].join("\r\n");
    const url = URL.createObjectURL(new Blob([body], { type: "text/plain;charset=utf-8" }));
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `${selected.slug}-run-plan.ps1`;
    anchor.click();
    URL.revokeObjectURL(url);
    notify("PowerShell run plan exported.");
  }

  return <main>
    <nav className="topbar" aria-label="Primary navigation">
      <a className="brand" href="#top"><span className="brand-glyph">7</span><span>Job-site<br />connectors</span></a>
      <div className="nav-links"><a href="#catalog">Catalog</a><a href="#contract">Contract</a><a href="#planner">Run planner</a></div>
      <a className="nav-action" href="/api/connectors/common/download">common.py <span>↓</span></a>
    </nav>

    <section className="hero" id="top" ref={heroRef}>
      <div className="hero-grid" aria-hidden="true" />
      <div className="hero-noise" aria-hidden="true" />
      <div className="hero-copy">
        <p className="eyebrow hero-enter enter-1">PersonalJobFinder / Recon R01—R07</p>
        <h1 aria-label="Seven sites. Seven files. Zero shortcuts.">
          <span className="headline-mask"><span className="hero-enter enter-2">Seven sites.</span></span>
          <span className="headline-mask"><span className="hero-enter enter-3">Seven files.</span></span>
          <span className="headline-mask accent-line"><span className="hero-enter enter-4">Zero shortcuts.</span></span>
        </h1>
        <p className="hero-deck hero-enter enter-5">Stand-alone Python 3.10 collectors built only from observed packs. Real parsers, real SQLite upserts, honest requests—and an offline test harness in every file.</p>
        <div className="hero-actions hero-enter enter-6">
          <button className="button button-dark" onClick={() => plannerRef.current?.scrollIntoView({ behavior: "smooth" })}>Build a run plan <span>↘</span></button>
          <a className="text-link" href="#catalog">Inspect all seven <span>07</span></a>
        </div>
      </div>
      <div className="hero-stage hero-enter enter-4" aria-hidden="true">
        <div className="orbit orbit-one" /><div className="orbit orbit-two" /><div className="orbit orbit-three" />
        <div className="hero-seven">07</div>
        <div className="orbit-label label-a"><b>95</b><span>checks passed</span></div>
        <div className="orbit-label label-b"><b>12</b><span>fields, exactly</span></div>
        <div className="orbit-label label-c"><b>0</b><span>live calls in tests</span></div>
        <svg className="hero-path" viewBox="0 0 600 600" fill="none"><path d="M72 363C135 100 434 67 533 263C624 443 365 594 180 504" /><circle cx="72" cy="363" r="6" /><circle cx="533" cy="263" r="6" /><circle cx="180" cy="504" r="6" /></svg>
      </div>
      <div className="hero-foot hero-enter enter-6"><span>01—07 / Complete build</span><span>Scroll to inspect</span><span className="scroll-line"><i /></span></div>
    </section>

    <section className="integrity-rail" aria-label="Safety guarantees">
      <div><span className="rail-index">A</span><p><b>Honest identity</b><br />PersonalJobFinder/1.0 on every request</p></div>
      <div><span className="rail-index">B</span><p><b>Stop, never evade</b><br />403 / 429 / 503 → exit 2, no retry</p></div>
      <div><span className="rail-index">C</span><p><b>Durable output</b><br />SQLite upsert + CSV after early stops</p></div>
      <div><span className="rail-index">D</span><p><b>No invented gaps</b><br />_unknown_ text, empty unknown dates</p></div>
    </section>

    <section className="catalog section-pad" id="catalog">
      <div className="section-heading reveal-block">
        <div><p className="eyebrow">01 / The build ledger</p><h2>One site.<br /><i>One complete file.</i></h2></div>
        <p>Every connector owns its parser, network wrapper, paging loop, CLI, fixtures, and tests. No base class. No cross-imports. No hidden framework.</p>
      </div>
      <div className="catalog-tools">
        <div className="filter-tabs" role="group" aria-label="Filter connector type">
          {["all", "ATS JSON", "HTML + JSON-LD", "ASP.NET"].map((item) => <button key={item} className={filter === item ? "active" : ""} onClick={() => setFilter(item)}>{item === "all" ? "All seven" : item}</button>)}
        </div>
        <label className="search-box"><span>Search</span><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="paging, salary, postback…" /></label>
      </div>
      <p className="result-count">Showing {visible.length} of 7 connectors</p>
      <div className="connector-list">
        {visible.map((connector, index) => {
          const isOpen = expanded === connector.slug;
          return <article className={`connector-card ${isOpen ? "open" : ""}`} key={connector.slug} style={{ "--i": index } as CSSProperties}>
            <div className="connector-main">
              <ConnectorMark connector={connector} />
              <div className="connector-title"><p>{connector.pack} / {connector.kind}</p><h3>{connector.name}</h3><span>{connector.file}</span></div>
              <p className="connector-tagline">{connector.tagline}</p>
              <div className="connector-proof"><b>{connector.checks}</b><span>checks<br />passed</span></div>
              <button className="expand-button" aria-expanded={isOpen} onClick={() => setExpanded(isOpen ? null : connector.slug)}><span>{isOpen ? "Close" : "Inspect"}</span><i>{isOpen ? "−" : "+"}</i></button>
            </div>
            <div className="connector-detail-wrap"><div className="connector-detail">
              <div className="detail-rules"><div><span>Access</span><p>{connector.access}</p></div><div><span>Paging</span><p>{connector.paging}</p></div><div><span>Closed rule</span><p>{connector.sourceRule}</p></div><div><span>Captured scale</span><p>{connector.statedTotal}</p></div></div>
              <div className="detail-bottom"><div><span className="mini-label">Assumptions, made visible</span><ol>{connector.assumptions.map((item, itemIndex) => <li key={item}><i>{String(itemIndex + 1).padStart(2, "0")}</i><p>{item}</p></li>)}</ol></div>
                <div className="detail-actions"><a className="button button-outline" href={`/api/connectors/${connector.slug}/download`}>Download {connector.file}</a><button className="button button-dark" onClick={() => choose(connector.slug, true)}>Configure run</button><p>{connector.fullRequests}<br />{connector.fullTime}</p></div>
              </div>
            </div></div>
          </article>;
        })}
      </div>
      {visible.length === 0 && <div className="empty-state"><b>No connector matches that search.</b><button onClick={() => { setQuery(""); setFilter("all"); }}>Reset filters</button></div>}
    </section>

    <section className="contract section-pad" id="contract" ref={sceneRef}>
      <div className="contract-scene" aria-hidden="true">
        <div className="scene-label">12 inputs / 1 durable row</div>
        <div className="scene-field">
          {contractColumns.map(([name], index) => {
            const angle = (index / 12) * Math.PI * 2 - Math.PI / 2;
            const radius = index % 2 ? 184 : 146;
            return <span key={name} className="scene-node" style={{ "--dx": `${Math.cos(angle) * radius}px`, "--dy": `${Math.sin(angle) * radius}px`, "--n": index } as CSSProperties}>{name}</span>;
          })}
          <div className="database-core"><span>jobs</span><i>SQLite</i><b>UPSERT</b></div>
        </div>
        <p>Scroll progress converges the source fields into one conflict-safe row.</p>
      </div>
      <div className="contract-copy"><p className="eyebrow">02 / The shared contract</p><h2>Twelve keys.<br /><i>Nothing missing.</i></h2><p className="contract-intro">The connectors share a contract, not an inheritance tree. Each file imports Alex’s <code>common.py</code>; upserts happen on <code>(source, job_id)</code>.</p>
        <div className="column-ledger">{contractColumns.map(([name, description], index) => <div key={name}><span>{String(index + 1).padStart(2, "0")}</span><code>{name}</code><p>{description}</p></div>)}</div>
      </div>
    </section>

    <section className="planner section-pad" id="planner" ref={plannerRef}>
      <div className="section-heading planner-heading"><div><p className="eyebrow">03 / Run planner</p><h2>Configure once.<br /><i>Run anywhere.</i></h2></div><p>Generate a pack-valid command, save it to PostgreSQL, copy it, or export a PowerShell plan. This dashboard never claims to run a live crawl.</p></div>
      <div className="planner-tabs" role="tablist" aria-label="Choose connector">{connectors.map((item) => <button role="tab" aria-selected={selected.slug === item.slug} className={selected.slug === item.slug ? "active" : ""} key={item.slug} onClick={() => choose(item.slug)}><span>{item.pack}</span>{item.name}</button>)}</div>
      <div className="planner-grid">
        <div className="config-panel">
          <div className="panel-heading"><div><span>Configuring</span><h3>{selected.name}</h3></div><span className="file-chip">{selected.file}</span></div>
          <div className="form-grid">
            {(selected.slug === "workable" || selected.slug === "smartrecruiters") && <>
              <Field label={selected.slug === "workable" ? "Employer slug" : "Company identifier"} hint={selected.slug === "smartrecruiters" ? "Case-sensitive, e.g. Wise" : "e.g. starling-bank"}><input value={config.identifier} onChange={(event) => update("identifier", event.target.value)} /></Field>
              {selected.slug === "workable" && <Field label="Display name"><input value={config.displayName} onChange={(event) => update("displayName", event.target.value)} /></Field>}
              <Field label="Companies file (optional)" hint="Adds --companies-file"><input value={config.companiesFile} onChange={(event) => update("companiesFile", event.target.value)} placeholder="employers.txt" /></Field>
            </>}
            {selected.slug === "jobsac" && <Field label="Keyword" hint="Blank uses the connector’s nine-keyword default"><input value={config.keyword} onChange={(event) => update("keyword", event.target.value)} /></Field>}
            {selected.slug === "jobsgopublic" && <>
              <div className="mode-control"><span>Mode</span><div><button className={config.mode === "list" ? "active" : ""} onClick={() => update("mode", "list")}>List only</button><button className={config.mode === "details" ? "active" : ""} onClick={() => update("mode", "details")}>Bounded details</button></div></div>
              {config.mode === "details" && <Field label="IDs file (optional)" hint="Otherwise provide a limit"><input value={config.idsFile} onChange={(event) => update("idsFile", event.target.value)} placeholder="job-ids.txt" /></Field>}
            </>}
            <Field label="Job limit (optional)"><input inputMode="numeric" value={config.limit} onChange={(event) => update("limit", event.target.value)} placeholder="No limit" /></Field>
            <Field label="List pages (optional)"><input inputMode="numeric" value={config.pages} onChange={(event) => update("pages", event.target.value)} placeholder="All pages" /></Field>
            <Field label="Delay in seconds" hint={`Pack minimum: ${selected.minimumDelay}`}><input type="number" step="0.5" min={selected.minimumDelay} value={config.delay} onChange={(event) => update("delay", event.target.value)} /></Field>
            <Field label="Saved plan label"><input value={planLabel} onChange={(event) => setPlanLabel(event.target.value)} placeholder={`${selected.name} collection`} /></Field>
          </div>
          <div className={`validation-message ${validation ? "invalid" : "valid"}`} role="status"><span>{validation ? "!" : "✓"}</span><p>{validation || `Configuration valid. ${requestEstimate(selected, config)}.`}</p></div>
        </div>
        <div className="command-panel">
          <div className="command-top"><span>Ready for Windows 11 / Python 3.10</span><i className={validation ? "red" : "green"} /></div>
          <pre><code>{command}</code></pre>
          <div className="command-meta"><div><span>Full-run baseline</span><b>{selected.fullRequests}</b></div><div><span>Offline proof</span><b>{selected.checks} checks passed</b></div></div>
          <div className="command-actions"><button className="button button-light" disabled={!!validation} onClick={copyCommand}>Copy command</button><button className="button button-accent" disabled={!!validation || saving} onClick={savePlan}>{saving ? "Saving…" : "Save plan"}</button></div>
          <div className="download-actions"><a href={`/api/connectors/${selected.slug}/download`}>Download {selected.file} <span>↓</span></a><button disabled={!!validation} onClick={exportPlan}>Export .ps1 <span>↗</span></button></div>
          <p className="command-note">Run from <code>connectors/{selected.slug}</code>. Keep <code>common.py</code> in <code>connectors/</code>. The CSV and SQLite database are created beside the connector.</p>
        </div>
      </div>
      <div className="saved-plans">
        <div className="saved-heading"><div><p className="eyebrow">Persistent work</p><h3>Saved run plans</h3></div><span>{plans.length} stored in PostgreSQL</span></div>
        {plans.length ? <div className="plan-list">{plans.map((plan) => {
          const connector = connectors.find((item) => item.slug === plan.connectorSlug);
          return <article key={plan.id}><div><span>{connector?.pack} / {connector?.name}</span><h4>{plan.label}</h4><code>{plan.command}</code><time>{new Date(plan.createdAt).toLocaleString()}</time></div><div><button onClick={() => loadPlan(plan)}>Load</button><button onClick={() => deletePlan(plan.id)}>Delete</button></div></article>;
        })}</div> : <div className="empty-plan"><span>No saved plans yet.</span><p>Your first validated configuration will appear here and survive a reload.</p></div>}
      </div>
    </section>

    <section className="test-protocol section-pad" id="testing">
      <div className="section-heading"><div><p className="eyebrow">04 / Real-site protocol</p><h2>Offline proof first.<br /><i>Live smoke second.</i></h2></div><p>Start with fixtures, then a bounded request run. Only after checking IDs, dates, descriptions, and the count line should you start a complete collection.</p></div>
      <div className="selected-test"><div className="test-sticky"><span>{selected.pack}</span><h3>{selected.name}</h3><p>{selected.tagline}</p><a href={`/api/connectors/${selected.slug}/download`}>Get {selected.file} ↓</a></div>
        <div className="command-steps"><div><span>01 / Fixtures and integration tests</span><code>python {selected.file} --selftest</code><p>Expected: SELFTEST PASSED ({selected.checks} checks)</p></div><div><span>02 / Offline pipeline</span><code>python {selected.file} --demo</code><p>No internet and no database writes; prints rows it would save.</p></div><div><span>03 / Bounded live smoke</span><code>{selected.smoke}</code><p>{selected.slug === "workable" || selected.slug === "smartrecruiters" || selected.slug === "w4mp" ? "Expect five jobs with descriptions." : selected.expected}</p></div><div><span>04 / Full collection</span><code>{selected.fullCommand}</code><p>{selected.expected}</p></div></div>
      </div>
      <div className="validation-table-wrap"><table className="validation-table"><thead><tr><th>Site</th><th>File</th><th>Offline selftest</th><th>Live item to check</th></tr></thead><tbody>{connectors.map((item) => <tr key={item.slug}><td><span>{item.pack}</span>{item.name}</td><td><code>{item.file}</code></td><td><b>Passed {item.checks} checks</b></td><td>{item.expected}</td></tr>)}</tbody></table></div>
      <div className="final-note"><b>{totalChecks} / {totalChecks}</b><p>offline checks passed in the build sandbox using Python 3.11 with Python 3.10-compatible syntax. No website was contacted. The sandbox lacked the promised common.py, so a minimal contract-compatible implementation is included and used by every download.</p></div>
    </section>

    <footer><a className="brand footer-brand" href="#top"><span className="brand-glyph">7</span><span>Job-site<br />connectors</span></a><p>Built from R01—R07. Honest requests, visible assumptions, durable local data.</p><a href="#top">Back to top ↑</a></footer>
    <div className={`toast ${toast ? "show" : ""}`} role="status" aria-live="polite">{toast}</div>
  </main>;
}
