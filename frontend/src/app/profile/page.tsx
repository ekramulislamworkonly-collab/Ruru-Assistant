"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  CheckCircle2,
  KeyRound,
  LogOut,
  Save,
  User,
} from "lucide-react";

import { useAuth } from "@/components/providers/auth-provider";
import { PageHeader } from "@/components/shared/page-header";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { changeMyPassword, updateMyProfile } from "@/lib/api/auth";
import { ApiError } from "@/lib/api/client";

const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const PHONE_REGEX = /^[0-9+\-().\s]{5,40}$/;

function isValidHttpUrl(value: string): boolean {
  const trimmed = value.trim();
  if (!trimmed) return true;
  try {
    const parsed = new URL(trimmed);
    return parsed.protocol === "http:" || parsed.protocol === "https:";
  } catch {
    return false;
  }
}

interface ProfileErrors {
  fullName?: string;
  email?: string;
  phoneNumber?: string;
  linkedinUrl?: string;
  githubUrl?: string;
  portfolioUrl?: string;
}

interface PasswordErrors {
  currentPassword?: string;
  newPassword?: string;
  confirmPassword?: string;
}

export default function ProfilePage() {
  const router = useRouter();
  const { user, setUser, logout } = useAuth();

  if (!user) {
    return null;
  }

  return (
    <ProfileForms
      key={user.id}
      user={user}
      onUserUpdated={setUser}
      onLogout={async () => {
        await logout();
        router.replace("/login");
      }}
    />
  );
}

interface ProfileFormsProps {
  user: NonNullable<ReturnType<typeof useAuth>["user"]>;
  onUserUpdated: ReturnType<typeof useAuth>["setUser"];
  onLogout: () => Promise<void>;
}

function ProfileForms({ user, onUserUpdated, onLogout }: ProfileFormsProps) {
  const [fullName, setFullName] = React.useState(user.full_name ?? "");
  const [email, setEmail] = React.useState(user.email ?? "");
  const [phoneNumber, setPhoneNumber] = React.useState(user.phone_number ?? "");
  const [location, setLocation] = React.useState(user.location ?? "");
  const [linkedinUrl, setLinkedinUrl] = React.useState(user.linkedin_url ?? "");
  const [githubUrl, setGithubUrl] = React.useState(user.github_url ?? "");
  const [portfolioUrl, setPortfolioUrl] = React.useState(user.portfolio_url ?? "");

  const [profileErrors, setProfileErrors] = React.useState<ProfileErrors>({});
  const [profileStatus, setProfileStatus] = React.useState<{
    type: "success" | "error";
    message: string;
  } | null>(null);
  const [savingProfile, setSavingProfile] = React.useState(false);

  const [currentPassword, setCurrentPassword] = React.useState("");
  const [newPassword, setNewPassword] = React.useState("");
  const [confirmPassword, setConfirmPassword] = React.useState("");
  const [passwordErrors, setPasswordErrors] = React.useState<PasswordErrors>({});
  const [passwordStatus, setPasswordStatus] = React.useState<{
    type: "success" | "error";
    message: string;
  } | null>(null);
  const [savingPassword, setSavingPassword] = React.useState(false);
  const [loggingOut, setLoggingOut] = React.useState(false);

  const syncFormFromUser = () => {
    setFullName(user.full_name ?? "");
    setEmail(user.email ?? "");
    setPhoneNumber(user.phone_number ?? "");
    setLocation(user.location ?? "");
    setLinkedinUrl(user.linkedin_url ?? "");
    setGithubUrl(user.github_url ?? "");
    setPortfolioUrl(user.portfolio_url ?? "");
    setProfileErrors({});
  };

  const validateProfile = (): boolean => {
    const errors: ProfileErrors = {};
    if (fullName.trim().length < 2) {
      errors.fullName = "Full name must be at least 2 characters.";
    }
    if (!EMAIL_REGEX.test(email.trim())) {
      errors.email = "Enter a valid email address.";
    }
    if (phoneNumber.trim() && !PHONE_REGEX.test(phoneNumber.trim())) {
      errors.phoneNumber = "Enter a valid phone number (digits, +, -, spaces, parentheses).";
    }
    if (!isValidHttpUrl(linkedinUrl)) {
      errors.linkedinUrl = "LinkedIn URL must start with http:// or https://.";
    }
    if (!isValidHttpUrl(githubUrl)) {
      errors.githubUrl = "GitHub URL must start with http:// or https://.";
    }
    if (!isValidHttpUrl(portfolioUrl)) {
      errors.portfolioUrl = "Portfolio URL must start with http:// or https://.";
    }

    setProfileErrors(errors);
    return Object.keys(errors).length === 0;
  };

  const handleProfileSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setProfileStatus(null);
    if (!validateProfile()) return;

    setSavingProfile(true);
    try {
      const updated = await updateMyProfile({
        full_name: fullName.trim(),
        email: email.trim().toLowerCase(),
        phone_number: phoneNumber.trim() || null,
        location: location.trim() || null,
        linkedin_url: linkedinUrl.trim() || null,
        github_url: githubUrl.trim() || null,
        portfolio_url: portfolioUrl.trim() || null,
      });
      onUserUpdated(updated);
      setProfileStatus({
        type: "success",
        message: "Your profile details have been saved.",
      });
    } catch (err) {
      setProfileStatus({
        type: "error",
        message: err instanceof ApiError ? err.message : "Failed to update profile.",
      });
    } finally {
      setSavingProfile(false);
    }
  };

  const validatePassword = (): boolean => {
    const errors: PasswordErrors = {};
    if (!currentPassword) {
      errors.currentPassword = "Current password is required.";
    }
    if (newPassword.length < 8) {
      errors.newPassword = "New password must be at least 8 characters long.";
    } else if (!/[A-Za-z]/.test(newPassword) || !/[0-9]/.test(newPassword)) {
      errors.newPassword = "New password must include at least one letter and one number.";
    } else if (newPassword === currentPassword) {
      errors.newPassword = "New password must differ from your current password.";
    }
    if (confirmPassword !== newPassword) {
      errors.confirmPassword = "Passwords do not match.";
    }

    setPasswordErrors(errors);
    return Object.keys(errors).length === 0;
  };

  const handlePasswordSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setPasswordStatus(null);
    if (!validatePassword()) return;

    setSavingPassword(true);
    try {
      const res = await changeMyPassword({
        current_password: currentPassword,
        new_password: newPassword,
      });
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setPasswordErrors({});
      setPasswordStatus({
        type: "success",
        message: res.message,
      });
    } catch (err) {
      setPasswordStatus({
        type: "error",
        message: err instanceof ApiError ? err.message : "Failed to change password.",
      });
    } finally {
      setSavingPassword(false);
    }
  };

  const handleLogout = async () => {
    setLoggingOut(true);
    try {
      await onLogout();
    } finally {
      setLoggingOut(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="User Profile"
        description="Manage your contact details, public career links, and account password."
        badge={<Badge variant="secondary">Account</Badge>}
        actions={
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void handleLogout()}
            disabled={loggingOut}
          >
            <LogOut className="h-3.5 w-3.5" />
            <span>{loggingOut ? "Signing out..." : "Log out"}</span>
          </Button>
        }
      />

      <div className="grid gap-6 lg:grid-cols-3">
        {/* Profile Information Form */}
        <Card className="lg:col-span-2">
          <CardHeader>
            <div className="flex items-center gap-2">
              <User className="h-4 w-4 text-primary" />
              <CardTitle>Personal &amp; Career Information</CardTitle>
            </div>
            <CardDescription>
              Keep your profile up to date for future resume generation and job matching.
            </CardDescription>
          </CardHeader>

          <form onSubmit={(e) => void handleProfileSubmit(e)} noValidate>
            <CardContent className="space-y-4">
              {profileStatus ? (
                <Alert variant={profileStatus.type === "error" ? "destructive" : "success"}>
                  {profileStatus.type === "error" ? (
                    <AlertCircle className="h-4 w-4" />
                  ) : (
                    <CheckCircle2 className="h-4 w-4" />
                  )}
                  <AlertTitle>
                    {profileStatus.type === "error" ? "Update failed" : "Profile updated"}
                  </AlertTitle>
                  <AlertDescription>{profileStatus.message}</AlertDescription>
                </Alert>
              ) : null}

              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label htmlFor="profile-full-name">Full name</Label>
                  <Input
                    id="profile-full-name"
                    type="text"
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Jane Doe"
                    aria-invalid={Boolean(profileErrors.fullName)}
                  />
                  {profileErrors.fullName ? (
                    <p className="text-xs text-destructive">{profileErrors.fullName}</p>
                  ) : null}
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="profile-email">Email</Label>
                  <Input
                    id="profile-email"
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="you@example.com"
                    aria-invalid={Boolean(profileErrors.email)}
                  />
                  {profileErrors.email ? (
                    <p className="text-xs text-destructive">{profileErrors.email}</p>
                  ) : null}
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="profile-phone">Phone number</Label>
                  <Input
                    id="profile-phone"
                    type="tel"
                    value={phoneNumber}
                    onChange={(e) => setPhoneNumber(e.target.value)}
                    placeholder="+1 (555) 123-4567"
                    aria-invalid={Boolean(profileErrors.phoneNumber)}
                  />
                  {profileErrors.phoneNumber ? (
                    <p className="text-xs text-destructive">{profileErrors.phoneNumber}</p>
                  ) : null}
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="profile-location">Location</Label>
                  <Input
                    id="profile-location"
                    type="text"
                    value={location}
                    onChange={(e) => setLocation(e.target.value)}
                    placeholder="San Francisco, CA / Remote"
                  />
                </div>
              </div>

              <div className="space-y-4 pt-2">
                <div className="space-y-1.5">
                  <Label htmlFor="profile-linkedin">LinkedIn URL</Label>
                  <Input
                    id="profile-linkedin"
                    type="url"
                    value={linkedinUrl}
                    onChange={(e) => setLinkedinUrl(e.target.value)}
                    placeholder="https://linkedin.com/in/username"
                    aria-invalid={Boolean(profileErrors.linkedinUrl)}
                  />
                  {profileErrors.linkedinUrl ? (
                    <p className="text-xs text-destructive">{profileErrors.linkedinUrl}</p>
                  ) : null}
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="profile-github">GitHub URL</Label>
                  <Input
                    id="profile-github"
                    type="url"
                    value={githubUrl}
                    onChange={(e) => setGithubUrl(e.target.value)}
                    placeholder="https://github.com/username"
                    aria-invalid={Boolean(profileErrors.githubUrl)}
                  />
                  {profileErrors.githubUrl ? (
                    <p className="text-xs text-destructive">{profileErrors.githubUrl}</p>
                  ) : null}
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="profile-portfolio">Portfolio URL</Label>
                  <Input
                    id="profile-portfolio"
                    type="url"
                    value={portfolioUrl}
                    onChange={(e) => setPortfolioUrl(e.target.value)}
                    placeholder="https://yourportfolio.dev"
                    aria-invalid={Boolean(profileErrors.portfolioUrl)}
                  />
                  {profileErrors.portfolioUrl ? (
                    <p className="text-xs text-destructive">{profileErrors.portfolioUrl}</p>
                  ) : null}
                </div>
              </div>
            </CardContent>

            <CardFooter className="flex flex-wrap items-center justify-between gap-2">
              <Button
                type="button"
                variant="outline"
                onClick={syncFormFromUser}
                disabled={savingProfile}
              >
                Reset
              </Button>
              <Button type="submit" disabled={savingProfile}>
                <Save className="h-4 w-4" />
                <span>{savingProfile ? "Saving..." : "Save changes"}</span>
              </Button>
            </CardFooter>
          </form>
        </Card>

        {/* Password Change Card */}
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <KeyRound className="h-4 w-4 text-primary" />
              <CardTitle>Change Password</CardTitle>
            </div>
            <CardDescription>
              Updating your password rotates your active security token across sessions.
            </CardDescription>
          </CardHeader>

          <form onSubmit={(e) => void handlePasswordSubmit(e)} noValidate>
            <CardContent className="space-y-4">
              {passwordStatus ? (
                <Alert variant={passwordStatus.type === "error" ? "destructive" : "success"}>
                  {passwordStatus.type === "error" ? (
                    <AlertCircle className="h-4 w-4" />
                  ) : (
                    <CheckCircle2 className="h-4 w-4" />
                  )}
                  <AlertTitle>
                    {passwordStatus.type === "error" ? "Password error" : "Password updated"}
                  </AlertTitle>
                  <AlertDescription>{passwordStatus.message}</AlertDescription>
                </Alert>
              ) : null}

              <div className="space-y-1.5">
                <Label htmlFor="current-password">Current password</Label>
                <Input
                  id="current-password"
                  type="password"
                  autoComplete="current-password"
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                  placeholder="Enter current password"
                  aria-invalid={Boolean(passwordErrors.currentPassword)}
                />
                {passwordErrors.currentPassword ? (
                  <p className="text-xs text-destructive">{passwordErrors.currentPassword}</p>
                ) : null}
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="new-password">New password</Label>
                <Input
                  id="new-password"
                  type="password"
                  autoComplete="new-password"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  placeholder="Minimum 8 chars (letters & numbers)"
                  aria-invalid={Boolean(passwordErrors.newPassword)}
                />
                {passwordErrors.newPassword ? (
                  <p className="text-xs text-destructive">{passwordErrors.newPassword}</p>
                ) : null}
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="confirm-new-password">Confirm new password</Label>
                <Input
                  id="confirm-new-password"
                  type="password"
                  autoComplete="new-password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  placeholder="Confirm new password"
                  aria-invalid={Boolean(passwordErrors.confirmPassword)}
                />
                {passwordErrors.confirmPassword ? (
                  <p className="text-xs text-destructive">{passwordErrors.confirmPassword}</p>
                ) : null}
              </div>
            </CardContent>

            <CardFooter>
              <Button type="submit" className="w-full" disabled={savingPassword}>
                <KeyRound className="h-4 w-4" />
                <span>{savingPassword ? "Updating..." : "Update password"}</span>
              </Button>
            </CardFooter>
          </form>
        </Card>
      </div>
    </div>
  );
}
