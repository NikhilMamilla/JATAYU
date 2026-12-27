// T-UI-02: every error code has a friendly message (the Record type enforces it at compile time;
// this test also guards against an empty message and checks unknown codes stay safe).
import { describe, expect, it } from "vitest";

import { ERROR_MESSAGES, friendlyMessage, isKnownCode } from "./errors";

describe("error message table (T-UI-02)", () => {
  it("has a non-empty message for every code", () => {
    const codes = Object.keys(ERROR_MESSAGES);
    // 64 API catalogue codes (contracts 1.7.0: 26, with E-DEC-008, + E-UPL-001..010 + E-ING-001..012 + E-LLM-001..008
    // + E-POL-001..008) + 3 client codes (E-NET-003, request timeout, added Week 2 with the decision screen)
    expect(codes.length).toBe(67);
    for (const code of codes) {
      expect(code).toMatch(/^E-[A-Z]{3,4}-\d{3}$/);
      expect(friendlyMessage(code).length).toBeGreaterThan(10);
    }
  });

  it("gives a safe generic message for an unknown code", () => {
    expect(isKnownCode("E-NEW-999")).toBe(false);
    expect(friendlyMessage("E-NEW-999")).toBe("Something unexpected happened.");
    expect(friendlyMessage("__proto__")).toBe("Something unexpected happened.");
  });
});
