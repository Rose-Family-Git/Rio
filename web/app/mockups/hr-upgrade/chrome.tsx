import Link from "next/link";
import { ROLES, type RoleId } from "./data";

export function MockBar({
  screen,
  role,
}: {
  screen: string;
  role: RoleId;
}) {
  return (
    <header className="rio-hrm-bar">
      <Link className="rio-hrm-back" href="/mockups/hr-upgrade">
        Mockup index
      </Link>
      <p className="rio-hrm-id">{screen}</p>
      <nav className="rio-hrm-role" aria-label="Role">
        {ROLES.map((item) => (
          <Link key={item.id} href={item.href} aria-current={role === item.id ? "page" : undefined}>
            {item.label}
          </Link>
        ))}
      </nav>
    </header>
  );
}

export function StateNav({
  label,
  items,
}: {
  label: string;
  items: readonly { href: string; label: string; current?: boolean }[];
}) {
  return (
    <nav className="rio-hrm-states" aria-label={label}>
      {items.map((item) => (
        <Link key={item.href} href={item.href} aria-current={item.current ? "page" : undefined}>
          {item.label}
        </Link>
      ))}
    </nav>
  );
}
