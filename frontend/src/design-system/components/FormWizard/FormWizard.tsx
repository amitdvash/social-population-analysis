import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Step from "@mui/material/Step";
import type { StepIconProps } from "@mui/material/StepIcon";
import StepConnector from "@mui/material/StepConnector";
import StepLabel from "@mui/material/StepLabel";
import Stepper from "@mui/material/Stepper";
import SvgIcon from "@mui/material/SvgIcon";
import Typography from "@mui/material/Typography";
import { useState } from "react";

import { tokens } from "../../theme";
import { LoadingState } from "../LoadingState/LoadingState";

const STEP_ICON_SIZE = 28;
const STEP_CONNECTOR_WIDTH = 80;

export type WizardStep = {
  label: string;
  content: React.ReactNode;
  /** Next is disabled until this is true. */
  isValid: boolean;
};

export type FormWizardProps = {
  steps: WizardStep[];
  onCancel: () => void;
  onFinish: () => void | Promise<void>;
  /** Says what the last step does, e.g. "Upload dataset". */
  finishLabel: string;
};

function WizardStepIcon({ active, completed, icon }: StepIconProps) {
  const upcoming = !active && !completed;
  return (
    <Box
      sx={{
        width: STEP_ICON_SIZE,
        height: STEP_ICON_SIZE,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        borderRadius: tokens.radius.pill,
        border: 1,
        borderColor: upcoming ? tokens.color.border : "transparent",
        color: completed ? tokens.color.success : upcoming ? "text.secondary" : "text.primary",
        bgcolor: completed ? tokens.color.successTint : active ? "primary.main" : "transparent",
        typography: "bodyStrong",
      }}
    >
      {completed ? (
        <SvgIcon aria-hidden sx={{ fontSize: 18 }}>
          <path d="M9 16.17 4.83 12l-1.42 1.41L9 19 21 7l-1.41-1.41z" />
        </SvgIcon>
      ) : (
        icon
      )}
    </Box>
  );
}

/**
 * A multi-step form: a stepper, the current step in a card, and Back / Cancel / Next.
 * Nothing is saved before `onFinish`; the page keeps the form values, the wizard keeps
 * only which step is current.
 */
export function FormWizard({ steps, onCancel, onFinish, finishLabel }: FormWizardProps) {
  const [current, setCurrent] = useState(0);
  const [isFinishing, setIsFinishing] = useState(false);

  const isLast = current === steps.length - 1;

  async function handleNext() {
    if (!isLast) {
      setCurrent(current + 1);
      return;
    }
    setIsFinishing(true);
    try {
      await onFinish();
    } finally {
      setIsFinishing(false);
    }
  }

  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: tokens.space.lg }}>
      <Stepper
        activeStep={current}
        connector={
          <StepConnector
            sx={{
              flex: "none",
              width: STEP_CONNECTOR_WIDTH,
              mx: tokens.space.md,
              "& .MuiStepConnector-line": {
                borderTopWidth: 2,
                borderColor: tokens.color.surfaceSecondary,
              },
            }}
          />
        }
      >
        {steps.map((step, index) => (
          <Step
            key={step.label}
            aria-current={index === current ? "step" : undefined}
            sx={{ px: 0, flex: "none" }}
          >
            <StepLabel slots={{ stepIcon: WizardStepIcon }}>
              <Typography
                variant={index === current ? "bodyStrong" : "body"}
                component="span"
                sx={{ color: index > current ? "text.secondary" : "text.primary" }}
              >
                {step.label}
              </Typography>
            </StepLabel>
          </Step>
        ))}
      </Stepper>

      <Box
        sx={{
          p: tokens.space.lg,
          border: 1,
          borderColor: tokens.color.border,
          borderRadius: tokens.radius.md,
        }}
      >
        {isFinishing ? <LoadingState /> : steps[current].content}
      </Box>

      <Box sx={{ display: "flex", alignItems: "center", gap: tokens.space.sm }}>
        {current > 0 && (
          <Button variant="outlined" disabled={isFinishing} onClick={() => setCurrent(current - 1)}>
            Back
          </Button>
        )}
        <Box sx={{ ml: "auto", display: "flex", gap: tokens.space.sm }}>
          <Button variant="text" disabled={isFinishing} onClick={onCancel}>
            Cancel
          </Button>
          <Button
            variant="contained"
            disabled={!steps[current].isValid || isFinishing}
            onClick={handleNext}
          >
            {isLast ? finishLabel : "Next"}
          </Button>
        </Box>
      </Box>
    </Box>
  );
}
