import { apiRequest } from "./api";

// The signed-in user's settings from GET and PATCH /users/me (US-04-A, T-76).

export type Jurisdiction = "US-IN" | "US-FED";
export type Theme = "light" | "dark" | "system";

export type Settings = {
  email: string;
  display_name: string | null;
  default_jurisdiction: Jurisdiction | null;
  theme: Theme;
  walkthrough_seen: boolean;
};

export type SettingsUpdate = Partial<Omit<Settings, "email">>;

// Loads the user's saved settings.
export function getSettings(token: string | null): Promise<Settings> {
  return apiRequest("/users/me", token);
}

// Saves only the fields in changes and returns the settings as stored.
export function updateSettings(token: string | null, changes: SettingsUpdate): Promise<Settings> {
  return apiRequest("/users/me", token, { method: "PATCH", body: JSON.stringify(changes) });
}
