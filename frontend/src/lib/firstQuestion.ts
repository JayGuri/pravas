/** Carries the last question asked on the landing page into the first chat after signing up. */
const KEY = "pravas:first-question";

export function rememberQuestion(q: string) {
  try {
    sessionStorage.setItem(KEY, q);
  } catch {
    /* storage can be blocked; the question is a convenience, not a requirement */
  }
}

export function takeQuestion(): string {
  try {
    const q = sessionStorage.getItem(KEY) ?? "";
    sessionStorage.removeItem(KEY);
    return q;
  } catch {
    return "";
  }
}
