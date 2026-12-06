"use client";

import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

type Props = {
  ticketId: number | null;
  status: "draft" | "approved" | "filed" | null;
  issueUrl: string | null;
  fixedIn: string | null;
};

export function TicketControls({ ticketId, status, issueUrl, fixedIn }: Props) {
  const [token, setToken] = useState("");
  const [version, setVersion] = useState(fixedIn ?? "");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  if (ticketId === null) return null;

  async function send(action: "approve" | "file" | "set_fixed_version") {
    setBusy(true);
    setMessage("");
    const res = await fetch("/api/tickets", {
      method: "POST",
      headers: { "content-type": "application/json", "x-admin-token": token },
      body: JSON.stringify({ ticketId, action, version }),
    });
    const body = await res.json().catch(() => ({}));
    setBusy(false);
    setMessage(res.ok ? "Done. Refresh in a minute to see the update." : (body.error ?? "Failed"));
  }

  return (
    <section className="space-y-3 rounded-md border p-4">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="font-medium">Ticket</h2>
        <Badge variant={status === "filed" ? "default" : "secondary"}>{status}</Badge>
        {issueUrl && (
          <a className="text-sm underline" href={issueUrl} target="_blank" rel="noreferrer">
            GitHub issue
          </a>
        )}
        {fixedIn && <Badge variant="outline">fixed in v{fixedIn}</Badge>}
      </div>
      <p className="text-sm text-muted-foreground">
        Nothing is sent to GitHub until a ticket is approved. Approving, filing and setting the fix
        version need the admin token.
      </p>
      <div className="flex flex-wrap items-center gap-2">
        <input
          type="password"
          placeholder="Admin token"
          value={token}
          onChange={(e) => setToken(e.target.value)}
          className="h-9 rounded-md border bg-background px-3 text-sm"
        />
        <Button size="sm" disabled={busy || !token || status !== "draft"} onClick={() => send("approve")}>
          Approve
        </Button>
        <Button
          size="sm"
          variant="outline"
          disabled={busy || !token || status !== "approved"}
          onClick={() => send("file")}
        >
          File to GitHub
        </Button>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <input
          placeholder="Fix shipped in version, e.g. 4.123.0"
          value={version}
          onChange={(e) => setVersion(e.target.value)}
          className="h-9 w-64 rounded-md border bg-background px-3 text-sm"
        />
        <Button
          size="sm"
          variant="outline"
          disabled={busy || !token || !version}
          onClick={() => send("set_fixed_version")}
        >
          Set fix version
        </Button>
      </div>
      {message && <p className="text-sm">{message}</p>}
    </section>
  );
}
