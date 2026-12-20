import { useI18n } from "../i18n/i18nContext";
import Icon from "../components/ui/Icon";
import { pathForPage } from "../components/layout/navigation";
import "./LandingPage.css";

function getLandingCopy(tx) {
  return {
    metrics: [
      {
        value: "4",
        label: tx("tingkat hierarki", "hierarchy levels"),
        detail: tx("Instrumen · BAB · Pasal · Ayat", "Instrument · Chapter · Article · Paragraph"),
      },
      {
        value: "3",
        label: tx("agen penalaran", "reasoning agents"),
        detail: "Researcher · Auditor · Adjudicator",
      },
      {
        value: "5",
        label: tx("relasi graf", "graph relations"),
        detail: "Amends · Repeals · Implements · Interprets · References",
      },
      {
        value: "10",
        label: tx("bagian opini", "opinion sections"),
        detail: tx("Dari ringkasan eksekutif hingga abstensi", "From executive summary to abstention"),
      },
    ],
    pipeline: [
      tx("Validasi input", "Input validation"),
      tx("Pemahaman pertanyaan", "Query understanding"),
      tx("Dekomposisi isu", "Issue decomposition"),
      tx("Perencanaan riset", "Research planning"),
      tx("Retrieval hibrida", "Hybrid retrieval"),
      tx("Retrieval hierarkis", "Hierarchical retrieval"),
      tx("Ekspansi graf", "Graph expansion"),
      tx("Fusi bukti", "Evidence fusion"),
      tx("Validitas temporal", "Temporal validity"),
      tx("Tinjauan multi-agen", "Multi-agent review"),
      tx("Sintesis jawaban", "Answer synthesis"),
      tx("Validasi sitasi", "Citation validation"),
      "Guardrails",
    ],
    chapters: [
      {
        numeral: "I",
        kicker: tx("Riset hukum", "Legal research"),
        title: tx("Pertanyaan biasa, jawaban yang bisa ditelusuri.", "Plain questions, traceable answers."),
        body: tx(
          "Retrieval hierarkis menjaga konteks lengkap dari instrumen sampai ayat, sementara pencarian leksikal mempertahankan frasa hukum yang exact seperti “Pasal 28” atau “jo.”.",
          "Hierarchical retrieval preserves full context from instrument down to paragraph, while lexical search keeps exact legal phrases like “Pasal 28” or “jo.” intact.",
        ),
        points: [
          tx("Retrieval dense dan sparse (BM25) digabungkan dengan reciprocal rank fusion.", "Dense and sparse (BM25) retrieval combined with reciprocal rank fusion."),
          tx("Setiap kutipan membawa instrumen, pasal, ayat, dan sumber asalnya.", "Every citation carries its instrument, article, paragraph, and origin."),
        ],
        page: "research",
        link: tx("Buka riset hukum", "Open legal research"),
        art: "hierarchy",
      },
      {
        numeral: "II",
        kicker: tx("Penjelajah dokumen", "Document explorer"),
        title: tx("Baca peraturan sebagaimana ia disusun.", "Read regulations as they were drafted."),
        body: tx(
          "Telusuri Instrumen → BAB → Pasal → Ayat tanpa kehilangan konteks induknya. Lihat provenance, riwayat versi, dan bandingkan perubahan antar-versi.",
          "Browse Instrument → Chapter → Article → Paragraph without losing parent context. Inspect provenance, version history, and compare changes across versions.",
        ),
        points: [
          tx("Navigasi hierarkis dengan filter domain dan status berlaku.", "Hierarchical navigation with domain and effective-status filters."),
          tx("Provenance sumber, riwayat versi, dan mode perbandingan.", "Source provenance, version history, and comparison mode."),
        ],
        page: "documents",
        link: tx("Jelajahi dokumen", "Explore documents"),
        art: "document",
      },
      {
        numeral: "III",
        kicker: tx("Graf pengetahuan", "Knowledge graph"),
        title: tx("Relasi antar-peraturan, terlihat.", "Relationships across regulations, made visible."),
        body: tx(
          "LegalGraphRAG merekam perubahan, pencabutan, implementasi, interpretasi, dan rujukan antar-instrumen, termasuk putusan Mahkamah Agung.",
          "LegalGraphRAG records amendments, repeals, implementations, interpretations, and references across instruments, including Supreme Court decisions.",
        ),
        points: [
          "AMENDS · REPEALS · IMPLEMENTS · INTERPRETS · REFERENCES.",
          tx("Telusuri rantai amandemen, jalur terpendek, dan provenance node.", "Trace amendment chains, shortest paths, and node provenance."),
        ],
        page: "graph",
        link: tx("Buka graf pengetahuan", "Open knowledge graph"),
        art: "graph",
      },
      {
        numeral: "IV",
        kicker: tx("Analisis kepatuhan", "Compliance analysis"),
        title: tx("Temuan risiko dengan tingkat yang jelas.", "Risk findings with explicit severity."),
        body: tx(
          "Uji skenario dan klausul kontrak terhadap korpus hukum. Setiap temuan diberi tingkat risiko, dasar peraturan, dan rekomendasi tindak lanjut.",
          "Test scenarios and contract clauses against the legal corpus. Every finding receives a risk tier, statutory basis, and recommended next steps.",
        ),
        points: [
          tx("Klasifikasi Kritis · Tinggi · Sedang · Rendah · Informasional.", "Critical · High · Medium · Low · Informational classification."),
          tx("Dasar peraturan dan kutipan untuk setiap temuan.", "Regulatory basis and citations for every finding."),
        ],
        page: "compliance",
        link: tx("Mulai analisis kepatuhan", "Start compliance analysis"),
        art: "risk",
      },
      {
        numeral: "V",
        kicker: "Benchmark",
        title: tx("Kualitas retrieval diukur, bukan diklaim.", "Retrieval quality measured, not claimed."),
        body: tx(
          "ILR-Bench mengevaluasi Recall@K, MRR, presisi sitasi, deteksi validitas temporal, dan kemampuan abstain ketika bukti tidak cukup.",
          "ILR-Bench evaluates Recall@K, MRR, citation precision, temporal validity detection, and abstention when evidence is insufficient.",
        ),
        points: [
          tx("Hasil per kategori, riwayat run, dan perbandingan antar-run.", "Per-category scores, run history, and cross-run comparison."),
          tx("Regression gate sebelum perubahan pipeline dirilis.", "Regression gate before shipping pipeline changes."),
        ],
        page: "benchmark",
        link: tx("Lihat benchmark", "View benchmark"),
        art: "benchmark",
      },
      {
        numeral: "VI",
        kicker: tx("Riwayat & reproduksibilitas", "History & reproducibility"),
        title: tx("Setiap riset dapat dibuka kembali.", "Every research session can be reopened."),
        body: tx(
          "Sesi menyimpan pertanyaan, jawaban, bukti, konfigurasi model, dan snapshot korpus. Beri catatan, kelompokkan ke proyek, lalu ekspor ke Markdown.",
          "Sessions store the query, answer, evidence, model configuration, and corpus snapshot. Add notes, organize into projects, and export to Markdown.",
        ),
        points: [
          tx("Snapshot korpus dan konfigurasi model per eksekusi.", "Corpus snapshot and model configuration per run."),
          tx("Catatan, proyek, perbandingan, dan ekspor Markdown.", "Notes, projects, comparison, and Markdown export."),
        ],
        page: "history",
        link: tx("Lihat riwayat riset", "View research history"),
        art: "snapshot",
      },
    ],
  };
}

function ChapterArt({ kind, tx }) {
  if (kind === "hierarchy") {
    return (
      <div className="landing-art-hierarchy" aria-hidden="true">
        <div className="landing-hier-row">
          <span>{tx("Instrumen", "Instrument")}</span>
          <strong>UU 13/2003</strong>
        </div>
        <div className="landing-hier-row landing-hier-1">
          <span>{tx("BAB", "Chapter")}</span>
          <strong>Pemutusan Hubungan Kerja</strong>
        </div>
        <div className="landing-hier-row landing-hier-2">
          <span>{tx("Pasal", "Article")}</span>
          <strong>Pasal 151</strong>
        </div>
        <div className="landing-hier-row landing-hier-3 landing-hier-active">
          <span>{tx("Ayat", "Paragraph")}</span>
          <strong>Ayat (1)</strong>
        </div>
      </div>
    );
  }

  if (kind === "document") {
    return (
      <div className="landing-art-doc" aria-hidden="true">
        <div className="landing-art-doc-head">
          <span>UUD 1945</span>
          <em>{tx("Sumber resmi", "Official source")}</em>
        </div>
        <ul>
          <li>
            <span>BAB XA</span>
            <em>Hak Asasi Manusia</em>
          </li>
          <li className="is-active">
            <span>Pasal 28D</span>
            <em>{tx("Hak atas kepastian hukum", "Right to legal certainty")}</em>
          </li>
          <li>
            <span>Ayat (1)</span>
            <em>{tx("Perlakuan yang sama", "Equal treatment")}</em>
          </li>
        </ul>
        <div className="landing-art-doc-foot">
          {tx("Provenance · Riwayat versi · Perbandingan", "Provenance · Version history · Comparison")}
        </div>
      </div>
    );
  }

  if (kind === "graph") {
    return (
      <div className="landing-art-graph" aria-hidden="true">
        <svg viewBox="0 0 320 214" role="presentation">
          <g className="landing-graph-edges">
            <path d="M160 107 74 48" />
            <path d="M160 107 252 52" />
            <path d="M160 107 72 168" />
            <path d="M160 107 250 166" />
          </g>
          <g className="landing-graph-node landing-graph-main">
            <circle cx="160" cy="107" r="43" />
            <text x="160" y="104" textAnchor="middle" className="landing-graph-title">
              UU 13/2003
            </text>
            <text x="160" y="120" textAnchor="middle" className="landing-graph-sub">
              Ketenagakerjaan
            </text>
          </g>
          <g className="landing-graph-node">
            <rect x="18" y="26" width="112" height="38" rx="9" />
            <text x="74" y="44" textAnchor="middle" className="landing-graph-title">
              UU 11/2020
            </text>
            <text x="74" y="57" textAnchor="middle" className="landing-graph-sub">
              AMENDS
            </text>
          </g>
          <g className="landing-graph-node">
            <rect x="206" y="30" width="100" height="38" rx="9" />
            <text x="256" y="48" textAnchor="middle" className="landing-graph-title">
              PP 35/2021
            </text>
            <text x="256" y="61" textAnchor="middle" className="landing-graph-sub">
              IMPLEMENTS
            </text>
          </g>
          <g className="landing-graph-node">
            <rect x="18" y="148" width="112" height="38" rx="9" />
            <text x="74" y="166" textAnchor="middle" className="landing-graph-title">
              Putusan MA
            </text>
            <text x="74" y="179" textAnchor="middle" className="landing-graph-sub">
              INTERPRETS
            </text>
          </g>
          <g className="landing-graph-node">
            <rect x="206" y="146" width="100" height="38" rx="9" />
            <text x="256" y="164" textAnchor="middle" className="landing-graph-title">
              UU 6/2023
            </text>
            <text x="256" y="177" textAnchor="middle" className="landing-graph-sub">
              REFERENCES
            </text>
          </g>
        </svg>
      </div>
    );
  }

  if (kind === "risk") {
    return (
      <div className="landing-art-risk" aria-hidden="true">
        <div className="landing-risk-head">
          <span>{tx("Matriks temuan", "Finding matrix")}</span>
          <em>{tx("Contoh klasifikasi", "Sample classification")}</em>
        </div>
        {[
          [tx("Kritis", "Critical"), "88%"],
          [tx("Tinggi", "High"), "72%"],
          [tx("Sedang", "Medium"), "54%"],
          [tx("Rendah", "Low"), "36%"],
          [tx("Informasional", "Informational"), "20%"],
        ].map(([label, width]) => (
          <div className="landing-risk-row" key={label}>
            <span>{label}</span>
            <i style={{ width }} />
          </div>
        ))}
      </div>
    );
  }

  if (kind === "benchmark") {
    return (
      <div className="landing-art-bench" aria-hidden="true">
        <div className="landing-bench-head">
          <span>ILR-Bench</span>
          <em>{tx("Per run", "Per run")}</em>
        </div>
        {[
          ["Recall@K", "Retrieval"],
          ["MRR", "Ranking"],
          [tx("Presisi sitasi", "Citation precision"), "Answer"],
          [tx("Validitas temporal", "Temporal validity"), "Validity"],
          [tx("Abstensi", "Abstention"), "Guardrail"],
        ].map(([label, tag]) => (
          <div className="landing-bench-row" key={label}>
            <span>{label}</span>
            <em>{tag}</em>
          </div>
        ))}
        <div className="landing-bench-foot">
          {tx("Riwayat run · Perbandingan · Regression gate", "Run history · Comparison · Regression gate")}
        </div>
      </div>
    );
  }

  return (
    <div className="landing-art-snapshot" aria-hidden="true">
      <div className="landing-snapshot-head">
        <span>{tx("Sesi riset", "Research session")}</span>
        <em>{tx("Tersimpan", "Saved")}</em>
      </div>
      <dl>
        <div>
          <dt>{tx("Pertanyaan", "Query")}</dt>
          <dd>{tx("PHK dan mutasi kerja", "Dismissal & job transfer")}</dd>
        </div>
        <div>
          <dt>{tx("Snapshot korpus", "Corpus snapshot")}</dt>
          <dd>{tx("Versi tercatat", "Version recorded")}</dd>
        </div>
        <div>
          <dt>{tx("Konfigurasi model", "Model config")}</dt>
          <dd>{tx("Disimpan per eksekusi", "Saved per run")}</dd>
        </div>
        <div>
          <dt>{tx("Ekspor", "Export")}</dt>
          <dd>Markdown</dd>
        </div>
      </dl>
    </div>
  );
}

export default function LandingPage({ navigate, theme, toggleTheme }) {
  const { locale, toggleLocale, t, tx } = useI18n();
  const resolvedTheme = theme === "light" ? "light" : "dark";
  const copy = getLandingCopy(tx);

  const go = (page) => (event) => {
    event.preventDefault();
    navigate(page);
  };

  return (
    <div className="landing" data-theme={resolvedTheme}>
      <a className="landing-skip" href="#landing-main">
        {tx("Lewati ke konten", "Skip to content")}
      </a>

      <header className="landing-header">
        <div className="landing-wrap landing-header-inner">
          <a
            className="landing-brand"
            href={pathForPage("landing")}
            onClick={go("landing")}
            aria-label={tx("PasalVA — beranda", "PasalVA — home")}
          >
            <span className="landing-brand-mark" aria-hidden="true">
              §
            </span>
            <span className="landing-brand-text">
              PasalVA
              <small>Legal Intelligence</small>
            </span>
          </a>

          <nav className="landing-nav" aria-label={tx("Navigasi beranda", "Home navigation")}>
            <a href={pathForPage("research")} onClick={go("research")}>
              {tx("Riset", "Research")}
            </a>
            <a href={pathForPage("documents")} onClick={go("documents")}>
              {tx("Dokumen", "Documents")}
            </a>
            <a href={pathForPage("graph")} onClick={go("graph")}>
              {tx("Graf", "Graph")}
            </a>
            <a href={pathForPage("compliance")} onClick={go("compliance")}>
              {tx("Kepatuhan", "Compliance")}
            </a>
            <a href={pathForPage("benchmark")} onClick={go("benchmark")}>
              Benchmark
            </a>
            <a href={pathForPage("documentation")} onClick={go("documentation")}>
              {tx("Dokumentasi", "Documentation")}
            </a>
          </nav>

          <div className="landing-header-actions">
            <button
              type="button"
              className="landing-icon-btn landing-lang-btn"
              onClick={toggleLocale}
              aria-label={locale === "en" ? t("common.switchToIndonesian") : t("common.switchToEnglish")}
              title={locale === "en" ? t("common.switchToIndonesian") : t("common.switchToEnglish")}
            >
              {locale === "en" ? "EN" : "ID"}
            </button>
            <button
              type="button"
              className="landing-icon-btn"
              onClick={toggleTheme}
              aria-label={resolvedTheme === "dark" ? t("common.enableLightTheme") : t("common.enableDarkTheme")}
              title={resolvedTheme === "dark" ? t("common.lightTheme") : t("common.darkTheme")}
            >
              <Icon name={resolvedTheme === "dark" ? "sun" : "moon"} size={16} />
            </button>
            <a
              className="landing-btn landing-btn-primary landing-btn-sm"
              href={pathForPage("overview")}
              onClick={go("overview")}
            >
              {tx("Buka Workspace", "Open Workspace")}
            </a>
          </div>
        </div>
      </header>

      <main id="landing-main">
        <section className="landing-hero">
          <div className="landing-wrap landing-hero-grid">
            <div className="landing-hero-copy">
              <p className="landing-eyebrow">
                <span>{tx("Edisi 2026", "2026 Edition")}</span>
                <span className="landing-eyebrow-rule" aria-hidden="true" />
                <span>Indonesian Legal Intelligence</span>
              </p>
              <h1>
                {tx("Hukum Indonesia,", "Indonesian Law,")}
                <br />
                <em>{tx("tersusun seperti ensiklopedia.", "structured like an encyclopedia.")}</em>
              </h1>
              <p className="landing-lead">
                {tx(
                  "PasalVA menghubungkan hierarki peraturan, graf relasi antar-instrumen, dan penalaran multi-agen ke dalam satu meja riset yang dapat diaudit.",
                  "PasalVA connects statutory hierarchy, cross-instrument knowledge graphs, and multi-agent reasoning in one auditable research desk.",
                )}
              </p>
              <div className="landing-cta-row">
                <a
                  className="landing-btn landing-btn-primary"
                  href={pathForPage("research")}
                  onClick={go("research")}
                >
                  {tx("Mulai Riset Hukum", "Start Legal Research")}
                  <Icon name="arrowRight" size={15} />
                </a>
                <a
                  className="landing-btn landing-btn-ghost"
                  href={pathForPage("documents")}
                  onClick={go("documents")}
                >
                  {tx("Jelajahi Korpus", "Explore Corpus")}
                </a>
              </div>
              <p className="landing-micro">
                {tx(
                  "Gratis · Tanpa akun · Setiap jawaban disertai sitasi yang dapat diperiksa",
                  "Free · No account required · Every answer includes inspectable citations",
                )}
              </p>
            </div>

            <div className="landing-entry-wrap">
              <span className="landing-entry-watermark" aria-hidden="true">
                §
              </span>
              <article className="landing-entry" aria-label={tx("Contoh entri ensiklopedia hukum", "Sample legal encyclopedia entry")}>
                <header className="landing-entry-head">
                  <p className="landing-entry-kicker">{tx("Ensiklopedia Hukum · Entri 028", "Legal Encyclopedia · Entry 028")}</p>
                  <p className="landing-entry-vol">Vol. II</p>
                </header>
                <h2>
                  Pasal 28D <span>ayat (1)</span>
                </h2>
                <p className="landing-entry-source">
                  Undang-Undang Dasar Negara Republik Indonesia Tahun 1945
                </p>
                <blockquote>
                  “Setiap orang berhak atas pengakuan, jaminan, perlindungan, dan kepastian hukum yang
                  adil serta perlakuan yang sama di hadapan hukum.”
                </blockquote>
                <dl className="landing-entry-meta">
                  <div>
                    <dt>{tx("Hierarki", "Hierarchy")}</dt>
                    <dd>UUD 1945 › BAB XA › Pasal 28D › Ayat (1)</dd>
                  </div>
                  <div>
                    <dt>{tx("Klasifikasi", "Classification")}</dt>
                    <dd>{tx("Hak konstitusional · Ketenagakerjaan", "Constitutional rights · Employment")}</dd>
                  </div>
                  <div>
                    <dt>Status</dt>
                    <dd className="landing-entry-valid">
                      <span className="landing-dot" aria-hidden="true" />
                      {tx("Berlaku · Sumber resmi", "In force · Official source")}
                    </dd>
                  </div>
                </dl>
                <footer className="landing-entry-foot">
                  <span>{tx("Contoh entri · Bukti dapat diperiksa", "Sample entry · Inspectable evidence")}</span>
                  <a href={pathForPage("documents")} onClick={go("documents")}>
                    {tx("Lihat entri", "View entry")}
                    <Icon name="arrowRight" size={12} />
                  </a>
                </footer>
              </article>
            </div>
          </div>
        </section>

        <section className="landing-band" aria-label={tx("Ringkasan kapabilitas", "Capability summary")}>
          <div className="landing-wrap landing-band-grid">
            {copy.metrics.map((metric) => (
              <div className="landing-band-item" key={metric.label}>
                <span className="landing-band-value">{metric.value}</span>
                <span className="landing-band-label">{metric.label}</span>
                <span className="landing-band-detail">{metric.detail}</span>
              </div>
            ))}
          </div>
        </section>

        <section className="landing-section landing-pipeline-section" id="cara-kerja">
          <div className="landing-wrap">
            <header className="landing-section-head">
              <p className="landing-eyebrow">{tx("Prinsip kerja", "How it works")}</p>
              <h2>{tx("Dari pertanyaan ke opini yang dapat diaudit.", "From question to auditable opinion.")}</h2>
              <p>
                {tx(
                  "Setiap tahap pipeline dapat dijalankan dan diperiksa secara terpisah. Tidak ada lompatan dari pertanyaan langsung ke kesimpulan.",
                  "Every pipeline stage can be executed and inspected independently. There are no shortcuts straight from question to conclusion.",
                )}
              </p>
            </header>
            <ol className="landing-pipeline">
              {copy.pipeline.map((step, index) => (
                <li key={step}>
                  <span className="landing-pipeline-num">{String(index + 1).padStart(2, "0")}</span>
                  <span className="landing-pipeline-label">{step}</span>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section className="landing-section landing-chapters-section" id="kapabilitas">
          <div className="landing-wrap">
            <header className="landing-section-head">
              <p className="landing-eyebrow">{tx("Kapabilitas · Enam entri", "Capabilities · Six entries")}</p>
              <h2>{tx("Satu korpus, enam cara membacanya.", "One corpus, six ways to read it.")}</h2>
              <p>
                {tx(
                  "Dari pencarian hierarkis sampai evaluasi kualitas, setiap bagian workspace menjawab pertanyaan yang berbeda tentang teks hukum.",
                  "From hierarchical lookup to quality evaluation, each workspace view answers a different question about legal text.",
                )}
              </p>
            </header>

            <div className="landing-chapters">
              {copy.chapters.map((chapter) => (
                <article className="landing-chapter" key={chapter.numeral}>
                  <div className="landing-chapter-numeral" aria-hidden="true">
                    {chapter.numeral}
                  </div>
                  <div className="landing-chapter-copy">
                    <p className="landing-chapter-kicker">{chapter.kicker}</p>
                    <h3>{chapter.title}</h3>
                    <p>{chapter.body}</p>
                    <ul>
                      {chapter.points.map((point) => (
                        <li key={point}>{point}</li>
                      ))}
                    </ul>
                    <a
                      className="landing-chapter-link"
                      href={pathForPage(chapter.page)}
                      onClick={go(chapter.page)}
                    >
                      {chapter.link}
                      <Icon name="arrowRight" size={13} />
                    </a>
                  </div>
                  <div className="landing-chapter-art">
                    <ChapterArt kind={chapter.art} tx={tx} />
                  </div>
                </article>
              ))}
            </div>
          </div>
        </section>

        <section className="landing-section landing-quote-section">
          <div className="landing-wrap landing-quote-wrap">
            <p className="landing-eyebrow">{tx("Catatan editorial", "Editorial note")}</p>
            <blockquote>“Evidence first. Reasoning second. Conclusions last.”</blockquote>
            <p className="landing-quote-body">
              {tx(
                "PasalVA tidak menggantikan penilaian hukum. Sistem ini menyusun bukti, memeriksa validitas temporal, dan menandai ketidakpastian — lalu berhenti ketika bukti tidak mencukupi.",
                "PasalVA does not replace legal judgment. It organizes evidence, verifies temporal validity, and flags uncertainty — then abstains when evidence is insufficient.",
              )}
            </p>
            <p className="landing-quote-note">{tx("Bukan pengganti nasihat hukum profesional.", "Not a substitute for professional legal advice.")}</p>
          </div>
        </section>

        <section className="landing-cta-section">
          <div className="landing-wrap landing-cta-grid">
            <div>
              <p className="landing-eyebrow">{tx("Mulai", "Get started")}</p>
              <h2>{tx("Mulai dari pertanyaan hukum Anda.", "Start with your legal question.")}</h2>
              <p>
                {tx(
                  "Susun pertanyaan, telusuri hierarki peraturan, dan periksa setiap sitasi sebelum mengambil keputusan.",
                  "Formulate your question, browse statutory hierarchy, and verify every citation before making decisions.",
                )}
              </p>
            </div>
            <div className="landing-cta-actions">
              <a
                className="landing-btn landing-btn-primary"
                href={pathForPage("research")}
                onClick={go("research")}
              >
                {tx("Buka Riset Hukum", "Open Legal Research")}
                <Icon name="arrowRight" size={15} />
              </a>
              <a
                className="landing-btn landing-btn-ghost"
                href={pathForPage("documentation")}
                onClick={go("documentation")}
              >
                {tx("Baca dokumentasi", "Read documentation")}
              </a>
            </div>
          </div>
        </section>
      </main>

      <footer className="landing-footer">
        <div className="landing-wrap">
          <div className="landing-footer-grid">
            <div className="landing-footer-brand">
              <a className="landing-brand" href={pathForPage("landing")} onClick={go("landing")}>
                <span className="landing-brand-mark" aria-hidden="true">
                  §
                </span>
                <span className="landing-brand-text">
                  PasalVA
                  <small>Legal Intelligence</small>
                </span>
              </a>
              <p>
                {tx(
                  "Workspace riset hukum Indonesia dengan retrieval hierarkis, graf pengetahuan, dan validasi sitasi.",
                  "Indonesian legal research workspace with hierarchical retrieval, knowledge graph, and citation validation.",
                )}
              </p>
              <p className="landing-footer-parent">
                This project is under{" "}
                <a href="https://nevatal.id" target="_blank" rel="noopener noreferrer">
                  nevatal.id
                </a>{" "}
                for educational purposes.
              </p>
            </div>
            <div>
              <h4>Workspace</h4>
              <a href={pathForPage("overview")} onClick={go("overview")}>
                {tx("Ringkasan", "Overview")}
              </a>
              <a href={pathForPage("research")} onClick={go("research")}>
                {tx("Riset Hukum", "Legal Research")}
              </a>
              <a href={pathForPage("documents")} onClick={go("documents")}>
                {tx("Penjelajah Dokumen", "Document Explorer")}
              </a>
              <a href={pathForPage("graph")} onClick={go("graph")}>
                {tx("Graf Pengetahuan", "Knowledge Graph")}
              </a>
            </div>
            <div>
              <h4>{tx("Sumber", "Resources")}</h4>
              <a href={pathForPage("compliance")} onClick={go("compliance")}>
                {tx("Analisis Kepatuhan", "Compliance Analysis")}
              </a>
              <a href={pathForPage("benchmark")} onClick={go("benchmark")}>
                Benchmark
              </a>
              <a href={pathForPage("documentation")} onClick={go("documentation")}>
                {tx("Dokumentasi", "Documentation")}
              </a>
              <a href={pathForPage("sources")} onClick={go("sources")}>
                {tx("Sumber Data", "Data Sources")}
              </a>
            </div>
            <div>
              <h4>Legal</h4>
              <a href="/privacy.html">Privacy Policy</a>
              <a href="/terms.html">Terms of Service</a>
              <a href="mailto:nevatalapp@gmail.com">{tx("Kontak", "Contact")}</a>
              <span className="landing-footer-meta">Personal, non-commercial project</span>
            </div>
          </div>
          <div className="landing-footer-bottom">
            <span>© 2026 Nevatal · PasalVA 2.0</span>
            <span>{tx("Bukan pengganti nasihat hukum profesional.", "Not a substitute for professional legal advice.")}</span>
          </div>
        </div>
      </footer>
    </div>
  );
}
