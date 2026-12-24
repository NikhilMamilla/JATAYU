// Names in documents are often in capitals. On screen they read as names: "KAVYA AGENCIES" becomes "Kavya Agencies". Only
// the case of the letters changes, and only when every letter is a capital, so nothing the document says is altered.
const KEEP = new Set(["LLP", "OPC", "MSME", "HUF"]);

export function titleName(name: string): string {
  if (name !== name.toUpperCase() || !/^[A-Z][A-Z &.'()-]*$/.test(name)) return name; // ids and mixed case stay as they are
  return name.replace(/[A-Z]+/g, (word) => (KEEP.has(word) ? word : word.charAt(0) + word.slice(1).toLowerCase()));
}
