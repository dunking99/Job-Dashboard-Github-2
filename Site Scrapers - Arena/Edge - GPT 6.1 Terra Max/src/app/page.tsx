import { Dashboard } from "@/components/dashboard";
import { connectors } from "@/lib/connectors";

export default function HomePage() {
  return <Dashboard connectors={connectors} />;
}
