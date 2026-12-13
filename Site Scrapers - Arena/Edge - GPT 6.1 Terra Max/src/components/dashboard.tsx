"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  ArrowDownToLine, ArrowRight, BookOpen, Check, CheckCircle2, ChevronDown,
  ChevronRight, CircleAlert, Clock3, Code2, Copy, ExternalLink, FileCode2,
  History, Layers3, LayoutGrid, LoaderCircle, Play, Search, ShieldCheck,
  Sparkles, Terminal, X,
} from "lucide-react";
import type { Connector } from "@/lib/connectors";

type Run = {
  id: number;
  connector: string;
  action: string;
  outcome: string;
  output: string;
  createdAt: string;
};
type Prerequisites = { common: boolean; beautifulSoup: boolean };
type Filter = "All" | "API" | "HTML";

function ConnectorMark({ connector, large = false }: { connector: Connector; large?: boolean }) {
  return <span className={`connector-mark mark-${connector.color}${large ? " mark-large" : ""}`}>{connector.initials}</span>;
}

function CopyButton({ value }: { value: string }) {
  const [copied, setCopied] = useState(false);
  const [failed, setFailed] = useState(false);
  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true); setFailed(false);
      window.setTimeout(() => setCopied(false), 2000);
    } catch { setFailed(true); }
  }
  return <button className="copy-button" onClick={copy} aria-label={copied ? "Copied" : failed ? "Copy unavailable" : "Copy command"} title={failed ? "Select the command to copy it" : "Copy command"}>{copied ? <Check size={14} /> : <Copy size={14} />}</button>;
}

export function Dashboard({ connectors }: { connectors: Connector[] }) {
  const [selectedId, setSelectedId] = useState(connectors[0].id);
  const [filter, setFilter] = useState<Filter>("All");
  const [query, setQuery] = useState("");
  const [runs, setRuns] = useState<Run[]>([]);
  const [prerequisites, setPrerequisites] = useState<Prerequisites | null>(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const [expandedRun, setExpandedRun] = useState<number | null>(null);
  const [assumptionsOpen, setAssumptionsOpen] = useState(false);

  const refresh = useCallback(async () => {
    try {
      const response = await fetch("/api/connectors", { cache: "no-store" });
      if (!response.ok) throw new Error("Could not load workspace status.");
      const data = await response.json();
      setRuns(data.runs); setPrerequisites(data.prerequisites);
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Could not load workspace status.");
    } finally { setLoading(false); }
  }, []);
  useEffect(() => { void refresh(); }, [refresh]);

  const selected = connectors.find((c) => c.id === selectedId) || connectors[0];
  const visible = useMemo(() => connectors.filter((connector) => {
    const categoryMatch = filter === "All" || (filter === "API" ? connector.category === "API" : connector.category !== "API");
    const term = query.trim().toLowerCase();
    return categoryMatch && (!term || `${connector.name} ${connector.categoryLabel} ${connector.scope}`.toLowerCase().includes(term));
  }), [connectors, filter, query]);
  const totalChecks = connectors.reduce((sum, c) => sum + c.checks, 0);
  const selectedRuns = runs.filter((run) => run.connector === selected.id);

  async function runAction(action: "demo" | "selftest") {
    setNotice(""); setRunning(action);
    try {
      const response = await fetch("/api/connectors", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id: selected.id, action }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "Could not run the check.");
      setRuns((previous) => [result.run, ...previous].slice(0, 30));
      setExpandedRun(result.run.id);
      if (result.run.outcome === "failed") setNotice("The offline run stopped. Open its output below for the reason.");
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Could not run the check.");
    } finally { setRunning(null); }
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="#overview" aria-label="Jobkit overview">
          <span className="brand-icon"><Layers3 size={19} strokeWidth={2.2} /></span>
          <span>jobkit<span className="brand-dot">.</span></span>
        </a>
        <div className="workspace-label">YOUR WORKSPACE</div>
        <nav className="side-nav" aria-label="Workspace navigation">
          <a className="nav-active" href="#overview"><LayoutGrid size={17} /> Overview <span className="nav-tick" /></a>
          <a href="#sources"><FileCode2 size={17} /> Connectors <span className="nav-count">07</span></a>
          <a href="#activity"><History size={17} /> Run history</a>
          <a href="#setup"><BookOpen size={17} /> Getting started</a>
        </nav>
        <div className="sidebar-spacer" />
        <div className="safe-card">
          <span className="safe-icon"><ShieldCheck size={17} /></span>
          <strong>Polite by default</strong>
          <p>Honest requests, sensible delays, and no retrying a block.</p>
        </div>
        <div className="profile"><span className="avatar">H</span><span><strong>Alex&apos;s workspace</strong><small>Personal job finder</small></span><ChevronDown size={15} /></div>
      </aside>

      <main className="main-content" id="overview">
        <div className="topbar">
          <div className="breadcrumbs"><span>WORKSPACE</span><ChevronRight size={13} /><strong>OVERVIEW</strong></div>
          <div className="top-actions"><span className="local-pill"><span /> Local-first workspace</span><a href="#setup" className="top-help">Setup guide <ArrowRight size={14} /></a></div>
        </div>

        <div className="page-heading">
          <div>
            <div className="eyebrow"><span className="eyebrow-spark"><Sparkles size={13} /></span> YOUR CONNECTOR WORKSPACE</div>
            <h1>One place for every source<span>.</span></h1>
            <p>Seven independent connectors. A little more clarity for your job search.</p>
          </div>
          <a href="#setup" className="outline-button heading-button">Get started <ArrowRight size={16} /></a>
        </div>

        {notice && <div className="notice" role="status"><CircleAlert size={17} /><span>{notice}</span><button onClick={() => setNotice("")} aria-label="Dismiss notice"><X size={15} /></button></div>}

        <section className="metrics" aria-label="Workspace summary">
          <div className="metric-card">
            <div className="metric-top"><span>YOUR SOURCES</span><span className="metric-icon metric-green"><Layers3 size={17} /></span></div>
            <div className="metric-number">07 <small>connectors</small></div>
            <p><span className="metric-dot" /> One standalone file per site</p>
          </div>
          <div className="metric-card">
            <div className="metric-top"><span>OFFLINE CHECKS</span><span className="metric-icon metric-lilac"><CheckCircle2 size={17} /></span></div>
            <div className="metric-number">{totalChecks} <small>checks passed*</small></div>
            <p><span className="metric-dot" /> Tested using a temporary helper double</p>
          </div>
          <div className="metric-card">
            <div className="metric-top"><span>LIVE SITE REQUESTS</span><span className="metric-icon metric-peach"><ShieldCheck size={17} /></span></div>
            <div className="metric-number">00 <small>during this build</small></div>
            <p><span className="metric-dot" /> Built from the recon packs only</p>
          </div>
        </section>

        <section id="sources" className="sources-section">
          <div className="section-heading">
            <div><div className="section-kicker">THE COLLECTION</div><h2>Your connectors <span className="count-badge">07</span></h2><p>Pick a source to see its details and download the file.</p></div>
            <span className="capture-label"><span className="capture-dot" /> Recon captured Nov 03, 2026</span>
          </div>

          <div className="content-grid">
            <div className="library-card">
              <div className="library-toolbar">
                <div className="filter-tabs" role="group" aria-label="Filter connectors">
                  {(["All", "API", "HTML"] as Filter[]).map((item) => <button key={item} onClick={() => setFilter(item)} className={filter === item ? "filter-active" : ""}>{item === "All" ? "All sources" : item}</button>)}
                </div>
                <label className="search-box"><Search size={15} /><input placeholder="Search sources..." value={query} onChange={(e) => setQuery(e.target.value)} aria-label="Search connectors" /></label>
              </div>
              <div className="table-heading"><span>SOURCE</span><span>COLLECTION</span><span>MIN. DELAY</span><span>CHECKS*</span><span /></div>
              <div className="source-list">
                {visible.map((connector, i) => <button key={connector.id} className={`source-row ${connector.id === selected.id ? "source-selected" : ""}`} onClick={() => { setSelectedId(connector.id); setAssumptionsOpen(false); }} aria-pressed={connector.id === selected.id}>
                  <span className="source-identity"><ConnectorMark connector={connector} /><span className="source-copy"><strong>{connector.name}</strong><small>{connector.categoryLabel}</small></span></span>
                  <span className="scope-cell">{connector.scope}</span>
                  <span className="delay-cell">{connector.delay}</span>
                  <span className="check-cell"><CheckCircle2 size={14} /> {connector.checks} passed</span>
                  <span className="row-arrow"><ChevronRight size={16} /></span>
                  <span className="sr-only">Select source {i + 1}</span>
                </button>)}
                {visible.length === 0 && <div className="empty-search"><Search size={19} /><strong>No matching sources</strong><span>Try another search or filter.</span></div>}
              </div>
              <div className="library-footer"><span><span className="tiny-dot" /> {visible.length} of {connectors.length} sources shown</span><span>*Fixture tests used a helper double</span></div>
            </div>

            <aside className="detail-card" aria-label={`${selected.name} connector details`}>
              <div className="detail-topline"><span>SOURCE DETAILS</span><span className="pack-pill">{selected.pack}</span></div>
              <div className="detail-title"><ConnectorMark connector={selected} large /><div><h3>{selected.name}</h3><span>{selected.categoryLabel}</span></div></div>
              <p className="detail-description">{selected.description}</p>
              <div className="detail-rule" />
              <div className="detail-facts">
                <div><span>OBSERVED IN PACK</span><strong>{selected.observed}</strong></div>
                <div><span>MINIMUM DELAY</span><strong>{selected.delay} / request</strong></div>
                <div className="full-fact"><span>ROUGH FULL-RUN TIME</span><strong><Clock3 size={14} /> {selected.duration}</strong></div>
              </div>
              {selected.id === "jobsgopublic" && <div className="detail-warning"><CircleAlert size={15} /><span>Slow by rule. List mode resumes from the last completed page.</span></div>}
              <div className="detail-actions">
                <a className="primary-button" href={`/api/connectors/${selected.id}/download`}><ArrowDownToLine size={16} /> Download {selected.id}.py</a>
                <div className="secondary-actions">
                  <button className="secondary-button" disabled={running !== null} onClick={() => void runAction("selftest")}>{running === "selftest" ? <LoaderCircle className="spinner" size={15} /> : <CheckCircle2 size={15} />} Selftest</button>
                  <button className="secondary-button" disabled={running !== null} onClick={() => void runAction("demo")}>{running === "demo" ? <LoaderCircle className="spinner" size={15} /> : <Play size={15} />} Demo</button>
                </div>
              </div>
              <button className="assumptions-toggle" onClick={() => setAssumptionsOpen(!assumptionsOpen)} aria-expanded={assumptionsOpen}>Assumptions <ChevronDown className={assumptionsOpen ? "rotate" : ""} size={16} /></button>
              {assumptionsOpen && <ul className="assumptions-list">{selected.assumptions.map((a) => <li key={a}>{a}</li>)}</ul>}
              <div className="detail-bottom"><span className="detail-bottom-icon"><Code2 size={15} /></span><span>Python 3.10+ <span>·</span> Windows-ready</span></div>
            </aside>
          </div>
        </section>

        <div className="lower-grid">
          <section className="history-card" id="activity">
            <div className="card-heading"><div><div className="section-kicker">OFFLINE ONLY</div><h2>Recent activity</h2><p>Runs started from this dashboard are saved here.</p></div><span className="header-icon"><History size={18} /></span></div>
            {loading ? <div className="history-empty"><LoaderCircle size={19} className="spinner" /><span>Loading history...</span></div> : runs.length === 0 ? <div className="history-empty"><span className="empty-icon"><Terminal size={20} /></span><strong>No dashboard runs yet</strong><span>Choose a connector and try its offline demo or selftest.</span></div> : <div className="history-list">
              {(selectedRuns.length ? selectedRuns : runs).slice(0, 4).map((run) => <div className="history-entry" key={run.id}>
                <button className="history-row" onClick={() => setExpandedRun(expandedRun === run.id ? null : run.id)} aria-expanded={expandedRun === run.id}>
                  <span className={`run-icon ${run.outcome === "passed" ? "run-passed" : "run-failed"}`}>{run.outcome === "passed" ? <Check size={15} /> : <X size={15} />}</span>
                  <span className="history-name"><strong>{connectors.find((c) => c.id === run.connector)?.name || run.connector} · {run.action}</strong><small>{new Date(run.createdAt).toLocaleString()}</small></span>
                  <span className={`run-status ${run.outcome}`}>{run.outcome}</span><ChevronDown size={15} />
                </button>
                {expandedRun === run.id && <pre className="run-output">{run.output}</pre>}
              </div>)}
            </div>}
          </section>

          <section className="setup-card" id="setup">
            <div className="card-heading"><div><div className="section-kicker">A QUICK HEADS-UP</div><h2>Before you run</h2><p>A couple of things to get the scripts ready.</p></div><span className="header-icon"><BookOpen size={18} /></span></div>
            <div className="setup-steps">
              <div className="setup-step"><span className="step-number">01</span><div><strong>Bring your existing common.py</strong><p>Put it in the folder above <code>connectors</code>. It wasn&apos;t supplied in this workspace.</p></div><span className={`setup-state ${prerequisites?.common ? "ready" : "needed"}`}>{loading ? "Checking" : prerequisites?.common ? "Found" : "Needed"}</span></div>
              <div className="setup-step"><span className="step-number">02</span><div><strong>Install Beautiful Soup</strong><p>Use Python 3.10+ and run <code>python -m pip install beautifulsoup4</code>.</p></div><span className={`setup-state ${prerequisites?.beautifulSoup ? "ready" : "needed"}`}>{loading ? "Checking" : prerequisites?.beautifulSoup ? "Found" : "Needed"}</span></div>
              <div className="setup-step"><span className="step-number">03</span><div><strong>Test, then collect</strong><p>From the connectors folder, try a small run before a full crawl.</p></div></div>
            </div>
            <div className="command-block"><div><span>SELECTED SOURCE · SMOKE TEST</span><code>{selected.smoke}</code></div><CopyButton value={selected.smoke} /></div>
            <div className="setup-foot"><span><CircleAlert size={14} /> Captured totals change over time.</span><a href={`/api/connectors/${selected.id}/download`}>Get the file <ExternalLink size={13} /></a></div>
          </section>
        </div>
        <footer className="page-footer"><span>Made for a more thoughtful job search.</span><span>No live crawls are started from this dashboard.</span></footer>
      </main>
    </div>
  );
}
