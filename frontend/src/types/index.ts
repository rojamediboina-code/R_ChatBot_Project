export type Role = "user" | "assistant";

export interface ChatMessage {
  id: string;
  role: Role;
  content: string;
}

export interface User {
  id: string;
  email: string;
}

export interface Thread {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}
