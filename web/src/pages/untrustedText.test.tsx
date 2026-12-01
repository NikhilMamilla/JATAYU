// T-UI-12: document-derived text (here: hidden text from synthetic case C) renders as plain text, never as HTML.
import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { ObjectionView } from "../api/types";
import { ObjectionItem } from "./CaseDetailPage";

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
});
