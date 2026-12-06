import Link from "next/link";

const links = [
  ["/", "Home"],
  ["/compare/1", "Food apps"],
  ["/compare/2", "Investing apps"],
  ["/tracker", "Fix tracker"],
  ["/try", "Try it"],
  ["/evals", "Evals"],
  ["/case-study", "Case study"],
];

export function SiteHeader() {
  return (
    <header className="border-b">
      <nav className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-5 gap-y-2 px-4 py-3 text-sm">
        <Link href="/" className="mr-4 text-base font-semibold">
          Feedmap
        </Link>
        {links.slice(1).map(([href, label]) => (
          <Link key={href} href={href} className="text-muted-foreground hover:text-foreground">
            {label}
          </Link>
        ))}
      </nav>
    </header>
  );
}
