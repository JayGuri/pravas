import { Link } from "react-router-dom";
import { LegalPage, Section } from "./Legal";

export default function Terms() {
  return (
    <LegalPage
      title="Terms of use"
      intro={<p>These terms cover your use of Pravas: the website, the student app, the counsellor console and, where the phone line is switched on, calls with Priya. By creating an account or using the service, you agree to them.</p>}
    >
      <Section title="What Pravas is, and isn't">
        <p>Pravas gives general guidance about studying in the UK, Ireland and Dubai: universities, costs, scholarships, English tests and visas. Priya is an AI and can be wrong or out of date. Nothing here is legal, immigration or financial advice, and we can't promise an offer, scholarship or visa.</p>
        <p>Fees, deadlines, visa rules and exchange rates change. Always confirm figures with the university or the official government source, or with a counsellor, before you pay anything or submit an application.</p>
      </Section>

      <Section title="Your account">
        <ul className="list-disc space-y-1.5 pl-5">
          <li>Give accurate details, keep your password to yourself, and tell us if you think someone else has used your account.</li>
          <li>Only verify a phone number that is yours.</li>
          <li>You can delete your account at any time from your Profile page.</li>
        </ul>
      </Section>

      <Section title="Fair use">
        <p>Please don't misuse the service: no harassment of Priya or counsellors, no attempts to break into accounts or the system, no automated scraping or bulk sign-ups, and no pretending to be someone else. We may suspend accounts that do.</p>
      </Section>

      <Section title="Counsellor sessions">
        <p>Sessions are free 30-minute calls with a human counsellor. Please cancel from the Sessions page if you can't make it, so someone else can have the slot.</p>
      </Section>

      <Section title="Demo deployments">
        <p>A public demo of Pravas may offer shared “try it” accounts. Anything entered in a demo can be seen by other visitors using the demo counsellor account, so don't enter real personal details there.</p>
      </Section>

      <Section title="Liability">
        <p>The service is provided as it is. To the extent the law allows, we aren't liable for decisions you make based on information from Pravas, or for losses from the service being unavailable. Nothing in these terms limits rights you have under consumer law.</p>
      </Section>

      <Section title="Changes">
        <p>We may update these terms; the date at the top shows the latest version. How we handle your data is described in the <Link className="link" to="/privacy">privacy policy</Link>.</p>
      </Section>
    </LegalPage>
  );
}
