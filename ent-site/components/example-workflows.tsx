const workflows = [
  {
    name: "Agent Bootstrap",
    detail:
      "Discover pending credential requirements, render structured instructions, and complete authorized bootstrap without putting plaintext in agent responses.",
  },
  {
    name: "Human-Assisted Seeding",
    detail:
      "Use a one-time localhost form or the persistent web dashboard for values that require human authorization.",
  },
  {
    name: "Multi-Environment Policy Lanes",
    detail:
      "Apply environment-aware provider identity controls and deterministic lockfile drift checks.",
  },
];

export function ExampleWorkflows() {
  return (
    <section className="section block">
      <h2>Example workflows with real controls</h2>
      <div className="workflow-list">
        {workflows.map((workflow) => (
          <article key={workflow.name} className="workflow-card">
            <h3>{workflow.name}</h3>
            <p>{workflow.detail}</p>
          </article>
        ))}
      </div>
    </section>
  );
}
