import Box from "@mui/material/Box";

import { CheckboxField, SelectField, TextInputField } from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { formatCount } from "../../../shared/format";
import { WHOLE_GROUP, type AuthorGroup, type GroupPick } from "../authorsToScore";

export type AuthorsToScoreFieldProps = {
  /** Empty until a dataset is chosen. */
  groups: AuthorGroup[];
  everyone: boolean;
  onEveryoneChange: (everyone: boolean) => void;
  picks: Record<string, GroupPick>;
  onPickChange: (key: string, pick: GroupPick) => void;
  /** By group key. */
  errors: Record<string, string>;
};

/**
 * The run form's "Authors to score": every author, or per population whether it is scored and
 * how many of its authors. A dataset without populations offers a sample of all its authors.
 */
export function AuthorsToScoreField({
  groups,
  everyone,
  onEveryoneChange,
  picks,
  onPickChange,
  errors,
}: AuthorsToScoreFieldProps) {
  const named = groups.some((group) => group.population !== null);
  const allAuthors = groups.reduce((total, group) => total + group.authors, 0);

  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: tokens.space.md }}>
      <SelectField
        label="Authors to score"
        disabled={groups.length === 0}
        value={everyone ? "all" : "some"}
        onChange={(value) => onEveryoneChange(value === "all")}
        helperText={
          everyone
            ? "Or some of the populations, or a random sample of authors."
            : "Leave a field empty to score all of its authors. A number scores a random sample, saved with the run, so a resume or a repeat scores the same authors."
        }
        options={[
          {
            value: "all",
            label: groups.length === 0 ? "All authors" : `All authors (${formatCount(allAuthors)})`,
          },
          { value: "some", label: named ? "Choose per population" : "A random sample" },
        ]}
      />
      {!everyone &&
        groups.map((group) => {
          const pick = picks[group.key] ?? WHOLE_GROUP;
          const field = (
            <TextInputField
              label={named ? `How many of ${group.label}` : "How many authors"}
              type="number"
              placeholder={`All ${formatCount(group.authors)}`}
              value={pick.count}
              onChange={(count) => onPickChange(group.key, { ...pick, count })}
              error={errors[group.key]}
            />
          );
          if (!named) return <Box key={group.key}>{field}</Box>;
          return (
            <Box key={group.key}>
              <CheckboxField
                label={`${group.label} · ${formatCount(group.authors)} authors`}
                checked={pick.checked}
                onChange={(checked) => onPickChange(group.key, { ...pick, checked })}
              />
              {pick.checked && <Box sx={{ pl: tokens.space.xl }}>{field}</Box>}
            </Box>
          );
        })}
    </Box>
  );
}
