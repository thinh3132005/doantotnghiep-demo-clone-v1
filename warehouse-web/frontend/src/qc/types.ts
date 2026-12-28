export type Policy = { id: number; sku: string | null; group_code: string | null; version: number; effective_from: string; effective_until: string | null; expiry_mode: string; min_remaining_days: number | null; na_allowed: string[]; required_document_types: string[] }
export type CheckResult = 'PASS' | 'FAIL' | 'NA'
export type Check = { criterion: string; result: CheckResult; note: string; checked_by: string }
export type Part = { own_checks?: boolean; id: number; quantity: string; status: string; checks: Check[]; decision: { outcome: string; reason: string; policy_snapshot?: Record<string, unknown> } | null }
type Revision = { id:number; part_id:number; kind:'SHORTAGE'|'SPLIT'; amount:string; approved:boolean|null; evidence_id:number|null; first:number|null; second:number|null; reason:string; resolution:string; author:string; reviewer:string|null; can_review:boolean }
export type Lot = { net_received:string; unit:string; history:Part[]; revisions:Revision[]; lot_id: number; sku: string; product_name: string; receipt_id: number; receipt_code: string; po_code: string; document_quantity: string; received_quantity: string; original_lot_code: string; original_expires_on: string | null; effective_lot_code: string; effective_expires_on: string | null; quarantined: string; available: string; policy: Policy | null; parts: Part[] }
export type Discrepancy = { recount:boolean; id: number; receipt_id: number | null; receipt_code: string | null; po_code: string; lot_id: number | null; part_id: number | null; kind: string; observed_sku: string; quantity: string | null; quantity_unit: string; holding_location: string; description: string; recorded_by: string; resolved_by: string | null; resolution: string }
export type Evidence = { mine:boolean; id: number; receipt_id: number | null; lot_id: number | null; part_id: number | null; discrepancy_id: number | null; purpose: string; name: string; retention_hold: boolean; retention_reason: string; retain_until: string | null; uploaded_at?: string }
export type Verification = { id: number; lot_id: number; proposed_lot_code: string; proposed_expires_on: string | null; accepted: boolean | null; requested_by: string }
export type Exception = { id: number; part_id: number; reason: string; approved: boolean | null; requested_by: string }
export type QCData = { location_code: string; actions: string[]; criteria: string[]; evidence_config: { max_file_bytes: number; retention_days: number; business_timezone: string; document_retention_days: Record<string, number> } | null; policies: Policy[]; orders: { code: string; supplier_code: string }[]; lots: Lot[]; matching_lots: number; discrepancies: Discrepancy[]; evidence: Evidence[]; verifications: Verification[]; exceptions: Exception[] }
export type Drafts = Record<string, string>
export type Confirmation = { title: string; description: string; label: string; danger?: boolean; action: string; payload: Record<string, unknown> }
export type Controller = {
  data: QCData; busy: boolean; drafts: Drafts;
  value: (key: string, fallback?: string) => string;
  set: (key: string, value: string) => void;
  policyProduct: import('../catalog/productDirectory').Product | null;
  selectPolicyProduct: (value: Controller['policyProduct']) => void;
  policyRevision: number;
  allowed: (action: string) => boolean;
  action: (action: string, payload: Record<string, unknown>, message: string) => Promise<boolean>;
  confirm: (confirmation: Confirmation) => void;
  files: import('./pendingEvidence').Queues;
  addFiles: (key: string, chosen: File[]) => Promise<void>;
  removeFile: (key: string, id: string) => void;
  upload: (key: string, payload: Record<string, string>) => Promise<boolean>;
}
