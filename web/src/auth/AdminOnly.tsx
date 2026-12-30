import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import { useAuth } from "./AuthContext";
import { ProtectedRoute } from "./ProtectedRoute";

/** A page for the admin. Anybody else who types the address reads why, and nothing is asked from the server. */
export function AdminOnly({ children }: { children: ReactNode }) {
  const { session } = useAuth();
  return (
    <ProtectedRoute>
      {session?.user.role === "admin" ? children : (
        <section aria-labelledby="admin-only">
          <h1 id="admin-only">This page is for the admin</h1>
          <p>It shows technical details. You don't need it to decide a case. <Link to="/cases">Your cases are here</Link>.</p>
        </section>
      )}
    </ProtectedRoute>
  );
}
