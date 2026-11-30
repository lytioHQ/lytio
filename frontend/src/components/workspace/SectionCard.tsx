interface Props {
  title: string;
  subtitle?: string;
  children: React.ReactNode;
}

export default function SectionCard({ title, subtitle, children }: Props) {
  return (
    <section className="editorial-card p-6">
      <div className="mb-5">
        <h3 className="text-h3 text-ink">{title}</h3>
        {subtitle && <p className="mt-1 text-caption leading-relaxed text-secondary">{subtitle}</p>}
      </div>
      {children}
    </section>
  );
}
