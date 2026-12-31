import { useEffect, useId, useRef, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import {
  Check,
  ChevronDown,
  FlaskConical,
  LayoutDashboard,
  LayoutGrid,
  Pill,
  Receipt,
  Users,
} from 'lucide-react';
import type { WebSession } from './runtime';
import { staffWorkspaces } from './sessionHome';
import './workspaceSwitcher.css';

const icons = {
  '/staff/summary': LayoutDashboard,
  '/staff/reception': Users,
  '/staff/diagnostic': FlaskConical,
  '/staff/cashier': Receipt,
  '/staff/pharmacy': Pill,
};

export function WorkspaceSwitcher({
  session,
  adminWorkspace,
}: {
  session?: WebSession;
  adminWorkspace: boolean;
}) {
  const { pathname } = useLocation();
  const choices = staffWorkspaces(session);
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const id = useId();
  useEffect(() => {
    if (!open) return;
    function dismiss(event: Event) {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener('pointerdown', dismiss);
    document.addEventListener('focusin', dismiss);
    return () => {
      document.removeEventListener('pointerdown', dismiss);
      document.removeEventListener('focusin', dismiss);
    };
  }, [open]);
  if (choices.length < 2) return null;
  return (
    <div
      ref={root}
      className="workspace-switcher"
      onKeyDown={(event) => {
        if (open && event.key === 'Escape') {
          setOpen(false);
          trigger.current?.focus();
        }
      }}
    >
      <button
        ref={trigger}
        type="button"
        aria-expanded={open}
        aria-controls={open ? id : undefined}
        aria-label="Chuyển không gian làm việc"
        title="Chuyển không gian làm việc"
        onClick={() => setOpen((value) => !value)}
      >
        <LayoutGrid size={17} aria-hidden="true" />
        <span>Chuyển không gian làm việc</span>
        <ChevronDown size={15} aria-hidden="true" />
      </button>
      {open && (
        <nav id={id} aria-label="Không gian làm việc">
          <strong>Không gian làm việc</strong>
          {choices.map(({ path, label }) => {
            const active =
              path === '/staff/summary'
                ? adminWorkspace
                : pathname === path || pathname.startsWith(path + '/');
            const Icon = icons[path];
            return (
              <Link
                key={path}
                to={path}
                aria-current={active ? 'location' : undefined}
                onClick={() => setOpen(false)}
              >
                <Icon size={18} aria-hidden="true" />
                {label}
                {active && <Check size={16} aria-hidden="true" />}
              </Link>
            );
          })}
        </nav>
      )}
    </div>
  );
}
