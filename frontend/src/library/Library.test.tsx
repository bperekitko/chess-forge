import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { Library } from "./Library";
import type { Resource } from "./resources";

const puzzle: Resource = {
  id: "03319b77-a09e-5b3b-b6d5-993c019e6b30",
  name: "Lichess Puzzles",
  description: "Practice tactics.",
  resource_type: "platform",
  category: "Tactics",
  competency_labels: [],
  recommended_level: null,
  difficulty: null,
  url: "https://lichess.org/training",
  reference: null,
  access_model: "free",
  availability: "available",
  access_status: "unknown",
  origin: "built_in",
  archived: false,
};

const book: Resource = {
  ...puzzle,
  id: "ee5baa59-40dc-46c1-8c95-7c88dc4b37ad",
  name: "Rook handbook",
  resource_type: "book",
  category: "Endgames",
  url: null,
  access_model: "paid",
  access_status: "no_access",
  origin: "user_defined",
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("filters the live catalogue by all controls and identifies inaccessible resources", async () => {
  vi.stubGlobal("fetch", () => Promise.resolve(Response.json([book, puzzle])));
  render(<Library />);

  const filters = await screen.findByRole("group", {
    name: "Filter training resources",
  });
  fireEvent.click(screen.getByRole("button", { name: "All resources" }));
  const results = screen.getByRole("list", { name: "Training resources" });
  expect(
    within(results)
      .getAllByRole("heading")
      .map((heading) => heading.textContent),
  ).toEqual(["Lichess Puzzles", "Rook handbook"]);
  const link = screen.getByRole("link", {
    name: "Open Lichess Puzzles (new tab)",
  });
  expect(link.getAttribute("href")).toBe("https://lichess.org/training");
  expect(link.getAttribute("rel")).toBe("noopener noreferrer");
  const controls = within(filters);
  for (const [label, value] of [
    ["Resource type", "book"],
    ["Training category", "endgames"],
    ["Availability", "unavailable"],
    ["Access model", "paid"],
  ]) {
    fireEvent.change(controls.getByLabelText(label), { target: { value } });
    expect(
      within(results)
        .getAllByRole("heading")
        .map((heading) => heading.textContent),
    ).toEqual(["Rook handbook"]);
    fireEvent.change(controls.getByLabelText(label), { target: { value: "" } });
  }
  expect(within(results).getByText("Unavailable")).toBeTruthy();
  fireEvent.change(controls.getByLabelText("Search by name"), {
    target: { value: "  PUZZ  " },
  });
  expect(within(results).queryByText("Rook handbook")).toBeNull();
});

test("retries loading and preserves edits when validation or saving fails", async () => {
  const resource = { ...book, name: "New handbook" };
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(Response.json({}, { status: 503 }))
    .mockResolvedValueOnce(Response.json([puzzle]))
    .mockResolvedValueOnce(
      Response.json({ detail: [{ loc: ["body", "url"] }] }, { status: 422 }),
    )
    .mockResolvedValueOnce(Response.json({}, { status: 503 }))
    .mockResolvedValueOnce(Response.json(resource, { status: 201 }));
  vi.stubGlobal("fetch", fetchMock);
  render(<Library />);
  expect((await screen.findByRole("alert")).textContent).toBe(
    "Unable to load training resources.",
  );
  fireEvent.click(screen.getByRole("button", { name: "Retry" }));
  await screen.findByRole("list", { name: "Training categories" });
  fireEvent.click(screen.getByRole("button", { name: "Add Resource" }));

  const editor = screen.getByRole("group", { name: "Resource details" });
  const name = within(editor).getByLabelText<HTMLInputElement>("Name", {
    exact: true,
  });
  const url = within(editor).getByLabelText<HTMLInputElement>("External URL");
  expect(document.activeElement).toBe(name);
  fireEvent.change(name, { target: { value: resource.name } });
  fireEvent.change(
    within(editor).getByRole("combobox", { name: "Resource type" }),
    {
      target: { value: "book" },
    },
  );
  const extra = within(editor).getByText("Additional resource details");
  const extraFields = extra.closest("details")!;
  const labels = within(editor).getByLabelText("Competency labels");
  const save = screen.getByRole("button", { name: "Save resource" });
  fireEvent.change(labels, { target: { value: "x".repeat(81) } });
  fireEvent.click(save);
  expect((await screen.findByRole("alert")).textContent).toContain(
    "each at most 80 characters",
  );
  expect(extraFields.open).toBe(true);
  expect(document.activeElement).toBe(labels);
  expect(labels.getAttribute("aria-invalid")).toBe("true");
  fireEvent.change(labels, { target: { value: "" } });

  fireEvent.change(url, { target: { value: "javascript:alert(1)" } });
  fireEvent.click(save);
  expect((await screen.findByRole("alert")).textContent).toContain(
    "HTTP or HTTPS",
  );
  await waitFor(() => expect(document.activeElement).toBe(url));
  fireEvent.change(url, { target: { value: "" } });
  fireEvent.click(save);
  expect((await screen.findByRole("alert")).textContent).toContain(
    "still in this form",
  );
  expect(name.value).toBe(resource.name);
  fireEvent.click(save);
  expect((await screen.findByRole("status")).textContent).toBe(
    "New handbook saved.",
  );
  expect(
    await screen.findByRole("heading", { name: resource.name }),
  ).toBeTruthy();
});
