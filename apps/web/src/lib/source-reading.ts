// Presentation only: canonical text and citation offsets remain unchanged.
export function readingBlocks(text: string): { heading: boolean; text: string }[] {
  const blocks: { heading: boolean; text: string }[] = [];
  let paragraph: string[] = [];
  const flush = () => {
    if (paragraph.length) blocks.push({ heading: false, text: paragraph.join("\n") });
    paragraph = [];
  };
  for (const line of text.split("\n")) {
    const value = line.trim();
    if (!value) { flush(); continue; }
    if (value.length <= 100 && /[A-Z]/.test(value) && !/[a-z]/.test(value)) {
      flush();
      blocks.push({ heading: true, text: line });
    } else {
      paragraph.push(line);
    }
  }
  flush();
  return blocks;
}
