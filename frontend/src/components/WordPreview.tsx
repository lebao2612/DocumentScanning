import React from 'react';
import { LessonPlan } from '../types';
import { getThemeById } from '../data/themes';

interface WordPreviewProps {
  plan: LessonPlan;
}

export const WordPreview: React.FC<WordPreviewProps> = ({ plan }) => {
  const theme = getThemeById(plan.style?.theme_id);
  const primaryColor = theme.is_dark ? theme.cover_start : theme.primary;
  const tintBg = theme.is_dark ? '#F1F5F9' : theme.badge_bg;

  return (
    <div className="w-full max-w-4xl mx-auto bg-white rounded-2xl border border-slate-200 shadow-md p-6 sm:p-10 space-y-6 font-sans">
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
            plan.teacher_name ? `Giáo viên: ${plan.teacher_name}` : null,
            plan.subject ? `Môn học / Lớp: ${plan.subject}` : null,
          ]
            .filter(Boolean)
            .join('   •   ') || 'Giáo án điện tử số hóa bằng AI'}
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
            className="text-xs font-extrabold uppercase tracking-wider"
            style={{ color: primaryColor }}
          >
            Mục lục nội dung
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
                      <div key={sIdx} className="text-xs text-slate-600 flex items-start space-x-1.5">
                        <span style={{ color: primaryColor }}>▸</span>
                        <span>{s.numbering ? `${s.numbering}. ${s.header}` : s.header}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Chapters -> Sections -> SubItems */}
      <div className="space-y-7">
        {plan.chapters.map((ch, chIdx) => (
          <div key={chIdx} className="space-y-4">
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
                {(ch.chapter_number || `Phần ${chIdx + 1}`).toUpperCase()}: {ch.title.toUpperCase()}
              </h2>
              {ch.overview && (
                <p className="text-xs text-slate-600 italic mt-0.5">{ch.overview}</p>
              )}
            </div>

            {/* Sections */}
            <div className="space-y-4 pl-1">
              {ch.sections.map((sec, sIdx) => (
                <div key={sIdx} className="space-y-2">
                  <h3
                    className="text-sm sm:text-base font-bold border-b pb-1"
                    style={{ color: primaryColor, borderColor: theme.card_border }}
                  >
                    {sec.numbering ? `${sec.numbering}. ${sec.header}` : sec.header}
                  </h3>
                  {sec.summary && (
                    <p className="text-xs sm:text-sm italic text-slate-500">{sec.summary}</p>
                  )}

                  {/* KPI Metrics Grid */}
                  {sec.kpi_metrics && sec.kpi_metrics.length > 0 && (
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 pt-1">
                      {sec.kpi_metrics.map((m, mIdx) => (
                        <div
                          key={mIdx}
                          className="rounded-xl p-3 border text-center space-y-1"
                          style={{
                            backgroundColor: tintBg,
                            borderColor: theme.card_border,
                          }}
                        >
                          <div className="text-xl font-extrabold" style={{ color: primaryColor }}>
                            {m.value}
                          </div>
                          <div className="text-xs font-bold text-slate-900">{m.label}</div>
                          {m.description && (
                            <div className="text-[11px] text-slate-600 leading-snug">
                              {m.description}
                            </div>
                          )}
                        </div>
                      ))}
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
                                    cIdx === 0 ? 'font-bold text-slate-900' : 'text-slate-700'
                                  }`}
                                >
                                  {row[cIdx] || ''}
                                </td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                      {sec.table_data.caption && (
                        <p className="text-[11px] italic text-slate-500">{sec.table_data.caption}</p>
                      )}
                    </div>
                  )}

                  {/* Chart Data Summary */}
                  {sec.chart_data && sec.chart_data.categories.length > 0 && (
                    <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3 space-y-1.5">
                      <div className="text-xs font-bold text-slate-800">
                        Biểu đồ ({sec.chart_data.chart_type.toUpperCase()}):{' '}
                        {sec.chart_data.title || sec.header}
                        {sec.chart_data.unit ? ` (${sec.chart_data.unit})` : ''}
                      </div>
                      <div className="overflow-x-auto">
                        <table className="w-full text-[11px] border-collapse">
                          <thead>
                            <tr className="border-b border-slate-200 text-slate-600">
                              <th className="py-1 pr-3 text-left font-bold">Danh mục</th>
                              {sec.chart_data.series.map((sr, srIdx) => (
                                <th key={srIdx} className="py-1 px-2 text-right font-bold">
                                  {sr.name}
                                </th>
                              ))}
                            </tr>
                          </thead>
                          <tbody>
                            {sec.chart_data.categories.map((cat, cIdx) => (
                              <tr key={cIdx} className="border-b border-slate-100 last:border-0">
                                <td className="py-1 pr-3 font-semibold text-slate-800">{cat}</td>
                                {sec.chart_data!.series.map((sr, srIdx) => (
                                  <td key={srIdx} className="py-1 px-2 text-right font-mono text-slate-700">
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
                          {sec.chart_data.source_note}
                        </p>
                      )}
                    </div>
                  )}

                  <div className="space-y-2.5 pl-2">
                    {sec.items.map((item, iIdx) => (
                      <div key={iIdx} className="space-y-1">
                        <div className="text-sm text-slate-900">
                          {item.label && (
                            <span className="font-bold mr-1.5" style={{ color: primaryColor }}>
                              {item.label}
                            </span>
                          )}
                          <span className={item.details.length > 0 || item.label ? 'font-bold' : ''}>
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

                  {/* Research Suggestion Box */}
                  {sec.research_suggestion && (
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
                          {sec.research_suggestion.search_queries.map((q) => `"${q}"`).join(' | ')}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
