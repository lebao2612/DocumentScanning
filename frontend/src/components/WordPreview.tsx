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
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
