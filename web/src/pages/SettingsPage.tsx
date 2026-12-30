// Settings: a list of parts on the left, the chosen part on the right. The admin sees every part; the others see their
// account, how the screen looks, and the lending rules. Only what works is here: no part is a promise.
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import type { EngineView, GuideSwitchView } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { ErrorNotice } from "../components/common";
import { ROLES } from "../components/Header";
import { type ApiError, toApiError } from "../errors";
import { Icon, type IconName, Loader, saveTheme, type Theme, useTheme } from "../ui";
import { AgentsPane, RulesPane, ScorePane } from "./settings/Lending";
import { Badge, Card, Head, Row } from "./settings/parts";

const PARTS: [group: string, items: { id: string; label: string; icon: IconName; all?: true }[]][] = [
  ["You", [
    { id: "me", label: "My account", icon: "user", all: true },
    { id: "look", label: "Appearance", icon: "sun", all: true },
  ]],
  ["Lending", [
    { id: "rules", label: "Lending rules", icon: "file-text", all: true },
    { id: "score", label: "Risk score", icon: "bars" },
    { id: "agents", label: "Agents", icon: "robot" },
  ]],
  ["Connections", [
    { id: "ai", label: "Sarathi and AI", icon: "bubble" },
    { id: "mail", label: "Email to customers", icon: "mail" },
    { id: "docs", label: "Documents", icon: "page" },
  ]],
  ["System", [
    { id: "health", label: "System health", icon: "pulse" },
    { id: "history", label: "Change history", icon: "clock" },
  ]],
];

function AccountPane() {
  const { session, logout } = useAuth();
  if (!session) return null;
  return (
    <>
      <Head title="My account">Who you are in this app.</Head>
      <Card title="Profile">
        <Row title="Username" text="Shown on decisions and in the audit trail. Cannot be changed."><span className="mono">{session.user.username}</span></Row>
        <Row title="Role" text="It decides what you may do here."><Badge>{ROLES[session.user.role]}</Badge></Row>
        <Row title="Sign out" text="You will need your password to come back."><button type="button" onClick={() => void logout()}>Sign out</button></Row>
      </Card>
    </>
  );
}

const THEMES: [Theme, string][] = [["light", "Light"], ["dark", "Dark"]];

function LookPane() {
  const theme = useTheme();
  return (
    <>
      <Head title="Appearance">How the app looks on this computer.</Head>
      <Card title="Screen">
        <div className="set-themes">
          {THEMES.map(([id, label]) => (
            <button key={id} type="button" aria-pressed={theme === id} onClick={() => saveTheme(id)}><i data-theme={id} aria-hidden="true" /><b>{label}</b></button>
          ))}
        </div>
      </Card>
    </>
  );
}

function AiPane() {
  const { client } = useAuth();
  const [saved, setSaved] = useState<GuideSwitchView | null>(null);
  const [on, setOn] = useState(false);
  const [note, setNote] = useState("No changes yet.");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  useEffect(() => {
    let active = true;
    client.getGuide().then((s) => { if (active) { setSaved(s); setOn(s.on); } }, (e: unknown) => { if (active) setError(toApiError(e)); });
    return () => { active = false; };
  }, [client]);
  const save = async () => {
    setBusy(true);
    try {
      const done = await client.setGuide(on);
      setSaved(done);
      setOn(done.on);
      setNote("Saved.");
    } catch {
      setNote("That did not work. Try again.");
    }
    setBusy(false);
  };
  const changed = saved !== null && saved.on !== on;
  return (
    <>
      <Head title="Sarathi and AI">What may answer questions, and where your words go.</Head>
      {error ? <ErrorNotice error={error} /> : saved === null ? <Loader kind="page">Reading the settings…</Loader> : (
        <Card title="Sarathi, the guide">
          <Row title="Wider answers for everybody" text={`General questions may go to an online AI service. Case data stays on this computer.${saved.set_up ? "" : " No online service is set up now, so nothing is sent."}`}>
            <button type="button" className="set-switch" role="switch" aria-checked={on} aria-label="Wider answers for everybody" disabled={busy} onClick={() => { setOn(!on); setNote("No changes yet."); }}><i aria-hidden="true" /><span aria-hidden="true">{on ? "On" : "Off"}</span></button>
          </Row>
          <footer>
            <p role="status">{changed && !note.startsWith("That") ? "You have a change that is not saved." : note}</p>
            <button type="button" className="set-dark" disabled={busy || !changed} onClick={() => void save()}>Save changes</button>
          </footer>
        </Card>
      )}
      <Card title="Decisions">
        <Row title="AI never decides" text="The rules are code. AI only words and explains."><Badge tone="lock">Locked</Badge></Row>
      </Card>
    </>
  );
}

function MailPane() {
  const { client } = useAuth();
  const [ready, setReady] = useState<boolean | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  useEffect(() => {
    let active = true;
    client.getMailStatus().then((s) => active && setReady(s.set_up), (e: unknown) => active && setError(toApiError(e)));
    return () => { active = false; };
  }, [client]);
  return (
    <>
      <Head title="Email to customers">Used by the Tell customer tab.</Head>
      {error ? <ErrorNotice error={error} /> : ready === null ? <Loader kind="page">Reading the settings…</Loader> : (
        <Card title="Connection">
          <Row title="State" text={ready ? "The password is kept in a file on the server. It is never shown here." : "No mail can be sent now. The connection is set up in a file on the server, not here."}><Badge tone={ready ? "pass" : undefined}>{ready ? "Set up" : "Off"}</Badge></Row>
          <Row title="Who sends" text="A mail goes out only after a person reads the draft and presses Send."><Badge tone="lock">Locked</Badge></Row>
        </Card>
      )}
    </>
  );
}

const PROBES = [["Web server", "health", "Answering"], ["Database", "ready", "Working"]] as const;

function HealthPane() {
  const { client } = useAuth();
  const [seen, setSeen] = useState<{ good: boolean[]; at: string } | null>(null);
  const [turn, setTurn] = useState(0);
  useEffect(() => {
    let active = true;
    void Promise.all(PROBES.map(([, probe]) => client[probe]().then(() => true, () => false))).then((good) => {
      if (active) setSeen({ good, at: new Date().toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit", second: "2-digit", hour12: true }) });
    });
    return () => { active = false; };
  }, [client, turn]);
  return (
    <>
      <Head title="System health" side={<button type="button" disabled={seen === null} onClick={() => { setSeen(null); setTurn(turn + 1); }}>Check again</button>}>
        <span role="status">{seen ? `Checked at ${seen.at}.` : "Checking…"}</span>
      </Head>
      <div className="set-tiles">
        {PROBES.map(([name, , fine], i) => (
          <div key={name}>
            <Badge tone={seen === null ? undefined : seen.good[i] ? "pass" : "stop"}>{seen === null ? "…" : seen.good[i] ? "Good" : "Problem"}</Badge>
            <b>{name}</b>
            <p>{seen === null ? "Checking" : seen.good[i] ? fine : "Not answering"}</p>
          </div>
        ))}
      </div>
    </>
  );
}

const DocsPane = () => (
  <>
    <Head title="Documents">What happens to every uploaded file.</Head>
    <Card title="Always on">
      <Row title="Hidden text scan" text="Looks for text a person cannot see."><Badge tone="lock">Locked</Badge></Row>
    </Card>
  </>
);

const HistoryPane = () => (
  <>
    <Head title="Change history">Who did what, newest first.</Head>
    <Card title="The audit trail">
      <Row title="Sign-ins, cases, runs and decisions" text="Every line has a seal. A line that was changed later does not fit its seal."><Link className="set-dark" to="/audit">Open the audit trail</Link></Row>
    </Card>
  </>
);

export function SettingsPage() {
  const { client, session } = useAuth();
  const admin = session?.user.role === "admin";
  const shown = PARTS.map(([group, items]) => [group, items.filter((i) => admin || i.all)] as const).filter(([, items]) => items.length > 0);
  const asked = useSearchParams()[0].get("part");
  const part = shown.flatMap(([, items]) => items).find((i) => i.id === asked)?.id ?? "me";
  const [engine, setEngine] = useState<EngineView | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const lending = part === "rules" || part === "score" || part === "agents";
  useEffect(() => {
    if (!lending || engine) return;
    let active = true;
    client.getEngine().then((view) => active && setEngine(view), (e: unknown) => active && setError(toApiError(e)));
    return () => { active = false; };
  }, [client, lending, engine]);
  return (
    <section className="set" aria-labelledby="settings-title">
      <div className="page-head"><h1 id="settings-title">Settings</h1></div>
      <div className="set-wrap">
        <nav className="set-side" aria-label="Settings">
          {shown.map(([group, items]) => (
            <div key={group}>
              <p>{group}</p>
              {items.map((i) => <Link key={i.id} to={`/settings?part=${i.id}`} aria-current={i.id === part ? "page" : undefined}><Icon name={i.icon} size={20} />{i.label}</Link>)}
            </div>
          ))}
        </nav>
        <div className="set-pane" key={part}>
          {part === "me" && <AccountPane />}
          {part === "look" && <LookPane />}
          {part === "ai" && <AiPane />}
          {part === "mail" && <MailPane />}
          {part === "docs" && <DocsPane />}
          {part === "health" && <HealthPane />}
          {part === "history" && <HistoryPane />}
          {lending && (error ? <ErrorNotice error={error} /> : engine === null ? <Loader kind="page">Reading the rules…</Loader> : part === "rules" ? <RulesPane engine={engine} admin={admin} /> : part === "score" ? <ScorePane engine={engine} /> : <AgentsPane engine={engine} />)}
        </div>
      </div>
    </section>
  );
}
