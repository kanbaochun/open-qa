import client from "./client";

export type UserRole = "admin" | "public";

export interface AuthUser {
  username: string;
  role: UserRole;
}

export interface LoginResponse {
  access_token: string;
  token_type: "bearer";
  user: AuthUser;
}

export async function login(username: string, password: string): Promise<LoginResponse> {
  const res = await client.post<LoginResponse>("/auth/login", { username, password });
  return res.data;
}

export async function getMe(): Promise<AuthUser> {
  const res = await client.get<AuthUser>("/auth/me");
  return res.data;
}
