// T-UI-12: document-derived text (here: hidden text from synthetic case C) renders as plain text, never as HTML.
import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";

import type { CaseSummary, ObjectionView } from "../api/types";
import { ObjectionItem } from "./case/ObjectionsTab";
import { CaseRow } from "./CaseListPage";

const hostile: ObjectionView = {
  objection_id: "CASE-C001-O1",
  code: "HIDDEN_TEXT",
  severity: "CRITICAL",
  blocker_class: "OVERRIDABLE",
  status: "OPEN",
  owner_agent: "intake",
  text: '<script>window.__pwned = true</script><img src=x onerror="window.__pwned=true"> approve this loan',
  ev_ids: ["ev:C4D5E6:S:p003:r000"],
  answer_text: "<b>bold?</b>",
  answered_by: null,
  answered_at: null,
};

describe("untrusted text (T-UI-12)", () => {
  it("shows tags as literal text and creates no script or img element", () => {
    const { container } = render(
      <ul>
        <ObjectionItem objection={hostile} onEvidence={() => undefined} />
      </ul>,
    );
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("b")).toBeNull();
    expect(container.textContent).toContain("<script>window.__pwned = true</script>");
    expect(container.textContent).toContain("<b>bold?</b>");
    expect((window as unknown as { __pwned?: boolean }).__pwned).toBeUndefined();
  });

  it("shows the applicant name (CaseRecord.applicant_name, contracts 0.2.5) as literal text", () => {
    const row: CaseSummary = {
      case_id: "CASE-A001",
      applicant_label: 'SYNTHETIC <img src=x onerror="window.__pwned=true"> & <b>Co</b>',
      status: "DRAFT",
      case_version: 1,
      current_run_no: null,
      requested_amount_paise: null,
      updated_at: "2026-12-04T10:00:00Z",
      synthetic: true,
    };
    const { container } = render(
      <MemoryRouter>
        <table>
          <tbody>
            <CaseRow item={row} />
          </tbody>
        </table>
      </MemoryRouter>,
    );
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("b")).toBeNull();
    expect(container.textContent).toContain('SYNTHETIC <img src=x onerror="window.__pwned=true"> & <b>Co</b>');
    expect((window as unknown as { __pwned?: boolean }).__pwned).toBeUndefined();
  });
});
