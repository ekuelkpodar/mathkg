import { useEffect, useRef, useState, type ReactNode } from "react";

/** Adds .is-visible when scrolled into view (CSS handles motion and reduced-motion). */
export function useInView<T extends Element>(threshold = 0.25): [React.RefObject<T | null>, boolean] {
  const ref = useRef<T>(null);
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    if (!ref.current || seen) return;
    const io = new IntersectionObserver(([e]) => e.isIntersecting && setSeen(true), { threshold });
    io.observe(ref.current);
    return () => io.disconnect();
  }, [seen, threshold]);
  return [ref, seen];
}

export default function Reveal({ children, className = "" }: { children: ReactNode; className?: string }) {
  const [ref, seen] = useInView<HTMLDivElement>(0.15);
  return <div ref={ref} className={`reveal ${seen ? "is-visible" : ""} ${className}`}>{children}</div>;
}
