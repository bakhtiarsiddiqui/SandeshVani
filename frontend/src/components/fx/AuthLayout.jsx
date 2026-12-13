import { Brand, ThemeSwitch } from "../ui/Brand";

export default function AuthLayout({ children }) {
  return <main className="account">
    <header><a href="/" aria-label="SandeshVani home"><Brand/></a><ThemeSwitch/></header>
    <aside><small>Community outreach</small><p>One message.<br/>Every language.<br/><em>Every community.</em></p></aside>
    <section>{children}</section>
  </main>;
}
