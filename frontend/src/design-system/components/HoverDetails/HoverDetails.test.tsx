import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";

import { HoverDetails } from "./HoverDetails";

const renderDetails = () =>
  render(
    <>
      <HoverDetails details="All about quartz">Quartz</HoverDetails>
      <HoverDetails details="All about opal">Opal</HoverDetails>
      <p>Elsewhere</p>
    </>,
  );

const isClosed = () => waitFor(() => expect(screen.queryByRole("tooltip")).toBeNull());

test("the details open when pointing at the content and close when moving away", async () => {
  renderDetails();
  const trigger = screen.getByRole("button", { name: "Quartz" });
  expect(screen.queryByText("All about quartz")).toBeNull();

  await userEvent.hover(trigger);

  const details = await screen.findByRole("tooltip");
  expect(details.textContent).toBe("All about quartz");
  // A screen reader reads them after the name.
  expect(trigger.getAttribute("aria-describedby")).toBe(details.id);
  await userEvent.unhover(trigger);
  await isClosed();
});

test("the keyboard opens the details, and Escape closes them", async () => {
  renderDetails();

  await userEvent.tab();

  expect(await screen.findByRole("tooltip")).toBeTruthy();
  await userEvent.keyboard("{Escape}");
  await isClosed();
});

test("a tap opens the details, and a tap elsewhere closes them", async () => {
  renderDetails();

  // As on a touch screen: a click, and then mouse events of a pointer that is not there.
  const trigger = screen.getByRole("button", { name: "Quartz" });
  fireEvent.click(trigger);
  expect(await screen.findByRole("tooltip")).toBeTruthy();
  fireEvent.mouseLeave(trigger);
  await new Promise((resolve) => setTimeout(resolve, 300));
  expect(screen.getByRole("tooltip")).toBeTruthy();

  fireEvent.click(screen.getByText("Elsewhere"));
  await isClosed();
});

test.each([
  ["a click", () => userEvent.click(screen.getByRole("button", { name: "Quartz" }))],
  ["the keyboard", () => userEvent.tab()],
])("details that %s opened close when others open", async (_how, openFirst) => {
  renderDetails();
  await openFirst();
  expect((await screen.findByRole("tooltip")).textContent).toBe("All about quartz");

  await userEvent.hover(screen.getByRole("button", { name: "Opal" }));

  await waitFor(() =>
    expect(screen.getAllByRole("tooltip").map((details) => details.textContent)).toEqual([
      "All about opal",
    ]),
  );
});
