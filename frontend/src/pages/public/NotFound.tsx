import { ButtonLink } from "@/components/ui";

export default function NotFound({ inline = false }: { inline?: boolean }) {
  return (
    <div className={inline ? "py-16" : "mx-auto max-w-6xl px-5 py-24"}>
      <p className="num font-display text-7xl font-semibold text-brass/70">404</p>
      <h1 className="mt-2 text-3xl">This page doesn't exist</h1>
      <p className="mt-2 max-w-md text-muted">The link may be out of date, or the page was moved. Head back and pick up where you left off.</p>
      <div className="mt-6">
        <ButtonLink to={inline ? ".." : "/"}>Go back home</ButtonLink>
      </div>
    </div>
  );
}
