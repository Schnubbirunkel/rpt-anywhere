import React from 'react';
import type { ConfirmState, ToastMessage } from '../types';

interface ConfirmModalProps {
  confirm: ConfirmState;
  onCancel: () => void;
  defaultCancelLabel: string;
  defaultConfirmLabel: string;
}

export const ConfirmModal: React.FC<ConfirmModalProps> = ({
  confirm,
  onCancel,
  defaultCancelLabel,
  defaultConfirmLabel,
}) => {
  return (
    <div
      className="fixed inset-0 z-50 bg-black/65 flex items-center justify-center p-4"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onCancel();
      }}
    >
      <div className="w-full max-w-[440px] bg-[#141922] border border-[#263045] rounded-[14px] p-6 shadow-2xl flex flex-col gap-4">
        <h3 className="text-[17px] font-bold text-[#e8ecf3]">
          {confirm.title}
        </h3>
        <p className="text-[13px] text-[#8a94a8] whitespace-pre-line leading-relaxed">
          {confirm.message}
        </p>
        <div className="flex items-center justify-end gap-2.5 pt-1">
          <button
            type="button"
            onClick={onCancel}
            className="bg-[#232c3d] hover:bg-[#2c3850] border border-[#263045] rounded-[9px] px-4 py-2 text-[13px] font-semibold text-[#e8ecf3] transition-colors cursor-pointer"
          >
            {confirm.cancelLabel ?? defaultCancelLabel}
          </button>
          <button
            type="button"
            onClick={() => {
              confirm.onConfirm();
              onCancel();
            }}
            className={
              confirm.danger
                ? 'bg-[#3a1d22] hover:bg-[#4a232a] border border-[#5b2a31] rounded-[9px] px-4 py-2 text-[13px] font-semibold text-[#ffc9c9] transition-colors cursor-pointer'
                : 'btn-primary-gradient rounded-[9px] px-4 py-2 text-[13px] font-extrabold transition-colors cursor-pointer'
            }
          >
            {confirm.confirmLabel ?? defaultConfirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
};

interface ToastBarProps {
  toast: ToastMessage | null;
}

export const ToastBar: React.FC<ToastBarProps> = ({ toast }) => {
  if (!toast) return null;

  const borderColor =
    toast.kind === 'ok'
      ? '#4ade80'
      : toast.kind === 'err'
        ? '#f87171'
        : toast.kind === 'warn'
          ? '#fbbf24'
          : '#ff7a59';

  return (
    <div
      style={{ borderLeftColor: borderColor }}
      className="fixed bottom-7 left-1/2 -translate-x-1/2 z-50 max-w-[520px] bg-[#232c3d] border border-[#263045] border-l-4 rounded-[12px] px-4 py-2.5 text-[13px] font-semibold text-[#e8ecf3] shadow-[0_8px_30px_rgba(0,0,0,0.6)] pointer-events-none"
    >
      {toast.text}
    </div>
  );
};
