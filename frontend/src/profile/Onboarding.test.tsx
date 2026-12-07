import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { Onboarding } from "./Onboarding";

afterEach(cleanup);

test("validates the campaign step and keeps its draft while going back", () => {
  render(<Onboarding onComplete={vi.fn()} onLoadSaved={vi.fn()} />);
  const next = () =>
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
  const fill = (name: string, value: string) =>
    fireEvent.change(screen.getByLabelText(name), { target: { value } });
  fill("Display name", "Example Player");
  next();
  fireEvent.click(screen.getByRole("checkbox", { name: "Sunday" }));
  fill("Session duration (minutes)", "17");
  next();
  expect(screen.queryByLabelText("Campaign goal")).toBeNull();
  const includeCampaign = screen.getByRole("checkbox", {
    name: "Include a campaign",
  });
  fireEvent.click(includeCampaign);
  fill("Campaign goal", "Practice defense");
  next();
  expect(screen.getByText("Enter a valid target date.")).toBeTruthy();
  expect(screen.getByLabelText("Target date")).toBe(document.activeElement);
  expect(
    screen.queryByRole("heading", { name: "Configuration Summary" }),
  ).toBeNull();
  fill("Target date", "2028-07-14");
  next();
  expect(screen.getByLabelText("Preferred time control")).toBe(
    document.activeElement,
  );
  fireEvent.click(includeCampaign);
  expect(screen.queryByLabelText("Target date")).toBeNull();
  fireEvent.click(includeCampaign);
  expect(screen.getByLabelText<HTMLInputElement>("Target date").value).toBe(
    "2028-07-14",
  );

  fireEvent.click(screen.getByRole("button", { name: "Back" }));
  next();
  expect(
    (screen.getByLabelText("Campaign goal") as HTMLInputElement).value,
  ).toBe("Practice defense");
  fill("Target date", "2028-07-14");
  fill("Preferred time control", "classical");
  next();
  expect(
    screen.getByRole("heading", { name: "Configuration Summary" }),
  ).toBeTruthy();
  expect(screen.getByText("Practice defense", { exact: true })).toBeTruthy();
  expect(screen.getByText("classical", { exact: true })).toBeTruthy();
});
