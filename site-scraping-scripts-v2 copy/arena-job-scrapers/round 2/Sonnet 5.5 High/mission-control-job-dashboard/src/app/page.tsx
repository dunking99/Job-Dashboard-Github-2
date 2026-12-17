export const dynamic = "force-static";

export default function HomePage() {
  return (
    <main className="grid min-h-screen place-items-center px-6 py-12">
      <section className="w-full max-w-2xl rounded-3xl bg-white p-10 shadow-[0_24px_60px_rgba(16,24,40,0.12)]">
        <p className="m-0 text-sm uppercase tracking-[0.08em] text-slate-600">Mission Control</p>
        <h1 className="mt-4 text-[clamp(2rem,5vw,3.25rem)] font-semibold leading-[1.05] text-slate-950">
          Your job dashboard lives on your own computer
        </h1>
        <p className="mt-4 text-base text-slate-700">
          Mission Control is a standard-library Python app in{" "}
          <code>site-scraping-scripts/mission_control/</code>. Double-click{" "}
          <code>Mission Control.command</code> (Mac) or <code>Mission Control.bat</code> (Windows), or run{" "}
          <code>python server.py</code>, then open <code>http://127.0.0.1:8600</code>. See the README in that folder.
        </p>
      </section>
    </main>
  );
}
