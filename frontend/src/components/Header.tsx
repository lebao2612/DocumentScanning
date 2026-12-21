import React from 'react';
import { Sparkles } from 'lucide-react';

export const Header: React.FC = () => {
  return (
    <header className="bg-white/90 backdrop-blur-md border-b border-slate-200 sticky top-0 z-50">
      <div className="max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-3 flex items-center justify-between">
        <div className="flex items-center space-x-3">
          <div className="w-11 h-11 rounded-xl shadow-md shadow-blue-900/15 flex-shrink-0 overflow-hidden ring-1 ring-blue-900/10">
            <img
              src="/favicon.svg?v=2"
              alt="SlideScan AI Logo"
              className="w-full h-full object-contain"
            />
          </div>
          <div>
            <div className="flex items-center space-x-2">
              <h1 className="text-lg font-extrabold text-slate-900 leading-tight tracking-tight">
                SlideScan AI Studio
              </h1>
              <span className="hidden md:inline-block px-2 py-0.5 rounded-md bg-indigo-50 text-indigo-700 text-[10px] font-extrabold uppercase tracking-wider border border-indigo-100">
                Education &amp; Research
              </span>
            </div>
            <p className="text-xs text-slate-500 font-medium">
              Số hóa Giáo án viết tay &amp; Thuyết trình Nghiên cứu • 8 Mẫu Nền HD • Hiệu ứng PowerPoint chuẩn
            </p>
          </div>
        </div>

        <div className="hidden sm:flex items-center space-x-2 bg-gradient-to-r from-blue-50 to-indigo-50 text-blue-700 px-3.5 py-1.5 rounded-full text-xs font-bold border border-blue-100">
          <Sparkles className="w-3.5 h-3.5 text-amber-500" />
          <span>Gemini Vision + Smart PPTX</span>
        </div>
      </div>
    </header>
  );
};
