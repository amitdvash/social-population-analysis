// The backend's largest page (shared/schemas.py MAX_PAGE_SIZE).
const PAGE_SIZE = 100;

type Page<Item> = { items: Item[]; total: number };

/** Asks for page 1, 2, ... of a `Page[T]` endpoint until it has every item. */
export async function fetchAllPages<Item extends { id: number }>(
  fetchPage: (page: number, pageSize: number) => Promise<Page<Item>>,
): Promise<Item[]> {
  const all: Item[] = [];
  for (let page = 1; ; page++) {
    const result = await fetchPage(page, PAGE_SIZE);
    // An item created between two requests pushes a row from one page onto the next.
    all.push(...result.items.filter((item) => !all.some((known) => known.id === item.id)));
    if (all.length >= result.total || result.items.length === 0) return all;
  }
}
