import React, { useEffect, useRef, useState } from "react";
import JsBarcode from "jsbarcode";
import { Download, Printer } from "lucide-react";
import type { Product } from "../types";
import { formatVND } from "../utils/format";
import { isValidEan13 } from "../utils/barcode";
import { Modal } from "./Modal";
import { useAuth } from "../context/AuthContext";

interface BarcodeSvgProps {
  value: string;
  height?: number;
  width?: number;
  fontSize?: number;
  className?: string;
}

export function BarcodeSvg({
  value,
  height = 54,
  width = 1.8,
  fontSize = 13,
  className = "",
}: BarcodeSvgProps) {
  const svgRef = useRef<SVGSVGElement>(null);

  useEffect(() => {
    const el = svgRef.current;
    const clean = value.trim();
    if (!el || !clean) return;

    const opts = {
      height,
      width,
      fontSize,
      margin: 6,
      displayValue: true,
      background: "#ffffff",
      lineColor: "#0f172a",
    };

    try {
      JsBarcode(el, clean, {
        ...opts,
        format: isValidEan13(clean) ? "EAN13" : "CODE128",
      });
    } catch {
      try {
        JsBarcode(el, clean, { ...opts, format: "CODE128" });
      } catch {
        // Ignore unrenderable strings
      }
    }
  }, [value, height, width, fontSize]);

  if (!value.trim()) return null;
  return <svg ref={svgRef} className={className} />;
}

interface BarcodeLabelModalProps {
  product: Product | null;
  onClose: () => void;
}

export function BarcodeLabelModal({ product, onClose }: BarcodeLabelModalProps) {
  const { storeInfo } = useAuth();
  const [copies, setCopies] = useState(4);
  const previewSvgRef = useRef<SVGSVGElement>(null);

  const codeValue = (product?.barcode || product?.sku || "").trim();

  useEffect(() => {
    const el = previewSvgRef.current;
    if (!el || !codeValue) return;
    const opts = {
      height: 62,
      width: 2,
      fontSize: 14,
      margin: 8,
      displayValue: true,
      background: "#ffffff",
      lineColor: "#0f172a",
    };
    try {
      JsBarcode(el, codeValue, {
        ...opts,
        format: isValidEan13(codeValue) ? "EAN13" : "CODE128",
      });
    } catch {
      try {
        JsBarcode(el, codeValue, { ...opts, format: "CODE128" });
      } catch {
        // ignore
      }
    }
  }, [codeValue, product]);

  const handleDownloadPng = () => {
    const svg = previewSvgRef.current;
    if (!svg || !product) return;

    const serializer = new XMLSerializer();
    const svgStr = serializer.serializeToString(svg);
    const svgBlob = new Blob([svgStr], { type: "image/svg+xml;charset=utf-8" });
    const url = URL.createObjectURL(svgBlob);
    const img = new Image();
    img.onload = () => {
      const pad = 24;
      const canvas = document.createElement("canvas");
      canvas.width = img.width + pad * 2;
      canvas.height = img.height + pad * 2;
      const ctx = canvas.getContext("2d");
      if (ctx) {
        ctx.fillStyle = "#ffffff";
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.drawImage(img, pad, pad);
        const pngUrl = canvas.toDataURL("image/png");
        const a = document.createElement("a");
        a.href = pngUrl;
        a.download = `barcode-${product.sku}-${codeValue}.png`;
        a.click();
      }
      URL.revokeObjectURL(url);
    };
    img.src = url;
  };

  const handlePrint = () => {
    const svg = previewSvgRef.current;
    if (!svg || !product) return;
    const svgMarkup = new XMLSerializer().serializeToString(svg);
    const count = Math.max(1, Math.min(48, copies));
    const cards = Array.from({ length: count })
      .map(
        () => `
        <div class="label">
          <div class="store">${storeInfo.store_name}</div>
          <div class="name">${product.name}</div>
          <div class="barcode">${svgMarkup}</div>
          <div class="price">${formatVND(product.sale_price)} / ${product.unit}</div>
        </div>`
      )
      .join("");

    const win = window.open("", "_blank", "width=760,height=640");
    if (!win) return;
    win.document.write(`
      <!doctype html>
      <html>
        <head>
          <meta charset="utf-8" />
          <title>In tem mã vạch - ${product.sku}</title>
          <style>
            * { box-sizing: border-box; font-family: 'Be Vietnam Pro', Arial, sans-serif; }
            body { margin: 12mm; background: #fff; color: #0f172a; }
            .grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8mm; }
            .label { border: 1px dashed #cbd5e1; border-radius: 6px; padding: 6px 8px; text-align: center; page-break-inside: avoid; }
            .store { font-size: 9px; font-weight: 700; color: #0f766e; text-transform: uppercase; letter-spacing: 0.04em; }
            .name { font-size: 11px; font-weight: 700; margin: 2px 0 4px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
            .barcode svg { max-width: 100%; height: 48px; }
            .price { font-size: 12px; font-weight: 800; margin-top: 2px; }
            @media print { body { margin: 6mm; } }
          </style>
        </head>
        <body>
          <div class="grid">${cards}</div>
          <script>window.onload = function () { window.print(); };</script>
        </body>
      </html>
    `);
    win.document.close();
  };

  return (
    <Modal
      open={Boolean(product)}
      onClose={onClose}
      title={product ? `Tem mã vạch · ${product.name}` : ""}
      size="sm"
    >
      {product && (
        <div className="space-y-4">
          <div className="rounded-2xl border border-slate-200 bg-slate-50/70 p-4 text-center space-y-1.5">
            <p className="text-[11px] font-bold uppercase tracking-wider text-teal-700" data-no-i18n="true">
              {storeInfo.store_name}
            </p>
            <p className="text-sm font-bold text-slate-900">{product.name}</p>
            <p className="text-xs text-slate-500">
              SKU: <strong>{product.sku}</strong>
              {!product.barcode && " (đang dùng SKU làm mã vạch)"}
            </p>
            <div className="bg-white rounded-xl border border-slate-200 p-3 flex justify-center my-2">
              <svg ref={previewSvgRef} className="max-w-full" />
            </div>
            <p className="text-base font-extrabold text-teal-800 tabular-nums">
              {formatVND(product.sale_price)}
              <span className="text-xs font-medium text-slate-500"> / {product.unit}</span>
            </p>
          </div>

          <div className="flex items-center justify-between gap-3">
            <label className="text-xs font-semibold text-slate-700">Số tem cần in:</label>
            <input
              type="number"
              min={1}
              max={48}
              value={copies}
              onChange={(e) => setCopies(Math.max(1, Math.min(48, Number(e.target.value) || 1)))}
              className="w-24 px-3 py-1.5 rounded-xl border border-slate-300 text-sm text-center tabular-nums"
            />
          </div>

          <div className="flex flex-wrap justify-end gap-2 pt-2 border-t border-slate-200">
            <button
              type="button"
              onClick={handleDownloadPng}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold"
            >
              <Download className="w-4 h-4" />
              Tải ảnh PNG
            </button>
            <button
              type="button"
              onClick={handlePrint}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-teal-700 hover:bg-teal-800 text-white text-xs font-semibold shadow-sm"
            >
              <Printer className="w-4 h-4" />
              In tem mã vạch
            </button>
          </div>
        </div>
      )}
    </Modal>
  );
}
