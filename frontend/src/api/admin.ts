import client from "./client";
import type { DataScope, MenuNode } from "./auth";

export interface AdminUser {
  id: number;
  username: string;
  displayName?: string | null;
  phone?: string | null;
  email?: string | null;
  status: boolean;
  isBuiltinAdmin: boolean;
  passwordChanged: boolean;
  roleIds: number[];
  roleNames: string[];
  lastLoginAt?: string | null;
  createdAt?: string | null;
}

export interface UserPayload {
  username?: string;
  displayName?: string | null;
  phone?: string | null;
  email?: string | null;
  status: boolean;
  roleIds: number[];
}

export interface UserCreateResponse {
  user: AdminUser;
  initialPassword: string;
}

export interface ResetPasswordResponse {
  username: string;
  initialPassword: string;
}

export interface AdminRole {
  id: number;
  roleCode: string;
  roleName: string;
  roleType: "SUPER_ADMIN" | "CUSTOM";
  description?: string | null;
  status: boolean;
  isBuiltin: boolean;
  userCount: number;
  menuIds: number[];
  dataScope: DataScope;
  createdAt?: string | null;
  updatedAt?: string | null;
}

export interface RolePayload {
  roleCode: string;
  roleName: string;
  description?: string | null;
  status: boolean;
}

export function getUsers() {
  return client.get<AdminUser[]>("/admin/users").then((res) => res.data);
}

export function getUserOptions() {
  return client.get<AdminUser[]>("/admin/users/options").then((res) => res.data);
}

export function createUser(payload: UserPayload & { username: string }) {
  return client.post<UserCreateResponse>("/admin/users", payload).then((res) => res.data);
}

export function updateUser(id: number, payload: UserPayload) {
  return client.put<AdminUser>(`/admin/users/${id}`, payload).then((res) => res.data);
}

export function deleteUser(id: number) {
  return client.delete<{ ok: boolean }>(`/admin/users/${id}`).then((res) => res.data);
}

export function resetPassword(id: number) {
  return client.post<ResetPasswordResponse>(`/admin/users/${id}/reset-password`).then((res) => res.data);
}

export function enableUser(id: number) {
  return client.post<AdminUser>(`/admin/users/${id}/enable`).then((res) => res.data);
}

export function disableUser(id: number) {
  return client.post<AdminUser>(`/admin/users/${id}/disable`).then((res) => res.data);
}

export function getRoles() {
  return client.get<AdminRole[]>("/admin/roles").then((res) => res.data);
}

export function createRole(payload: RolePayload) {
  return client.post<AdminRole>("/admin/roles", payload).then((res) => res.data);
}

export function updateRole(id: number, payload: RolePayload) {
  return client.put<AdminRole>(`/admin/roles/${id}`, payload).then((res) => res.data);
}

export function deleteRole(id: number) {
  return client.delete<{ ok: boolean }>(`/admin/roles/${id}`).then((res) => res.data);
}

export function updateRoleMenus(id: number, menuIds: number[]) {
  return client.post<AdminRole>(`/admin/roles/${id}/menus`, { menuIds }).then((res) => res.data);
}

export function updateRoleDataScope(id: number, dataScope: DataScope) {
  return client
    .post<AdminRole>(`/admin/roles/${id}/data-scope`, {
      scopeType: dataScope.scopeType,
      scopeConfig: dataScope.scopeConfig || {},
    })
    .then((res) => res.data);
}

export function getMenuTree() {
  return client.get<MenuNode[]>("/admin/menus/tree").then((res) => res.data);
}
