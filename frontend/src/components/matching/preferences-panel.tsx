"use client";

import * as React from "react";
import { Save, SlidersHorizontal, X } from "lucide-react";

import { SkillTagEditor } from "@/components/resume/skill-tag-editor";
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
import type {
  MatchingPreferences,
  MatchingPreferencesPayload,
} from "@/lib/api/matching";

interface PreferencesPanelProps {
  preferences: MatchingPreferences;
  saving: boolean;
  onSave: (payload: MatchingPreferencesPayload) => Promise<void>;
  onClose: () => void;
}

export function PreferencesPanel({
  preferences,
  saving,
  onSave,
  onClose,
}: PreferencesPanelProps) {
  const [titles, setTitles] = React.useState<string[]>(preferences.preferred_job_titles);
  const [industries, setIndustries] = React.useState<string[]>(preferences.preferred_industries);
  const [locations, setLocations] = React.useState<string[]>(preferences.preferred_locations);
  const [excludedCompanies, setExcludedCompanies] = React.useState<string[]>(
    preferences.excluded_companies
  );
  const [remoteJobs, setRemoteJobs] = React.useState<boolean>(preferences.remote_jobs);
  const [entryLevel, setEntryLevel] = React.useState<boolean>(preferences.entry_level_positions);
  const [internships, setInternships] = React.useState<boolean>(
    preferences.internship_opportunities
  );
  const [minScore, setMinScore] = React.useState<number>(preferences.minimum_match_score);
  const [maxExperience, setMaxExperience] = React.useState<string>(
    preferences.maximum_experience_years !== null ? String(preferences.maximum_experience_years) : ""
  );
  const [salaryPref, setSalaryPref] = React.useState<string>(preferences.salary_preferences ?? "");

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const parsedMaxExp =
      maxExperience.trim() === "" ? null : Math.max(0, Math.min(50, Number(maxExperience)));

    await onSave({
      preferred_job_titles: titles,
      preferred_industries: industries,
      preferred_locations: locations,
      remote_jobs: remoteJobs,
      entry_level_positions: entryLevel,
      internship_opportunities: internships,
      minimum_match_score: Math.max(0, Math.min(100, Number(minScore) || 0)),
      maximum_experience_years: Number.isFinite(parsedMaxExp) ? parsedMaxExp : null,
      salary_preferences: salaryPref.trim() || null,
      excluded_companies: excludedCompanies,
    });
  };

  return (
    <Card>
      <CardHeader className="flex flex-row items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <SlidersHorizontal className="h-4 w-4 text-primary" />
            <CardTitle>Matching &amp; Filtering Preferences</CardTitle>
          </div>
          <CardDescription>
            Customize role targets, minimum score threshold, experience cap, and excluded companies.
          </CardDescription>
        </div>
        <Button type="button" variant="ghost" size="icon" onClick={onClose} aria-label="Close">
          <X className="h-4 w-4" />
        </Button>
      </CardHeader>

      <form onSubmit={(e) => void handleSubmit(e)}>
        <CardContent className="space-y-5">
          <div className="grid gap-4 sm:grid-cols-2">
            <SkillTagEditor
              id="pref-titles"
              label="Preferred Job Titles"
              placeholder="Backend Engineer, Full-Stack Developer"
              items={titles}
              onChange={setTitles}
            />
            <SkillTagEditor
              id="pref-industries"
              label="Preferred Industries"
              placeholder="FinTech, Developer Tools, AI"
              items={industries}
              onChange={setIndustries}
            />
            <SkillTagEditor
              id="pref-locations"
              label="Preferred Locations"
              placeholder="San Francisco, New York, London"
              items={locations}
              onChange={setLocations}
            />
            <SkillTagEditor
              id="pref-excluded"
              label="Excluded Companies"
              placeholder="Company names to filter out"
              items={excludedCompanies}
              onChange={setExcludedCompanies}
            />
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <div className="space-y-1.5">
              <Label htmlFor="pref-min-score">Minimum Match Score ({minScore}%)</Label>
              <Input
                id="pref-min-score"
                type="number"
                min={0}
                max={100}
                value={minScore}
                onChange={(e) => setMinScore(Number(e.target.value) || 0)}
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="pref-max-exp">Max Experience Required (years)</Label>
              <Input
                id="pref-max-exp"
                type="number"
                min={0}
                max={50}
                value={maxExperience}
                onChange={(e) => setMaxExperience(e.target.value)}
                placeholder="No limit"
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="pref-salary">Salary Preferences</Label>
              <Input
                id="pref-salary"
                value={salaryPref}
                onChange={(e) => setSalaryPref(e.target.value)}
                placeholder="e.g. $100k+ or €70,000"
              />
            </div>
          </div>

          <div className="flex flex-wrap gap-6 pt-1 text-sm">
            <label className="inline-flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={remoteJobs}
                onChange={(e) => setRemoteJobs(e.target.checked)}
                className="rounded border-border"
              />
              <span>Include Remote Jobs</span>
            </label>

            <label className="inline-flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={entryLevel}
                onChange={(e) => setEntryLevel(e.target.checked)}
                className="rounded border-border"
              />
              <span>Include Entry-Level Positions</span>
            </label>

            <label className="inline-flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={internships}
                onChange={(e) => setInternships(e.target.checked)}
                className="rounded border-border"
              />
              <span>Include Internship Opportunities</span>
            </label>
          </div>
        </CardContent>

        <CardFooter className="flex justify-end gap-2">
          <Button type="button" variant="outline" onClick={onClose} disabled={saving}>
            Close
          </Button>
          <Button type="submit" disabled={saving}>
            <Save className="h-4 w-4" />
            <span>{saving ? "Saving..." : "Save Preferences"}</span>
          </Button>
        </CardFooter>
      </form>
    </Card>
  );
}
