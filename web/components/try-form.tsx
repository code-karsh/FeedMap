"use client";

import Script from "next/script";
import { useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { LANGUAGE_LABELS } from "@/lib/types";

type Row = { id: number; language: string; gloss_en: string; type: string; severity: number; sentiment?: string };
type Out = { reviews: string[]; results: Row[]; fallback?: boolean };

declare global {
  interface Window {
    turnstile?: {
      render: (el: HTMLElement, opts: { sitekey: string; callback: (t: string) => void }) => string;
      reset: (id?: string) => void;
    };
  }
}

export function TryForm({ siteKey }: { siteKey: string }) {
  const [text, setText] = useState("");
  const [token, setToken] = useState("");
  const [out, setOut] = useState<Out | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const widget = useRef<string | undefined>(undefined);

  const reviews = text.split("\n").map((l) => l.trim()).filter(Boolean);

  function mountWidget() {
    if (box.current && window.turnstile && !widget.current && siteKey) {
      widget.current = window.turnstile.render(box.current, { sitekey: siteKey, callback: setToken });
    }
  }

  async function run() {
    setBusy(true);
    setError("");
    const res = await fetch("/api/try", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ reviews, token }),
    });
    const body = await res.json().catch(() => ({}));
    setBusy(false);
    if (!res.ok) setError(body.error ?? "Something went wrong.");
    else setOut(body);
    window.turnstile?.reset(widget.current);
    setToken("");
  }

  return (
    <div className="space-y-4">
      <Script
        src="https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit"
        strategy="afterInteractive"
        onReady={mountWidget}
      />
      <Textarea
        rows={8}
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder={"One review per line, up to 30. For example:\nbahut bekar app hai, paise kat gaye refund nahi aaya\nUPI payment fail ho raha hai bar bar"}
      />
      <div className="flex flex-wrap items-center gap-4">
        <div ref={box} />
        <Button disabled={busy || reviews.length === 0 || reviews.length > 30 || (!token && !!siteKey)} onClick={run}>
          {busy
            ? "Analysing…"
            : reviews.length === 0
              ? "Analyse reviews"
              : `Analyse ${reviews.length} review${reviews.length === 1 ? "" : "s"}`}
        </Button>
        {reviews.length > 30 && <span className="text-sm text-red-600">Max 30 reviews</span>}
      </div>
      {error && <p className="text-sm text-red-600">{error}</p>}

      {out && (
        <div className="space-y-2">
          {out.fallback && (
            <p className="rounded-md border bg-muted/40 p-3 text-sm">
              Live analysis is unavailable right now (the free model quota may be used up), so this is
              a saved example from the pipeline.
            </p>
          )}
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Original</TableHead>
                <TableHead>English</TableHead>
                <TableHead>Language</TableHead>
                <TableHead>Type</TableHead>
                <TableHead className="text-right">Severity</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {out.results.map((r) => (
                <TableRow key={r.id}>
                  <TableCell className="max-w-xs whitespace-normal">{out.reviews[r.id]}</TableCell>
                  <TableCell className="max-w-xs whitespace-normal">{r.gloss_en}</TableCell>
                  <TableCell>{LANGUAGE_LABELS[r.language]}</TableCell>
                  <TableCell>{r.type}</TableCell>
                  <TableCell className="text-right">{r.severity}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
    </div>
  );
}
