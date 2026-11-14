import React, { useState } from "react";
import Navbar from "./component/LegalIntelligence/Navbar";
import LegalAssistantTab from "./component/LegalIntelligence/LegalAssistantTab";
import DocumentExplorerTab from "./component/LegalIntelligence/DocumentExplorerTab";
import KnowledgeGraphTab from "./component/LegalIntelligence/KnowledgeGraphTab";
import ComplianceTab from "./component/LegalIntelligence/ComplianceTab";
import BenchmarkTab from "./component/LegalIntelligence/BenchmarkTab";
import PasalChatbot from "./component/Chatbot/PasalChatbot";
import "./App.css";

export default function App() {
  const [activeTab, setActiveTab] = useState("assistant");
  const [showLegacyVoiceModal, setShowLegacyVoiceModal] = useState(false);

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col font-sans selection:bg-emerald-500 selection:text-white">
      {/* Top Navigation */}
      <Navbar activeTab={activeTab} setActiveTab={setActiveTab} />

      {/* Main Container */}
      <main className="flex-1 max-w-7xl w-full mx-auto p-4 md:p-6">
        {activeTab === "assistant" && <LegalAssistantTab />}
        {activeTab === "documents" && <DocumentExplorerTab />}
        {activeTab === "graph" && <KnowledgeGraphTab />}
        {activeTab === "compliance" && <ComplianceTab />}
        {activeTab === "benchmark" && <BenchmarkTab />}
      </main>

      {/* Optional Legacy Voice Interface Floating Button */}
      <div className="fixed bottom-4 right-4 z-20">
        <button
          onClick={() => setShowLegacyVoiceModal(!showLegacyVoiceModal)}
          className="flex items-center gap-2 bg-slate-800/90 hover:bg-slate-700 text-slate-200 hover:text-white text-xs px-3.5 py-2 rounded-full border border-slate-700 shadow-xl backdrop-blur transition cursor-pointer"
          title="Buka Antarmuka Suara Opsional"
        >
          <span>🎙️</span>
          <span>{showLegacyVoiceModal ? "Tutup Suara" : "Mode Suara Aksesibilitas"}</span>
        </button>
      </div>

      {/* Floating Voice Modal */}
      {showLegacyVoiceModal && (
        <div className="fixed inset-0 z-40 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-700 rounded-3xl w-full max-w-md p-4 shadow-2xl relative">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800 mb-3">
              <span className="font-bold text-sm text-white flex items-center gap-2">
                <span>🎙️</span> Voice Assistant (Opsional)
              </span>
              <button
                onClick={() => setShowLegacyVoiceModal(false)}
                className="text-slate-400 hover:text-white text-sm px-2 py-0.5 rounded-lg bg-slate-800"
              >
                ✕
              </button>
            </div>
            <div className="h-[480px] overflow-hidden">
              <PasalChatbot />
            </div>
          </div>
        </div>
      )}

      {/* Footer */}
      <footer className="border-t border-slate-800 bg-slate-900/60 py-4 px-6 text-center text-xs text-slate-500">
        PasalVA Indonesian Legal Intelligence System · Orchestrated via OpenRouter Free Tier & Hierarchical LawRAG
      </footer>
    </div>
  );
}
