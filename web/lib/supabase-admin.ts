import "server-only";
import { createClient } from "@supabase/supabase-js";

// Server-only client with the secret key. Never import this from a client component.
export function adminDb() {
  return createClient(process.env.SUPABASE_URL!, process.env.SUPABASE_SECRET_KEY!);
}
