import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { PlanImport } from "./PlanImport";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("shows backend field errors and requires a valid preview before offering approval", async () => {
  const fetchMock = vi.fn().mockResolvedValue(
    Response.json(
      {
        detail: [
          { path: "/phases/0/weeks/0", message: "Weeks must start on Monday." },
        ],
      },
      { status: 422 },
    ),
  );
  vi.stubGlobal("fetch", fetchMock);
  const onSaved = vi.fn();
  const onCancel = vi.fn();
  render(<PlanImport onSaved={onSaved} onCancel={onCancel} />);
  const button = screen.getByRole("button", { name: "Validate and preview" });
  expect(button.hasAttribute("disabled")).toBe(true);
  fireEvent.change(screen.getByLabelText("Training plan JSON file"), {
    target: {
      files: [new File(["{}"], "plan.json", { type: "application/json" })],
    },
  });
  fireEvent.click(button);
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("/phases/0/weeks/0");
  expect(alert.textContent).toContain("Weeks must start on Monday.");
  expect(
    screen.queryByRole("button", { name: "Approve and save inactive plan" }),
  ).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Cancel import" }));
  expect(onCancel).toHaveBeenCalledOnce();
  expect(onSaved).not.toHaveBeenCalled();
});
