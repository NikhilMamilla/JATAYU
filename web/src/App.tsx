import { Link, Navigate, NavLink, Route, Routes, useLocation } from "react-router-dom";

import { useAuth } from "./auth/AuthContext";
import { ProtectedRoute } from "./auth/ProtectedRoute";
import { HealthFooter, SeededDocumentsNote, SyntheticBanner } from "./components/common";
import { AuditPage } from "./pages/AuditPage";
import { CaseDetailPage } from "./pages/CaseDetailPage";
import { CaseListPage } from "./pages/CaseListPage";
import { EnginePage } from "./pages/EnginePage";
import { LoginPage } from "./pages/LoginPage";
import { NewCasePage } from "./pages/NewCasePage";
import { StepsPage } from "./pages/StepsPage";
import { UploadPage } from "./pages/UploadPage";
import { ThemeSwitch } from "./ui";

/** Header (UI guide v2 page 13): logo, nav, theme switch, user, sign out. */
function Header() {
  const { session, logout } = useAuth();
  return (
    <header className="header">
      <div className="header-inner">
        <Link to="/cases" className="brand" aria-label="Saakshya, credit officer desk">
          <span className="brand-name">
            Saakshya<span className="brand-dot">.</span>
          </span>
          <span className="brand-mark" lang="sa">
            साक्ष्य
          </span>
        </Link>
        {session && (
          <nav className="nav" aria-label="Main">
            <NavLink to="/cases">Cases</NavLink>
            <NavLink to="/engine">How it works</NavLink>
            {session.user.role !== "analyst" && <NavLink to="/audit">Audit trail</NavLink>}
          </nav>
        )}
        <div className="header-end">
          <ThemeSwitch />
          {session && (
            <>
              <span className="user">
                {session.user.username} ({session.user.role})
              </span>
              <button type="button" className="linklike" onClick={() => void logout()}>
                Sign out
              </button>
            </>
          )}
        </div>
      </div>
    </header>
  );
}

export function App() {
  const { session } = useAuth();
  // Sign in has no top bar (guide v2 page 14); the synthetic strip stays on every screen.
  const onSignIn = useLocation().pathname === "/login";
  return (
    <>
      <SyntheticBanner />
      {!onSignIn && <Header />}
      {/* Every signed-in screen shows a case or its id; the sign-in page shows none. One slim line under the header. */}
      {session && <SeededDocumentsNote />}
      <main className="main">
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route
            path="/cases"
            element={
              <ProtectedRoute>
                <CaseListPage />
              </ProtectedRoute>
            }
          />
          <Route path="/engine" element={<ProtectedRoute><EnginePage /></ProtectedRoute>} />
          <Route path="/cases/new" element={<ProtectedRoute><NewCasePage /></ProtectedRoute>} />
          <Route
            path="/cases/:caseId"
            element={
              <ProtectedRoute>
                <CaseDetailPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/cases/:caseId/steps"
            element={
              <ProtectedRoute>
                <StepsPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/cases/:caseId/upload"
            element={
              <ProtectedRoute>
                <UploadPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/audit"
            element={
              <ProtectedRoute>
                <AuditPage />
              </ProtectedRoute>
            }
          />
          <Route path="*" element={<Navigate to="/cases" replace />} />
        </Routes>
      </main>
      <HealthFooter />
    </>
  );
}
