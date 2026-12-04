import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { Input } from "./Fields";

describe("Governed temporal inputs", () => {
  it("accepts second precision for decisions after freshly issued assessments", () => {
    render(<Input label="Decision time" type="datetime-local" value="2026-11-27T20:44:31" onChange={() => {}} />);
    expect(screen.getByLabelText("Decision time")).toHaveAttribute("step", "1");
  });
  it("keeps unconstrained numeric decimals", () => {
    render(<Input label="Quantity" type="number" value="1.25" onChange={() => {}} />);
    expect(screen.getByLabelText("Quantity")).toHaveAttribute("step", "any");
  });
});
