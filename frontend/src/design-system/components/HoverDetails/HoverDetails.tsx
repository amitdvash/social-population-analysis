import ButtonBase from "@mui/material/ButtonBase";
import ClickAwayListener from "@mui/material/ClickAwayListener";
import Tooltip from "@mui/material/Tooltip";
import { useState } from "react";

import { TOUCH_TARGET_SIZE, tokens } from "../../theme";

const MAX_WIDTH = 380;

let closeLastOpened = () => {};

/** One at a time on a page, so the details of one thing never cover those of another. */
function closeOthers(closeThis: () => void) {
  closeLastOpened();
  closeLastOpened = closeThis;
}

export type HoverDetailsProps = {
  /** What opens: text, or a few lines such as a `KeyValueList`. Nothing to click in it. */
  details: React.ReactNode;
  /** Where it opens when there is room; otherwise above or below. */
  placement?: "left" | "top";
  /** What is always in view. Inline content only, since it is inside a button. */
  children: React.ReactNode;
};

/**
 * Short content that shows more on demand: pointing at it, reaching it with the keyboard or
 * tapping it opens the details. Escape, moving away or a tap elsewhere closes them; after a
 * click or a tap, moving the mouse away does not.
 */
export function HoverDetails({ details, placement = "top", children }: HoverDetailsProps) {
  const [isOpen, setIsOpen] = useState(false);
  // Opened by a click or a tap. Phones also send mouse events, which must not close it again.
  const [isPinned, setIsPinned] = useState(false);

  function close() {
    setIsOpen(false);
    setIsPinned(false);
  }

  function open() {
    closeOthers(close);
    setIsOpen(true);
  }

  function pin() {
    open();
    setIsPinned(true);
  }

  return (
    <ClickAwayListener onClickAway={close}>
      <Tooltip
        describeChild
        title={details}
        placement={placement}
        open={isOpen}
        onOpen={open}
        onClose={(event) => {
          if (!(isPinned && event.type === "mouseleave")) close();
        }}
        // Its own touch handling waits for a long press and closes by a timer; a tap is a click.
        disableTouchListener
        slotProps={{
          popper: {
            popperOptions: {
              modifiers: [{ name: "flip", options: { fallbackPlacements: ["top", "bottom"] } }],
            },
          },
          tooltip: {
            sx: {
              maxWidth: MAX_WIDTH,
              p: tokens.space.md,
              color: "text.primary",
              bgcolor: "background.paper",
              border: 1,
              borderColor: "divider",
              borderRadius: tokens.radius.md,
              boxShadow: tokens.shadow.raised,
            },
          },
        }}
      >
        <ButtonBase
          onClick={pin}
          sx={{
            display: "block",
            width: "100%",
            minHeight: { xs: TOUCH_TARGET_SIZE, md: "auto" },
            textAlign: "left",
            cursor: "help",
            borderRadius: tokens.radius.sm,
            "&:focus-visible": { outline: `2px solid ${tokens.color.accent}` },
          }}
        >
          {children}
        </ButtonBase>
      </Tooltip>
    </ClickAwayListener>
  );
}
