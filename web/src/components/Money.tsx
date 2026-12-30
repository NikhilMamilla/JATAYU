// An exact amount in big digits: the paise are small, and ".00" is left off.
import { rupeesText } from "../pages/case/MoneyCircle";

export function Money({ paise }: { paise: number | string | null | undefined }) {
  if (paise === null || paise === undefined) return <>—</>;
  const [rupees, rest] = rupeesText(paise).split(".");
  return <>{rupees}{rest && <small>.{rest}</small>}</>;
}
