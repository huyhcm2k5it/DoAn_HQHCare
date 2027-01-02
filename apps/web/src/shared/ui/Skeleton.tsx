import type { CSSProperties } from 'react';

export function Skeleton({
  width = '100%',
  height = 14,
  style,
  className = '',
}: {
  width?: number | string;
  height?: number | string;
  style?: CSSProperties;
  className?: string;
}) {
  return (
    <span
      className={`hqh-skeleton ${className}`.trim()}
      aria-hidden="true"
      style={{ width, height, ...style }}
    />
  );
}
