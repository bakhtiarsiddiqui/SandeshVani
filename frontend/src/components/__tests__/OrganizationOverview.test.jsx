import { render, screen, fireEvent } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import OrganizationOverview from "../../pages/workspaces/OrganizationOverview";
import api from "../../api/client";

vi.mock("../../api/client", () => ({ default: { get: vi.fn() } }));
vi.mock("../../context", () => ({ useAuth: () => ({ activeOrg: { id: "org" } }) }));
afterEach(() => vi.clearAllMocks());

const permissions = ["campaigns:read", "campaigns.analytics.view"];
const campaigns = { data: { data: [{ id: "c", name: "Water advisory", status: "submitted", latest_version: null }] } };
const comparison = { data: { items: [{ execution_id: "run" }] } };

it("keeps campaigns visible for legacy administrators without requesting restricted analytics", async () => {
  api.get.mockResolvedValue(campaigns);
  const navigate = vi.fn();
  render(<OrganizationOverview permissions={["campaigns:read", "analytics:read", "organization:update", "roles:assign"]} onNavigateWorkspace={navigate} />);
  expect((await screen.findAllByText("Water advisory")).length).toBe(2);
  expect(api.get).toHaveBeenCalledTimes(1);
  expect(api.get).toHaveBeenCalledWith("/governance/campaigns");
  expect(screen.queryByText("0.0%")).toBeNull();
  fireEvent.click(screen.getByText(/Open Settings/));
  expect(navigate).toHaveBeenCalledWith("org-settings");
});

it("keeps campaigns visible during a slow analytics request and recovers after a denied detail request", async () => {
  let deny;
  api.get.mockResolvedValueOnce(campaigns).mockResolvedValueOnce(comparison)
    .mockReturnValueOnce(new Promise((_, reject) => { deny = reject; }))
    .mockResolvedValueOnce(campaigns).mockResolvedValueOnce({ data: { items: [] } });
  render(<OrganizationOverview permissions={permissions} />);
  await screen.findAllByText("Water advisory");
  expect(screen.getByText(/Loading delivery/)).toBeInTheDocument();
  deny({ response: { status: 403 } });
  await screen.findByText(/Could not load delivery/);
  expect(screen.getAllByText("Water advisory")).toHaveLength(2);
  fireEvent.click(screen.getByText("Retry"));
  await screen.findByText("No dispatch activity");
  expect(screen.queryByText(/Could not load delivery/)).toBeNull();
});

it("retains the latest execution when campaigns fail", async () => {
  api.get.mockRejectedValueOnce(new Error()).mockResolvedValueOnce(comparison)
    .mockResolvedValueOnce({ data: { campaign_title: "Health alert", execution_status: "completed", channel_breakdown: [], total_messages: 10, delivery_rate: 90 } });
  render(<OrganizationOverview permissions={permissions} />);
  await screen.findByText("Health alert");
  expect(screen.getByRole("alert")).toHaveTextContent("Could not load campaigns");
  expect(screen.queryByText("No campaigns yet")).toBeNull();
});
