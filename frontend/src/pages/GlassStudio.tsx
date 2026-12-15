import { lazy, Suspense, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { GlassButton } from "@/components/liquid-glass/glass-button";
const modules = import.meta.glob<{default: React.ComponentType}>("./glass-demos/*.tsx");
const demos = Object.entries(modules).map(([path, load]) => ({
  id: path.split("/").pop()!.replace(".tsx", ""),
  Component: lazy(load),
}));
export default function GlassStudio() {
  const [selected, setSelected] = useState(demos[0].id);
  const [dark, setDark] = useState(() => document.documentElement.classList.contains("dark"));
  useEffect(() => { document.documentElement.classList.toggle("dark", dark); }, [dark]);
  const current = demos.find(d => d.id === selected)!;
  return <main className="min-h-screen bg-[#f6f3f0] text-neutral-900 dark:bg-[#19191d] dark:text-white px-4 py-8 sm:px-8">
    <div className="mx-auto max-w-6xl">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <GlassButton asChild><Link to="/app">Back to RetailMind</Link></GlassButton>
        <GlassButton onClick={() => setDark(v => !v)}>{dark ? "Light mode" : "Dark mode"}</GlassButton>
      </header>
      <p className="mt-10 text-sm font-semibold uppercase tracking-widest text-wine dark:text-peach">RetailMind · Design studio</p>
      <h1 className="mt-2 font-sans text-4xl font-bold tracking-tight sm:text-6xl">Liquid Glass</h1>
      <p className="mt-4 max-w-2xl text-sm opacity-75">Explore the original WebGL2 components and spring animations in an isolated demonstration. These sample actions never submit real orders or change inventory.</p>
      <div className="mt-8 grid gap-5 md:grid-cols-[240px_minmax(0,1fr)]">
        <nav aria-label="Glass components" className="rounded-2xl border border-black/10 p-3 dark:border-white/10">
          {demos.map(d => <button key={d.id} type="button" aria-pressed={selected === d.id} onClick={() => setSelected(d.id)} className={"block w-full rounded-xl px-3 py-2 text-left text-sm capitalize "+(selected===d.id?"bg-wine text-white":"hover:bg-black/5 dark:hover:bg-white/10")}>{d.id.replace(/^glass-/, "").replace(/-basic$| -compact$/g, "").replaceAll("-", " ")}</button>)}
        </nav>
        <section className="min-w-0 rounded-3xl border border-black/10 bg-white p-4 dark:border-white/10 dark:bg-[#242428]">
          <h2 className="mb-2 font-sans text-lg font-semibold capitalize">{current.id.replaceAll("-", " ")}</h2>
          <div className="relative isolate flex min-h-[28rem] w-full items-center justify-center overflow-hidden">
            <Suspense fallback={<p role="status">Loading component…</p>}><current.Component key={current.id}/></Suspense>
          </div>
        </section>
      </div>
      <p className="mt-6 text-xs opacity-70">Original components and examples: <a className="underline" href="https://github.com/bilalgursen/liquid-glass">Liquid Glass UI by bilalgursen</a> · MIT license.</p>
    </div>
  </main>;
}
