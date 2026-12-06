import { createHash } from "node:crypto";
import { GoogleGenAI } from "@google/genai";
import { adminDb } from "@/lib/supabase-admin";
import { DAILY_LIMIT, EXAMPLE, MAX_CHARS, MAX_REVIEWS, SYSTEM, parseResults } from "@/lib/try";

async function turnstileOk(token: string, ip: string): Promise<boolean> {
  const secret = process.env.TURNSTILE_SECRET_KEY;
  if (!secret) return process.env.NODE_ENV === "development"; // only skipped on a dev machine
  const res = await fetch("https://challenges.cloudflare.com/turnstile/v0/siteverify", {
    method: "POST",
    body: new URLSearchParams({ secret, response: token, remoteip: ip }),
  });
  return Boolean((await res.json()).success);
}

export async function POST(req: Request) {
  const body = (await req.json().catch(() => null)) as { reviews?: unknown; token?: unknown } | null;
  const reviews = Array.isArray(body?.reviews)
    ? body.reviews.filter((r): r is string => typeof r === "string").map((r) => r.trim()).filter(Boolean)
    : [];
  if (reviews.length === 0) return Response.json({ error: "Paste at least one review." }, { status: 400 });
  if (reviews.length > MAX_REVIEWS) {
    return Response.json({ error: `At most ${MAX_REVIEWS} reviews per request.` }, { status: 400 });
  }
  if (reviews.some((r) => r.length > MAX_CHARS)) {
    return Response.json({ error: `Each review must be under ${MAX_CHARS} characters.` }, { status: 400 });
  }

  const ip = (req.headers.get("x-forwarded-for") ?? "unknown").split(",")[0].trim();
  if (!(await turnstileOk(typeof body?.token === "string" ? body.token : "", ip))) {
    return Response.json({ error: "Bot check failed. Reload and try again." }, { status: 403 });
  }

  // Per-visitor daily limit. Only a hash of the IP is stored.
  const visitor = createHash("sha256").update(`feedmap:${ip}`).digest("hex").slice(0, 32);
  const day = new Date().toISOString().slice(0, 10);
  const db = adminDb();
  const { data: usage } = await db.from("try_usage").select("requests").eq("visitor", visitor).eq("day", day).maybeSingle();
  if ((usage?.requests ?? 0) >= DAILY_LIMIT) {
    return Response.json({ error: `Limit reached: ${DAILY_LIMIT} requests per day.` }, { status: 429 });
  }
  await db.from("try_usage").upsert({ visitor, day, requests: (usage?.requests ?? 0) + 1 });

  try {
    const ai = new GoogleGenAI({ apiKey: process.env.GEMINI_API_KEY! });
    const resp = await ai.models.generateContent({
      model: process.env.GEMINI_MODEL_FAST!,
      contents: JSON.stringify(reviews.map((text, id) => ({ id, text }))),
      config: { systemInstruction: SYSTEM, responseMimeType: "application/json", temperature: 0 },
    });
    const results = parseResults(resp.text ?? "", reviews.length);
    if (!results) throw new Error("invalid model output");
    return Response.json({ reviews, results });
  } catch {
    // Quota or model trouble: show a saved example instead of an error.
    return Response.json({ fallback: true, ...EXAMPLE });
  }
}
