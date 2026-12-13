import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import QualityComplianceSection from "../ai/QualityComplianceSection";
import api from "../../api/client";

vi.mock("../../api/client", () => ({ default: { get: vi.fn(), post: vi.fn() } }));
vi.mock("../../api/endpoints/ai", () => ({
  runQualityCheck: async () => ({ checks: [], passed: true, score: 100 }),
  getAiErrorMessage: (_, fallback) => fallback,
}));
afterEach(() => { api.get.mockReset(); api.post.mockReset(); });

const permissions = ["campaigns:read", "campaigns:create", "campaigns:update", "segments:read", "segments:create", "segments:update"];
const campaign = { id: "c", name: "Community notice", status: "draft" };
const segment = { id: "s", name: "Local contacts", status: "active", latest_version_id: "v", latest_version_number: 1, matched_count: 3 };
const root = "/governance/";
const show = () => render(<QualityComplianceSection permissions={permissions} activeDraft="Draft text" campaignName={campaign.name} objective="Inform residents" />);

it("creates and selects both targets without losing edited text and saves the correct version", async () => {
  const campaigns = [], segments = [];
  api.get.mockImplementation(async path => ({ data: path.endsWith("/c") ? { ...campaign, versions: [] }
    : { data: path.endsWith("/campaigns") ? [...campaigns] : [...segments] } }));
  api.post.mockImplementation(async path => {
    if (path === root+"campaigns") { campaigns.push(campaign); return { data: campaign }; }
    if (path === root+"segments/save") { segments.push(segment); return { data: segment }; }
    return { data: { version_number: 1 } };
  });
  show();
  await screen.findByText(/No campaigns yet/);
  await screen.findByText(/No saved segment versions/);
  const save = screen.getByText("Save as New Campaign Version");
  expect(save).toBeDisabled();
  fireEvent.change(screen.getByLabelText("English Governance Variant"), { target: { value: "Edited text" } });
  fireEvent.click(screen.getByText("+ New Campaign"));
  fireEvent.click(screen.getByText("Create Campaign"));
  await waitFor(() => expect(screen.getByLabelText("Target Campaign")).toHaveValue("c"));
  fireEvent.click(screen.getByText("+ New Segment"));
  fireEvent.change(screen.getByLabelText("Segment name"), { target: { value: segment.name } });
  fireEvent.click(screen.getByText("Save segment"));
  await waitFor(() => expect(screen.getByLabelText("Target Audience Segment Version")).toHaveValue("v"));
  expect(save).toBeEnabled();
  fireEvent.click(save);
  await screen.findByText(/Created campaign version v1/);
  expect(api.post).toHaveBeenCalledWith(root+"campaigns/c/versions", expect.objectContaining({
    segment_version_id: "v", rendered_variants: { sms: { en: "Edited text" } },
  }));
});

it("retains campaigns when the segment request fails and filters unusable segments on retry", async () => {
  api.get.mockResolvedValueOnce({ data: { data: [campaign] } }).mockRejectedValueOnce(new Error())
    .mockResolvedValueOnce({ data: { ...campaign, versions: [] } });
  show();
  await screen.findByText(/Could not load segments/);
  expect(screen.getByLabelText("Target Campaign")).toHaveValue("c");
  api.get.mockResolvedValueOnce({ data: { data: [campaign] } })
    .mockResolvedValueOnce({ data: { data: [segment, { ...segment, name: "Old", status: "archived" }, { name: "Unversioned" }] } })
    .mockResolvedValueOnce({ data: { ...campaign, versions: [] } });
  fireEvent.click(screen.getByText("Refresh targets"));
  await screen.findByText(/Local contacts/);
  expect(screen.queryByText(/Old|Unversioned/)).toBeNull();
});

it("previews a confirmed date without guessing a contact and links to the shared editor", async () => {
  api.get.mockImplementation(async path => ({ data: path.endsWith("/c") ? { ...campaign, versions: [] }
    : { data: path.endsWith("/campaigns") ? [campaign] : [segment] } }));
  api.post.mockImplementation(async (path, {values}) => {
    expect(path).toBe("/ai/render");
    return {data:{en:{text:"Hello {{recipient_name}} on "+(values.date || "{{date}}"),
      missing: {recipient_name:"recipient",...(!values.date && {date:"campaign"})}},hi:{text:"",missing:{}}}};
  });
  const navigate = vi.fn();
  render(<QualityComplianceSection permissions={permissions} activeDraft="Hello {{recipient_name}} on {{date}}" onNavigateWorkspace={navigate}/>);
  fireEvent.change(await screen.findByLabelText("Target Audience Segment Version"),{target:{value:"v"}});
  const save = screen.getByText("Save as New Campaign Version");
  expect(save).toBeDisabled();
  const date = await screen.findByLabelText(/date.*campaign value/);
  expect(date).toHaveValue("");
  fireEvent.change(date, {target:{value:"2026-12-15"}});
  await screen.findByText("Hello {{recipient_name}} on 2026-12-15");
  expect(screen.getByText(/pending recipient record/)).toBeInTheDocument();
  expect(save).toBeEnabled();
  fireEvent.click(screen.getByText("Manage in Audience Segmentation"));
  expect(navigate).toHaveBeenCalledWith("segments");
});
