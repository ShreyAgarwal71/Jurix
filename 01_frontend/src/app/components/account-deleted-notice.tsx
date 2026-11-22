"use client";

import { useEffect, useState } from "react";
import { DELETED_MESSAGE, DELETION_NOTICE } from "@/lib/account-deletion";

export function AccountDeletedNotice() {
  const [visible, setVisible] = useState(false);
  useEffect(() => {
    let active = true;
    async function readNotice() {
      // Read browser-only storage after hydration, including Strict Mode remounts.
      await Promise.resolve();
      if (!active) return;
      try {
        if (sessionStorage.getItem(DELETION_NOTICE) === "true") {
          setVisible(true);
          sessionStorage.removeItem(DELETION_NOTICE);
        }
      } catch {}
      const url = new URL(window.location.href);
      if (url.searchParams.has("account_deleted")) {
        url.searchParams.delete("account_deleted");
        window.history.replaceState(
          window.history.state,
          "",
          url.pathname + url.search + url.hash,
        );
      }
    }
    void readNotice();
    return () => {
      active = false;
    };
  }, []);
  return visible ? (
    <p role="status" className="jx-callout jx-callout-success mb-6">
      {DELETED_MESSAGE}
    </p>
  ) : null;
}
