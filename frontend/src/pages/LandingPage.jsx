import Icon from "../components/ui/Icon";
import { pathForPage } from "../components/layout/navigation";
import "./LandingPage.css";

const METRICS = [
  {
    value: "4",
    label: "tingkat hierarki",
    detail: "Instrumen · BAB · Pasal · Ayat",
  },
  {
    value: "3",
    label: "agen penalaran",
    detail: "Researcher · Auditor · Adjudicator",
  },
  {
    value: "5",
    label: "relasi graf",
    detail: "Amends · Repeals · Implements · Interprets · References",
  },
  {
    value: "10",
    label: "bagian opini",
    detail: "Dari ringkasan eksekutif hingga abstensi",
  },
];

const PIPELINE = [
  "Validasi input",
  "Pemahaman pertanyaan",
  "Dekomposisi isu",
  "Perencanaan riset",
  "Retrieval hibrida",
  "Retrieval hierarkis",
  "Ekspansi graf",
  "Fusi bukti",
  "Validitas temporal",
  "Tinjauan multi-agen",
  "Sintesis jawaban",
  "Validasi sitasi",
  "Guardrails",
];

const CHAPTERS = [
  {
    numeral: "I",
    kicker: "Riset hukum",
    title: "Pertanyaan biasa, jawaban yang bisa ditelusuri.",
    body:
      "Retrieval hierarkis menjaga konteks lengkap dari instrumen sampai ayat, sementara pencarian leksikal mempertahankan frasa hukum yang exact seperti “Pasal 28” atau “jo.”.",
    points: [
      "Retrieval dense dan sparse (BM25) digabungkan dengan reciprocal rank fusion.",
      "Setiap kutipan membawa instrumen, pasal, ayat, dan sumber asalnya.",
    ],
    page: "research",
    link: "Buka riset hukum",
    art: "hierarchy",
  },
  {
    numeral: "II",
    kicker: "Penjelajah dokumen",
    title: "Baca peraturan sebagaimana ia disusun.",
    body:
      "Telusuri Instrumen → BAB → Pasal → Ayat tanpa kehilangan konteks induknya. Lihat provenance, riwayat versi, dan bandingkan perubahan antar-versi.",
    points: [
      "Navigasi hierarkis dengan filter domain dan status berlaku.",
      "Provenance sumber, riwayat versi, dan mode perbandingan.",
    ],
    page: "documents",
    link: "Jelajahi dokumen",
    art: "document",
  },
  {
    numeral: "III",
    kicker: "Graf pengetahuan",
    title: "Relasi antar-peraturan, terlihat.",
    body:
      "LegalGraphRAG merekam perubahan, pencabutan, implementasi, interpretasi, dan rujukan antar-instrumen, termasuk putusan Mahkamah Agung.",
    points: [
      "AMENDS · REPEALS · IMPLEMENTS · INTERPRETS · REFERENCES.",
      "Telusuri rantai amandemen, jalur terpendek, dan provenance node.",
    ],
    page: "graph",
    link: "Buka graf pengetahuan",
    art: "graph",
  },
  {
    numeral: "IV",
    kicker: "Analisis kepatuhan",
    title: "Temuan risiko dengan tingkat yang jelas.",
    body:
      "Uji skenario dan klausul kontrak terhadap korpus hukum. Setiap temuan diberi tingkat risiko, dasar peraturan, dan rekomendasi tindak lanjut.",
    points: [
      "Klasifikasi Kritis · Tinggi · Sedang · Rendah · Informasional.",
      "Dasar peraturan dan kutipan untuk setiap temuan.",
    ],
    page: "compliance",
    link: "Mulai analisis kepatuhan",
    art: "risk",
  },
  {
    numeral: "V",
    kicker: "Benchmark",
    title: "Kualitas retrieval diukur, bukan diklaim.",
    body:
      "ILR-Bench mengevaluasi Recall@K, MRR, presisi sitasi, deteksi validitas temporal, dan kemampuan abstain ketika bukti tidak cukup.",
    points: [
      "Hasil per kategori, riwayat run, dan perbandingan antar-run.",
      "Regression gate sebelum perubahan pipeline dirilis.",
    ],
    page: "benchmark",
    link: "Lihat benchmark",
    art: "benchmark",
  },
  {
    numeral: "VI",
    kicker: "Riwayat & reproduksibilitas",
    title: "Setiap riset dapat dibuka kembali.",
    body:
      "Sesi menyimpan pertanyaan, jawaban, bukti, konfigurasi model, dan snapshot korpus. Beri catatan, kelompokkan ke proyek, lalu ekspor ke Markdown.",
    points: [
      "Snapshot korpus dan konfigurasi model per eksekusi.",
      "Catatan, proyek, perbandingan, dan ekspor Markdown.",
    ],
    page: "history",
    link: "Lihat riwayat riset",
    art: "snapshot",
  },
];

function ChapterArt({ kind }) {
  if (kind === "hierarchy") {
    return (
      <div className="landing-art-hierarchy" aria-hidden="true">
        <div className="landing-hier-row">
          <span>Instrumen</span>
          <strong>UU 13/2003</strong>
        </div>
        <div className="landing-hier-row landing-hier-1">
          <span>BAB</span>
          <strong>Pemutusan Hubungan Kerja</strong>
        </div>
        <div className="landing-hier-row landing-hier-2">
          <span>Pasal</span>
          <strong>Pasal 151</strong>
        </div>
        <div className="landing-hier-row landing-hier-3 landing-hier-active">
          <span>Ayat</span>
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
          <em>Sumber resmi</em>
        </div>
        <ul>
          <li>
            <span>BAB XA</span>
            <em>Hak Asasi Manusia</em>
          </li>
          <li className="is-active">
            <span>Pasal 28D</span>
            <em>Hak atas kepastian hukum</em>
          </li>
          <li>
            <span>Ayat (1)</span>
            <em>Perlakuan yang sama</em>
          </li>
        </ul>
        <div className="landing-art-doc-foot">Provenance · Riwayat versi · Perbandingan</div>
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
          <span>Matriks temuan</span>
          <em>Contoh klasifikasi</em>
        </div>
        {[
          ["Kritis", "88%"],
          ["Tinggi", "72%"],
          ["Sedang", "54%"],
          ["Rendah", "36%"],
          ["Informasional", "20%"],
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
          <em>Per run</em>
        </div>
        {[
          ["Recall@K", "Retrieval"],
          ["MRR", "Ranking"],
          ["Presisi sitasi", "Answer"],
          ["Validitas temporal", "Validity"],
          ["Abstensi", "Guardrail"],
        ].map(([label, tag]) => (
          <div className="landing-bench-row" key={label}>
            <span>{label}</span>
            <em>{tag}</em>
          </div>
        ))}
        <div className="landing-bench-foot">Riwayat run · Perbandingan · Regression gate</div>
      </div>
    );
  }

  return (
    <div className="landing-art-snapshot" aria-hidden="true">
      <div className="landing-snapshot-head">
        <span>Sesi riset</span>
        <em>Tersimpan</em>
      </div>
      <dl>
        <div>
          <dt>Pertanyaan</dt>
          <dd>PHK dan mutasi kerja</dd>
        </div>
        <div>
          <dt>Snapshot korpus</dt>
          <dd>Versi tercatat</dd>
        </div>
        <div>
          <dt>Konfigurasi model</dt>
          <dd>Disimpan per eksekusi</dd>
        </div>
        <div>
          <dt>Ekspor</dt>
          <dd>Markdown</dd>
        </div>
      </dl>
    </div>
  );
}

export default function LandingPage({ navigate, theme, toggleTheme }) {
  const resolvedTheme = theme === "light" ? "light" : "dark";

  const go = (page) => (event) => {
    event.preventDefault();
    navigate(page);
  };

  return (
    <div className="landing" data-theme={resolvedTheme}>
      <a className="landing-skip" href="#landing-main">
        Lewati ke konten
      </a>

      <header className="landing-header">
        <div className="landing-wrap landing-header-inner">
          <a
            className="landing-brand"
            href={pathForPage("landing")}
            onClick={go("landing")}
            aria-label="PasalVA — beranda"
          >
            <span className="landing-brand-mark" aria-hidden="true">
              §
            </span>
            <span className="landing-brand-text">
              PasalVA
              <small>Legal Intelligence</small>
            </span>
          </a>

          <nav className="landing-nav" aria-label="Navigasi beranda">
            <a href={pathForPage("research")} onClick={go("research")}>
              Riset
            </a>
            <a href={pathForPage("documents")} onClick={go("documents")}>
              Dokumen
            </a>
            <a href={pathForPage("graph")} onClick={go("graph")}>
              Graf
            </a>
            <a href={pathForPage("compliance")} onClick={go("compliance")}>
              Kepatuhan
            </a>
            <a href={pathForPage("benchmark")} onClick={go("benchmark")}>
              Benchmark
            </a>
            <a href={pathForPage("documentation")} onClick={go("documentation")}>
              Dokumentasi
            </a>
          </nav>

          <div className="landing-header-actions">
            <button
              type="button"
              className="landing-icon-btn"
              onClick={toggleTheme}
              aria-label={resolvedTheme === "dark" ? "Aktifkan tema terang" : "Aktifkan tema gelap"}
              title={resolvedTheme === "dark" ? "Tema terang" : "Tema gelap"}
            >
              <Icon name={resolvedTheme === "dark" ? "sun" : "moon"} size={16} />
            </button>
            <a
              className="landing-btn landing-btn-primary landing-btn-sm"
              href={pathForPage("overview")}
              onClick={go("overview")}
            >
              Buka Workspace
            </a>
          </div>
        </div>
      </header>

      <main id="landing-main">
        <section className="landing-hero">
          <div className="landing-wrap landing-hero-grid">
            <div className="landing-hero-copy">
              <p className="landing-eyebrow">
                <span>Edisi 2026</span>
                <span className="landing-eyebrow-rule" aria-hidden="true" />
                <span>Indonesian Legal Intelligence</span>
              </p>
              <h1>
                Hukum Indonesia,
                <br />
                <em>tersusun seperti ensiklopedia.</em>
              </h1>
              <p className="landing-lead">
                PasalVA menghubungkan hierarki peraturan, graf relasi antar-instrumen, dan penalaran
                multi-agen ke dalam satu meja riset yang dapat diaudit.
              </p>
              <div className="landing-cta-row">
                <a
                  className="landing-btn landing-btn-primary"
                  href={pathForPage("research")}
                  onClick={go("research")}
                >
                  Mulai Riset Hukum
                  <Icon name="arrowRight" size={15} />
                </a>
                <a
                  className="landing-btn landing-btn-ghost"
                  href={pathForPage("documents")}
                  onClick={go("documents")}
                >
                  Jelajahi Korpus
                </a>
              </div>
              <p className="landing-micro">
                Gratis · Tanpa akun · Setiap jawaban disertai sitasi yang dapat diperiksa
              </p>
            </div>

            <div className="landing-entry-wrap">
              <span className="landing-entry-watermark" aria-hidden="true">
                §
              </span>
              <article className="landing-entry" aria-label="Contoh entri ensiklopedia hukum">
                <header className="landing-entry-head">
                  <p className="landing-entry-kicker">Ensiklopedia Hukum · Entri 028</p>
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
                    <dt>Hierarki</dt>
                    <dd>UUD 1945 › BAB XA › Pasal 28D › Ayat (1)</dd>
                  </div>
                  <div>
                    <dt>Klasifikasi</dt>
                    <dd>Hak konstitusional · Ketenagakerjaan</dd>
                  </div>
                  <div>
                    <dt>Status</dt>
                    <dd className="landing-entry-valid">
                      <span className="landing-dot" aria-hidden="true" />
                      Berlaku · Sumber resmi
                    </dd>
                  </div>
                </dl>
                <footer className="landing-entry-foot">
                  <span>Contoh entri · Bukti dapat diperiksa</span>
                  <a href={pathForPage("documents")} onClick={go("documents")}>
                    Lihat entri
                    <Icon name="arrowRight" size={12} />
                  </a>
                </footer>
              </article>
            </div>
          </div>
        </section>

        <section className="landing-band" aria-label="Ringkasan kapabilitas">
          <div className="landing-wrap landing-band-grid">
            {METRICS.map((metric) => (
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
              <p className="landing-eyebrow">Prinsip kerja</p>
              <h2>Dari pertanyaan ke opini yang dapat diaudit.</h2>
              <p>
                Setiap tahap pipeline dapat dijalankan dan diperiksa secara terpisah. Tidak ada lompatan
                dari pertanyaan langsung ke kesimpulan.
              </p>
            </header>
            <ol className="landing-pipeline">
              {PIPELINE.map((step, index) => (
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
              <p className="landing-eyebrow">Kapabilitas · Enam entri</p>
              <h2>Satu korpus, enam cara membacanya.</h2>
              <p>
                Dari pencarian hierarkis sampai evaluasi kualitas, setiap bagian workspace menjawab
                pertanyaan yang berbeda tentang teks hukum.
              </p>
            </header>

            <div className="landing-chapters">
              {CHAPTERS.map((chapter) => (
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
                    <ChapterArt kind={chapter.art} />
                  </div>
                </article>
              ))}
            </div>
          </div>
        </section>

        <section className="landing-section landing-quote-section">
          <div className="landing-wrap landing-quote-wrap">
            <p className="landing-eyebrow">Catatan editorial</p>
            <blockquote>“Evidence first. Reasoning second. Conclusions last.”</blockquote>
            <p className="landing-quote-body">
              PasalVA tidak menggantikan penilaian hukum. Sistem ini menyusun bukti, memeriksa
              validitas temporal, dan menandai ketidakpastian — lalu berhenti ketika bukti tidak
              mencukupi.
            </p>
            <p className="landing-quote-note">Bukan pengganti nasihat hukum profesional.</p>
          </div>
        </section>

        <section className="landing-cta-section">
          <div className="landing-wrap landing-cta-grid">
            <div>
              <p className="landing-eyebrow">Mulai</p>
              <h2>Mulai dari pertanyaan hukum Anda.</h2>
              <p>
                Susun pertanyaan, telusuri hierarki peraturan, dan periksa setiap sitasi sebelum
                mengambil keputusan.
              </p>
            </div>
            <div className="landing-cta-actions">
              <a
                className="landing-btn landing-btn-primary"
                href={pathForPage("research")}
                onClick={go("research")}
              >
                Buka Riset Hukum
                <Icon name="arrowRight" size={15} />
              </a>
              <a
                className="landing-btn landing-btn-ghost"
                href={pathForPage("documentation")}
                onClick={go("documentation")}
              >
                Baca dokumentasi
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
                Workspace riset hukum Indonesia dengan retrieval hierarkis, graf pengetahuan, dan
                validasi sitasi.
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
                Ringkasan
              </a>
              <a href={pathForPage("research")} onClick={go("research")}>
                Riset Hukum
              </a>
              <a href={pathForPage("documents")} onClick={go("documents")}>
                Penjelajah Dokumen
              </a>
              <a href={pathForPage("graph")} onClick={go("graph")}>
                Graf Pengetahuan
              </a>
            </div>
            <div>
              <h4>Sumber</h4>
              <a href={pathForPage("compliance")} onClick={go("compliance")}>
                Analisis Kepatuhan
              </a>
              <a href={pathForPage("benchmark")} onClick={go("benchmark")}>
                Benchmark
              </a>
              <a href={pathForPage("documentation")} onClick={go("documentation")}>
                Dokumentasi
              </a>
              <a href={pathForPage("sources")} onClick={go("sources")}>
                Sumber Data
              </a>
            </div>
            <div>
              <h4>Legal</h4>
              <a href="/privacy.html">Privacy Policy</a>
              <a href="/terms.html">Terms of Service</a>
              <a href="mailto:nevatalapp@gmail.com">Kontak</a>
              <span className="landing-footer-meta">Personal, non-commercial project</span>
            </div>
          </div>
          <div className="landing-footer-bottom">
            <span>© 2026 Nevatal · PasalVA 2.0</span>
            <span>Bukan pengganti nasihat hukum profesional.</span>
          </div>
        </div>
      </footer>
    </div>
  );
}