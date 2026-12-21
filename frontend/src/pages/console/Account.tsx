import { useAuth } from "@/lib/auth";
import { PageHeader } from "@/components/ui";
import { AccountSecurity } from "@/components/AccountSecurity";

export default function Account() {
  const { user } = useAuth();
  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader title="Your account" description={`Signed in as ${user?.name ?? ""}, ${user?.role ?? ""}. Staff accounts are added and removed by an admin on the Team page.`} />
      <div className="space-y-6">
        <AccountSecurity allowDelete={false} />
      </div>
    </div>
  );
}
