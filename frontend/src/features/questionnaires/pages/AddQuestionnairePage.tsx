import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import { useState } from "react";
import { Link, useNavigate } from "react-router";

import {
  CheckboxField,
  PageHeader,
  SectionCard,
  SelectField,
  TextInputField,
} from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { useProjectId } from "../../../shared/useProjectId";
import { createQuestionnaire, type NewQuestionnaire } from "../api";

// The form's width in the Figma screen.
const FORM_WIDTH = 560;

const SCALES = [
  { min: 0, max: 3, labels: "Not at all … Nearly every day" },
  { min: 0, max: 4, labels: "Never … Very often" },
  { min: 1, max: 5, labels: "Disagree strongly … Agree strongly" },
  { min: 0, max: 6, labels: "Never … Every day" },
];

/** Questionnaire library › New questionnaire: its items, answer scale and scoring rule. */
export function AddQuestionnairePage() {
  const navigate = useNavigate();
  const library = `/projects/${useProjectId()}/questionnaires/library`;
  const [name, setName] = useState("");
  const [measures, setMeasures] = useState("");
  const [scaleIndex, setScaleIndex] = useState("0");
  const [items, setItems] = useState(["", "", ""]);
  const [scoringRule, setScoringRule] = useState<NewQuestionnaire["scoring_rule"]>("sum");
  const [isPublic, setIsPublic] = useState(true);
  const [isSaving, setIsSaving] = useState(false);

  const scale = SCALES[Number(scaleIndex)];
  const filledItems = items.map((item) => item.trim()).filter((item) => item !== "");
  const canSave = name.trim() !== "" && measures.trim() !== "" && filledItems.length > 0;

  function setItem(index: number, text: string) {
    setItems((previous) => previous.map((item, at) => (at === index ? text : item)));
  }

  async function save() {
    setIsSaving(true);
    try {
      await createQuestionnaire({
        name: name.trim(),
        measures: measures.trim(),
        items: filledItems,
        scale_min: scale.min,
        scale_max: scale.max,
        scale_labels: scale.labels,
        scoring_rule: scoringRule,
        is_public: isPublic,
      });
      navigate(library);
    } finally {
      setIsSaving(false);
    }
  }

  return (
    <>
      <PageHeader
        breadcrumbs={[
          { label: "Questionnaire library", to: library },
          { label: "New questionnaire" },
        ]}
        title="Add questionnaire"
        description="Enter the items and the scoring rule exactly as in the validated questionnaire."
      />
      <Box
        sx={{
          width: FORM_WIDTH,
          maxWidth: "100%",
          display: "flex",
          flexDirection: "column",
          gap: tokens.space.lg,
        }}
      >
        <TextInputField label="Name" placeholder="e.g. GAD-7" value={name} onChange={setName} />
        <TextInputField
          label="What it measures"
          placeholder="e.g. Anxiety"
          value={measures}
          onChange={setMeasures}
        />
        <SelectField
          label="Answer scale"
          helperText="The LLM answers each item on this scale."
          value={scaleIndex}
          onChange={setScaleIndex}
          options={SCALES.map((option, index) => ({
            value: String(index),
            label: `${option.min}–${option.max} · ${option.labels}`,
          }))}
        />
        <SectionCard title="Items" description="One line per item, in the original order.">
          {items.map((item, index) => (
            <TextInputField
              key={index}
              label={`Item ${index + 1}`}
              value={item}
              onChange={(text) => setItem(index, text)}
            />
          ))}
          <Box>
            <Button variant="text" onClick={() => setItems((previous) => [...previous, ""])}>
              + Add item
            </Button>
          </Box>
        </SectionCard>
        <SelectField
          label="Scoring rule"
          helperText="Reverse-scored items can be marked per item."
          value={scoringRule}
          onChange={(value) => setScoringRule(value as NewQuestionnaire["scoring_rule"])}
          options={[
            {
              value: "sum",
              label: `Sum of all items (${scale.min * filledItems.length}–${scale.max * filledItems.length})`,
            },
            { value: "mean", label: `Mean of all items (${scale.min}–${scale.max})` },
          ]}
        />
        <CheckboxField
          label="Public: everyone in the lab can use it"
          checked={isPublic}
          onChange={setIsPublic}
        />
        <Box sx={{ display: "flex", justifyContent: "flex-end", gap: tokens.space.sm }}>
          <Button variant="outlined" component={Link} to={library}>
            Cancel
          </Button>
          <Button variant="contained" disabled={!canSave || isSaving} onClick={save}>
            Save questionnaire
          </Button>
        </Box>
      </Box>
    </>
  );
}
