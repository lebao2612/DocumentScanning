import React, { useCallback } from 'react';
import { useDropzone } from 'react-dropzone';
import { UploadCloud, X, ChevronLeft, ChevronRight } from 'lucide-react';
import { PresentationMode, UploadFileWithPreview } from '../types';

interface FileUploaderProps {
  files: UploadFileWithPreview[];
  onFilesChange: (files: UploadFileWithPreview[]) => void;
  disabled?: boolean;
  mode?: PresentationMode;
}

export const FileUploader: React.FC<FileUploaderProps> = ({
  files,
  onFilesChange,
  disabled = false,
  mode = 'lesson_plan',
}) => {
  const onDrop = useCallback(
    (acceptedFiles: File[]) => {
      const newFiles: UploadFileWithPreview[] = acceptedFiles.map((file) =>
        Object.assign(file, {
          preview: URL.createObjectURL(file),
          id: `${file.name}-${Date.now()}-${Math.random()}`,
        })
      );
      onFilesChange([...files, ...newFiles]);
    },
    [files, onFilesChange]
  );

  const removeFile = (id: string) => {
    onFilesChange(files.filter((f) => f.id !== id));
  };

  const moveFile = (index: number, direction: -1 | 1) => {
    const target = index + direction;
    if (target < 0 || target >= files.length) return;
    const copy = [...files];
    const [moved] = copy.splice(index, 1);
    copy.splice(target, 0, moved);
    onFilesChange(copy);
  };

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: {
      'image/*': ['.jpeg', '.jpg', '.png', '.webp', '.heic'],
    },
    disabled,
    multiple: true,
  });

  return (
    <div className="space-y-4">
      <div
        {...getRootProps()}
        className={`border-2 border-dashed rounded-2xl p-6 text-center cursor-pointer transition-all duration-200 ${
          isDragActive
            ? 'border-blue-500 bg-blue-50/60 scale-[1.01]'
            : 'border-slate-300 hover:border-blue-400 hover:bg-slate-50/70 bg-white'
        } ${disabled ? 'opacity-50 cursor-not-allowed' : ''}`}
      >
        <input {...getInputProps()} />
        <div className="flex flex-col items-center justify-center space-y-2.5">
          <div
            className={`w-12 h-12 rounded-2xl flex items-center justify-center shadow-xs transition-colors ${
              mode === 'research_deck'
                ? 'bg-indigo-50 text-indigo-600'
                : 'bg-blue-50 text-blue-600'
            }`}
          >
            <UploadCloud className="w-6 h-6" />
          </div>
          <div>
            <p className="text-sm sm:text-base font-bold text-slate-800">
              {isDragActive
                ? mode === 'research_deck'
                  ? 'Thả các trang sách / tài liệu vào đây...'
                  : 'Thả các trang ảnh giáo án vào đây...'
                : mode === 'research_deck'
                ? 'Kéo & thả ảnh các trang sách / tài liệu, hoặc bấm để chọn nhiều trang'
                : 'Kéo & thả ảnh giáo án viết tay, hoặc bấm để chọn nhiều trang'}
            </p>
            <p className="text-xs text-slate-500 mt-1">
              Hỗ trợ PNG, JPG, JPEG, WEBP • Có thể tải nhiều trang nối tiếp theo chương và sắp xếp lại thứ tự
            </p>
          </div>
        </div>
      </div>

      {files.length > 0 && (
        <div className="space-y-2.5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-slate-600 uppercase tracking-wider">
              Thứ tự trang sẽ gửi cho AI ({files.length} trang)
            </span>
            <span className="text-[11px] text-slate-400">
              Dùng mũi tên để chỉnh đúng thứ tự từ Chương đầu → Chương cuối
            </span>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            {files.map((file, idx) => (
              <div
                key={file.id}
                className="relative group rounded-xl overflow-hidden border border-slate-200 bg-white shadow-xs hover:shadow-sm transition-shadow"
              >
                <div className="relative">
                  <img
                    src={file.preview}
                    alt={file.name}
                    className="w-full h-28 object-cover"
                  />
                  <span className="absolute top-1.5 left-1.5 px-2 py-0.5 rounded-md bg-slate-900/75 text-white text-[10px] font-bold backdrop-blur-xs">
                    Trang {idx + 1}
                  </span>
                  <button
                    type="button"
                    onClick={() => removeFile(file.id)}
                    disabled={disabled}
                    className="absolute top-1.5 right-1.5 p-1 rounded-md bg-white/90 hover:bg-red-50 text-slate-500 hover:text-red-600 shadow-xs transition-colors"
                    title="Xóa ảnh"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                </div>
                <div className="px-2 py-1.5 bg-white flex items-center justify-between gap-1 border-t border-slate-100">
                  <span className="text-[11px] font-medium text-slate-700 truncate">
                    {file.name}
                  </span>
                  <div className="flex items-center space-x-0.5 flex-shrink-0">
                    <button
                      type="button"
                      onClick={() => moveFile(idx, -1)}
                      disabled={disabled || idx === 0}
                      className="p-0.5 rounded hover:bg-slate-100 text-slate-500 disabled:opacity-25"
                      title="Đưa lên trước"
                    >
                      <ChevronLeft className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={() => moveFile(idx, 1)}
                      disabled={disabled || idx === files.length - 1}
                      className="p-0.5 rounded hover:bg-slate-100 text-slate-500 disabled:opacity-25"
                      title="Đưa ra sau"
                    >
                      <ChevronRight className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
