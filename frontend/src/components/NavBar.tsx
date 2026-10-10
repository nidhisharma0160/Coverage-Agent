import Link from "next/link";

const LINKS = [
  { href: "/#product", label: "Product" },
  { href: "/#how-it-works", label: "How It Works" },
  { href: "/demo", label: "Agent Demo" },
];

export function NavBar() {
  return (
    <header className="navBar">
      <nav className="navInner" aria-label="Primary">
        <Link href="/" className="navWordmark">
          <span className="navWordmarkMark" aria-hidden="true" />
          Coverage Agent
        </Link>
        <ul className="navLinks">
          {LINKS.map((link) => (
            <li key={link.href}>
              <Link href={link.href} className="navLink">
                {link.label}
              </Link>
            </li>
          ))}
          <li>
            <Link href="/dashboard" className="navLink navDashboardLink">
              Dashboard
            </Link>
          </li>
        </ul>
      </nav>
    </header>
  );
}
