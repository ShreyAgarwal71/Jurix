"use client";

import { ErrorNotice } from "@/app/components/error-notice";

import { useAuth } from "@clerk/nextjs";
import { useEffect, useState } from "react";
import { Loading } from "@/app/components/ui";

import {
  getLegalAid,
  type Jurisdiction,
  type LegalAidDirectory,
} from "@/lib/urgency";

type Props = {
  jurisdiction: Jurisdiction;
};

type LoadResult = {
  jurisdiction: Jurisdiction;
  directory?: LegalAidDirectory;
  error?: Error | string;
};

export function LegalAidContacts({ jurisdiction }: Props) {
  const { getToken } = useAuth();
  const [result, setResult] = useState<LoadResult | null>(null);
  const [retry, setRetry] = useState(0);

  const current = result?.jurisdiction === jurisdiction ? result : null;

  useEffect(() => {
    let active = true;

    async function load() {
      try {
        const token = await getToken();

        if (!token) {
          throw new Error("Sign in again to load legal-aid resources.");
        }

        const directory = await getLegalAid(token, jurisdiction);

        if (active) {
          setResult({ jurisdiction, directory });
        }
      } catch (error) {
        if (active) {
          setResult({
            jurisdiction,
            error:
              error instanceof Error
                ? error
                : "Unable to load legal-aid resources. Reload the page or check your input.",
          });
        }
      }
    }

    load();

    return () => {
      active = false;
    };
  }, [getToken, jurisdiction, retry]);

  function retryLoading() {
    setResult(null);
    setRetry((previous) => previous + 1);
  }

  return (
    <div className="jx-stack-sm">
      <h3>Legal-aid resources</h3>

      {!current && <Loading label="Loading legal-aid resources…" />}

      {current?.error && (
        <div>
          <ErrorNotice error={current.error} onRetry={retryLoading} />
        </div>
      )}

      {current?.directory && (
        <>
          {current.directory.organizations.length === 0 ? (
            <p className="jx-small jx-muted">No resources are currently listed for this jurisdiction.</p>
          ) : (
            <ul className="jx-list">
              {current.directory.organizations.map((organization) => (
                <li key={organization.organization_id} className="jx-stack-sm">
                  <a
                    href={organization.website}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="jx-link font-semibold"
                  >
                    {organization.name} (opens in a new tab)
                  </a>

                  {organization.phone && (
                    <p className="jx-small">
                      Phone:{" "}
                      <a
                        href={`tel:${organization.phone}`}
                        className="jx-link"
                      >
                        {organization.phone}
                      </a>
                    </p>
                  )}

                  {organization.notes && <p className="jx-small jx-muted">{organization.notes}</p>}
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </div>
  );
}
