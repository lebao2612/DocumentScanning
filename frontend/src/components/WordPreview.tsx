import React from 'react';
import { BookOpen, FileText, Settings2, StickyNote } from 'lucide-react';
import { DocxPageSize, LessonPlan, PresentationStyle, SectionItem } from '../types';
import { FONT_OPTIONS, getThemeById } from '../data/themes';
import { SlideChartVisual } from './SlideChartVisual';

interface WordPreviewProps {
  plan: LessonPlan;
  onStyleChange?: (nextStyle: PresentationStyle) => void;
}

const cleanSectionNum = (raw?: string | null, fallbackIdx?: number): string => {
  const cleaned = (raw || '').trim().replace(/\.$/, '').trim();
  if (!cleaned) return fallbackIdx !== undefined ? `${fallbackIdx + 1}` : '';
  const m = cleaned.match(/^[IVXLCDM]+\.\s*(\d+)$/i);
  return m ? m[1] : cleaned;
};

const formatSecHeading = (sec: SectionItem, idx: number): string => {
  const num = cleanSectionNum(sec.numbering, idx);
  const hdr = (sec.header || '').trim();
  if (num && !hdr.toLowerCase().startsWith(`${num.toLowerCase()}.`)) {
    return `${num}. ${hdr}`;
  }
  return hdr || 'Nội dung chính';
};

export const WordPreview: React.FC<WordPreviewProps> = ({ plan, onStyleChange }) => {
  const theme = getThemeById(plan.style?.theme_id);
  const primaryColor = theme.is_dark ? theme.cover_start : theme.primary;
  const secondaryColor = theme.secondary;
  const tintBg = theme.is_dark ? '#F1F5F9' : theme.badge_bg;
  const activeFont = plan.style?.font_family || 'Segoe UI';

  const pageSize: DocxPageSize = plan.style?.docx_page_size || 'A4';
  const includeNotes = plan.style?.docx_include_speaker_notes ?? true;
  const includeRs = plan.style?.docx_include_research_suggestions ?? true;
  const chapterBreaks = plan.style?.docx_chapter_page_breaks ?? false;

  // Printable theme adapter for embedded chart SVG inside white Word page
  const printableTheme = {
    ...theme,
    is_dark: false,
    primary: primaryColor,
    card_bg: '#FFFFFF',
    text_primary: '#0F172A',
    text_secondary: '#475569',
  };

  const updateWordOption = <K extends keyof PresentationStyle>(
    key: K,
    value: PresentationStyle[K]
  ) => {
    if (!onStyleChange) return;
    onStyleChange({ ...plan.style, [key]: value });
  };

  return (
    <div className="space-y-4">
      {/* Word Export Rules & Settings Toolbar */}
      {onStyleChange && (
        <div className="max-w-4xl mx-auto bg-white rounded-2xl border border-slate-200 shadow-xs px-4 py-3 flex flex-wrap items-center justify-between gap-3 text-xs">
          <div className="flex items-center space-x-2 text-blue-700 font-bold">
            <Settings2 className="w-4 h-4" />
            <span>Tùy chọn xuất Word (.docx) chuẩn in ấn</span>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <label className="flex items-center space-x-1.5 font-semibold text-slate-600">
              <span>Khổ giấy:</span>
              <select
                value={pageSize}
                onChange={(e) => updateWordOption('docx_page_size', e.target.value as DocxPageSize)}
                className="px-2 py-1 rounded-lg border border-slate-200 bg-slate-50 text-slate-800 font-bold outline-none focus:border-blue-500"
              >
                <option value="A4">A4 (210×297mm)</option>
                <option value="Letter">Letter (US)</option>
              </select>
            </label>

            <label className="flex items-center space-x-1.5 font-semibold text-slate-600">
              <span>Font:</span>
              <select
                value={activeFont}
                onChange={(e) => updateWordOption('font_family', e.target.value)}
                className="px-2 py-1 rounded-lg border border-slate-200 bg-slate-50 text-slate-800 font-bold outline-none focus:border-blue-500"
              >
                {FONT_OPTIONS.map((f) => (
                  <option key={f.value} value={f.value}>
                    {f.value}
                  </option>
                ))}
              </select>
            </label>

            <label className="inline-flex items-center space-x-1.5 cursor-pointer font-semibold text-slate-700">
              <input
                type="checkbox"
                checked={includeNotes}
                onChange={(e) => updateWordOption('docx_include_speaker_notes', e.target.checked)}
                className="rounded border-slate-300 text-blue-600"
              />
              <span>Ghi chú giảng dạy</span>
            </label>

            <label className="inline-flex items-center space-x-1.5 cursor-pointer font-semibold text-slate-700">
              <input
                type="checkbox"
                checked={includeRs}
                onChange={(e) =>
                  updateWordOption('docx_include_research_suggestions', e.target.checked)
                }
                className="rounded border-slate-300 text-blue-600"
              />
              <span>Gợi ý số liệu</span>
            </label>

            <label className="inline-flex items-center space-x-1.5 cursor-pointer font-semibold text-slate-700">
              <input
                type="checkbox"
                checked={chapterBreaks}
                onChange={(e) => updateWordOption('docx_chapter_page_breaks', e.target.checked)}
                className="rounded border-slate-300 text-blue-600"
              />
              <span>Ngắt trang mỗi Chương</span>
            </label>
          </div>
        </div>
      )}

      {/* Printable A4 / Letter Document Sheet Preview */}
      <div
        className="w-full max-w-4xl mx-auto bg-white rounded-2xl border border-slate-200 shadow-md p-6 sm:p-10 space-y-6"
        style={{ fontFamily: activeFont }}
      >
        {/* Running Header Preview */}
        <div className="flex items-center justify-between text-[11px] text-slate-400 border-b border-slate-100 pb-2">
          <span className="inline-flex items-center space-x-1">
            <FileText className="w-3.5 h-3.5" />
            <span>
              Xem trước bố cục Word ({pageSize} • Heading Outline • Header &amp; Số trang tự động)
            </span>
          </span>
          <span className="italic truncate max-w-[45%]">
            {plan.title || 'Giáo án'} {plan.subject ? `• ${plan.subject}` : ''}
          </span>
        </div>

        {/* Cover Banner */}
        <div
          className="rounded-xl p-6 sm:p-8 text-center text-white space-y-2"
          style={{ backgroundColor: primaryColor }}
        >
          <h1 className="text-xl sm:text-2xl font-extrabold uppercase tracking-wide">
            {plan.title || 'GIÁO ÁN BÀI GIẢNG'}
          </h1>
          {plan.subtitle && (
            <p className="text-sm text-white/85 font-medium">{plan.subtitle}</p>
          )}
          <p className="text-xs text-white/75 italic pt-1">
            {[
              plan.teacher_name ? `Người trình bày: ${plan.teacher_name}` : null,
              plan.subject ? `Môn học / Lĩnh vực: ${plan.subject}` : null,
            ]
              .filter(Boolean)
              .join('   •   ') || 'Tài liệu số hóa bằng AI'}
          </p>
        </div>

        {/* Table of Contents Box */}
        {plan.style?.include_toc && plan.chapters.length > 0 && (
          <div
            className="rounded-xl p-4 sm:p-5 border space-y-2"
            style={{
              backgroundColor: tintBg,
              borderColor: theme.card_border,
              borderLeftWidth: '4px',
              borderLeftColor: primaryColor,
            }}
          >
            <h2
              className="text-xs font-extrabold uppercase tracking-wider flex items-center space-x-1.5"
              style={{ color: primaryColor }}
            >
              <BookOpen className="w-3.5 h-3.5" />
              <span>Mục lục nội dung</span>
            </h2>
            <div className="space-y-1.5">
              {plan.chapters.map((ch, idx) => (
                <div key={idx} className="text-xs sm:text-sm">
                  <div className="font-bold text-slate-900">
                    {ch.chapter_number || `Phần ${idx + 1}`}: {ch.title}
                  </div>
                  {ch.sections.length > 0 && (
                    <div className="space-y-0.5 pl-4 pt-1">
                      {ch.sections.map((s, sIdx) => (
                        <div
                          key={sIdx}
                          className="text-xs text-slate-600 flex items-start space-x-1.5"
                        >
                          <span style={{ color: primaryColor }}>▸</span>
                          <span>{formatSecHeading(s, sIdx)}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Chapters -> Sections */}
        <div className="space-y-7">
          {plan.chapters.map((ch, chIdx) => (
            <div key={chIdx} className="space-y-4">
              {chapterBreaks && chIdx > 0 && (
                <div className="flex items-center gap-3 py-1 text-[10px] font-bold uppercase tracking-wider text-slate-400">
                  <div className="flex-1 border-t border-dashed border-slate-300" />
                  <span>Ngắt trang (Page Break)</span>
                  <div className="flex-1 border-t border-dashed border-slate-300" />
                </div>
              )}

              {/* Chapter Banner */}
              <div
                className="rounded-xl px-4 py-3 border"
                style={{
                  backgroundColor: tintBg,
                  borderColor: theme.card_border,
                  borderLeftWidth: '5px',
                  borderLeftColor: theme.accent,
                }}
              >
                <h2
                  className="text-base sm:text-lg font-extrabold uppercase"
                  style={{ color: primaryColor }}
                >
                  {(ch.chapter_number || `Phần ${chIdx + 1}`).toUpperCase()}:{' '}
                  {ch.title.toUpperCase()}
                </h2>
                {ch.overview && (
                  <p className="text-xs text-slate-600 italic mt-0.5">{ch.overview}</p>
                )}
              </div>

              {/* Sections */}
              <div className="space-y-5 pl-1">
                {ch.sections.map((sec, sIdx) => {
                  const ov0 = plan.slide_overrides?.[`sec-${chIdx}-${sIdx}-0`];
                  const resolvedNote =
                    ov0?.speaker_notes?.trim() || sec.speaker_notes?.trim() || '';
                  const secPrefix = `sec-${chIdx}-${sIdx}-`;
                  const studioImages = Object.entries(plan.slide_overrides || {})
                    .filter(([k]) => k.startsWith(secPrefix))
                    .flatMap(([, ov]) =>
                      (ov?.elements || []).filter((e) => e.kind === 'image' && e.image_data)
                    );

                  return (
                    <div key={sIdx} className="space-y-2.5">
                      <h3
                        className="text-sm sm:text-base font-bold border-b pb-1"
                        style={{ color: primaryColor, borderColor: theme.card_border }}
                      >
                        {formatSecHeading(sec, sIdx)}
                      </h3>
                      {sec.summary && (
                        <p className="text-xs sm:text-sm italic text-slate-500">{sec.summary}</p>
                      )}

                      {/* KPI Metrics Grid (Multi-row, no truncation) */}
                      {sec.kpi_metrics && sec.kpi_metrics.length > 0 && (
                        <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-2.5 pt-1">
                          {sec.kpi_metrics.map((m, mIdx) => (
                            <div
                              key={mIdx}
                              className="rounded-xl p-3 border text-center space-y-1"
                              style={{
                                backgroundColor: sec.is_data_placeholder ? '#FFFBEB' : tintBg,
                                borderColor: sec.is_data_placeholder
                                  ? '#FDE68A'
                                  : theme.card_border,
                                borderLeftWidth: '4px',
                                borderLeftColor: sec.is_data_placeholder
                                  ? '#D97706'
                                  : primaryColor,
                              }}
                            >
                              <div
                                className="text-xl font-extrabold"
                                style={{
                                  color: sec.is_data_placeholder ? '#B45309' : primaryColor,
                                }}
                              >
                                {m.value}
                              </div>
                              <div className="text-xs font-bold text-slate-900">{m.label}</div>
                              {m.trend && (
                                <div
                                  className="text-[10.5px] italic font-semibold"
                                  style={{ color: secondaryColor }}
                                >
                                  {m.trend}
                                </div>
                              )}
                              {m.description && (
                                <div className="text-[11px] text-slate-600 leading-snug">
                                  {m.description}
                                </div>
                              )}
                            </div>
                          ))}
                        </div>
                      )}

                      {/* Chart Visual (1:1 High-DPI PNG in DOCX) + Companion Data Table */}
                      {sec.chart_data && sec.chart_data.categories.length > 0 && (
                        <div className="rounded-xl border border-slate-200 bg-white p-4 space-y-3">
                          <div className="text-xs font-bold text-slate-900">
                            {sec.chart_data.title || sec.header}
                            {sec.chart_data.unit &&
                            !(sec.chart_data.title || sec.header)
                              .toLowerCase()
                              .includes(`(${sec.chart_data.unit.trim().toLowerCase()})`)
                              ? ` (${sec.chart_data.unit})`
                              : ''}
                          </div>
                          <div className="h-60 w-full">
                            <SlideChartVisual chartData={sec.chart_data} theme={printableTheme} />
                          </div>
                          <div className="overflow-x-auto border-t border-slate-100 pt-2">
                            <table className="w-full text-[11px] border-collapse">
                              <thead>
                                <tr style={{ backgroundColor: primaryColor }} className="text-white">
                                  <th className="py-1.5 px-2.5 text-left font-bold">Danh mục</th>
                                  {sec.chart_data.series.map((sr, srIdx) => (
                                    <th key={srIdx} className="py-1.5 px-2.5 text-right font-bold">
                                      {sr.name}
                                      {sec.chart_data?.unit ? ` (${sec.chart_data.unit})` : ''}
                                    </th>
                                  ))}
                                </tr>
                              </thead>
                              <tbody>
                                {sec.chart_data.categories.map((cat, cIdx) => (
                                  <tr
                                    key={cIdx}
                                    className={cIdx % 2 === 1 ? 'bg-slate-50' : 'bg-white'}
                                  >
                                    <td className="py-1.5 px-2.5 font-semibold text-slate-800 border-t border-slate-100">
                                      {cat}
                                    </td>
                                    {sec.chart_data!.series.map((sr, srIdx) => (
                                      <td
                                        key={srIdx}
                                        className="py-1.5 px-2.5 text-right font-mono text-slate-700 border-t border-slate-100"
                                      >
                                        {sr.values[cIdx] ?? 0}
                                      </td>
                                    ))}
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                          {sec.chart_data.source_note && (
                            <p className="text-[10.5px] italic text-slate-500">
                              Nguồn: {sec.chart_data.source_note}
                            </p>
                          )}
                        </div>
                      )}

                      {/* Table Data */}
                      {sec.table_data && sec.table_data.headers.length > 0 && (
                        <div className="overflow-x-auto pt-1 space-y-1">
                          <table className="w-full text-xs border-collapse rounded-lg overflow-hidden border border-slate-200">
                            <thead>
                              <tr style={{ backgroundColor: primaryColor }} className="text-white">
                                {sec.table_data.headers.map((h, hIdx) => (
                                  <th key={hIdx} className="px-3 py-2 text-left font-bold">
                                    {h}
                                  </th>
                                ))}
                              </tr>
                            </thead>
                            <tbody>
                              {sec.table_data.rows.map((row, rIdx) => (
                                <tr
                                  key={rIdx}
                                  className={rIdx % 2 === 1 ? 'bg-slate-50' : 'bg-white'}
                                >
                                  {sec.table_data!.headers.map((_, cIdx) => (
                                    <td
                                      key={cIdx}
                                      className={`px-3 py-2 border-t border-slate-200 ${
                                        cIdx === 0 ? 'font-bold' : 'text-slate-700'
                                      }`}
                                      style={cIdx === 0 ? { color: primaryColor } : undefined}
                                    >
                                      {row[cIdx] || ''}
                                    </td>
                                  ))}
                                </tr>
                              ))}
                            </tbody>
                          </table>
                          {sec.table_data.caption && (
                            <p className="text-[11px] italic text-slate-500">
                              {sec.table_data.caption}
                            </p>
                          )}
                        </div>
                      )}

                      {/* Layout-Aware Items Preview (matches generate_word() 1:1) */}
                      {sec.layout === 'comparison' && sec.items.length === 2 ? (
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
                          {sec.items.map((item, cIdx) => (
                            <div
                              key={cIdx}
                              className="rounded-xl border overflow-hidden"
                              style={{ borderColor: theme.card_border }}
                            >
                              <div
                                className="px-3.5 py-2 text-xs font-bold text-white"
                                style={{
                                  backgroundColor: cIdx === 0 ? primaryColor : secondaryColor,
                                }}
                              >
                                {(item.label || (cIdx === 0 ? 'A' : 'B')).replace(/[.)]+$/, '')} •{' '}
                                {item.title}
                              </div>
                              <div className="p-3 space-y-1.5 bg-white">
                                {item.details.map((d, dIdx) => (
                                  <div
                                    key={dIdx}
                                    className="text-xs text-slate-700 flex items-start gap-1.5"
                                  >
                                    <span
                                      className="font-bold"
                                      style={{ color: cIdx === 0 ? primaryColor : secondaryColor }}
                                    >
                                      •
                                    </span>
                                    <span>{d.replace(/^[•\-*\s]+/, '')}</span>
                                  </div>
                                ))}
                                {item.highlight && (
                                  <div className="pt-1.5 text-xs font-bold text-amber-800">
                                    ★ Trọng tâm: {item.highlight}
                                  </div>
                                )}
                              </div>
                            </div>
                          ))}
                        </div>
                      ) : (sec.layout === 'timeline' || sec.layout === 'numbered_steps') &&
                        sec.items.length > 0 ? (
                        <div className="space-y-2 pt-1">
                          {sec.items.map((item, iIdx) => {
                            const acc = [primaryColor, secondaryColor, theme.accent][iIdx % 3];
                            return (
                              <div
                                key={iIdx}
                                className="flex rounded-xl border overflow-hidden"
                                style={{ borderColor: theme.card_border }}
                              >
                                <div
                                  className="w-24 flex-shrink-0 px-2 py-2.5 flex items-center justify-center text-center text-xs font-extrabold text-white"
                                  style={{ backgroundColor: acc }}
                                >
                                  {sec.layout === 'timeline'
                                    ? item.label || `GĐ ${iIdx + 1}`
                                    : `Bước ${String(iIdx + 1).padStart(2, '0')}`}
                                </div>
                                <div className="flex-1 p-2.5 bg-white space-y-1">
                                  <div className="text-xs sm:text-sm font-bold text-slate-900">
                                    {item.title}
                                  </div>
                                  {item.details.map((d, dIdx) => (
                                    <div
                                      key={dIdx}
                                      className="text-xs text-slate-700 flex items-start gap-1.5 pl-1"
                                    >
                                      <span style={{ color: secondaryColor }}>•</span>
                                      <span>{d.replace(/^[•\-*\s]+/, '')}</span>
                                    </div>
                                  ))}
                                  {item.highlight && (
                                    <div className="text-xs font-bold text-amber-800 pt-0.5">
                                      ★ Trọng tâm: {item.highlight}
                                    </div>
                                  )}
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      ) : (
                        <div className="space-y-2.5 pl-2">
                          {sec.layout === 'highlight' &&
                            (sec.items.find((i) => i.highlight)?.highlight ||
                              sec.summary ||
                              sec.items[0]?.title) && (
                              <div
                                className="px-3.5 py-2.5 rounded-lg border text-xs font-extrabold"
                                style={{
                                  backgroundColor: tintBg,
                                  borderColor: theme.card_border,
                                  borderLeftWidth: '4px',
                                  borderLeftColor: theme.accent,
                                  color: primaryColor,
                                }}
                              >
                                ★ TRỌNG TÂM:{' '}
                                {sec.items.find((i) => i.highlight)?.highlight ||
                                  sec.summary ||
                                  sec.items[0]?.title}
                              </div>
                            )}

                          {sec.items.map((item, iIdx) => (
                            <div key={iIdx} className="space-y-1">
                              <div className="text-sm text-slate-900">
                                {item.label && (
                                  <span
                                    className="font-bold mr-1.5"
                                    style={{ color: primaryColor }}
                                  >
                                    {item.label}
                                  </span>
                                )}
                                <span
                                  className={
                                    item.details.length > 0 || item.label ? 'font-bold' : ''
                                  }
                                >
                                  {item.title}
                                </span>
                              </div>

                              {item.details.length > 0 && (
                                <ul className="list-disc pl-6 space-y-0.5 text-xs sm:text-sm text-slate-700">
                                  {item.details.map((det, dIdx) => (
                                    <li key={dIdx}>{det.replace(/^[•\-*\s]+/, '')}</li>
                                  ))}
                                </ul>
                              )}

                              {item.highlight && (
                                <div
                                  className="mt-1.5 px-3 py-2 rounded-lg bg-amber-50 border border-amber-200 text-xs font-semibold text-amber-900"
                                  style={{ borderLeftWidth: '4px', borderLeftColor: theme.accent }}
                                >
                                  ★ Ghi chú / Trọng tâm: {item.highlight}
                                </div>
                              )}
                            </div>
                          ))}
                        </div>
                      )}

                      {/* Studio-Inserted Overlay Images */}
                      {studioImages.length > 0 && (
                        <div className="flex flex-wrap gap-3 justify-center pt-1">
                          {studioImages.map((imgEl) => (
                            <img
                              key={imgEl.id}
                              src={imgEl.image_data || ''}
                              alt="Minh họa từ Studio"
                              className="max-h-56 rounded-lg border border-slate-200 object-contain"
                            />
                          ))}
                        </div>
                      )}

                      {/* Speaker Notes Callout */}
                      {includeNotes && resolvedNote && (
                        <div
                          className="mt-2 px-3.5 py-2.5 rounded-xl bg-slate-50 border border-slate-200 text-xs space-y-1"
                          style={{ borderLeftWidth: '4px', borderLeftColor: secondaryColor }}
                        >
                          <div
                            className="font-extrabold flex items-center space-x-1.5"
                            style={{ color: primaryColor }}
                          >
                            <StickyNote className="w-3.5 h-3.5" />
                            <span>GHI CHÚ GIẢNG DẠY / DIỄN GIẢI MỞ RỘNG</span>
                          </div>
                          <p className="text-slate-600 leading-relaxed">{resolvedNote}</p>
                        </div>
                      )}

                      {/* Research Suggestion Box */}
                      {includeRs && sec.research_suggestion && (
                        <div className="mt-2 px-3.5 py-2.5 rounded-xl bg-amber-50 border border-amber-300 text-xs space-y-1">
                          <div className="font-extrabold text-amber-900">
                            ★ GỢI Ý TÌM SỐ LIỆU NGHIÊN CỨU
                            {sec.is_data_placeholder ? ' (SLIDE MẪU)' : ''}
                          </div>
                          <div className="text-amber-950">
                            <strong>Cần bổ sung:</strong> {sec.research_suggestion.missing_data}
                          </div>
                          {sec.research_suggestion.suggested_sources?.length > 0 && (
                            <div className="text-amber-900">
                              <strong>Nguồn gợi ý:</strong>{' '}
                              {sec.research_suggestion.suggested_sources.join(' • ')}
                            </div>
                          )}
                          {sec.research_suggestion.search_queries?.length > 0 && (
                            <div className="text-amber-900">
                              <strong>Từ khóa tìm kiếm:</strong>{' '}
                              {sec.research_suggestion.search_queries
                                .map((q) => `"${q}"`)
                                .join(' | ')}
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          ))}
        </div>

        {/* Running Footer Preview */}
        <div className="pt-4 border-t border-slate-100 text-center text-[11px] text-slate-400">
          Trang 1 / N (Số trang tự động chuẩn XML trong file .docx)
        </div>
      </div>
    </div>
  );
};
