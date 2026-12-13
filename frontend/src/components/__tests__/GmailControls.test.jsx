import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import api from "../../api/client";
import { GmailDelivery, GmailSettings } from "../distribution/GmailControls";

vi.mock("../../api/client", () => ({ default: { get: vi.fn(), post: vi.fn() } }));
afterEach(() => {
  vi.restoreAllMocks();
  vi.resetAllMocks();
});

it("requires separate selection, recipient review and exact confirmation", async () => {
  render(<GmailDelivery campaigns={[
    { id: "one", name: "Approved notice", status: "approved" },
    { id: "two", name: "Draft notice", status: "draft" },
  ]} />);
  expect(screen.queryByText("Send real email now")).toBeNull();
  expect(api.post).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("checkbox"));
  expect(screen.queryByText("Draft notice")).toBeNull();
  fireEvent.change(screen.getByLabelText("Live email campaign"), { target: { value: "one" } });
  api.post.mockResolvedValueOnce({ data: {
    connection_id: "grant", version: 2, digest: "digest", expires: 123,
    recipients: [{ id: "reader", address: "reader@example.com", language: "en", subject: "Library", body: "Hello" }],
  } });
  fireEvent.click(screen.getByText("Review real recipients"));
  await screen.findByText(/reader@example.com/);
  const send = screen.getByText("Send real email now");
  expect(send.disabled).toBe(true);
  fireEvent.change(screen.getByLabelText(/Type SEND REAL EMAIL/), { target: { value: "SEND REAL EMAIL" } });
  api.post.mockResolvedValueOnce({ data: { accepted: 1, unknown: 0, blocked: 0, rejected: 0 } });
  fireEvent.click(send);
  await screen.findByText(/Gmail accepted 1/);
  expect(api.post).toHaveBeenLastCalledWith("/gmail/campaigns/one/send", {
    mode: "live_gmail", confirmation: "SEND REAL EMAIL", digest: "digest", expires: 123,
  });
  expect(screen.getByRole("checkbox").checked).toBe(false);
});

it("opens only Google consent and requests confirmation for disconnect", async () => {
  const tab = { location: { replace: vi.fn() }, close: vi.fn() };
  vi.spyOn(window, "open").mockReturnValue(tab);
  api.get.mockResolvedValueOnce({ data: { configured: true } })
    .mockResolvedValue({ data: { configured: true, connected: true, connection_id: "grant" } });
  const url = "https://accounts.google.com/o/oauth2/v2/auth?state=test";
  api.post.mockResolvedValueOnce({ data: { authorization_url: url } });
  render(<GmailSettings />);
  fireEvent.click(await screen.findByText("Connect Gmail"));
  await waitFor(() => expect(tab.location.replace).toHaveBeenCalledWith(url));
  expect(tab.opener).toBeNull();
  const disconnect = await screen.findByText("Disconnect Gmail");
  vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
  fireEvent.click(disconnect);
  expect(api.post).toHaveBeenCalledTimes(1);
  fireEvent.click(disconnect);
  await waitFor(() => expect(api.post).toHaveBeenLastCalledWith("/gmail/disconnect"));
});
