"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useId, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { LogoMark, Wordmark } from "./Logo";

const LINKS = [
  { href: "/#product", label: "Product" },
  { href: "/#how-it-works", label: "How It Works" },
  { href: "/demo", label: "Agent Demo" },
];

const ease = [0.22, 1, 0.36, 1] as const;

export function NavBar() {
  const [open, setOpen] = useState(false);
  const panelId = useId();
  const toggleRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const pathname = usePathname();

  // Close on route change (a link inside the menu was followed).
  const [lastPath, setLastPath] = useState(pathname);
  if (pathname !== lastPath) {
    setLastPath(pathname);
    setOpen(false);
  }

  useEffect(() => {
    if (!open) return undefined;
    document.body.style.overflow = "hidden";
    // The menu covers the page, so make everything else inert (unfocusable
    // and hidden from screen readers) until it closes.
    const header = panelRef.current?.closest("header");
    const others = [...document.body.children].filter(
      (el): el is HTMLElement => el instanceof HTMLElement && el !== header && !el.contains(header ?? null),
    );
    others.forEach((el) => (el.inert = true));
    panelRef.current?.querySelector<HTMLElement>("a")?.focus();

    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false);
        toggleRef.current?.focus();
        return;
      }
      // Keep Tab inside the open menu + its toggle: the panel covers the
      // page, so focus must not move to content hidden underneath it.
      if (e.key === "Tab" && panelRef.current) {
        const items = [
          toggleRef.current,
          ...panelRef.current.querySelectorAll<HTMLElement>("a"),
        ].filter(Boolean) as HTMLElement[];
        const first = items[0];
        const last = items[items.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    };
    const onResize = () => {
      if (window.innerWidth > 760) setOpen(false);
    };
    document.addEventListener("keydown", onKey);
    window.addEventListener("resize", onResize);
    return () => {
      document.body.style.overflow = "";
      others.forEach((el) => (el.inert = false));
      document.removeEventListener("keydown", onKey);
      window.removeEventListener("resize", onResize);
    };
  }, [open]);

  return (
    <header className={"navBar" + (open ? " navBarOpen" : "")}>
      <nav className="navInner" aria-label="Primary">
        <Link href="/" className="navWordmark">
          <LogoMark className="navLogoMark" />
          <Wordmark />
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
        <button
          ref={toggleRef}
          type="button"
          className="navToggle"
          aria-expanded={open}
          aria-controls={panelId}
          aria-label={open ? "Close menu" : "Open menu"}
          onClick={() => setOpen((o) => !o)}
        >
          <motion.span
            className="navToggleBar"
            animate={open ? { y: 4, rotate: 45 } : { y: 0, rotate: 0 }}
            transition={{ duration: 0.35, ease }}
          />
          <motion.span
            className="navToggleBar"
            animate={open ? { y: -4, rotate: -45 } : { y: 0, rotate: 0 }}
            transition={{ duration: 0.35, ease }}
          />
        </button>
      </nav>

      <AnimatePresence>
        {open && (
          <motion.div
            ref={panelRef}
            id={panelId}
            className="navMenu"
            initial={{ opacity: 0, y: -16 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -12 }}
            transition={{ duration: 0.4, ease }}
          >
            <ul className="navMenuLinks">
              {[...LINKS, { href: "/dashboard", label: "Dashboard" }].map((link, i) => (
                <motion.li
                  key={link.href}
                  initial={{ opacity: 0, y: 18 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.5, ease, delay: 0.06 + i * 0.06 }}
                >
                  <Link
                    href={link.href}
                    className={
                      "navMenuLink" + (link.href === "/dashboard" ? " navMenuLinkPrimary" : "")
                    }
                    onClick={() => setOpen(false)}
                  >
                    {link.label}
                    <span aria-hidden="true">→</span>
                  </Link>
                </motion.li>
              ))}
            </ul>
            <p className="navMenuNote">
              Prototype · all case data is synthetic
            </p>
          </motion.div>
        )}
      </AnimatePresence>
    </header>
  );
}
