// What the words beside the rules mean, in two lines. Shown wherever the rules are.
export function RuleNotes({ unknown }: { unknown: boolean }) {
  return (
    <p className="rule-notes">
      <strong>Hard</strong> rule: if it does not pass, nobody can approve the loan. <strong>Soft</strong> rule: the officer must
      look at it and answer.
      {unknown && (
        <>
          {" "}
          <strong>Not checked</strong>: a fact was missing. A hard rule that cannot be checked counts as failed.
        </>
      )}
    </p>
  );
}
