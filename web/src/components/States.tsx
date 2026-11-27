export function Loading({ label = "Loading" }: { label?: string }) {
  return (
    <div role="status" aria-live="polite" className="mx-auto max-w-7xl px-6 py-24 flex items-center gap-3 text-ink-3">
      <span className="inline-block size-2 rounded-full bg-accent motion-safe:animate-pulse" aria-hidden="true" />
      {label}…
    </div>
  );
}

export function ErrorState({ error }: { error: string }) {
  return (
    <div role="alert" className="mx-auto max-w-3xl px-6 py-16">
      <p className="serif text-2xl mb-2">Something didn’t load.</p>
      <p className="text-ink-2 text-sm font-mono">{error}</p>
    </div>
  );
}
