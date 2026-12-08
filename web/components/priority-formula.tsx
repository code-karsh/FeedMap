export function PriorityFormula() {
  return (
    <div className="rounded-md border bg-muted/40 p-3 text-sm">
      <p className="font-medium">How the priority score works</p>
      <code className="mt-1 block overflow-x-auto text-xs">
        priority = 0.40 × volume_norm + 0.25 × growth_norm + 0.20 × (5 − avg_rating) / 4 + 0.15 ×
        severity_norm
      </code>
      <p className="mt-1 text-muted-foreground">
        Volume is relative to the app&apos;s biggest theme. Growth compares the last 14 days with the
        14 days before, min-max scaled across the app&apos;s themes, and counts as 0 until an app
        has 28 days of fully scraped reviews. Severity runs 1 to 3.
      </p>
    </div>
  );
}
