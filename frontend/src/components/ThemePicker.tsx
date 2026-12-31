import React from 'react';
import {
  Check,
  Palette,
  Sparkles,
  Play,
  Sliders,
  Layers,
  MousePointerClick,
  Wand2,
} from 'lucide-react';
import { DesignStyle, PresentationStyle } from '../types';
import {
  ANIMATION_OPTIONS,
  DESIGN_STYLE_OPTIONS,
  SAMPLE_THEMES,
  TRANSITION_OPTIONS,
  TRIGGER_OPTIONS,
} from '../data/themes';
import { getThemePreviewUrl } from '../services/api';

interface ThemePickerProps {
  style: PresentationStyle;
  onChange: (updated: PresentationStyle) => void;
}

export const ThemePicker: React.FC<ThemePickerProps> = ({ style, onChange }) => {
  const update = <K extends keyof PresentationStyle>(key: K, value: PresentationStyle[K]) => {
    onChange({ ...style, [key]: value });
  };

  const activeDesignStyle: DesignStyle = style.design_style || 'modern_bento';

  const renderStyleMiniPreview = (ds: DesignStyle, active: boolean) => {
    const acc = active ? '#2563EB' : '#64748B';
    if (ds === 'modern_bento') {
      return (
        <div className="h-14 rounded-xl bg-slate-100/90 p-2 grid grid-cols-2 gap-1.5">
          {[0, 1].map((i) => (
            <div
              key={i}
              className="rounded-lg bg-white border border-slate-200/80 shadow-xs p-1.5 flex flex-col justify-between relative overflow-hidden"
            >
              <span className="h-1 w-5 rounded-full" style={{ backgroundColor: acc }} />
              <span className="absolute right-1 top-0.5 text-[10px] font-black opacity-10">
                0{i + 1}
              </span>
              <div className="space-y-1">
                <div className="h-1 w-full rounded bg-slate-300" />
                <div className="h-1 w-2/3 rounded bg-slate-200" />
              </div>
            </div>
          ))}
        </div>
      );
    }
    if (ds === 'editorial_minimal') {
      return (
        <div className="h-14 rounded-xl bg-slate-50 border border-slate-200/60 p-2 grid grid-cols-2 gap-2">
          {[0, 1].map((i) => (
            <div key={i} className="flex flex-col justify-between">
              <div className="h-0.5 w-full" style={{ backgroundColor: acc }} />
              <span className="text-[9px] font-black leading-none" style={{ color: acc }}>
                0{i + 1}
              </span>
              <div className="space-y-0.5">
                <div className="h-1 w-full rounded bg-slate-300" />
                <div className="h-1 w-3/4 rounded bg-slate-200" />
              </div>
            </div>
          ))}
        </div>
      );
    }
    if (ds === 'bold_swiss') {
      return (
        <div className="h-14 rounded-xl bg-slate-100/90 p-2 grid grid-cols-2 gap-1.5">
          {[0, 1].map((i) => (
            <div
              key={i}
              className="rounded bg-white border border-slate-300 overflow-hidden flex flex-col justify-between"
            >
              <div className="h-2.5 w-full" style={{ backgroundColor: acc }} />
              <div className="p-1.5 space-y-1">
                <div className="h-1 w-full rounded-none bg-slate-400" />
                <div className="h-1 w-2/3 rounded-none bg-slate-200" />
              </div>
            </div>
          ))}
        </div>
      );
    }
    return (
      <div className="h-14 rounded-xl bg-slate-100/90 p-2 grid grid-cols-2 gap-1.5">
        {[0, 1].map((i) => (
          <div
            key={i}
            className="rounded-lg bg-white border border-slate-200 px-1.5 pb-1.5 pt-1 flex flex-col justify-between"
          >
            <div className="h-1 mx-0.5 rounded-full" style={{ backgroundColor: acc }} />
            <div className="space-y-1">
              <div className="h-1 w-full rounded bg-slate-300" />
              <div className="h-1 w-2/3 rounded bg-slate-200" />
            </div>
          </div>
        ))}
      </div>
    );
  };

  return (
    <div className="space-y-6">
      {/* 0. Modern Design Style Selector */}
      <div className="bg-white rounded-2xl p-5 sm:p-6 border border-slate-200 shadow-sm space-y-4">
        <div className="flex items-center space-x-2 border-b border-slate-100 pb-3">
          <div className="w-8 h-8 rounded-xl bg-blue-50 text-blue-600 flex items-center justify-center">
            <Wand2 className="w-4 h-4" />
          </div>
          <div>
            <h3 className="text-sm sm:text-base font-bold text-slate-900">
              Phong cách Thiết kế Slide (Design System)
            </h3>
            <p className="text-xs text-slate-500">
              Đổi hoàn toàn ngôn ngữ hình khối, độ nổi, đường nhấn và bố cục — đồng bộ 1:1 giữa Web Studio và file PowerPoint (.pptx).
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
          {DESIGN_STYLE_OPTIONS.map((opt) => {
            const active = activeDesignStyle === opt.value;
            return (
              <button
                key={opt.value}
                type="button"
                onClick={() => update('design_style', opt.value)}
                className={`p-3 rounded-2xl border-2 text-left transition-all space-y-2.5 ${
                  active
                    ? 'border-blue-600 bg-blue-50/50 ring-4 ring-blue-500/10 shadow-sm'
                    : 'border-slate-200 hover:border-slate-300 bg-white'
                }`}
              >
                {renderStyleMiniPreview(opt.value, active)}
                <div className="space-y-0.5">
                  <div className="flex items-center justify-between gap-1">
                    <span
                      className={`text-xs font-extrabold ${
                        active ? 'text-blue-800' : 'text-slate-900'
                      }`}
                    >
                      {opt.label}
                    </span>
                    <span
                      className={`text-[9.5px] font-bold px-1.5 py-0.5 rounded-full ${
                        active
                          ? 'bg-blue-600 text-white'
                          : 'bg-slate-100 text-slate-500'
                      }`}
                    >
                      {opt.badge}
                    </span>
                  </div>
                  <p className="text-[11px] text-slate-500 leading-snug">{opt.desc}</p>
                </div>
              </button>
            );
          })}
        </div>
      </div>

      {/* 1. Sample Background Gallery */}
      <div className="bg-white rounded-2xl p-5 sm:p-6 border border-slate-200 shadow-sm space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-100 pb-3">
          <div className="flex items-center space-x-2">
            <div className="w-8 h-8 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center">
              <Palette className="w-4 h-4" />
            </div>
            <div>
              <h3 className="text-sm sm:text-base font-bold text-slate-900">
                Chọn mẫu nền thuyết trình (Sample Backgrounds)
              </h3>
              <p className="text-xs text-slate-500">
                8 bộ nền HD thiết kế riêng cho từng phong cách bài giảng — đồng bộ trực tiếp khi xuất PowerPoint &amp; Word.
              </p>
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {SAMPLE_THEMES.map((theme) => {
            const isSelected = style.theme_id === theme.id;
            const bgImgUrl = getThemePreviewUrl(theme.id, 'cover');
            return (
              <button
                key={theme.id}
                type="button"
                onClick={() => update('theme_id', theme.id)}
                className={`group text-left rounded-2xl overflow-hidden border-2 transition-all duration-200 flex flex-col bg-white ${
                  isSelected
                    ? 'border-blue-600 ring-4 ring-blue-500/15 shadow-md scale-[1.01]'
                    : 'border-slate-200 hover:border-slate-300 hover:shadow-sm'
                }`}
              >
                {/* 16:9 Live Thumbnail */}
                <div
                  className="aspect-[16/9] w-full relative overflow-hidden p-3 flex flex-col justify-between"
                  style={{
                    backgroundImage: `url("${bgImgUrl}"), linear-gradient(135deg, ${theme.cover_start}, ${theme.cover_end})`,
                    backgroundSize: 'cover',
                    backgroundPosition: 'center',
                  }}
                >
                  <div className="flex items-center justify-between">
                    <span
                      className="text-[9px] font-extrabold uppercase tracking-wider px-2 py-0.5 rounded-full"
                      style={{
                        backgroundColor: theme.accent,
                        color:
                          theme.accent === '#F59E0B' ||
                          theme.accent === '#EAB308' ||
                          theme.accent === '#34D399' ||
                          theme.accent === '#22D3EE'
                            ? '#0F172A'
                            : '#FFFFFF',
                      }}
                    >
                      {theme.category}
                    </span>
                    {isSelected && (
                      <span className="w-5 h-5 rounded-full bg-blue-600 text-white flex items-center justify-center shadow-sm">
                        <Check className="w-3 h-3" />
                      </span>
                    )}
                  </div>

                  {/* Mini slide typography preview */}
                  <div className="space-y-1">
                    <div
                      className="text-xs font-extrabold leading-tight line-clamp-1"
                      style={{ color: theme.cover_text }}
                    >
                      {theme.name}
                    </div>
                    <div className="flex items-center space-x-1">
                      <span
                        className="h-1 w-6 rounded-full"
                        style={{ backgroundColor: theme.accent }}
                      />
                      <span
                        className="h-1 w-10 rounded-full opacity-50"
                        style={{ backgroundColor: theme.cover_text }}
                      />
                    </div>
                  </div>

                  {/* Mini content palette swatch pill */}
                  <div className="flex items-center space-x-1">
                    {[theme.primary, theme.secondary, theme.accent, theme.content_bg].map(
                      (c, i) => (
                        <span
                          key={i}
                          className="w-3.5 h-3.5 rounded-full border border-white/60 shadow-xs"
                          style={{ backgroundColor: c }}
                        />
                      )
                    )}
                  </div>
                </div>

                {/* Theme Info */}
                <div className="p-3 space-y-0.5 flex-1">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-slate-900">{theme.name}</span>
                    {theme.is_dark && (
                      <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-slate-900 text-sky-300">
                        Dark
                      </span>
                    )}
                  </div>
                  <p className="text-[11px] text-slate-500 leading-snug">{theme.subtitle}</p>
                </div>
              </button>
            );
          })}
        </div>
      </div>

      {/* 2. Slide Transitions & Content Entrance Animations */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Transitions */}
        <div className="bg-white rounded-2xl p-5 border border-slate-200 shadow-sm space-y-4">
          <div className="flex items-center space-x-2 border-b border-slate-100 pb-3">
            <div className="w-8 h-8 rounded-xl bg-amber-50 text-amber-600 flex items-center justify-center">
              <Play className="w-4 h-4" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-slate-900">
                Hiệu ứng chuyển Slide (Slide Transition)
              </h3>
              <p className="text-xs text-slate-500">
                Áp dụng chuẩn PowerPoint XML khi chuyển giữa các trang chiếu
              </p>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2.5">
            {TRANSITION_OPTIONS.map((opt) => {
              const active = style.transition === opt.value;
              return (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => update('transition', opt.value)}
                  className={`p-3 rounded-xl border text-left transition-all ${
                    active
                      ? 'border-blue-600 bg-blue-50/70 ring-2 ring-blue-500/15'
                      : 'border-slate-200 hover:border-slate-300 bg-white'
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span
                      className={`text-xs font-bold ${
                        active ? 'text-blue-800' : 'text-slate-800'
                      }`}
                    >
                      {opt.label}
                    </span>
                    {active && <Check className="w-3.5 h-3.5 text-blue-600" />}
                  </div>
                  <p className="text-[11px] text-slate-500 mt-0.5 leading-snug">{opt.desc}</p>
                </button>
              );
            })}
          </div>
        </div>

        {/* Entrance Animations + Trigger */}
        <div className="bg-white rounded-2xl p-5 border border-slate-200 shadow-sm space-y-4">
          <div className="flex items-center space-x-2 border-b border-slate-100 pb-3">
            <div className="w-8 h-8 rounded-xl bg-purple-50 text-purple-600 flex items-center justify-center">
              <Sparkles className="w-4 h-4" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-slate-900">
                Hiệu ứng xuất hiện nội dung (Entrance Animation)
              </h3>
              <p className="text-xs text-slate-500">
                Hiệu ứng hiển thị từng thẻ kiến thức, cột &amp; bước nội dung
              </p>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2.5">
            {ANIMATION_OPTIONS.map((opt) => {
              const active = style.animation === opt.value;
              return (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => update('animation', opt.value)}
                  className={`p-3 rounded-xl border text-left transition-all ${
                    active
                      ? 'border-purple-600 bg-purple-50/70 ring-2 ring-purple-500/15'
                      : 'border-slate-200 hover:border-slate-300 bg-white'
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span
                      className={`text-xs font-bold ${
                        active ? 'text-purple-800' : 'text-slate-800'
                      }`}
                    >
                      {opt.label}
                    </span>
                    {active && <Check className="w-3.5 h-3.5 text-purple-600" />}
                  </div>
                  <p className="text-[11px] text-slate-500 mt-0.5 leading-snug">{opt.desc}</p>
                </button>
              );
            })}
          </div>

          {/* Animation Trigger Mode */}
          <div className="pt-2 border-t border-slate-100 space-y-2">
            <div className="flex items-center space-x-1.5 text-xs font-bold text-slate-700">
              <MousePointerClick className="w-3.5 h-3.5 text-slate-500" />
              <span>Cách kích hoạt hiệu ứng trên slide:</span>
            </div>
            <div className="grid grid-cols-2 gap-2.5">
              {TRIGGER_OPTIONS.map((opt) => {
                const active = style.animation_trigger === opt.value;
                return (
                  <button
                    key={opt.value}
                    type="button"
                    onClick={() => update('animation_trigger', opt.value)}
                    className={`px-3 py-2 rounded-xl border text-left transition-all ${
                      active
                        ? 'border-slate-900 bg-slate-900 text-white'
                        : 'border-slate-200 hover:border-slate-300 bg-slate-50 text-slate-700'
                    }`}
                  >
                    <div className="text-xs font-bold">{opt.label}</div>
                    <div
                      className={`text-[10px] mt-0.5 ${
                        active ? 'text-slate-300' : 'text-slate-500'
                      }`}
                    >
                      {opt.desc}
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      </div>

      {/* 3. Presentation Deck Structure Toggles */}
      <div className="bg-white rounded-2xl p-5 border border-slate-200 shadow-sm space-y-3">
        <div className="flex items-center space-x-2">
          <Sliders className="w-4 h-4 text-blue-600" />
          <h3 className="text-sm font-bold text-slate-900">
            Cấu trúc trang bổ trợ chuẩn bài thuyết trình
          </h3>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          {[
            {
              key: 'include_toc' as const,
              title: 'Slide Mục lục (Agenda)',
              desc: 'Tổng quan các chương & mục chính đầu bài',
            },
            {
              key: 'include_chapter_dividers' as const,
              title: 'Slide Chuyển Chương',
              desc: 'Trang mở đầu riêng nổi bật cho mỗi Chương',
            },
            {
              key: 'include_closing' as const,
              title: 'Slide Kết thúc / Cảm ơn',
              desc: 'Trang cảm ơn & Hỏi đáp (Q&A) cuối bài',
            },
          ].map((item) => {
            const enabled = style[item.key];
            return (
              <label
                key={item.key}
                className={`flex items-start space-x-3 p-3.5 rounded-xl border cursor-pointer transition-all ${
                  enabled
                    ? 'border-blue-300 bg-blue-50/50'
                    : 'border-slate-200 bg-white hover:bg-slate-50'
                }`}
              >
                <input
                  type="checkbox"
                  checked={enabled}
                  onChange={(e) => update(item.key, e.target.checked)}
                  className="mt-0.5 h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-500"
                />
                <div className="space-y-0.5">
                  <div className="text-xs font-bold text-slate-800 flex items-center space-x-1">
                    <Layers className="w-3.5 h-3.5 text-blue-600" />
                    <span>{item.title}</span>
                  </div>
                  <p className="text-[11px] text-slate-500">{item.desc}</p>
                </div>
              </label>
            );
          })}
        </div>
      </div>
    </div>
  );
};
