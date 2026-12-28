import { expect, test } from "vitest";

import { identityIds, panNote, udyamNote } from "./identity";

// Made-up numbers in the shape of the demo's (the SYN prefix marks them as ours).
const item = (ev_id: string, doc_type: string, field_name: string, text_excerpt: string) => ({ ev_id, doc_type, field_name, text_excerpt }) as never;
const PAN = (text: string, paper = "KYC") => item("ev:AAAAAA:F:p001:r002", paper, "pan", text);
const NAME = (text: string) => item("ev:AAAAAA:F:p001:r001", "KYC", "name", text);
const UDYAM = (text: string) => item("ev:BBBBBB:F:p001:r001", "UDYAM", "registration_number", text);

test("the 4th letter of a company's PAN fits a name that ends in Limited", () => {
  const note = panNote([PAN("SYNCS6770Q"), NAME("MERUVA TEXTILES PRIVATE LIMITED")]);
  expect(note.word).toBe("Passed");
  expect(note.why).toBe("The 4th letter of the PAN is C, the letter of a company. It fits a name that ends in Limited.");
  expect(note.ev).toEqual(["ev:AAAAAA:F:p001:r002", "ev:AAAAAA:F:p001:r001"]);
});

test("a person's PAN for a Limited company is something to look at", () => {
  const note = panNote([PAN("SYNPS6770Q"), NAME("Talari Traders Pvt. Ltd.")]);
  expect(note.word).toBe("Look at this");
  expect(note.why).toBe("The 4th letter of the PAN is P, the letter of a person. A name that ends in Limited is a company, whose PAN has the letter C.");
});

test("an LLP is a firm, not a company, though its name holds the word Limited", () => {
  expect(panNote([PAN("SYNFS6770Q"), NAME("Vemora Prints LLP")]).word).toBe("Passed");
  expect(panNote([PAN("SYNCS6770Q"), NAME("Vemora Prints Limited Liability Partnership")]).word).toBe("Look at this");
});

test("a name that says nothing of the kind of business: could not tell, and the letter is still named", () => {
  const note = panNote([PAN("SYNCS6770Q"), NAME("MERUVA TEXTILES")]);
  expect(note.word).toBe("Could not tell");
  expect(note.why).toContain("The 4th letter of the PAN is C, the letter of a company.");
  expect(panNote([PAN("SYNCS6770Q")]).word).toBe("Could not tell"); // no name read at all
});

test("a PAN of the wrong shape, an unused 4th letter or a look-alike letter is something to look at", () => {
  expect(panNote([PAN("SYNC6770Q")]).word).toBe("Look at this");
  expect(panNote([PAN("SYNXS6770Q")]).why).toBe("The 4th letter of the PAN is X, which no kind of holder has.");
  expect(panNote([PAN("SYNСS6770Q")]).word).toBe("Look at this"); // a Cyrillic С in 4th place: never repaired
  expect(panNote([PAN(" syncs6770q ")]).word).toBe("Could not tell"); // spaces and lower case are only tidied
});

test("a PAN masked for an analyst is not checked, and never called a wrong shape", () => {
  const note = panNote([PAN("XXXXXX770Q"), NAME("MERUVA TEXTILES PRIVATE LIMITED")]);
  expect(note).toMatchObject({ word: "Not checked", ev: ["ev:AAAAAA:F:p001:r002"] });
  expect(note.why).toBe("Your role sees only the last 4 characters of the PAN, so its shape is not looked at here.");
  expect(panNote([PAN("XXXXX6770Q")]).why).toBe("The 4th letter of the PAN is X, which no kind of holder has."); // not the masked form
});

test("no PAN read: not checked; the KYC record's PAN is the one read first", () => {
  expect(panNote([]).word).toBe("Not checked");
  expect(panNote([item("ev:CCCCCC:F:p001:r001", "GST_RETURN_3B", "pan", "GSTR-3B return field pan")]).word).toBe("Not checked");
  const note = panNote([PAN("SYNPS1111Q", "BUREAU_REPORT"), item("ev:DDDDDD:F:p001:r002", "KYC", "pan", "SYNCS6770Q")]);
  expect(note.why).toContain("The 4th letter of the PAN is C,");
});

test("the Udyam number: the right shape, the wrong shape, or none read", () => {
  expect(udyamNote([UDYAM("UDYAM-TS-00-6746770")])).toMatchObject({ word: "Passed", ev: ["ev:BBBBBB:F:p001:r001"] });
  expect(udyamNote([UDYAM("UDYAM-TS-0-6746770")]).word).toBe("Look at this");
  expect(udyamNote([UDYAM("UDYAM-T5-00-6746770")]).word).toBe("Look at this");
  expect(udyamNote([UDYAM("UDYAM-TS-00-674677")]).word).toBe("Look at this"); // six digits, not seven
  expect(udyamNote([UDYAM("UDYAM-TS-00-67467701")]).word).toBe("Look at this");
  expect(udyamNote([]).word).toBe("Not checked");
});

test("no note claims more than the shape", () => {
  const notes = [panNote([PAN("SYNCS6770Q"), NAME("A LIMITED")]), udyamNote([UDYAM("UDYAM-TS-00-6746770")])];
  for (const n of notes) expect(n.why).not.toMatch(/verified|government|genuine|valid/i);
});

test("only the identity metrics' evidence is read, once each, in one batch", () => {
  const metrics = [
    { code: "KYC_MATCH", ev_ids: ["a", "b"] },
    { code: "UDYAM_VALID", ev_ids: ["b", "c"] },
    { code: "DSCR", ev_ids: ["d"] },
  ];
  expect(identityIds(metrics)).toEqual(["a", "b", "c"]);
  expect(identityIds([{ code: "KYC_MATCH", ev_ids: Array.from({ length: 80 }, (_, i) => `e${i}`) }])).toHaveLength(50);
});
