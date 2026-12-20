export type UnitType = "G" | "KG" | "L" | "PCS";

export interface UnitOption {
    value: UnitType;
    label: "g" | "kg" | "l" | "pcs";
    defaultLoose: boolean;
}

export interface PackChip {
    label: "100g" | "250g" | "500g" | "1kg" | "1L" | "1 Pcs";
    unitType: UnitType;
    weightGrams: number | null;
    isLoose: boolean;
}

export const UNIT_OPTIONS: readonly UnitOption[] = [
    { value: "G", label: "g", defaultLoose: false },
    { value: "KG", label: "kg", defaultLoose: true },
    { value: "L", label: "l", defaultLoose: false },
    { value: "PCS", label: "pcs", defaultLoose: false },
] as const;

export const PACK_CHIPS: readonly PackChip[] = [
    { label: "100g", unitType: "G", weightGrams: 100, isLoose: false },
    { label: "250g", unitType: "G", weightGrams: 250, isLoose: false },
    { label: "500g", unitType: "G", weightGrams: 500, isLoose: false },
    { label: "1kg", unitType: "KG", weightGrams: 1000, isLoose: true },
    { label: "1L", unitType: "L", weightGrams: null, isLoose: false },
    { label: "1 Pcs", unitType: "PCS", weightGrams: null, isLoose: false },
] as const;