import React from "react";

export default function Navbar({ activeTab, setActiveTab }) {
  const tabs = [
    { id: "assistant", label: "AI Legal Assistant", icon: "⚖️" },
    { id: "documents", label: "Document Explorer", icon: "📜" },
    { id: "graph", label: "Knowledge Graph", icon: "🕸️" },
    { id: "compliance", label: "Case Compliance", icon: "🔍" },
    { id: "benchmark", label: "ILR Benchmark", icon: "📊" },
  ];

  return (
    <header className="border-b border-slate-700 bg-slate-900/90 backdrop-blur sticky top-0 z-30 px-4 py-3">
      <div className="max-w-7xl mx-auto flex flex-col md:flex-row items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="h-10 w-10 rounded-lg bg-emerald-600/20 border border-emerald-500/30 flex items-center justify-center text-xl text-emerald-400 font-bold shadow-inner">
            §
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="font-bold text-lg text-white tracking-wide">
                PasalVA
              </span>
              <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
                Legal Intelligence 2.0
              </span>
            </div>
            <p className="text-xs text-slate-400">
              Indonesian Statutory Research, Hierarchical RAG & Multi-Agent Reasoning
            </p>
          </div>
        </div>

        {/* Tab Switcher */}
        <nav className="flex items-center gap-1 bg-slate-800/80 p-1 rounded-xl border border-slate-700">
          {tabs.map((tab) => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={`px-3 py-1.5 text-xs font-medium rounded-lg transition-all flex items-center gap-1.5 ${
                activeTab === tab.id
                  ? "bg-emerald-600 text-white shadow-sm font-semibold"
                  : "text-slate-300 hover:text-white hover:bg-slate-700/60"
              }`}
            >
              <span>{tab.icon}</span>
              <span>{tab.label}</span>
            </button>
          ))}
        </nav>

        {/* Orchestrator Badge */}
        <div className="hidden lg:flex items-center gap-2 text-xs bg-slate-800/60 border border-slate-700/60 px-3 py-1.5 rounded-lg text-slate-300">
          <span className="h-2 w-2 rounded-full bg-emerald-400 animate-pulse"></span>
          <span>Orchestrator:</span>
          <span className="font-mono text-emerald-400 font-medium">OpenRouter Free Tier</span>
        </div>
      </div>
    </header>
  );
}
