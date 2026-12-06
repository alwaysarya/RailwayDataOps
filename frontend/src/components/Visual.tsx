import type { CSSProperties, ReactNode } from 'react';

type VisualBandProps = {
  src: string;
  /**
   * Describe the artwork for assistive tech. Pass an empty string when the band
   * is purely decorative and the adjacent heading already conveys the meaning.
   */
  alt?: string;
  kicker?: string;
  title: string;
  text?: string;
  children?: ReactNode;
  className?: string;
  /** CSS object-position for the artwork, e.g. 'center 40%'. */
  position?: string;
  /** Rendered at the right edge on wide screens. */
  aside?: ReactNode;
};

/**
 * Full-width editorial band: original vector artwork, a controlled dark scrim
 * and live HTML copy on top. Text stays real and selectable, so the artwork is
 * never the only carrier of information.
 */
export function VisualBand({
  src,
  alt = '',
  kicker,
  title,
  text,
  children,
  className,
  position,
  aside,
}: VisualBandProps) {
  return (
    <section
      className={`visual-band${className ? ` ${className}` : ''}`}
      style={position ? ({ '--vb-pos': position } as CSSProperties) : undefined}
    >
      <img
        className="vb-img"
        src={src}
        alt={alt}
        width={1200}
        height={700}
        loading="lazy"
        decoding="async"
        aria-hidden={alt ? undefined : true}
      />
      <span className="vb-scrim" aria-hidden="true" />
      <span className="vb-grid" aria-hidden="true" />
      <div className="vb-body">
        {kicker && <span className="vb-tag">{kicker}</span>}
        <h2 className="vb-title">{title}</h2>
        {text && <p className="vb-text">{text}</p>}
        {children}
      </div>
      {aside && <div className="vb-aside">{aside}</div>}
    </section>
  );
}

type AssetFigureProps = {
  src: string;
  alt: string;
  caption?: string;
  className?: string;
  /** CSS aspect-ratio, e.g. '16 / 9'. */
  ratio?: string;
};

/** Framed artwork with an optional caption, used where the image is content. */
export function AssetFigure({ src, alt, caption, className, ratio }: AssetFigureProps) {
  return (
    <figure className={`asset-figure${className ? ` ${className}` : ''}`} style={ratio ? { aspectRatio: ratio } : undefined}>
      <img src={src} alt={alt} width={1200} height={700} loading="lazy" decoding="async" />
      {caption && <figcaption>{caption}</figcaption>}
    </figure>
  );
}

type VisualTileProps = {
  src: string;
  alt?: string;
  label: string;
  value: string;
  tone?: 'accent' | 'success' | 'warning' | 'danger';
};

/** Compact artwork tile used inside metric strips. */
export function VisualTile({ src, alt = '', label, value, tone = 'accent' }: VisualTileProps) {
  return (
    <div className={`visual-tile tone-${tone}`}>
      <img src={src} alt={alt} width={1200} height={700} loading="lazy" decoding="async" aria-hidden={alt ? undefined : true} />
      <span className="vt-scrim" aria-hidden="true" />
      <div className="vt-body">
        <span className="vt-label">{label}</span>
        <span className="vt-value">{value}</span>
      </div>
    </div>
  );
}
