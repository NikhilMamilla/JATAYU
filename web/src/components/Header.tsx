// The bar at the top of every signed-in screen: a floating pill as wide as what is in it. The orange spot slides to the
// chosen link. Which links a role sees is unchanged. The round letter opens the account menu.
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";

import type { UserView } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Icon, Logo, ThemeSwitch } from "../ui";

export const ROLES: Record<UserView["role"], string> = { admin: "Admin", officer: "Officer", analyst: "Analyst" };

function MainNav({ role }: { role: UserView["role"] }) {
  const { pathname } = useLocation();
  const nav = useRef<HTMLElement>(null);
  const [spot, setSpot] = useState<{ left: number; width: number } | null>(null);
  useLayoutEffect(() => {
    let active = true;
    const place = () => {
      const bar = nav.current;
      if (!active || !bar) return;
      const on = bar.querySelector<HTMLElement>('[aria-current="page"]');
      setSpot(on ? { left: on.offsetLeft, width: on.offsetWidth } : null);
      // On a narrow screen the links scroll sideways: the chosen one is brought into view, the page does not move.
      if (on && bar.scrollWidth > bar.clientWidth) bar.scrollLeft = on.offsetLeft - (bar.clientWidth - on.offsetWidth) / 2;
    };
    place();
    void document.fonts?.ready.then(place);
    window.addEventListener("resize", place);
    return () => { active = false; window.removeEventListener("resize", place); };
  }, [pathname, role]);
  const comparing = pathname.startsWith("/compare/"); // two cases side by side belong to Cases
  return (
    <nav className="nav" aria-label="Main" ref={nav}>
      {spot && <span className="nav-spot" aria-hidden="true" style={{ left: spot.left, width: spot.width }} />}
      <NavLink to="/desk">Desk</NavLink>
      {comparing ? <Link to="/cases" className="active" aria-current="page">Cases</Link> : <NavLink to="/cases">Cases</NavLink>}
      <NavLink to="/sanctions">Sanctions</NavLink>
      {role !== "analyst" && <NavLink to="/try">Try to fool us</NavLink>}
      <NavLink to="/engine">How it works</NavLink>
      {role !== "analyst" && <NavLink to="/audit">Audit trail</NavLink>}
    </nav>
  );
}

function Account({ user, onSignOut }: { user: UserView; onSignOut: () => void }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    const outside = (e: PointerEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    const escape = (e: KeyboardEvent) => { if (e.key === "Escape") { setOpen(false); button.current?.focus(); } };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", escape);
    return () => { document.removeEventListener("pointerdown", outside); document.removeEventListener("keydown", escape); };
  }, [open]);
  return (
    <div className="account" ref={box}>
      <button type="button" className="round round-me" ref={button} aria-label="Your account" aria-expanded={open} onClick={() => setOpen(!open)}>
        {user.username.charAt(0).toUpperCase()}
      </button>
      {open && (
        <div className="account-menu">
          <p><strong>{user.username}</strong><span>{ROLES[user.role]}</span></p>
          <Link to="/settings" onClick={() => setOpen(false)}><Icon name="sliders" /> Settings</Link>
          <button type="button" onClick={onSignOut}><Icon name="log-out" /> Sign out</button>
        </div>
      )}
    </div>
  );
}

export function Header() {
  const { session, logout } = useAuth();
  return (
    <header className="header">
      <Link to="/cases" className="brand" aria-label="Saakshya, credit officer desk">
        <Logo />
        <span className="brand-name">Saakshya<span className="brand-dot">.</span></span>
      </Link>
      {session && <MainNav role={session.user.role} />}
      <ThemeSwitch />
      {session && <Account user={session.user} onSignOut={() => void logout()} />}
    </header>
  );
}
