import { HeroScene } from "../components/hero-scene";
import { WorkflowDiagrams } from "../components/workflow-diagrams";
import { ExampleWorkflows } from "../components/example-workflows";
import { WaitlistForm } from "../components/waitlist-form";

export default function Page() {
  return (
    <main className="page">
      <header className="top-nav">
        <a href="/" className="brand">
          SecretZero
        </a>
        <a href="#waitlist" className="btn primary">
          Enterprise updates
        </a>
      </header>

      <section className="hero">
        <div className="hero-text">
          <p className="eyebrow">Credential lifecycle infrastructure for AI agents</p>
          <h1>Give AI agents capabilities, not custody of credentials.</h1>
          <p className="sub">
            SecretZero provides declarative, auditable credential provisioning and lifecycle
            management for AI agents, applications, and infrastructure.
          </p>
          <div className="hero-actions">
            <a className="btn primary" href="#waitlist">
              Get enterprise updates
            </a>
            <a className="btn secondary" href="https://github.com/zloeber/SecretZero">
              Start with OSS
            </a>
          </div>
        </div>
        <HeroScene />
      </section>

      <WorkflowDiagrams />
      <ExampleWorkflows />
      <WaitlistForm />
    </main>
  );
}
