import { createClient } from "@supabase/supabase-js";

// Read-only client for pages. Uses the publishable key; RLS only allows SELECT.
export const supabase = createClient(
  process.env.NEXT_PUBLIC_SUPABASE_URL!,
  process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY!,
);
