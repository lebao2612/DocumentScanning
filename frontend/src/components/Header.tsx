import React from 'react';
import { BookOpen, Sparkles } from 'lucide-react';

export const Header: React.FC = () => {
  return (
    <header className="bg-white/90 backdrop-blur-md border-b border-slate-200 sticky top-0 z-50">
      <div className="max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-3.5 flex items-center justify-between">
        <div className="flex items-center space-x-3">
          <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-blue-600 to-indigo-700 flex items-center justify-center text-white shadow-sm">
            <BookOpen className="w-5 h-5" />
          </div>
          <div>
            <h1 className="text-lg font-extrabold text-slate-900 leading-tight tracking-tight">
              Số Hóa Giáo Án AI Studio
            </h1>
            <p className="text-xs text-slate-500 font-medium">
              Tự động chia Chương &amp; Mục • 8 Mẫu Nền HD • Hiệu ứng PowerPoint chuẩn thuyết trình
            </p>
          </div>
        </div>

        <div className="hidden sm:flex items-center space-x-2 bg-blue-50 text-blue-700 px-3.5 py-1.5 rounded-full text-xs font-bold border border-blue-100">
          <Sparkles className="w-3.5 h-3.5 text-blue-600" />
          <span>Gemini Vision + Smart PPTX</span>
        </div>
      </div>
    </header>
  );
};
