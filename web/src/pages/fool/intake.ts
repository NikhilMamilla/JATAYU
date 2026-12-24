// What Intake makes of files nobody has labelled: each PDF is read by the server, and the slot comes from its answer.
import type { ApiClient } from "../../api/client";
import type { DocType, IdentifiedView } from "../../api/types";
import { type ApiError, toApiError } from "../../errors";
import type { BankSlot } from "../../upload/bankSlot";

export type Role = "APPLICANT" | "PROMOTER" | "RELATED_ENTITY" | "OTHER";
export interface Paper {
  id: number;
  fileName: string;
  blob: Blob;
  state: "waiting" | "reading" | "read" | "sending" | "sent" | "left out";
  found?: IdentifiedView;
  error?: ApiError;
  /** Bank statements only: whose account it is, and the bank code the server needs. */
  role?: Role;
  ifsc?: string;
}

/** Sent when a statement prints no IFSC and nobody gave one. The server needs a code to tell accounts apart; this one
 * belongs to no real bank. */
export const DEMO_IFSC = "SYNT0000001";
const plain = (name: string) => name.toUpperCase().replace(/[^A-Z0-9]+/g, " ").trim();

/** The name most papers print, bank statements last: it is very likely the business. */
export function likelyBusiness(papers: readonly Paper[]): string | null {
  const count = new Map<string, number>();
  for (const p of papers) if (p.found?.name && p.found.doc_type !== "BANK_STATEMENT") count.set(plain(p.found.name), (count.get(plain(p.found.name)) ?? 0) + 1);
  const best = [...count].sort((a, b) => b[1] - a[1])[0]?.[0];
  if (!best) return null;
  return best.toLowerCase().replace(/\b[a-z]/g, (c) => c.toUpperCase());
}

/** Whose account each bank statement is: the one in the business's name is the applicant's. When none is, the first one
 * is still handed in as the applicant's, because that is what the business claims; the agents then compare the names. */
export function withRoles(papers: readonly Paper[], business: string): Paper[] {
  const own = plain(business);
  const banks = papers.filter((p) => p.found?.doc_type === "BANK_STATEMENT" && !p.role);
  const named = banks.find((p) => p.found?.name && plain(p.found.name) === own) ?? banks[0];
  const taken = papers.some((p) => p.role === "APPLICANT");
  return papers.map((p) => (banks.includes(p) ? { ...p, role: p === named && !taken ? "APPLICANT" : "RELATED_ENTITY" } : p));
}

export function usable(p: Paper): boolean {
  return p.found !== undefined && p.found.sure && p.found.doc_type !== "UNKNOWN";
}

/** What is said about a bank statement. The holder of the applicant's account is the business, as it claims. */
export function slotOf(p: Paper, business: string): { slot: DocType; bankSlot?: BankSlot } {
  const slot = (p.found?.doc_type ?? "UNKNOWN") as DocType;
  if (slot !== "BANK_STATEMENT") return { slot };
  const role = p.role ?? "APPLICANT";
  const holder = role === "APPLICANT" ? business : (p.found?.name ?? "Not printed");
  return { slot, bankSlot: { role, account_type: "CURRENT", holder, bank_ifsc: (p.ifsc || p.found?.ifsc || DEMO_IFSC).toUpperCase() } };
}

/** Read every waiting file, three at a time, and tell the screen after each step. */
export async function readAll(client: Pick<ApiClient, "identifyFile">, papers: readonly Paper[], onChange: (id: number, change: Partial<Paper>) => void): Promise<void> {
  const waiting = papers.filter((p) => p.state === "waiting");
  const one = async () => {
    for (let p = waiting.shift(); p; p = waiting.shift()) {
      onChange(p.id, { state: "reading" });
      try {
        onChange(p.id, { state: "read", found: await client.identifyFile(await p.blob.arrayBuffer()) });
      } catch (e: unknown) {
        onChange(p.id, { state: "left out", error: toApiError(e) });
      }
    }
  };
  await Promise.all([one(), one(), one()]);
}
