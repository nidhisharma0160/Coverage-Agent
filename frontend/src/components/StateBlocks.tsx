export function LoadingState({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="stateBlock" role="status" aria-live="polite">
      {label}
    </div>
  );
}

export function EmptyState({
  label = "No cases found.",
}: {
  label?: string;
}) {
  return <div className="stateBlock">{label}</div>;
}

export function ErrorState({ message }: { message: string }) {
  return (
    <div className="stateBlock stateBlockError" role="alert">
      {message}
    </div>
  );
}
