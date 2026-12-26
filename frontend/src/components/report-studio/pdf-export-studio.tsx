"use client";

import { useMemo, useState } from "react";
import { ArrowDown, ArrowUp, Download, Printer, SeparatorHorizontal, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { PdfExportSettings, StudioDocument, StudioSection, defaultPdfSettings } from "./types";

interface PdfExportStudioProps {
  doc: StudioDocument;
  onClose: () => void;
  onDownloadServerPdf?: () => Promise<void> | void;
  onReorderSection?: (fromId: string, toId: string) => void;
}

function escapeHtml(raw: string): string {
  return String(raw || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function renderSectionToHtml(sec: StudioSection, num: string, brandColor: string): string {
  const parts: string[] = [];
  parts.push(
    `<div class="sec-head" style="border-left:3px solid ${escapeHtml(brandColor)};padding-left:10px;margin:18px 0 10px;">
      <div style="font-size:10px;color:#64748b;text-transform:uppercase;letter-spacing:0.06em;">Section ${escapeHtml(num)}</div>
      <h2 style="margin:2px 0 0;font-size:${sec.level === 2 ? "14px" : "17px"};color:#0f172a;break-after:avoid;">${escapeHtml(sec.title)}</h2>
    </div>`
  );

  for (const b of sec.blocks) {
    if (b.type === "heading") {
      parts.push(`<h3 style="font-size:15px;margin:14px 0 6px;color:#0f172a;break-after:avoid;">${escapeHtml(b.content)}</h3>`);
    } else if (b.type === "subheading") {
      parts.push(`<h4 style="font-size:11px;margin:12px 0 4px;color:${escapeHtml(brandColor)};text-transform:uppercase;letter-spacing:0.05em;break-after:avoid;">${escapeHtml(b.content)}</h4>`);
    } else if (b.type === "paragraph" || b.type === "richtext") {
      parts.push(`<p style="margin:6px 0;color:#334155;line-height:1.55;">${escapeHtml(b.content)}</p>`);
    } else if (b.type === "callout") {
      parts.push(`<div style="margin:8px 0;padding:10px 12px;border-radius:8px;background:#eff6ff;border:1px solid #bfdbfe;color:#1e3a8a;break-inside:avoid;">${escapeHtml(b.content)}</div>`);
    } else if (b.type === "bullets" || b.type === "numbered") {
      const tag = b.type === "numbered" ? "ol" : "ul";
      const lis = (b.items || []).map((i) => `<li style="margin:3px 0;color:#334155;">${escapeHtml(i)}</li>`).join("");
      parts.push(`<${tag} style="margin:6px 0;padding-left:20px;">${lis}</${tag}>`);
    } else if (b.type === "table" && b.table) {
      const ths = b.table.headers.map((h) => `<th style="text-align:left;padding:6px 8px;background:#f8fafc;border-bottom:1px solid #cbd5e1;font-size:10px;text-transform:uppercase;color:#475569;">${escapeHtml(h)}</th>`).join("");
      const trs = b.table.rows
        .map(
          (r) =>
            `<tr style="break-inside:avoid;">${r
              .map((c) => `<td style="padding:6px 8px;border-bottom:1px solid #e2e8f0;font-size:10.5px;color:#1e293b;vertical-align:top;">${escapeHtml(c)}</td>`)
              .join("")}</tr>`
        )
        .join("");
      parts.push(`<table style="width:100%;border-collapse:collapse;margin:8px 0;border:1px solid #e2e8f0;"><thead><tr>${ths}</tr></thead><tbody>${trs}</tbody></table>`);
    } else if (b.type === "project_card" && b.project) {
      parts.push(
        `<div style="margin:8px 0;padding:10px 12px;border:1px solid #e2e8f0;border-radius:8px;background:#f8fafc;break-inside:avoid;">
          <strong style="color:#0f172a;font-size:12px;">${escapeHtml(b.project.title)}</strong>
          <p style="margin:4px 0;font-size:11px;color:#334155;">${escapeHtml(b.project.description)}</p>
          ${b.project.impact ? `<div style="font-size:10px;color:#475569;"><b>Impact:</b> ${escapeHtml(b.project.impact)}</div>` : ""}
          ${b.project.howToPublicize ? `<div style="font-size:10px;color:#475569;"><b>Publicize:</b> ${escapeHtml(b.project.howToPublicize)}</div>` : ""}
        </div>`
      );
    } else if (b.type === "research_topic" && b.research) {
      parts.push(
        `<div style="margin:8px 0;padding:10px 12px;border:1px solid #dbeafe;border-radius:8px;background:#f0f7ff;break-inside:avoid;">
          <div style="font-size:10px;font-weight:700;color:${escapeHtml(brandColor)};text-transform:uppercase;">${escapeHtml(b.research.area)}</div>
          <div style="font-size:11.5px;font-weight:600;color:#0f172a;margin:3px 0;">${escapeHtml(b.research.topics)}</div>
          ${b.research.whyItStandsOut ? `<div style="font-size:10.5px;color:#475569;">${escapeHtml(b.research.whyItStandsOut)}</div>` : ""}
        </div>`
      );
    } else if (b.type === "timeline" && b.timeline) {
      const items = b.timeline
        .map(
          (m) =>
            `<div style="margin:6px 0;padding-left:10px;border-left:2px solid ${escapeHtml(brandColor)};break-inside:avoid;">
              <div style="font-size:10px;font-weight:700;color:${escapeHtml(brandColor)};">${escapeHtml(m.period)}</div>
              <div style="font-size:11.5px;font-weight:600;color:#0f172a;">${escapeHtml(m.title)}</div>
              <div style="font-size:10.5px;color:#475569;">${escapeHtml(m.detail)}</div>
            </div>`
        )
        .join("");
      parts.push(`<div style="margin:8px 0;">${items}</div>`);
    } else if (b.type === "link" && b.url) {
      parts.push(`<p style="margin:4px 0;"><a href="${escapeHtml(b.url)}" style="color:${escapeHtml(brandColor)};">${escapeHtml(b.content || b.url)}</a></p>`);
    }
  }
  return parts.join("\n");
}

export function PdfExportStudio({
  doc,
  onClose,
  onDownloadServerPdf,
  onReorderSection,
}: PdfExportStudioProps) {
  const [settings, setSettings] = useState<PdfExportSettings>(() => defaultPdfSettings(doc));
  const [serverBusy, setServerBusy] = useState(false);

  const includedSections = useMemo(
    () => doc.sections.filter((s) => settings.includedSectionIds[s.id] !== false),
    [doc.sections, settings.includedSectionIds]
  );

  const pageDims = useMemo(() => {
    let w = 210;
    let h = 297;
    if (settings.pageSize === "Letter") {
      w = 215.9;
      h = 279.4;
    } else if (settings.pageSize === "Custom") {
      w = Math.max(120, Math.min(420, settings.customWidthMm));
      h = Math.max(160, Math.min(594, settings.customHeightMm));
    }
    if (settings.orientation === "landscape") return { w: h, h: w };
    return { w, h };
  }, [settings]);

  const fontCss =
    settings.fontFamily === "Georgia"
      ? "Georgia, serif"
      : settings.fontFamily === "System"
      ? "system-ui, -apple-system, sans-serif"
      : "Inter, ui-sans-serif, system-ui, sans-serif";

  function handlePrintConfiguredPdf() {
    const win = window.open("", "_blank", "width=1024,height=768");
    if (!win) return;

    const logoSvg = settings.includeLogo
      ? `<div style="display:flex;align-items:center;gap:8px;margin-bottom:18px;">
          <span style="display:inline-flex;width:30px;height:30px;border-radius:8px;background:${escapeHtml(settings.brandColor)};color:#fff;align-items:center;justify-content:center;font-weight:800;font-size:14px;">E</span>
          <div>
            <div style="font-weight:800;font-size:15px;color:#0f172a;">Edu<span style="color:${escapeHtml(settings.brandColor)};">Quest</span></div>
            <div style="font-size:9px;color:#64748b;letter-spacing:0.06em;text-transform:uppercase;">Mentorship Services</div>
          </div>
        </div>`
      : "";

    const coverHtml = settings.includeCover
      ? `<section style="min-height:${pageDims.h - settings.marginMm * 2 - 15}mm;display:flex;flex-direction:column;justify-content:space-between;page-break-after:always;padding:12mm 0;">
          ${logoSvg}
          <div>
            <div style="font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:0.12em;color:${escapeHtml(settings.brandColor)};margin-bottom:10px;">EduQuest Profile Building Guide</div>
            <h1 style="font-size:32px;line-height:1.15;color:#0f172a;margin:0 0 14px;">${escapeHtml(doc.title)}</h1>
            <p style="font-size:14px;color:#475569;margin:0;">Personalised 1-to-1 Profile Building &amp; College Strategy</p>
          </div>
          <div style="border-top:2px solid ${escapeHtml(settings.brandColor)};padding-top:14px;font-size:12px;color:#334155;">
            <div><strong>Student:</strong> ${escapeHtml(doc.studentName)}</div>
            ${doc.grade ? `<div><strong>Grade:</strong> ${escapeHtml(doc.grade)}</div>` : ""}
            ${doc.intendedField ? `<div><strong>Intended Field:</strong> ${escapeHtml(doc.intendedField)}</div>` : ""}
            <div><strong>Version:</strong> v${doc.version}</div>
          </div>
        </section>`
      : "";

    const tocHtml = settings.includeToc
      ? `<section style="page-break-after:always;">
          <h2 style="font-size:20px;color:#0f172a;border-bottom:2px solid ${escapeHtml(settings.brandColor)};padding-bottom:6px;margin-bottom:14px;">Table of Contents</h2>
          ${includedSections
            .map(
              (s, i) =>
                `<div style="display:flex;justify-content:space-between;padding:5px 0;border-bottom:1px dotted #cbd5e1;font-size:11.5px;${s.level === 2 ? "padding-left:18px;" : "font-weight:600;"}">
                  <span>${i + 1}. ${escapeHtml(s.title)}</span>
                  <span style="color:#64748b;">§${i + 1}</span>
                </div>`
            )
            .join("")}
        </section>`
      : "";

    const bodyHtml = includedSections
      .map((s, idx) => {
        const br = settings.pageBreakSectionIds[s.id] ? "page-break-before:always;" : "";
        return `<section style="${br}">${renderSectionToHtml(s, String(idx + 1), settings.brandColor)}</section>`;
      })
      .join("\n");

    const pageSizeCss =
      settings.pageSize === "Custom"
        ? `${pageDims.w}mm ${pageDims.h}mm`
        : `${settings.pageSize} ${settings.orientation}`;

    const html = `<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8" />
  <title>${escapeHtml(settings.documentName)}</title>
  <style>
    @page {
      size: ${pageSizeCss};
      margin: ${settings.marginMm}mm;
      @top-left { content: "${escapeHtml(settings.headerText)}"; font-size: 9px; color: #64748b; }
      @bottom-left { content: "${escapeHtml(settings.footerText)}"; font-size: 9px; color: #64748b; }
      ${settings.includePageNumbers ? '@bottom-right { content: "Page " counter(page) " of " counter(pages); font-size: 9px; color: #64748b; }' : ""}
    }
    body {
      font-family: ${fontCss};
      font-size: ${settings.fontSizePt}pt;
      color: #0f172a;
      margin: 0;
      padding: 0;
    }
    h1, h2, h3, h4 { break-after: avoid; page-break-after: avoid; }
    tr, .card, table { break-inside: avoid; }
    table { break-inside: auto; }
    thead { display: table-header-group; }
  </style>
</head>
<body>
  ${coverHtml}
  ${tocHtml}
  ${bodyHtml}
</body>
</html>`;

    win.document.open();
    win.document.write(html);
    win.document.close();
    win.focus();
    setTimeout(() => win.print(), 350);
  }

  async function handleServerDownload() {
    if (!onDownloadServerPdf) return;
    setServerBusy(true);
    try {
      await onDownloadServerPdf();
    } finally {
      setServerBusy(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex bg-slate-950/60 backdrop-blur-sm">
      <div className="flex h-full w-full flex-col bg-[#f1f5f9] md:flex-row">
        {/* Controls panel */}
        <aside className="flex w-full flex-col border-b border-slate-200 bg-white md:w-[370px] md:border-b-0 md:border-r md:h-full">
          <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
            <div>
              <h2 className="text-base font-semibold text-slate-900">PDF Export Studio</h2>
              <p className="text-xs text-slate-500">Configure layout, branding &amp; pagination</p>
            </div>
            <button
              type="button"
              onClick={onClose}
              className="rounded-xl p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
              aria-label="Close export studio"
            >
              <X className="h-5 w-5" />
            </button>
          </div>

          <div className="flex-1 overflow-y-auto p-5 space-y-5 text-xs">
            <div className="space-y-1.5">
              <label className="font-semibold text-slate-700">Document name</label>
              <Input
                value={settings.documentName}
                onChange={(e) => setSettings((s) => ({ ...s, documentName: e.target.value }))}
                className="h-9 text-xs"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <label className="font-semibold text-slate-700">Page size</label>
                <select
                  value={settings.pageSize}
                  onChange={(e) =>
                    setSettings((s) => ({ ...s, pageSize: e.target.value as PdfExportSettings["pageSize"] }))
                  }
                  className="h-9 w-full rounded-xl border border-slate-200 bg-white px-2.5 text-xs"
                >
                  <option value="A4">A4 (210 × 297 mm)</option>
                  <option value="Letter">Letter (8.5 × 11 in)</option>
                  <option value="Custom">Custom</option>
                </select>
              </div>
              <div className="space-y-1.5">
                <label className="font-semibold text-slate-700">Orientation</label>
                <select
                  value={settings.orientation}
                  onChange={(e) =>
                    setSettings((s) => ({ ...s, orientation: e.target.value as "portrait" | "landscape" }))
                  }
                  className="h-9 w-full rounded-xl border border-slate-200 bg-white px-2.5 text-xs"
                >
                  <option value="portrait">Portrait</option>
                  <option value="landscape">Landscape</option>
                </select>
              </div>
            </div>

            {settings.pageSize === "Custom" && (
              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1">
                  <label className="font-medium text-slate-600">Width (mm)</label>
                  <Input
                    type="number"
                    value={settings.customWidthMm}
                    onChange={(e) => setSettings((s) => ({ ...s, customWidthMm: Number(e.target.value) || 210 }))}
                    className="h-8 text-xs"
                  />
                </div>
                <div className="space-y-1">
                  <label className="font-medium text-slate-600">Height (mm)</label>
                  <Input
                    type="number"
                    value={settings.customHeightMm}
                    onChange={(e) => setSettings((s) => ({ ...s, customHeightMm: Number(e.target.value) || 297 }))}
                    className="h-8 text-xs"
                  />
                </div>
              </div>
            )}

            <div className="grid grid-cols-3 gap-2">
              <div className="space-y-1">
                <label className="font-semibold text-slate-700">Margins</label>
                <select
                  value={settings.marginMm}
                  onChange={(e) =>
                    setSettings((s) => ({ ...s, marginMm: Number(e.target.value) as 12 | 18 | 24 }))
                  }
                  className="h-9 w-full rounded-xl border border-slate-200 bg-white px-2 text-xs"
                >
                  <option value={12}>Compact</option>
                  <option value={18}>Normal</option>
                  <option value={24}>Wide</option>
                </select>
              </div>
              <div className="space-y-1">
                <label className="font-semibold text-slate-700">Font</label>
                <select
                  value={settings.fontFamily}
                  onChange={(e) =>
                    setSettings((s) => ({ ...s, fontFamily: e.target.value as PdfExportSettings["fontFamily"] }))
                  }
                  className="h-9 w-full rounded-xl border border-slate-200 bg-white px-2 text-xs"
                >
                  <option value="Inter">Inter</option>
                  <option value="Georgia">Georgia</option>
                  <option value="System">System</option>
                </select>
              </div>
              <div className="space-y-1">
                <label className="font-semibold text-slate-700">Size</label>
                <select
                  value={settings.fontSizePt}
                  onChange={(e) =>
                    setSettings((s) => ({ ...s, fontSizePt: Number(e.target.value) as 10 | 11 | 12 }))
                  }
                  className="h-9 w-full rounded-xl border border-slate-200 bg-white px-2 text-xs"
                >
                  <option value={10}>10 pt</option>
                  <option value={11}>11 pt</option>
                  <option value={12}>12 pt</option>
                </select>
              </div>
            </div>

            <div className="space-y-2 rounded-xl border border-slate-200 bg-slate-50/70 p-3">
              <p className="font-semibold text-slate-700">Include &amp; Branding</p>
              {[
                ["includeCover", "Cover page"],
                ["includeToc", "Table of contents"],
                ["includePageNumbers", "Page numbers"],
                ["includeLogo", "EduQuest logo & branding"],
              ].map(([key, label]) => (
                <label key={key} className="flex items-center justify-between cursor-pointer text-slate-700">
                  <span>{label}</span>
                  <input
                    type="checkbox"
                    checked={Boolean(settings[key as keyof PdfExportSettings])}
                    onChange={(e) => setSettings((s) => ({ ...s, [key]: e.target.checked }))}
                    className="h-4 w-4 rounded accent-blue-600"
                  />
                </label>
              ))}
              <div className="flex items-center justify-between pt-1">
                <span className="text-slate-700">Accent colour</span>
                <input
                  type="color"
                  value={settings.brandColor}
                  onChange={(e) => setSettings((s) => ({ ...s, brandColor: e.target.value }))}
                  className="h-6 w-10 cursor-pointer rounded border border-slate-200"
                />
              </div>
            </div>

            <div className="space-y-2">
              <label className="font-semibold text-slate-700">Header text</label>
              <Input
                value={settings.headerText}
                onChange={(e) => setSettings((s) => ({ ...s, headerText: e.target.value }))}
                className="h-8 text-xs"
              />
              <label className="font-semibold text-slate-700 block pt-1">Footer text</label>
              <Input
                value={settings.footerText}
                onChange={(e) => setSettings((s) => ({ ...s, footerText: e.target.value }))}
                className="h-8 text-xs"
              />
            </div>

            <div className="space-y-2">
              <p className="font-semibold text-slate-700">
                Sections ({includedSections.length}/{doc.sections.length})
              </p>
              <div className="max-h-56 overflow-y-auto rounded-xl border border-slate-200 divide-y divide-slate-100">
                {doc.sections.map((s, idx) => (
                  <div key={s.id} className="flex items-center gap-2 px-2.5 py-2 hover:bg-slate-50">
                    <input
                      type="checkbox"
                      checked={settings.includedSectionIds[s.id] !== false}
                      onChange={(e) =>
                        setSettings((prev) => ({
                          ...prev,
                          includedSectionIds: { ...prev.includedSectionIds, [s.id]: e.target.checked },
                        }))
                      }
                      className="h-3.5 w-3.5 accent-blue-600"
                    />
                    <span className="flex-1 truncate text-[11px] text-slate-700">
                      {idx + 1}. {s.title}
                    </span>
                    <button
                      type="button"
                      onClick={() =>
                        setSettings((prev) => ({
                          ...prev,
                          pageBreakSectionIds: {
                            ...prev.pageBreakSectionIds,
                            [s.id]: !prev.pageBreakSectionIds[s.id],
                          },
                        }))
                      }
                      className={`rounded p-1 ${
                        settings.pageBreakSectionIds[s.id]
                          ? "bg-blue-50 text-blue-600"
                          : "text-slate-300 hover:text-slate-600"
                      }`}
                      title="Toggle page break before"
                    >
                      <SeparatorHorizontal className="h-3 w-3" />
                    </button>
                    {onReorderSection && (
                      <>
                        <button
                          type="button"
                          disabled={idx === 0}
                          onClick={() => onReorderSection(s.id, doc.sections[idx - 1].id)}
                          className="p-0.5 text-slate-400 hover:text-slate-800 disabled:opacity-20"
                          title="Move up"
                        >
                          <ArrowUp className="h-3 w-3" />
                        </button>
                        <button
                          type="button"
                          disabled={idx === doc.sections.length - 1}
                          onClick={() => onReorderSection(s.id, doc.sections[idx + 1].id)}
                          className="p-0.5 text-slate-400 hover:text-slate-800 disabled:opacity-20"
                          title="Move down"
                        >
                          <ArrowDown className="h-3 w-3" />
                        </button>
                      </>
                    )}
                  </div>
                ))}
              </div>
            </div>
          </div>

          <div className="border-t border-slate-200 p-4 space-y-2">
            <Button className="w-full" onClick={handlePrintConfiguredPdf}>
              <Printer className="h-4 w-4" />
              Save / Print Configured PDF
            </Button>
            {onDownloadServerPdf && (
              <Button
                variant="outline"
                className="w-full"
                onClick={handleServerDownload}
                disabled={serverBusy}
              >
                <Download className="h-4 w-4" />
                {serverBusy ? "Rendering server PDF…" : "Download Server PDF (Playwright)"}
              </Button>
            )}
          </div>
        </aside>

        {/* Live A4 Preview canvas */}
        <div className="hidden md:flex flex-1 flex-col overflow-hidden">
          <div className="flex items-center justify-between border-b border-slate-200 bg-white/80 px-6 py-3 text-xs text-slate-600">
            <span className="font-semibold text-slate-800">Live Print Preview</span>
            <span>
              {settings.pageSize} · {settings.orientation} · {pageDims.w} × {pageDims.h} mm · {settings.marginMm} mm margin
            </span>
          </div>
          <div className="flex-1 overflow-y-auto p-8 flex flex-col items-center gap-6">
            {settings.includeCover && (
              <div
                className="bg-white shadow-xl border border-slate-200 flex flex-col justify-between shrink-0"
                style={{
                  width: `${Math.min(pageDims.w * 2.9, 640)}px`,
                  minHeight: `${Math.min(pageDims.h * 2.5, 760)}px`,
                  padding: `${settings.marginMm * 2.2}px`,
                  fontFamily: fontCss,
                }}
              >
                {settings.includeLogo ? (
                  <div className="flex items-center gap-2">
                    <span
                      className="flex h-8 w-8 items-center justify-center rounded-lg text-sm font-extrabold text-white"
                      style={{ backgroundColor: settings.brandColor }}
                    >
                      E
                    </span>
                    <div>
                      <div className="text-sm font-extrabold text-slate-900">
                        Edu<span style={{ color: settings.brandColor }}>Quest</span>
                      </div>
                      <div className="text-[9px] uppercase tracking-wider text-slate-500">
                        Mentorship Services
                      </div>
                    </div>
                  </div>
                ) : (
                  <div />
                )}
                <div>
                  <p
                    className="text-[11px] font-bold uppercase tracking-[0.14em] mb-2"
                    style={{ color: settings.brandColor }}
                  >
                    EduQuest Profile Building Guide
                  </p>
                  <h1 className="text-3xl font-bold leading-tight text-slate-900">{doc.title}</h1>
                  <p className="mt-3 text-sm text-slate-500">
                    Personalised 1-to-1 Profile Building &amp; College Strategy
                  </p>
                </div>
                <div className="border-t-2 pt-4 text-xs text-slate-700 space-y-1" style={{ borderColor: settings.brandColor }}>
                  <div><strong>Student:</strong> {doc.studentName}</div>
                  {doc.grade && <div><strong>Grade:</strong> {doc.grade}</div>}
                  {doc.intendedField && <div><strong>Intended Field:</strong> {doc.intendedField}</div>}
                  <div><strong>Version:</strong> v{doc.version}</div>
                </div>
              </div>
            )}

            <div
              className="bg-white shadow-xl border border-slate-200 shrink-0"
              style={{
                width: `${Math.min(pageDims.w * 2.9, 640)}px`,
                padding: `${settings.marginMm * 2.2}px`,
                fontFamily: fontCss,
                fontSize: `${settings.fontSizePt}pt`,
              }}
            >
              <div className="flex justify-between border-b border-slate-200 pb-2 mb-5 text-[9px] text-slate-400">
                <span>{settings.headerText}</span>
                <span>Preview</span>
              </div>
              {includedSections.slice(0, 4).map((sec, idx) => (
                <div
                  key={sec.id}
                  className={idx > 0 && settings.pageBreakSectionIds[sec.id] ? "mt-8 pt-6 border-t-2 border-dashed border-blue-200" : "mb-6"}
                >
                  <div
                    className="pl-3 mb-2"
                    style={{ borderLeft: `3px solid ${settings.brandColor}` }}
                  >
                    <p className="text-[9px] uppercase tracking-wider text-slate-400">Section {idx + 1}</p>
                    <h3 className="text-base font-bold text-slate-900">{sec.title}</h3>
                  </div>
                  <p className="text-[11px] text-slate-500">
                    {sec.blocks.length} content block{sec.blocks.length === 1 ? "" : "s"} included
                  </p>
                </div>
              ))}
              {includedSections.length > 4 && (
                <p className="text-center text-xs text-slate-400 py-4 border-t border-slate-100">
                  + {includedSections.length - 4} more section{includedSections.length - 4 === 1 ? "" : "s"} in exported PDF
                </p>
              )}
              <div className="flex justify-between border-t border-slate-200 pt-2 mt-6 text-[9px] text-slate-400">
                <span>{settings.footerText}</span>
                {settings.includePageNumbers && <span>Page 1</span>}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
