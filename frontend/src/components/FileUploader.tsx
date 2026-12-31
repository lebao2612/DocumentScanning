import React, { useCallback, useEffect, useRef } from 'react';
import { useDropzone } from 'react-dropzone';
import { toast } from 'sonner';
import { UploadCloud, X, ChevronLeft, ChevronRight, FileText, FileType2 } from 'lucide-react';
import { PresentationMode, UploadFileWithPreview } from '../types';

const MB = 1024 * 1024;
const MAX_DOC_MB = 30;
const MAX_IMAGE_MB = 8;
const MAX_TOTAL_MB = 35;
const MAX_IMAGES = 15;

interface FileUploaderProps {
  files: UploadFileWithPreview[];
  onFilesChange: (files: UploadFileWithPreview[]) => void;
  disabled?: boolean;
  mode?: PresentationMode;
}

const getFileKind = (file: File): 'pdf' | 'docx' | 'text' | 'image' => {
  const lower = (file.name || '').toLowerCase();
  if (lower.endsWith('.pdf') || file.type === 'application/pdf') return 'pdf';
  if (
    lower.endsWith('.docx') ||
    file.type === 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
  ) {
    return 'docx';
  }
  if (lower.endsWith('.txt') || lower.endsWith('.md')) return 'text';
  return 'image';
};

const formatFileSize = (bytes: number): string => {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
};

export const FileUploader: React.FC<FileUploaderProps> = ({
  files,
  onFilesChange,
  disabled = false,
  mode = 'lesson_plan',
}) => {
  const onDrop = useCallback(
    (acceptedFiles: File[]) => {
      let totalBytes = files.reduce((sum, f) => sum + (f.size || 0), 0);
      let imageCount = files.filter((f) => getFileKind(f) === 'image').length;
      const validFiles: UploadFileWithPreview[] = [];

      for (const file of acceptedFiles) {
        const kind = getFileKind(file);
        const isImage = kind === 'image';
        const limitMb = isImage ? MAX_IMAGE_MB : MAX_DOC_MB;

        if (isImage && imageCount + 1 > MAX_IMAGES) {
          toast.error(`Tối đa ${MAX_IMAGES} ảnh mỗi lần quét. Hãy ghép thành PDF hoặc chia làm 2 đợt.`);
          continue;
        }
        if (file.size > limitMb * MB) {
          toast.error(
            `${isImage ? 'Ảnh' : 'File'} "${file.name}" vượt quá ${limitMb} MB (${formatFileSize(file.size)}).`
          );
          continue;
        }
        if (totalBytes + file.size > MAX_TOTAL_MB * MB) {
          toast.error(`Tổng dung lượng tải lên không được vượt quá ${MAX_TOTAL_MB} MB mỗi lượt.`);
          continue;
        }

        totalBytes += file.size;
        if (isImage) imageCount += 1;

        validFiles.push(
          Object.assign(file, {
            preview: isImage ? URL.createObjectURL(file) : undefined,
            id: `${file.name}-${Date.now()}-${Math.random()}`,
          })
        );
      }

      if (validFiles.length > 0) {
        onFilesChange([...files, ...validFiles]);
      }
    },
    [files, onFilesChange]
  );

  const filesRef = useRef<UploadFileWithPreview[]>(files);
  filesRef.current = files;

  // Revoke object URLs on unmount to avoid browser memory leaks
  useEffect(() => {
    return () => {
      filesRef.current.forEach((f) => {
        if (f.preview) URL.revokeObjectURL(f.preview);
      });
    };
  }, []);

  const removeFile = (id: string) => {
    const target = files.find((f) => f.id === id);
    if (target?.preview) URL.revokeObjectURL(target.preview);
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
      'image/*': ['.jpeg', '.jpg', '.png', '.webp', '.bmp', '.tif', '.tiff'],
      'application/pdf': ['.pdf'],
      'application/vnd.openxmlformats-officedocument.wordprocessingml.document': ['.docx'],
      'text/plain': ['.txt', '.md'],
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
                ? 'Thả tài liệu (Ảnh, PDF hoặc Word .docx) vào đây...'
                : mode === 'research_deck'
                ? 'Kéo & thả file PDF, Word (.docx) hoặc ảnh trang sách vào đây'
                : 'Kéo & thả ảnh giáo án viết tay, file PDF hoặc Word (.docx) vào đây'}
            </p>
            <p className="text-xs text-slate-500 mt-1">
              Hỗ trợ <strong>Ảnh (PNG, JPG, WEBP)</strong> • <strong>PDF (.pdf)</strong> •{' '}
              <strong>Word (.docx)</strong> — tối đa {MAX_DOC_MB}MB/PDF, {MAX_IMAGE_MB}MB/ảnh ({MAX_IMAGES} ảnh, tổng ≤ {MAX_TOTAL_MB}MB)
            </p>
          </div>
        </div>
      </div>

      {files.length > 0 && (
        <div className="space-y-2.5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-slate-600 uppercase tracking-wider">
              Thứ tự tài liệu sẽ gửi cho AI ({files.length} file)
            </span>
            <span className="text-[11px] text-slate-400">
              Dùng mũi tên để chỉnh đúng thứ tự từ đầu → cuối
            </span>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            {files.map((file, idx) => {
              const kind = getFileKind(file);
              return (
                <div
                  key={file.id}
                  className="relative group rounded-xl overflow-hidden border border-slate-200 bg-white shadow-xs hover:shadow-sm transition-shadow"
                >
                  <div className="relative">
                    {kind === 'image' && file.preview ? (
                      <img
                        src={file.preview}
                        alt={file.name}
                        className="w-full h-28 object-cover"
                      />
                    ) : (
                      <div
                        className={`w-full h-28 flex flex-col items-center justify-center space-y-1.5 ${
                          kind === 'pdf'
                            ? 'bg-gradient-to-br from-rose-50 to-orange-50 text-rose-600'
                            : kind === 'docx'
                            ? 'bg-gradient-to-br from-blue-50 to-indigo-50 text-blue-600'
                            : 'bg-slate-50 text-slate-600'
                        }`}
                      >
                        {kind === 'pdf' ? (
                          <FileText className="w-9 h-9" />
                        ) : (
                          <FileType2 className="w-9 h-9" />
                        )}
                        <div className="flex items-center space-x-1.5">
                          <span
                            className={`px-2 py-0.5 rounded-md text-[10px] font-extrabold uppercase tracking-wider ${
                              kind === 'pdf'
                                ? 'bg-rose-600 text-white'
                                : kind === 'docx'
                                ? 'bg-blue-600 text-white'
                                : 'bg-slate-600 text-white'
                            }`}
                          >
                            {kind === 'pdf' ? 'PDF' : kind === 'docx' ? 'WORD' : 'TEXT'}
                          </span>
                          <span className="text-[10px] font-semibold text-slate-500">
                            {formatFileSize(file.size)}
                          </span>
                        </div>
                      </div>
                    )}

                    <span className="absolute top-1.5 left-1.5 px-2 py-0.5 rounded-md bg-slate-900/75 text-white text-[10px] font-bold backdrop-blur-xs">
                      #{idx + 1}
                    </span>
                    <button
                      type="button"
                      onClick={() => removeFile(file.id)}
                      disabled={disabled}
                      className="absolute top-1.5 right-1.5 p-1 rounded-md bg-white/90 hover:bg-red-50 text-slate-500 hover:text-red-600 shadow-xs transition-colors"
                      title="Xóa file"
                    >
                      <X className="w-3.5 h-3.5" />
                    </button>
                  </div>
                  <div className="px-2 py-1.5 bg-white flex items-center justify-between gap-1 border-t border-slate-100">
                    <span className="text-[11px] font-medium text-slate-700 truncate" title={file.name}>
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
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
};
