import { apiFetch } from "./client";
import type { AuthSession, User } from "../types";

export async function login(email: string, password: string, tenantId?: number): Promise<AuthSession> {
  return apiFetch<AuthSession>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password, ...(tenantId !== undefined ? { tenant_id: tenantId } : {}) }),
  });
}

export async function me(token: string): Promise<User> {
  return apiFetch<User>("/api/v1/auth/me", { token });
}
