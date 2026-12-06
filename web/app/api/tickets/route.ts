import { timingSafeEqual } from "node:crypto";
import { revalidatePath } from "next/cache";
import { adminDb } from "@/lib/supabase-admin";

type Body = { ticketId?: number; action?: string; version?: string };

function authorised(req: Request): boolean {
  const expected = process.env.ADMIN_TOKEN;
  if (!expected) return false; // no token configured: nobody can approve or file
  const given = Buffer.from(req.headers.get("x-admin-token") ?? "");
  const want = Buffer.from(expected);
  return given.length === want.length && timingSafeEqual(given, want);
}

export async function POST(req: Request) {
  if (!process.env.ADMIN_TOKEN) {
    return Response.json({ error: "Ticket actions are disabled: ADMIN_TOKEN is not set." }, { status: 503 });
  }
  if (!authorised(req)) return Response.json({ error: "Wrong admin token." }, { status: 401 });

  const { ticketId, action, version } = (await req.json().catch(() => ({}))) as Body;
  if (!Number.isInteger(ticketId)) return Response.json({ error: "ticketId required" }, { status: 400 });

  const db = adminDb();
  const { data: ticket } = await db.from("tickets").select("*").eq("id", ticketId).maybeSingle();
  if (!ticket) return Response.json({ error: "Ticket not found" }, { status: 404 });
  const { data: prd } = await db.from("prds").select("markdown,theme_id").eq("id", ticket.prd_id).single();
  const done = () => {
    if (prd) revalidatePath(`/themes/${prd.theme_id}`);
    revalidatePath("/tracker");
    return Response.json({ ok: true });
  };

  if (action === "approve") {
    if (ticket.status !== "draft") return Response.json({ error: `Ticket is ${ticket.status}` }, { status: 409 });
    await db.from("tickets").update({ status: "approved" }).eq("id", ticketId);
    return done();
  }

  if (action === "set_fixed_version") {
    if (!version || !/^\d+(\.\d+)*$/.test(version)) {
      return Response.json({ error: "Version must look like 4.123.0" }, { status: 400 });
    }
    await db.from("tickets").update({ fixed_in_version: version }).eq("id", ticketId);
    return done();
  }

  if (action === "file") {
    // Same rule as the pipeline: never file without status = approved.
    if (ticket.status !== "approved") {
      return Response.json({ error: `Ticket is ${ticket.status}, not approved` }, { status: 409 });
    }
    if (!process.env.GITHUB_TOKEN || !process.env.GITHUB_TICKETS_REPO) {
      return Response.json({ error: "GitHub is not configured." }, { status: 503 });
    }
    const { data: theme } = await db.from("themes").select("name").eq("id", prd!.theme_id).single();
    const res = await fetch(`https://api.github.com/repos/${process.env.GITHUB_TICKETS_REPO}/issues`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${process.env.GITHUB_TOKEN}`,
        Accept: "application/vnd.github+json",
      },
      body: JSON.stringify({ title: theme!.name, body: prd!.markdown }),
    });
    if (!res.ok) return Response.json({ error: `GitHub returned ${res.status}` }, { status: 502 });
    const issue = (await res.json()) as { html_url: string };
    await db.from("tickets").update({ status: "filed", github_issue_url: issue.html_url }).eq("id", ticketId);
    return done();
  }

  return Response.json({ error: "Unknown action" }, { status: 400 });
}
