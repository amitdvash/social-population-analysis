import Typography from "@mui/material/Typography";

type StepIntroProps = { title: string; description: string };

/** The title and one-line description at the top of each upload step. */
export function StepIntro({ title, description }: StepIntroProps) {
  return (
    <>
      <Typography variant="sectionTitle">{title}</Typography>
      <Typography variant="body" sx={{ color: "text.secondary" }}>
        {description}
      </Typography>
    </>
  );
}
