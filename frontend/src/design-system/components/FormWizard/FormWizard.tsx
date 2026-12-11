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
import { ErrorState } from "../ErrorState/ErrorState";
import { LoadingState } from "../LoadingState/LoadingState";

const STEP_ICON_SIZE = 28;
const STEP_CONNECTOR_WIDTH = 80;

export type WizardStep = {
  label: string;
  content: React.ReactNode;
  /** Next is disabled until this is true. */
  isValid: boolean;
  /**
   * Saves when leaving this step, e.g. an upload whose result the next step shows. Next is
   * named `label`; once `run` succeeds, Back and Cancel are gone, since the data is saved.
   */
  submit?: { label: string; run: () => Promise<void> };
};

export type FormWizardProps = {
  steps: WizardStep[];
  onCancel: () => void;
  /**
   * Throwing or rejecting shows a generic "Couldn't finish" message. To tell the user
   * something specific (e.g. a validation error), handle it inside `onFinish`.
   */
  onFinish: () => void | Promise<void>;
  /** Says what the last step does, e.g. "Upload dataset". */
  finishLabel: string;
  /**
   * What to tell the user about a failed `submit` or `onFinish` that trying again won't fix,
   * e.g. the API's message for a name that is taken; it shows no Try again, and Back leads
   * to the entry to change. `undefined` keeps the generic message and Try again.
   */
  describeError?: (error: unknown) => string | undefined;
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
        borderColor: upcoming ? "divider" : "transparent",
        color: completed ? "success.main" : upcoming ? "text.secondary" : "text.primary",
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
 * Nothing is saved before a step's `submit` or `onFinish`; the page keeps the form values,
 * the wizard keeps only which step is current.
 */
export function FormWizard({
  steps,
  onCancel,
  onFinish,
  finishLabel,
  describeError,
}: FormWizardProps) {
  const [requested, setRequested] = useState(0);
  const [isFinishing, setIsFinishing] = useState(false);
  // null while nothing failed; `described` is describeError's answer.
  const [failure, setFailure] = useState<{ described: string | undefined } | null>(null);

  // The page may shorten `steps` while the wizard is on a later step.
  const current = Math.min(requested, steps.length - 1);
  const isLast = current === steps.length - 1;
  const submit = isLast ? { label: finishLabel, run: onFinish } : steps[current].submit;
  const isSubmitted = steps.slice(0, current).some((step) => step.submit);
  // Sending the same entries again would fail the same way; Back clears it.
  const needsChange = failure !== null && failure.described !== undefined;

  async function handleNext() {
    if (!submit) {
      setRequested(current + 1);
      return;
    }
    setFailure(null);
    setIsFinishing(true);
    try {
      await submit.run();
      if (!isLast) setRequested(current + 1);
    } catch (error) {
      setFailure({ described: describeError?.(error) });
    } finally {
      setIsFinishing(false);
    }
  }

  function handleBack() {
    setFailure(null);
    setRequested(current - 1);
  }

  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: tokens.space.lg }}>
      <Stepper
        activeStep={current}
        connector={
          <StepConnector
            sx={{
              flex: "none",
              width: { md: STEP_CONNECTOR_WIDTH },
              mx: { xs: tokens.space.sm, md: tokens.space.md },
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
            key={index}
            aria-current={index === current ? "step" : undefined}
            // On a phone a step after the first grows, so its connector line fills the room
            // the hidden labels leave; MUI puts the connector inside that step.
            sx={{ px: 0, flex: { xs: index > 0 ? 1 : "none", md: "none" } }}
          >
            <StepLabel slots={{ stepIcon: WizardStepIcon }}>
              <Typography
                variant={index === current ? "bodyStrong" : "body"}
                component="span"
                sx={{
                  color: index > current ? "text.secondary" : "text.primary",
                  // A phone has room for one label: the current step's.
                  display: { xs: index === current ? "inline" : "none", md: "inline" },
                }}
              >
                {step.label}
              </Typography>
            </StepLabel>
          </Step>
        ))}
      </Stepper>

      <Box
        sx={{
          p: { xs: tokens.space.md, sm: tokens.space.lg },
          border: 1,
          borderColor: "divider",
          borderRadius: tokens.radius.md,
        }}
      >
        {isFinishing && <LoadingState />}
        {failure && (
          <ErrorState
            title="Couldn't finish"
            description={
              failure.described ??
              "Nothing was saved. Try again; if it keeps failing, tell the team."
            }
            onRetry={failure.described === undefined ? handleNext : undefined}
          />
        )}
        {/* Hidden, not unmounted, so a step's own state survives a failed finish. */}
        <Box hidden={isFinishing || failure !== null}>{steps[current].content}</Box>
      </Box>

      <Box sx={{ display: "flex", alignItems: "center", gap: tokens.space.sm }}>
        {current > 0 && !isSubmitted && (
          <Button variant="outlined" disabled={isFinishing} onClick={handleBack}>
            Back
          </Button>
        )}
        <Box sx={{ ml: "auto", display: "flex", gap: tokens.space.sm }}>
          {!isSubmitted && (
            <Button variant="text" disabled={isFinishing} onClick={onCancel}>
              Cancel
            </Button>
          )}
          <Button
            variant="contained"
            disabled={!steps[current].isValid || isFinishing || needsChange}
            onClick={handleNext}
          >
            {submit?.label ?? "Next"}
          </Button>
        </Box>
      </Box>
    </Box>
  );
}
