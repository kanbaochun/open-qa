const TRAILING_URL_PUNCTUATION = "）)]}，。；、！？,.!?;:";
const URL_PATTERN = /https?:\/\/[^\s<>"'`]+/g;

function trimTrailingUrlPunctuation(url: string): string {
  let cleanUrl = url;
  while (cleanUrl && TRAILING_URL_PUNCTUATION.includes(cleanUrl.slice(-1))) {
    cleanUrl = cleanUrl.slice(0, -1);
  }
  return cleanUrl;
}

function normalizeTextUrls(text: string): string {
  return text.replace(URL_PATTERN, (rawUrl, offset: number, source: string) => {
    const cleanUrl = trimTrailingUrlPunctuation(rawUrl);
    if (!cleanUrl) return rawUrl;

    const previous = source.slice(Math.max(0, offset - 2), offset);
    const following = source.slice(offset + rawUrl.length, offset + rawUrl.length + 2);
    const previousCharacter = source[offset - 1] || "";

    // Keep existing Markdown links, autolinks and HTML attributes unchanged.
    if (
      previous.endsWith("](")
      || previousCharacter === "<"
      || previousCharacter === '"'
      || previousCharacter === "'"
      || previousCharacter === "="
      || (previousCharacter === "[" && following.startsWith("]("))
    ) {
      return rawUrl;
    }

    const trailing = rawUrl.slice(cleanUrl.length);
    return `[${cleanUrl}](${cleanUrl})${trailing}`;
  });
}

function normalizeInlineCodeAware(line: string): string {
  return line
    .split(/(`+[^`]*`+)/g)
    .map((segment) => (segment.startsWith("`") ? segment : normalizeTextUrls(segment)))
    .join("");
}

/** Convert bare URLs to stable Markdown links without touching code or existing links. */
export function normalizeMarkdownLinks(markdown: string): string {
  let fenceMarker = "";
  return markdown
    .split("\n")
    .map((line) => {
      const fence = line.match(/^\s*(```|~~~)/)?.[1] || "";
      if (fence) {
        if (!fenceMarker) fenceMarker = fence;
        else if (fence === fenceMarker) fenceMarker = "";
        return line;
      }
      return fenceMarker ? line : normalizeInlineCodeAware(line);
    })
    .join("\n");
}
