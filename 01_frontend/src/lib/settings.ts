import { apiRequest } from "./api";

export type Jurisdiction = "US-IN" | "US-FED";
export type Theme = "light" | "dark" | "system";
export type AnswerStyle = "detailed" | "simple";

export type Settings = {
  email: string;
  display_name: string | null;
  default_jurisdiction: Jurisdiction | null;
  theme: Theme;
  walkthrough_seen: boolean;
  history_paused?: boolean;
  answer_style?: AnswerStyle;
};

export type SettingsUpdate = Partial<Omit<Settings, "email">>;

export function getSettings(token: string | null): Promise<Settings> {
  return apiRequest("/users/me", token);
}

export function updateSettings(
  token: string | null,
  changes: SettingsUpdate,
): Promise<Settings> {
  return apiRequest("/users/me", token, {
    method: "PATCH",
    body: JSON.stringify(changes),
  });
}