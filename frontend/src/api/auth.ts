import client from "./client";

export type UserRole = "admin" | "public";

export interface AuthUser {
  id: number;
  username: string;
  displayName?: string | null;
  role: UserRole;
  isSuperAdmin: boolean;
  passwordChanged: boolean;
}

export interface MenuNode {
  id: number;
  parentId: number;
  menuCode: string;
  menuName: string;
  menuType: "DIRECTORY" | "MENU" | "BUTTON";
  routePath?: string | null;
  permissionCode?: string | null;
  icon?: string | null;
  sortOrder: number;
  children: MenuNode[];
}

export interface DataScope {
  scopeType: "ALL" | "SELF" | "CUSTOM";
  scopeConfig?: Record<string, unknown>;
}

export interface LoginResponse {
  access_token: string;
  token_type: "bearer";
  user: AuthUser;
  menus: MenuNode[];
  permissions: string[];
  dataScope: DataScope;
}

export interface AuthProfile {
  user: AuthUser;
  menus: MenuNode[];
  permissions: string[];
  dataScope: DataScope;
}

export async function login(username: string, password: string): Promise<LoginResponse> {
  const res = await client.post<LoginResponse>("/auth/login", { username, password });
  return res.data;
}

export async function getMe(): Promise<AuthUser> {
  const res = await client.get<AuthUser>("/auth/me");
  return res.data;
}

export async function getProfile(): Promise<AuthProfile> {
  const res = await client.get<AuthProfile>("/auth/profile");
  return res.data;
}

export async function changePassword(oldPassword: string, newPassword: string) {
  const res = await client.post<{ ok: boolean }>("/account/change-password", {
    oldPassword,
    newPassword,
  });
  return res.data;
}
