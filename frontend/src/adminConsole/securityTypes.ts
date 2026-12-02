// IP of Webby-Soft SRL.
// Security types in the admin console (U33-DEC-21, 2026-12-02): the investor design's seven types,
// with the same names as the investor portal. New loans and new securities use only these seven; a
// record with an older type keeps it, is shown with its own name and can be saved without a change.
import { CollateralTypeEnum } from "../api/generated/banxumApi";

export const DESIGN_SECURITY_TYPES: CollateralTypeEnum[] = [
  CollateralTypeEnum.real_estate,
  CollateralTypeEnum.equipment,
  CollateralTypeEnum.vehicle,
  CollateralTypeEnum.receivables,
  CollateralTypeEnum.share_pledge,
  CollateralTypeEnum.personal_guarantee,
  CollateralTypeEnum.corporate_guarantee
];

const NAMES: Record<string, string> = {
  real_estate: "Property mortgage",
  equipment: "Equipment pledge",
  vehicle: "Vehicle mortgage",
  receivables: "Rights to payments",
  share_pledge: "Company share pledge",
  personal_guarantee: "Personal guarantee",
  corporate_guarantee: "Company guarantee",
  // Older types, kept on existing records only.
  inventory: "Inventory pledge (older type)",
  securities_pledge: "Securities pledge (older type)",
  cash_collateral: "Cash collateral (older type)",
  invoices: "Invoices (older type)",
  asset_backed: "Asset-backed (older type)",
  mixed_collateral: "Mixed collateral (older type)",
  other: "Other security (older type)",
  unsecured_exception: "No collateral (older type)"
};

/** The admin name of a security type. */
export function securityTypeLabel(value: string) {
  return NAMES[value] ?? value.replace(/_/g, " ");
}

/** The types to offer for a value: the seven, and the record's own older type first when it has one. */
export function securityTypeOptions(current?: string | null): CollateralTypeEnum[] {
  if (current && !DESIGN_SECURITY_TYPES.includes(current as CollateralTypeEnum)) {
    return [current as CollateralTypeEnum, ...DESIGN_SECURITY_TYPES];
  }
  return DESIGN_SECURITY_TYPES;
}
