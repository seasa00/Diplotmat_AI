import type { ComponentProps, ReactNode } from "react";

type FieldProps = { id: string; label: string; error?: string; hint?: ReactNode; required?: boolean; children: ReactNode };

export function Field({ id, label, error, hint, required = false, children }: FieldProps) {
  return (
    <div className="field">
      <div className="field-label-row"><label className="field-label" htmlFor={id} data-required={required || undefined}>{label}</label></div>
      {children}
      <span className={error ? "field-error" : "field-hint"} id={`${id}-hint`} aria-live={error ? "assertive" : undefined}>{error ?? hint}</span>
    </div>
  );
}

export function TextInput(props: ComponentProps<"input">) { return <input className="control" {...props} />; }
export function TextArea(props: ComponentProps<"textarea">) { return <textarea className="control textarea" {...props} />; }
export function Select(props: ComponentProps<"select">) { return <select className="control select" {...props} />; }
