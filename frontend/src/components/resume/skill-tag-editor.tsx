"use client";

import * as React from "react";
import { Plus, X } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

interface SkillTagEditorProps {
  id: string;
  label: string;
  placeholder?: string;
  items: string[];
  onChange: (nextItems: string[]) => void;
}

export function SkillTagEditor({
  id,
  label,
  placeholder = "Type an item and press Enter",
  items,
  onChange,
}: SkillTagEditorProps) {
  const [draft, setDraft] = React.useState("");

  const addItem = () => {
    const tokens = draft
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    if (tokens.length === 0) return;

    const existingLower = new Set(items.map((item) => item.toLowerCase()));
    const next = [...items];
    for (const token of tokens) {
      if (!existingLower.has(token.toLowerCase())) {
        existingLower.add(token.toLowerCase());
        next.push(token);
      }
    }
    onChange(next);
    setDraft("");
  };

  const removeItem = (target: string) => {
    onChange(items.filter((item) => item !== target));
  };

  return (
    <div className="space-y-2">
      <Label htmlFor={id}>{label}</Label>
      <div className="flex gap-2">
        <Input
          id={id}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              addItem();
            }
          }}
          placeholder={placeholder}
        />
        <Button type="button" variant="outline" size="sm" onClick={addItem} className="shrink-0">
          <Plus className="h-3.5 w-3.5" />
          <span>Add</span>
        </Button>
      </div>

      {items.length > 0 ? (
        <div className="flex flex-wrap gap-1.5 pt-1">
          {items.map((item) => (
            <Badge key={item} variant="secondary" className="gap-1 pr-1.5">
              <span>{item}</span>
              <button
                type="button"
                onClick={() => removeItem(item)}
                className="rounded-full p-0.5 text-muted-foreground hover:bg-background hover:text-foreground cursor-pointer"
                aria-label={`Remove ${item}`}
              >
                <X className="h-3 w-3" />
              </button>
            </Badge>
          ))}
        </div>
      ) : (
        <p className="text-xs text-muted-foreground">No items added yet.</p>
      )}
    </div>
  );
}
