import React from "react";
import { useI18n } from "../../i18n/i18nContext";

const CITATION_RE =
  /(Pasal\s+\d+[A-Za-z]?(?:\s+ayat\s*\(?\d+\)?)?(?:\s+huruf\s+[a-z])?|(?:UU|PP|Perpres|Undang-Undang|Peraturan\s+Pemerintah|Peraturan\s+Presiden)\s+(?:No\.?\s*|Nomor\s*)?\d+(?:\s*Tahun\s*|\/)\s*\d{4})/gi;

const LINK_RE = /\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g;

function CitationSpan({ text, onCitation, title }) {
  if (!onCitation) return text;
  const parts = [];
  let last = 0;
  for (const match of text.matchAll(CITATION_RE)) {
    const index = match.index ?? 0;
    if (index > last) parts.push(text.slice(last, index));
    parts.push(
      <button
        type="button"
        key={`${index}-${match[0]}`}
        onClick={() => onCitation(match[0])}
        className="rounded px-0.5 underline decoration-dotted underline-offset-2 transition hover:opacity-80"
        style={{ color: "var(--accent)", background: "transparent" }}
        title={title}
      >
        {match[0]}
      </button>,
    );
    last = index + match[0].length;
  }
  if (last === 0) return text;
  if (last < text.length) parts.push(text.slice(last));
  return parts;
}

function Inline({ text = "", onCitation, citationTitle }) {
  const nodes = [];
  let cursor = 0;
  const combined = new RegExp(`${LINK_RE.source}|\\*\\*([^*]+)\\*\\*|` + "`([^`]+)`", "g");
  for (const match of text.matchAll(combined)) {
    const index = match.index ?? 0;
    if (index > cursor) nodes.push(<CitationSpan key={`t-${cursor}`} text={text.slice(cursor, index)} onCitation={onCitation} title={citationTitle} />);
    if (match[1] && match[2]) {
      nodes.push(
        <a
          key={`a-${index}`}
          href={match[2]}
          target="_blank"
          rel="noopener noreferrer"
          className="underline underline-offset-2"
          style={{ color: "var(--accent)" }}
        >
          {match[1]}
        </a>,
      );
    } else if (match[3]) {
      nodes.push(<strong key={`b-${index}`} style={{ color: "var(--ink)" }}>{match[3]}</strong>);
    } else if (match[4]) {
      nodes.push(<code key={`c-${index}`}>{match[4]}</code>);
    }
    cursor = index + match[0].length;
  }
  if (cursor < text.length) {
    nodes.push(<CitationSpan key={`t-${cursor}`} text={text.slice(cursor)} onCitation={onCitation} title={citationTitle} />);
  }
  return nodes.length ? nodes : text;
}

/**
 * Small, dependency-free Markdown renderer for model output.
 *
 * It intentionally supports a limited subset: headings, paragraphs, ordered
 * and unordered lists, blockquotes, bold, inline code and links. The output is
 * rendered as React nodes, never as raw HTML, so retrieved legal text cannot
 * inject markup.
 */
export default function Markdown({ content = "", onCitation, className = "" }) {
  const { t } = useI18n();
  const citationTitle = t("common.citationTitle");
  const lines = String(content || "").split("\n");
  const blocks = [];
  let list = null;
  let quote = null;
  let paragraph = [];

  const flushParagraph = () => {
    if (!paragraph.length) return;
    blocks.push(
      <p key={`p-${blocks.length}`}>
        <Inline text={paragraph.join(" ")} onCitation={onCitation} citationTitle={citationTitle} />
      </p>,
    );
    paragraph = [];
  };
  const flushList = () => {
    if (!list) return;
    const Tag = list.ordered ? "ol" : "ul";
    blocks.push(
      <Tag
        key={`l-${blocks.length}`}
        className={list.ordered ? "list-decimal pl-5 my-2 space-y-1" : "list-disc pl-5 my-2 space-y-1"}
      >
        {list.items.map((item, index) => (
          <li key={index}><Inline text={item} onCitation={onCitation} citationTitle={citationTitle} /></li>
        ))}
      </Tag>,
    );
    list = null;
  };
  const flushQuote = () => {
    if (!quote) return;
    blocks.push(
      <blockquote key={`q-${blocks.length}`} className="border-l-2 pl-3 my-2 italic" style={{ borderColor: "var(--accent)", color: "var(--muted)" }}>
        <Inline text={quote.join(" ")} onCitation={onCitation} citationTitle={citationTitle} />
      </blockquote>,
    );
    quote = null;
  };

  lines.forEach((raw, index) => {
    const line = raw.replace(/\s+$/, "");
    const trimmed = line.trim();
    if (!trimmed) {
      flushParagraph();
      flushList();
      flushQuote();
      return;
    }
    const heading = trimmed.match(/^(#{1,4})\s+(.*)$/);
    if (heading) {
      flushParagraph();
      flushList();
      flushQuote();
      const level = heading[1].length;
      const Tag = level <= 2 ? "h3" : "h4";
      blocks.push(
        <Tag
          key={`h-${index}`}
          className={level <= 2 ? "text-base font-bold mt-4 mb-2" : "text-sm font-bold mt-3 mb-1.5"}
          style={{ color: "var(--ink)" }}
        >
          <Inline text={heading[2].replace(/\*\*/g, "")} onCitation={onCitation} citationTitle={citationTitle} />
        </Tag>,
      );
      return;
    }
    const bullet = trimmed.match(/^[-*•]\s+(.*)$/);
    const ordered = trimmed.match(/^\d+[.)]\s+(.*)$/);
    if (bullet || ordered) {
      flushParagraph();
      flushQuote();
      const isOrdered = Boolean(ordered);
      if (!list || list.ordered !== isOrdered) {
        flushList();
        list = { ordered: isOrdered, items: [] };
      }
      list.items.push((bullet || ordered)[1]);
      return;
    }
    if (trimmed.startsWith(">")) {
      flushParagraph();
      flushList();
      quote = quote || [];
      quote.push(trimmed.replace(/^>\s?/, ""));
      return;
    }
    if (list) flushList();
    if (quote) flushQuote();
    paragraph.push(trimmed);
  });
  flushParagraph();
  flushList();
  flushQuote();

  return (
    <div className={`legal-prose ${className}`}>
      {blocks.length ? blocks : <p style={{ color: "var(--muted)" }}>{t("common.noContent")}</p>}
    </div>
  );
}

export function CitationList({ items = [], onCitation }) {
  const { t } = useI18n();
  if (!items.length) return null;
  return (
    <div className="flex flex-wrap gap-1.5">
      {items.map((item) => (
        <button
          type="button"
          key={typeof item === "string" ? item : item.doc_id || item.citation}
          className="chip chip-accent text-left hover:opacity-80"
          onClick={() => onCitation?.(item)}
          title={t("common.openSource")}
        >
          {typeof item === "string" ? item : item.citation}
        </button>
      ))}
    </div>
  );
}