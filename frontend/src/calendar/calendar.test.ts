import { expect, test } from "vitest";
import { rangeFor } from "./calendar";

test("weeks start Monday and can cross local calendar years", () => {
  expect(rangeFor("2027-01-01", "Week")).toEqual({
    start: "2026-12-28",
    end: "2027-01-03",
    previous: "2026-12-21",
    next: "2027-01-04",
  });
});

test("month navigation never skips a short month from the end of a long month", () => {
  expect(rangeFor("2028-01-31", "Month").next).toBe("2028-02-01");
  expect(rangeFor("2028-02-01", "Month").end).toBe("2028-02-29");
  expect(rangeFor("2027-12-31", "Month").next).toBe("2028-01-01");
});

test("annual views contain the whole year and navigate at year boundaries", () => {
  expect(rangeFor("2028-02-29", "Year")).toEqual({
    start: "2028-01-01",
    end: "2028-12-31",
    previous: "2027-01-01",
    next: "2029-01-01",
  });
});
