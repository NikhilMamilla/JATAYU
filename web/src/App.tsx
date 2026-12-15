import { Navigate, Route, Routes } from "react-router-dom";

import { useAuth } from "./auth/AuthContext";
import { ProtectedRoute } from "./auth/ProtectedRoute";
import { HealthFooter, SyntheticBanner } from "./components/common";
import { CaseDetailPage } from "./pages/CaseDetailPage";
import { CaseListPage } from "./pages/CaseListPage";
import { LoginPage } from "./pages/LoginPage";
import { UploadPage } from "./pages/UploadPage";

function Header() {
  const { session, logout } = useAuth();
  return (
    <header className="header">
      <span className="brand">Saakshya · credit officer desk</span>
      {session && (
        <span>
          {session.user.username} ({session.user.role}){" "}
          <button type="button" onClick={() => void logout()}>
            Sign out
          </button>
        </span>
      )}
    </header>
  );
}

export function App() {
  return (
    <>
      <SyntheticBanner />
      <Header />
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
          <Route
            path="/cases/:caseId"
            element={
              <ProtectedRoute>
                <CaseDetailPage />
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
          <Route path="*" element={<Navigate to="/cases" replace />} />
        </Routes>
      </main>
      <HealthFooter />
    </>
  );
}
