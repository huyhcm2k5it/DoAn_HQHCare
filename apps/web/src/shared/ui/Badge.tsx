import type { HTMLAttributes } from 'react';

export type BadgeTone =
  'neutral' | 'primary' | 'info' | 'success' | 'warning' | 'danger' | 'violet';

export function Badge({
  tone = 'neutral',
  dot = false,
  className = '',
  children,
  ...props
}: HTMLAttributes<HTMLSpanElement> & {
  tone?: BadgeTone;
  dot?: boolean;
}) {
  const classes = ['hqh-badge', `hqh-badge--${tone}`, className]
    .filter(Boolean)
    .join(' ');
  return (
    <span className={classes} {...props}>
      {dot && <span className="hqh-badge-dot" aria-hidden="true" />}
      {children}
    </span>
  );
}
