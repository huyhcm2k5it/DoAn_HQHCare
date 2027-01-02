import type { HTMLAttributes } from 'react';

export function Card({
  padded = true,
  interactive = false,
  className = '',
  ...props
}: HTMLAttributes<HTMLDivElement> & {
  padded?: boolean;
  interactive?: boolean;
}) {
  const classes = [
    'hqh-card',
    padded ? 'hqh-card--padded' : '',
    interactive ? 'hqh-card--interactive' : '',
    className,
  ]
    .filter(Boolean)
    .join(' ');
  return <div className={classes} {...props} />;
}
