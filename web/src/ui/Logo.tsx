// The Saakshya mark. It takes the text colour, so it fits the light and the dark screen; only the dot is orange.
import { LOGO_BOX, LOGO_PARTS } from "./logoParts";

export function Logo({ size = 34, className = "logo" }: { size?: number; className?: string }) {
  return (
    <svg className={className} width={size} height={size} viewBox={LOGO_BOX} aria-hidden="true" focusable="false">
      {LOGO_PARTS.map(([name, path]) => <path key={name} className={`logo-${name}`} fillRule="evenodd" d={path} />)}
    </svg>
  );
}
