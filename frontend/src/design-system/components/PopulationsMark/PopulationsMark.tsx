import SvgIcon, { type SvgIconProps } from "@mui/material/SvgIcon";

/** The logo mark: three overlapping populations, drawn in the current text colour. */
export function PopulationsMark(props: SvgIconProps) {
  return (
    <SvgIcon aria-hidden viewBox="0 0 20 20" {...props}>
      <g fill="none" stroke="currentColor" strokeWidth={1.6}>
        <circle cx={7.5} cy={8} r={4.5} />
        <circle cx={12.5} cy={8} r={4.5} />
        <circle cx={10} cy={12.5} r={4.5} />
      </g>
    </SvgIcon>
  );
}
