export function Loading({ what }: { what: string }) {
  return (
    <p role="status" className="py-8 text-soft">
      Loading {what}…
    </p>
  );
}

export function Failed({ text, retry }: { text: string; retry?: () => void }) {
  return (
    <div role="alert" className="my-4 rounded-lg bg-chilli-tint p-4">
      <p>{text}</p>
      {retry && (
        <button type="button" className="button-plain mt-3" onClick={retry}>
          Try again
        </button>
      )}
    </div>
  );
}
