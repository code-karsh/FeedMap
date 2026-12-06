import { TryForm } from "@/components/try-form";

export default function TryPage() {
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold">Try it on your own reviews</h1>
        <p className="max-w-2xl text-sm text-muted-foreground">
          Paste up to 30 reviews, one per line, in English, Hinglish, romanized Hindi or any Indian
          language. You get the language, an English gloss, the type and the severity. Nothing you
          paste is stored. Limit: 5 requests per visitor per day.
        </p>
      </div>
      <TryForm siteKey={process.env.NEXT_PUBLIC_TURNSTILE_SITE_KEY ?? ""} />
    </div>
  );
}
