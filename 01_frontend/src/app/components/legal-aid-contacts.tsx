"use client";

import { useAuth } from "@clerk/nextjs";
import { useEffect, useState } from "react";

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
  error?: string;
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
                ? error.message
                : "Unable to load legal-aid resources.",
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
    <div className="space-y-3">
      <h3 className="font-semibold">Legal-aid resources</h3>

      {!current && <p role="status">Loading legal-aid resources…</p>}

      {current?.error && (
        <div className="space-y-2">
          <p role="alert">{current.error}</p>
          <button
            type="button"
            onClick={retryLoading}
            className="font-semibold underline"
          >
            Retry loading contacts
          </button>
        </div>
      )}

      {current?.directory && (
        <>
          {current.directory.organizations.length === 0 ? (
            <p>No resources are currently listed for this jurisdiction.</p>
          ) : (
            <ul className="space-y-3">
              {current.directory.organizations.map((organization) => (
                <li key={organization.organization_id} className="space-y-1">
                  <a
                    href={organization.website}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="font-semibold underline"
                  >
                    {organization.name} (opens in a new tab)
                  </a>

                  {organization.phone && (
                    <p>
                      Phone:{" "}
                      <a
                        href={`tel:${organization.phone}`}
                        className="underline"
                      >
                        {organization.phone}
                      </a>
                    </p>
                  )}

                  {organization.notes && <p>{organization.notes}</p>}
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </div>
  );
}
