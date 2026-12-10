import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { login } from "../api/auth";
import { useAuthStore } from "../store/auth";
import type { AuthSession } from "../types";
import LoginView from "./LoginView";

vi.mock("../api/auth", () => ({ login: vi.fn() }));
describe("Explicit tenant login", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useAuthStore.getState().logout();
    vi.mocked(login).mockResolvedValue({ access_token: "test-token", user: { id: 1 } } as AuthSession);
  });
  it("keeps an omitted tenant omitted", async () => {
    render(
      <MemoryRouter>
        <LoginView />
      </MemoryRouter>
    );
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() => expect(login).toHaveBeenCalledWith("admin", "1234", undefined));
  });
  it("submits a positive tenant identity without guessing it from the email", async () => {
    render(
      <MemoryRouter>
        <LoginView />
      </MemoryRouter>
    );
    fireEvent.change(screen.getByLabelText("Tenant ID (opcional)"), { target: { value: "21" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() => expect(login).toHaveBeenCalledWith("admin", "1234", 21));
  });
  it("rejects invalid tenant identities before calling authentication", async () => {
    const { container } = render(
      <MemoryRouter>
        <LoginView />
      </MemoryRouter>
    );
    fireEvent.change(screen.getByLabelText("Tenant ID (opcional)"), { target: { value: "1.5" } });
    fireEvent.submit(container.querySelector("form")!);
    expect(await screen.findByRole("alert")).toHaveTextContent("entero positivo");
    expect(login).not.toHaveBeenCalled();
  });
});
