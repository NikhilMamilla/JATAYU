import type { CaseDetail, ReviewPacket } from "../../api/types";

/** What every part of the case page gets. onEvidence takes a list of evidence ids. */
export interface CaseTabProps {
  packet: ReviewPacket;
  detail: CaseDetail;
  onEvidence: (evIds: string[]) => void;
}

export type CaseTab = "summary" | "rules" | "memo" | "objections" | "documents" | "tools" | "history" | "tell";
