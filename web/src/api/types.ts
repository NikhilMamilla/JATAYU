// Friendly names for the generated API types. Regenerate schema.d.ts with `npm run gen:api`
// after any API change (the API's OpenAPI snapshot is the source).
import type { components } from "./schema";

type Schemas = components["schemas"];

export type ErrorCode = Schemas["ErrorBody"]["code"];
export type ErrorEnvelope = Schemas["ErrorEnvelope"];
export type HealthResponse = Schemas["HealthResponse"];
export type TokenResponse = Schemas["TokenResponse"];
export type UserView = Schemas["UserView"];
export type CaseSummary = Schemas["CaseSummary"];
export type CaseListResponse = Schemas["CaseListResponse"];
export type CaseDetail = Schemas["CaseDetail"];
export type CaseStatus = Schemas["CaseSummary"]["status"];
export type ReviewPacket = Schemas["ReviewPacket"];
export type ObjectionView = Schemas["ObjectionView"];
export type CamSentenceView = Schemas["CamSentenceView"];
export type FindingView = Schemas["FindingView"];
export type DecisionRequestBody = Schemas["DecisionRequestBody"];
export type DecisionView = Schemas["DecisionView"];
export type RunStarted = Schemas["RunStarted"];
export type PolicyResultView = Schemas["PolicyResultView"];
export type EvidenceView = Schemas["EvidenceView"];
export type AuditAction = Schemas["AuditAction"];
export type AuditEventView = Schemas["AuditEventView"];
export type AuditListResponse = Schemas["AuditListResponse"];
export type AuditVerifyResponse = Schemas["AuditVerifyResponse"];
export type DocType = Schemas["DocType"];
export type DocumentView = Schemas["Document"];
export type UploadSession = Schemas["UploadSession"];
export type UploadChunkAck = Schemas["UploadChunkAck"];
export type FinalisedView = Schemas["FinalisedView"];
export type EngineView = Schemas["EngineView"];
export type EngineCard = Schemas["EngineCardView"];
export type EngineBand = Schemas["EngineBandView"];
export type WorkflowView = Schemas["WorkflowView"];
export type WorkflowStep = Schemas["WorkflowStepView"];
export type WorkflowMonth = Schemas["WorkflowMonthView"];
export type WorkflowRisk = Schemas["WorkflowRiskView"];
