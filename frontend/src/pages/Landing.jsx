import { Brand, ThemeSwitch } from "../components/ui/Brand";

const features = [
  ["AI Campaign Assistant", "Turn a brief into editable drafts. Check names, dates and places before asking for a translation."],
  ["Audience segments", "Group contacts by location, language and other details you already know."],
  ["Independent review", "Give reviewers the exact version that needs their decision."],
  ["Delivery reports", "Compare simulated delivery across channels and investigate failed messages."],
];

export default function Landing() {
  const start = <a href="/register" className="btn btn-primary">Get started <span aria-hidden="true">↗</span></a>;
  return <main className="landing">
    <nav><a href="/"><Brand /></a><div className="links">
      <a href="#platform">Platform</a><a href="#solutions">Solutions</a><a href="#workflow">How it works</a><a href="#about">About</a>
    </div><div><ThemeSwitch/><a href="/login">Sign in</a>{start}</div></nav>
    <header>
      <small>Multilingual communication</small>
      <h1>One message. Every language.<br/><em>Every community.</em></h1>
      <p>Draft with AI, review translations with your team and plan outreach in the languages your community speaks.</p>
      <div>{start}<a className="btn bg-base-100" href="#platform">Explore platform ↓</a></div>
    </header>
    <figure id="platform">
      <img src="/overview.jpg" alt="SandeshVani overview showing a simulated campaign and its delivery report" width="1440" height="900"/>
      <figcaption>Product preview · Sample organization and simulated results</figcaption>
    </figure>
    <section><small>Platform</small><h2>From the first draft to delivery</h2>
      <div className="tiles">{features.map(([name, description], index) => <article key={name}><b>0{index+1}</b><h3>{name}</h3><p>{description}</p></article>)}</div>
    </section>
    <section className="split" id="workflow">
      <div><small>How it works</small><h2>One brief, many languages</h2>
        <p>Start with the facts. Edit each AI draft and check that translations keep important details intact. Choose a segment, check consent and submit the version for approval. Run a simulation to see the results.</p></div>
      <article><small>Example announcement</small><h3>The clinic opens at 9 am.</h3><h3 lang="hi">क्लिनिक सुबह 9 बजे खुलता है।</h3><h3 lang="ur" dir="rtl">کلینک صبح ۹ بجے کھلتا ہے۔</h3></article>
    </section>
    <section className="split" id="solutions">
      <img src="/community.jpg" loading="lazy" width="1100" height="619" alt="Two women reading a message together"/>
      <div><small>Public awareness</small><h2>Make the next step clear</h2><p>Help families find a vaccination clinic, remind parents about school enrolment or coordinate volunteers for a local drive. Keep the time, place and contact details consistent across languages.</p></div>
    </section>
    <section id="about"><small>About SandeshVani</small><h2>Built for outreach teams</h2>
      <details><summary>Can I start on my own?</summary><p>You can set up an organization yourself. Campaign tools currently require an organization workspace.</p></details>
      <details><summary>Who can approve a campaign?</summary><p>A reviewer with the required permissions checks the submitted version. Authors cannot approve their own submissions.</p></details>
      <details id="support"><summary>How do I recover access?</summary><p>Use your registered email to <a className="link text-primary" href="/login?view=forgot-password">request a recovery link</a>. If a workspace is missing after sign-in, ask an organization administrator to check your membership and role.</p></details>
      <details><summary>Does a simulation contact people?</summary><p>No. Simulated messages stay inside the workspace.</p></details>
    </section>
    <section className="text-center"><h2>Plan your first campaign</h2>{start}</section>
    <footer><Brand/><a href="#support">Support</a><a href="#platform">Platform ↑</a><a href="/login">Sign in</a></footer>
  </main>;
}
