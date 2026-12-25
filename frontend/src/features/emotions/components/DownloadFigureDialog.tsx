import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import { useState } from "react";

import { CheckboxField, FormDialog, SelectField } from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import type { ChartSpec, Figure } from "../figures/chartSpec";
import { renderFigureSvg, type FigureWidth } from "../figures/figureSvg";
import { fitsInCanvas, pngSize, svgToPng } from "../figures/png";

type FigureFormat = "png" | "svg";

const FORMATS: { value: FigureFormat; label: string }[] = [
  { value: "png", label: "PNG, 300 DPI" },
  { value: "svg", label: "SVG, vector" },
];
const WIDTHS: { value: string; label: string }[] = [
  { value: "3.5", label: "Single column, 3.5 in" },
  { value: "7", label: "Double column, 7 in" },
];
const TOO_TALL = "This many charts is too tall for one PNG. Choose fewer charts, or download SVG.";
const NOT_DRAWN = "The figure couldn't be drawn in this browser. Try SVG, or fewer charts.";

/** Lets the browser paint "Preparing…" before the figure is built. */
const nextFrame = () => new Promise((resolve) => setTimeout(resolve, 0));

function save(blob: Blob, fileName: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = fileName;
  link.click();
  // After the click has handed the file to the browser.
  setTimeout(() => URL.revokeObjectURL(url), 0);
}

type DownloadFigureDialogProps = {
  /** The charts on screen, in their order; all are ticked to start with. */
  charts: ChartSpec[];
  /** The figure of the ticked charts, with or without the run's details. */
  figureOf: (charts: ChartSpec[], withDetails: boolean) => Figure;
  /** Without the extension, e.g. "job-12-emotions-over-time-month-author-weighted". */
  fileName: string;
  onClose: () => void;
};

/** Saves the ticked charts, stacked, as one PNG at 300 DPI or one SVG, for a paper. */
function DownloadFigureDialog({ charts, figureOf, fileName, onClose }: DownloadFigureDialogProps) {
  const [ticked, setTicked] = useState<string[]>(() => charts.map((chart) => chart.key));
  const [format, setFormat] = useState<FigureFormat>("png");
  const [width, setWidth] = useState<FigureWidth>(3.5);
  const [withDetails, setWithDetails] = useState(true);
  const [preparing, setPreparing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const chosen = charts.filter((chart) => ticked.includes(chart.key));

  async function download() {
    setError(null);
    setPreparing(true);
    try {
      await nextFrame();
      const { svg, heightPoints } = renderFigureSvg(figureOf(chosen, withDetails), width);
      if (format === "svg") {
        save(new Blob([svg], { type: "image/svg+xml" }), `${fileName}.svg`);
        onClose();
        return;
      }
      const size = pngSize(width, heightPoints);
      if (!fitsInCanvas(size)) {
        setError(TOO_TALL);
        return;
      }
      save(await svgToPng(svg, size), `${fileName}.png`);
      onClose();
    } catch {
      setError(NOT_DRAWN);
    } finally {
      setPreparing(false);
    }
  }

  const toggle = (key: string, checked: boolean) =>
    setTicked((current) =>
      checked ? [...current, key] : current.filter((other) => other !== key),
    );
  const count = `${chosen.length} ${chosen.length === 1 ? "chart" : "charts"}`;

  return (
    <FormDialog
      open
      title="Download figure"
      description="The charts as they are on screen, stacked in one file, with one legend."
      confirmLabel={preparing ? `Preparing… (${count})` : `Download ${format.toUpperCase()}`}
      confirmDisabled={chosen.length === 0 || preparing}
      onConfirm={download}
      onCancel={onClose}
    >
      {charts.length > 1 && (
        <Box
          role="group"
          aria-label="Charts"
          sx={{ display: "flex", flexDirection: "column", gap: tokens.space.xs }}
        >
          <Typography variant="bodyStrong" component="span">
            Charts
          </Typography>
          <Box sx={{ display: "flex", flexWrap: "wrap", columnGap: tokens.space.md }}>
            {charts.map((chart) => (
              <CheckboxField
                key={chart.key}
                label={chart.title}
                checked={ticked.includes(chart.key)}
                onChange={(checked) => toggle(chart.key, checked)}
              />
            ))}
          </Box>
        </Box>
      )}
      <SelectField
        label="Format"
        value={format}
        options={FORMATS}
        onChange={(value) => setFormat(value as FigureFormat)}
      />
      <SelectField
        label="Width"
        value={String(width)}
        options={WIDTHS}
        onChange={(value) => setWidth(Number(value) as FigureWidth)}
      />
      <CheckboxField
        label="Include run details: the run, its dates, resolution and rules"
        checked={withDetails}
        onChange={setWithDetails}
      />
      <Typography
        variant="small"
        role={error ? "alert" : undefined}
        sx={{ color: error ? "error.main" : "text.secondary" }}
      >
        {error ?? `${count}, stacked.`}
      </Typography>
    </FormDialog>
  );
}

/** What a figure holds, and the button that opens the dialog to save it. */
export function DownloadFigure(props: Omit<DownloadFigureDialogProps, "onClose">) {
  const [isOpen, setIsOpen] = useState(false);
  return (
    <Box
      sx={{
        display: "flex",
        flexWrap: "wrap",
        alignItems: "center",
        justifyContent: "space-between",
        gap: tokens.space.sm,
      }}
    >
      <Box>
        <Typography variant="bodyStrong" component="p">
          Download figure
        </Typography>
        <Typography variant="small" sx={{ color: "text.secondary" }}>
          The charts shown, as a PNG at 300 DPI or an SVG, ready for a paper.
        </Typography>
      </Box>
      <Button variant="outlined" onClick={() => setIsOpen(true)}>
        Download figure
      </Button>
      {isOpen && <DownloadFigureDialog {...props} onClose={() => setIsOpen(false)} />}
    </Box>
  );
}
