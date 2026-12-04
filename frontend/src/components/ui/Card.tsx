import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { Maximize2, X } from "lucide-react";
import { ExpandedContext } from "./expandContext";

export function Card({
    title,
    subtitle,
    actions,
    children,
    className = "",
    bodyClassName = "px-5 pb-4 pt-3",
    expandable = true,
}: {
    title?: string;
    subtitle?: string;
    actions?: ReactNode;
    children: ReactNode;
    className?: string;
    bodyClassName?: string;
    expandable?: boolean;
}) {
    const [expanded, setExpanded] = useState(false);
    const [placeholderH, setPlaceholderH] = useState(0);
    const ref = useRef<HTMLElement>(null);

    const canExpand = expandable && !!title;

    const open = () => {
        setPlaceholderH(ref.current?.offsetHeight ?? 0);
        setExpanded(true);
    };

    useEffect(() => {
        if (!expanded) return;
        const onKey = (e: KeyboardEvent) => e.key === "Escape" && setExpanded(false);
        window.addEventListener("keydown", onKey);
        return () => window.removeEventListener("keydown", onKey);
    }, [expanded]);

    return (
        <>
            {expanded && (
                <>
                    <div className={className} style={{ height: placeholderH }} aria-hidden />
                    <div className="fixed inset-0 z-40 bg-black/50" onClick={() => setExpanded(false)} />
                </>
            )}

            <section
                ref={ref}
                role={expanded ? "dialog" : undefined}
                aria-modal={expanded || undefined}
                aria-label={expanded ? title : undefined}
                className={
                    expanded
                        ? "fixed inset-4 z-50 flex min-w-0 flex-col rounded-2xl border border-border bg-surface shadow-2xl"
                        : `flex min-w-0 flex-col rounded-2xl border border-border bg-surface ${className}`
                }
            >
                {(title || actions) && (
                    <header className="flex items-start justify-between gap-3 px-5 pt-4">
                        <div className="min-w-0 flex-1">
                            {title && <h2 className="text-[15px] font-semibold leading-tight">{title}</h2>}
                            {subtitle && (
                                <p className={`mt-0.5 text-xs text-muted ${expanded ? "" : "truncate"}`}>{subtitle}</p>
                            )}
                        </div>
                        <div className="flex shrink-0 items-center gap-2">
                            {actions}
                            {canExpand &&
                                (expanded ? (
                                    <button
                                        onClick={() => setExpanded(false)}
                                        aria-label="Close full screen"
                                        title="Close (Esc)"
                                        className="rounded-full p-2 text-muted transition-colors hover:bg-gray-100 hover:text-ink"
                                    >
                                        <X size={18} />
                                    </button>
                                ) : (
                                    <button
                                        onClick={open}
                                        aria-label="Expand to full screen"
                                        title="Expand"
                                        className="rounded-full p-2 text-muted transition-colors hover:bg-gray-100 hover:text-ink"
                                    >
                                        <Maximize2 size={15} />
                                    </button>
                                ))}
                        </div>
                    </header>
                )}
                <div
                    className={
                        expanded
                            ? "expanded-body flex min-h-0 flex-1 flex-col overflow-auto px-5 pb-4 pt-3"
                            : `min-h-0 flex-1 ${bodyClassName}`
                    }
                >
                    <ExpandedContext.Provider value={expanded}>{children}</ExpandedContext.Provider>
                </div>
            </section>
        </>
    );
}