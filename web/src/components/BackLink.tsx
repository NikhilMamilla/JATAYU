// The way back: the same link, in the same place (top left), on every screen except the case list.
import { Link } from "react-router-dom";

import { Icon } from "../ui";

export function BackLink({ to = "/cases", children = "All cases" }: { to?: string; children?: string }) {
  return (
    <p className="back">
      <Link to={to}>
        <Icon name="arrow-left" /> {children}
      </Link>
    </p>
  );
}
