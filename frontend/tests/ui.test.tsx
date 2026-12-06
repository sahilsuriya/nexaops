import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { AiNotice, Badge, Button, Drawer, ErrorState } from "@/components/ui";

describe("shared UI", () => {
  it("always shows the AI-generated notice and flags demo output", () => {
    render(<AiNotice demo />);
    expect(screen.getByText(/AI-generated — verify before acting/)).toBeInTheDocument();
    expect(screen.getByText(/demo output/)).toBeInTheDocument();
  });

  it("explains permission-denied errors without a retry button", () => {
    render(<ErrorState error={{ status: 403, message: "Your role does not allow this action" }} retry={() => {}} />);
    expect(screen.getByRole("alert")).toHaveTextContent("don't have access");
    expect(screen.queryByText("Try again")).toBeNull();
  });

  it("shows an offline message for network errors and offers retry", () => {
    const retry = vi.fn();
    render(<ErrorState error={{ status: 0, message: "Cannot reach the server" }} retry={retry} />);
    fireEvent.click(screen.getByText("Try again"));
    expect(retry).toHaveBeenCalled();
    expect(screen.getByText(/offline/)).toBeInTheDocument();
  });

  it("disables a loading button so approvals cannot be double-submitted", () => {
    const onClick = vi.fn();
    render(<Button loading onClick={onClick}>Approve</Button>);
    fireEvent.click(screen.getByRole("button"));
    expect(onClick).not.toHaveBeenCalled();
  });

  it("closes the drawer with Escape and labels it for assistive tech", () => {
    const close = vi.fn();
    render(<Drawer open onClose={close} title="Approval"><p>body</p></Drawer>);
    expect(screen.getByRole("dialog", { name: "Approval" })).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "Escape" });
    expect(close).toHaveBeenCalled();
  });

  it("maps statuses to readable badges", () => {
    render(<Badge>changes_requested</Badge>);
    expect(screen.getByText("changes requested")).toBeInTheDocument();
  });
});
