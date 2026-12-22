// What the officer states about a bank statement at upload (R-HK-13, docs/architecture/web/slot_fields_plan.md).
//
// The server decides: `BankSlot.parse` in src/saakshya/ingestion/slots.py, and the router answers E-API-002 on
// `body.bank_slot` for any bad value. These rules only help the officer before sending. The `bank_slot` object is not in
// the generated OpenAPI schema (the router reads the body by hand), so the option values are written here by hand and
// must follow the server's lists.

export const BANK_ROLES = ["APPLICANT", "PROMOTER", "RELATED_ENTITY", "OTHER"] as const;
export const BANK_ACCOUNT_TYPES = ["CURRENT", "SAVINGS", "CC", "OD", "OTHER"] as const;

export const ROLE_LABELS: Readonly<Record<(typeof BANK_ROLES)[number], string>> = {
  APPLICANT: "Applicant",
  PROMOTER: "Promoter",
  RELATED_ENTITY: "Related entity",
  OTHER: "Other",
};
export const ACCOUNT_TYPE_LABELS: Readonly<Record<(typeof BANK_ACCOUNT_TYPES)[number], string>> = {
  CURRENT: "Current",
  SAVINGS: "Savings",
  CC: "Cash credit (CC)",
  OD: "Overdraft (OD)",
  OTHER: "Other",
};

/** The object sent as `bank_slot`. */
export interface BankSlot {
  role: (typeof BANK_ROLES)[number];
  account_type: (typeof BANK_ACCOUNT_TYPES)[number];
  holder: string;
  bank_ifsc: string;
}

/** What the form holds: "" is "not chosen yet". */
export interface BankSlotValues {
  role: string;
  account_type: string;
  holder: string;
  bank_ifsc: string;
}

export const EMPTY_BANK_SLOT: BankSlotValues = { role: "", account_type: "", holder: "", bank_ifsc: "" };

const HOLDER = /^[\x20-\x7e]{1,100}$/; // 1 to 100 printable ASCII; a tab, a newline, a zero-width or look-alike letter is outside it
const IFSC = /^[A-Z]{4}0[A-Z0-9]{6}$/; // four letters, a zero, six letters or digits

export interface SlotProblems {
  role: string | null;
  account_type: string | null;
  holder: string | null;
  bank_ifsc: string | null;
}

/** One message per field that is empty or wrong, null for a field that is fine. */
export function slotProblems(values: BankSlotValues): SlotProblems {
  return {
    role: (BANK_ROLES as readonly string[]).includes(values.role) ? null : "Choose whose account this is.",
    account_type: (BANK_ACCOUNT_TYPES as readonly string[]).includes(values.account_type)
      ? null
      : "Choose the account type.",
    holder:
      HOLDER.test(values.holder) && values.holder.trim() !== ""
        ? null
        : "Enter the account holder: 1 to 100 letters, digits, spaces or common symbols (no tabs or accents).",
    bank_ifsc: IFSC.test(values.bank_ifsc.toUpperCase())
      ? null
      : "Enter the bank IFSC: four letters, a zero, then six letters or digits (for example HDFC0001234).",
  };
}

export function slotIsComplete(values: BankSlotValues): boolean {
  return Object.values(slotProblems(values)).every((problem) => problem === null);
}

/** The request object for complete values; the IFSC goes in upper case. */
export function toBankSlot(values: BankSlotValues): BankSlot {
  return {
    role: values.role as BankSlot["role"],
    account_type: values.account_type as BankSlot["account_type"],
    holder: values.holder,
    bank_ifsc: values.bank_ifsc.toUpperCase(),
  };
}
