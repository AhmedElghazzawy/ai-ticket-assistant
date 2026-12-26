// Web addresses inside an answer become links. The server already refused any address that is not in
// the official documents (domain/facts.py), and only http(s) is matched.
const ADDRESS = /(https?:\/\/[^\s<>"]*[^\s<>".,;:!?)\]'’”])/;

export function LinkedText({ text }: { text: string }) {
  // split() with a group keeps the matches: every second part is an address.
  return text.split(ADDRESS).map((part, index) =>
    index % 2 === 1 ? (
      <a
        // biome-ignore lint/suspicious/noArrayIndexKey: the parts of one fixed text never move
        key={index}
        href={part}
        target="_blank"
        rel="noopener noreferrer"
        className="break-words underline underline-offset-2"
      >
        {part}
      </a>
    ) : (
      part
    ),
  );
}
