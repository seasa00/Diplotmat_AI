import type { ComponentProps, ReactNode } from "react";

type FieldProps = { id: string; label: string; error?: string; hint?: ReactNode; children: ReactNode };

export function Field({ id, label, error, hint, children }: FieldProps) {
  return (
    <div className="field">
      <label className="field-label" htmlFor={id}>{label}</label>
      {children}
      <span className={error ? "field-error" : "field-hint"}>{error ?? hint}</span>
    </div>
  );
}

export function TextInput(props: ComponentProps<"input">) { return <input className="control" {...props} />; }
export function TextArea(props: ComponentProps<"textarea">) { return <textarea className="control textarea" {...props} />; }
export function Select(props: ComponentProps<"select">) { return <select className="control select" {...props} />; }
