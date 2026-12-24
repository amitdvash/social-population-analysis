import SvgIcon, { type SvgIconProps } from "@mui/material/SvgIcon";

/** The logo mark: two linked groups of people, drawn in the current text colour. */
export function LinkedGroupsMark(props: SvgIconProps) {
  return (
    <SvgIcon aria-hidden viewBox="0 0 512 512" {...props}>
      <path
        d="M96 404Q170 438 244 404Q230 318 170 276Q110 318 96 404ZM416 108Q342 74 268 108Q282 194 342 236Q402 194 416 108ZM170 276C228 194 284 318 342 236"
        fill="none"
        stroke="currentColor"
        strokeWidth={36}
        strokeLinejoin="round"
      />
      <circle cx={96} cy={404} r={44} />
      <circle cx={244} cy={404} r={44} />
      <circle cx={170} cy={276} r={44} />
      <circle cx={416} cy={108} r={44} />
      <circle cx={268} cy={108} r={44} />
      <circle cx={342} cy={236} r={44} />
    </SvgIcon>
  );
}
