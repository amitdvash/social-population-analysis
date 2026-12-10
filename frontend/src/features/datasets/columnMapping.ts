import type { ColumnMapping } from "./api";

export type FieldSpec<Key extends string> = {
  key: Key;
  label: string;
  required: boolean;
  /** Ends "Choose the column that holds the …" when a required field is empty. */
  holds: string;
  helperText?: string;
};

type AuthorField = "author_id" | "username" | "population";
type PostField = "post_id" | "author_id" | "text" | "created_at" | "lang";

export const AUTHOR_FIELDS: FieldSpec<AuthorField>[] = [
  {
    key: "author_id",
    label: "Author id",
    required: true,
    holds: "author id",
    helperText: "The column that identifies each author.",
  },
  {
    key: "username",
    label: "Username (optional)",
    required: false,
    holds: "username",
    helperText: "Leave empty if the file has no usernames.",
  },
  {
    key: "population",
    label: "Population (optional)",
    required: false,
    holds: "population",
    helperText:
      "Groups authors to compare, e.g. doctor and nurse. Up to 4 values; leave empty for one population.",
  },
];

export const POST_FIELDS: FieldSpec<PostField>[] = [
  {
    key: "post_id",
    label: "Post id",
    required: true,
    holds: "post id",
    helperText: "The column that identifies each post.",
  },
  {
    key: "author_id",
    label: "Author id",
    required: true,
    holds: "author id",
    helperText: "Must match the author id in the authors file.",
  },
  {
    key: "text",
    label: "Text",
    required: true,
    holds: "post's text",
    helperText: "The column with the post's text.",
  },
  { key: "created_at", label: "Timestamp", required: true, holds: "timestamp" },
  {
    key: "lang",
    label: "Language (optional)",
    required: false,
    holds: "language",
    helperText: "The language code of each post, e.g. en.",
  },
];

/** One file's mapping while it is being chosen: "" is a field with no column yet. */
export type FileMappingDraft<Key extends string> = {
  fields: Record<Key, string>;
  /** Ticked extra columns; may include columns since mapped to a field, see `extraColumns`. */
  metadata: string[];
};

export type AuthorsDraft = FileMappingDraft<AuthorField>;
export type PostsDraft = FileMappingDraft<PostField>;

/** Starts each field on the column with the same name, when the file has one. */
export function guessDraft<Key extends string>(
  specs: FieldSpec<Key>[],
  columns: string[],
): FileMappingDraft<Key> {
  const fields = Object.fromEntries(
    specs.map((spec) => [spec.key, columns.includes(spec.key) ? spec.key : ""]),
  ) as Record<Key, string>;
  return { fields, metadata: [] };
}

/** The columns not mapped to a field, which can be kept as extra information. */
export function extraColumns<Key extends string>(
  columns: string[],
  draft: FileMappingDraft<Key>,
): string[] {
  const mapped = Object.values<string>(draft.fields);
  return columns.filter((column) => !mapped.includes(column));
}

export function isDraftComplete<Key extends string>(
  specs: FieldSpec<Key>[],
  draft: FileMappingDraft<Key>,
): boolean {
  return specs.every((spec) => !spec.required || draft.fields[spec.key] !== "");
}

function keptMetadata<Key extends string>(columns: string[], draft: FileMappingDraft<Key>) {
  return extraColumns(columns, draft).filter((column) => draft.metadata.includes(column));
}

/** The mapping the backend expects, from two complete drafts. */
export function toColumnMapping(
  authorColumns: string[],
  authors: AuthorsDraft,
  postColumns: string[],
  posts: PostsDraft,
): ColumnMapping {
  return {
    authors: {
      author_id: authors.fields.author_id,
      username: authors.fields.username || null,
      population: authors.fields.population || null,
      metadata_columns: keptMetadata(authorColumns, authors),
    },
    posts: {
      post_id: posts.fields.post_id,
      author_id: posts.fields.author_id,
      text: posts.fields.text,
      created_at: posts.fields.created_at,
      lang: posts.fields.lang || null,
      metadata_columns: keptMetadata(postColumns, posts),
    },
  };
}
