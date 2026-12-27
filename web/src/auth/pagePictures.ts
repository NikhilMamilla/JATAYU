// May the signed-in user see page pictures? An analyst may not: a picture shows the full PAN and account number and
// cannot be masked, so the server refuses it (403). The screen only hides the View button and says why.
import { useAuth } from "./AuthContext";

export const PAGES_REFUSED = "Your role can read the extracted text, not the page pictures.";

/** False only for an analyst. Outside a signed-in screen (no session) the server's answer decides, as before. */
export function usePagePictures(): boolean {
  let role: string | undefined;
  try {
    role = useAuth().session?.user.role;
  } catch {
    role = undefined; // drawn outside <AuthProvider> (a part shown on its own): nothing to hide
  }
  return role !== "analyst";
}
