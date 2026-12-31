import { Navigate, Route, Routes, useLocation } from "react-router-dom";

import { AdminOnly } from "./auth/AdminOnly";
import { useAuth } from "./auth/AuthContext";
import { ProtectedRoute } from "./auth/ProtectedRoute";
import { Helper } from "./components/Helper";
import { SeededDocumentsNote } from "./components/common";
import { Header } from "./components/Header";
import { AuditPage } from "./pages/AuditPage";
import { CaseDetailPage } from "./pages/CaseDetailPage";
import { CaseListPage } from "./pages/CaseListPage";
import { ComparePage } from "./pages/ComparePage";
import { DeskPage } from "./pages/DeskPage";
import { EnginePage } from "./pages/EnginePage";
import { FoolUsPage } from "./pages/FoolUsPage";
import { LogPage } from "./pages/LogPage";
import { LoginPage } from "./pages/LoginPage";
import { MemoPage } from "./pages/memo/PrintMemo";
import { CertificatePage } from "./pages/memo/Certificate";
import { ReportPage } from "./pages/memo/CaseReport";
import { NewCasePage } from "./pages/NewCasePage";
import { ResultsPage } from "./pages/ResultsPage";
import { SanctionsPage } from "./pages/SanctionsPage";
import { SettingsPage } from "./pages/SettingsPage";
import { StepsPage } from "./pages/StepsPage";
import { UploadPage } from "./pages/UploadPage";

export function App() {
  const { session, client } = useAuth();
  // Sign in has no top bar (guide v2 page 14).
  const onSignIn = useLocation().pathname === "/login";
  return (
    <>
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
          <Route path="/results" element={<ProtectedRoute><ResultsPage /></ProtectedRoute>} />
          <Route path="/cases/:caseId/log" element={<AdminOnly><LogPage /></AdminOnly>} />
          <Route path="/cases/:caseId/memo" element={<ProtectedRoute><MemoPage /></ProtectedRoute>} />
          <Route path="/cases/:caseId/report" element={<ProtectedRoute><ReportPage /></ProtectedRoute>} />
          <Route path="/cases/:caseId/certificate" element={<ProtectedRoute><CertificatePage /></ProtectedRoute>} />
          <Route path="/compare/:left/:right" element={<ProtectedRoute><ComparePage /></ProtectedRoute>} />
          <Route path="/desk" element={<ProtectedRoute><DeskPage /></ProtectedRoute>} />
          <Route path="/try" element={<ProtectedRoute><FoolUsPage /></ProtectedRoute>} />
          <Route path="/sanctions" element={<ProtectedRoute><SanctionsPage /></ProtectedRoute>} />
          <Route path="/settings" element={<ProtectedRoute><SettingsPage /></ProtectedRoute>} />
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
      {session && !onSignIn && <Helper client={client} admin={session.user.role === "admin"} />}
    </>
  );
}
