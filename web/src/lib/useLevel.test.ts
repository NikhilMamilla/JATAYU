import { expect, it } from "vitest";

import { isClose } from "./useLevel";

it("evens out only two sides that almost end on one line", () => {
  expect(isClose([700, 620])).toBe(true);
  expect(isClose([1700, 480])).toBe(false);
  expect(isClose([600, 600])).toBe(false);
  expect(isClose([600])).toBe(false);
});
