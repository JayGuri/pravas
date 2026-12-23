import { Link } from "react-router-dom";
import { LegalPage, Section } from "./Legal";

export default function Privacy() {
  return (
    <LegalPage
      title="Privacy policy"
      intro={<p>Pravas helps you plan a degree abroad. To do that it keeps a profile of you and a record of your conversations with Priya, our AI counsellor. This page explains exactly what is stored, who can see it, and how to delete it.</p>}
    >
      <Section title="What we collect">
        <ul className="list-disc space-y-1.5 pl-5">
          <li><strong>Your account:</strong> name, email, and either a securely hashed password or your Google account ID if you sign in with Google.</li>
          <li><strong>Your phone number,</strong> if you give one. Where the phone line is switched on, it is only linked to your calls after you verify it with a one-time code.</li>
          <li><strong>Your study profile:</strong> things like your education, marks, English test, target countries, course, intake and budget. Priya fills these in from what you say, and you can edit them.</li>
          <li><strong>Conversations:</strong> transcripts of your web chats with Priya (and phone calls, where the phone line is switched on), with the summaries, lead score and notes counsellors use to help you.</li>
          <li><strong>Sessions</strong> you book with a counsellor, and WhatsApp messages a counsellor sends you.</li>
          <li><strong>Technical data:</strong> server logs with request times and errors. Your IP address is used briefly in memory to limit abuse (for example, repeated sign-in attempts) and is not stored with your profile.</li>
        </ul>
      </Section>

      <Section title="How it is used">
        <p>Only to counsel you: answering your questions, suggesting universities and scholarships that fit your profile, estimating costs, and letting a human counsellor follow up. We do not sell your data, show ads, or use tracking or analytics cookies.</p>
      </Section>

      <Section title="Who can see it">
        <p>You, and the counsellors and administrators who run this service. To provide the service, some data passes through these processors:</p>
        <ul className="list-disc space-y-1.5 pl-5">
          <li><strong>Our database host,</strong> where everything above is stored.</li>
          <li><strong>AI model providers</strong> (such as Anthropic, Groq or Google, depending on configuration) receive the text of a conversation turn and the relevant knowledge passages so Priya can reply.</li>
          <li><strong>Twilio</strong>, only where the phone line is switched on, handles phone calls (including converting your speech to text), verification codes and WhatsApp messages.</li>
          <li><strong>Sarvam AI</strong>, also only with the phone line, may turn Priya's replies (not your words) into speech on calls.</li>
          <li><strong>Google</strong>, if you choose to sign in with Google, and our email provider for password-reset emails.</li>
        </ul>
      </Section>

      <Section title="Cookies">
        <p>We set one essential cookie, <code>pravas_session</code>, which keeps you signed in for up to 7 days. Signing in with Google also sets a short-lived cookie for 10 minutes to protect the sign-in. There are no other cookies.</p>
      </Section>

      <Section title="How long we keep it">
        <p>For as long as you have an account. When you delete your account, your profile, conversations, call transcripts and sessions are erased. Questions Priya couldn't answer remain in the counsellors' knowledge queue without your name, so the answer can help the next student.</p>
      </Section>

      <Section title="Your choices">
        <ul className="list-disc space-y-1.5 pl-5">
          <li>See and correct your profile on the <Link className="link" to="/app/profile">Profile</Link> page, and read past conversations under History.</li>
          <li>Delete your account and data yourself at the bottom of the Profile page.</li>
          <li>Don't want calls? Leave your phone number out. It is optional.</li>
        </ul>
      </Section>

      <Section title="Security">
        <p>Passwords are hashed with bcrypt and never stored in readable form. Sessions use a signed, HTTP-only cookie, all traffic is encrypted in transit, and changing your password signs you out on every other device.</p>
      </Section>

      <Section title="Changes">
        <p>If this policy changes, the date at the top changes too. Material changes will be shown in the app before they apply.</p>
      </Section>
    </LegalPage>
  );
}
