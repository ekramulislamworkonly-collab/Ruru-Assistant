import { apiRequest } from "@/lib/api/client";

export interface UserProfile {
  id: string;
  full_name: string;
  email: string;
  phone_number: string | null;
  location: string | null;
  linkedin_url: string | null;
  github_url: string | null;
  portfolio_url: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface RegisterPayload {
  full_name: string;
  email: string;
  password: string;
}

export interface LoginPayload {
  email: string;
  password: string;
}

export interface AuthResponse {
  message: string;
  user: UserProfile;
}

export interface ProfileUpdatePayload {
  full_name?: string;
  email?: string;
  phone_number?: string | null;
  location?: string | null;
  linkedin_url?: string | null;
  github_url?: string | null;
  portfolio_url?: string | null;
}

export interface PasswordChangePayload {
  current_password: string;
  new_password: string;
}

export interface MessageResponse {
  message: string;
}

export async function registerUser(payload: RegisterPayload): Promise<AuthResponse> {
  return apiRequest<AuthResponse>("/api/v1/auth/register", {
    method: "POST",
    body: payload,
  });
}

export async function loginUser(payload: LoginPayload): Promise<AuthResponse> {
  return apiRequest<AuthResponse>("/api/v1/auth/login", {
    method: "POST",
    body: payload,
  });
}

export async function logoutUser(): Promise<MessageResponse> {
  return apiRequest<MessageResponse>("/api/v1/auth/logout", {
    method: "POST",
  });
}

export async function fetchCurrentUser(): Promise<UserProfile> {
  return apiRequest<UserProfile>("/api/v1/auth/me", {
    method: "GET",
    cache: "no-store",
  });
}

export async function updateMyProfile(payload: ProfileUpdatePayload): Promise<UserProfile> {
  return apiRequest<UserProfile>("/api/v1/users/me", {
    method: "PATCH",
    body: payload,
  });
}

export async function changeMyPassword(payload: PasswordChangePayload): Promise<MessageResponse> {
  return apiRequest<MessageResponse>("/api/v1/users/me/password", {
    method: "POST",
    body: payload,
  });
}
