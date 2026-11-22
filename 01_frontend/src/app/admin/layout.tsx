import { AdminTabs } from "./admin-tabs";

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return <AdminTabs>{children}</AdminTabs>;
}
