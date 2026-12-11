// An error with a "Try again" button: the same request, sent again.
export default function Failed({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <p className="error" role="alert">
      {message}{" "}
      <button type="button" className="secondary retry" onClick={onRetry}>
        Try again
      </button>
    </p>
  );
}
