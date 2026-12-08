import React from "react";

interface MoneyInputProps {
  value: number | "";
  onChange: (value: number) => void;
  onEmptyChange?: (isEmpty: boolean) => void;
  allowEmpty?: boolean;
  placeholder?: string;
  required?: boolean;
  className?: string;
}

export function formatMoneyInput(val: number | ""): string {
  if (val === "" || val === null || val === undefined) return "";
  if (!Number.isFinite(val)) return "";
  return Math.max(0, Math.round(val)).toLocaleString("vi-VN");
}

export function parseMoneyInput(raw: string): number {
  const digits = raw.replace(/\D/g, "");
  return digits ? Number(digits) : 0;
}

export function MoneyInput({
  value,
  onChange,
  onEmptyChange,
  allowEmpty = false,
  placeholder = "0",
  required,
  className = "w-full px-3 py-2 rounded-xl border border-slate-300 text-sm tabular-nums",
}: MoneyInputProps) {
  const displayValue =
    value === "" ? "" : value === 0 && allowEmpty ? "" : formatMoneyInput(value);

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const digits = e.target.value.replace(/\D/g, "");
    if (!digits) {
      onEmptyChange?.(true);
      onChange(0);
      return;
    }
    onEmptyChange?.(false);
    onChange(Number(digits));
  };

  return (
    <input
      type="text"
      inputMode="numeric"
      required={required}
      value={displayValue}
      onChange={handleChange}
      placeholder={placeholder}
      className={className}
    />
  );
}
