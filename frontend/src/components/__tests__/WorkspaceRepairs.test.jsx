import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import Segments from "../../pages/workspaces/Segments";
import OrganizationProfile from "../../pages/workspaces/OrganizationProfile";
import { GmailSettings } from "../distribution/GmailControls";
import api from "../../api/client";
import { useAuth } from "../../context";

vi.mock("../../api/client", () => ({ default: { get: vi.fn(), post: vi.fn(), patch: vi.fn() } }));
vi.mock("../../context", () => ({ useAuth: vi.fn() }));
afterEach(() => { vi.resetAllMocks(); vi.restoreAllMocks(); });

it("creates a named segment in one request and previews the same OR filter", async () => {
  api.get.mockResolvedValue({data:{data:[]}});
  api.post.mockResolvedValueOnce({data:{ matched_count:1, items:[{id:"id",full_name:"Asha Example",city:"Meerut"}] }})
    .mockResolvedValueOnce({data:{id:"seg"}});
  render(<Segments permissions={["audiences:read","segments:read","segments:create","segments:update"]}/>);
  expect(screen.getByRole("status")).toHaveTextContent("Loading segments");
  await screen.findByText("No saved segments yet.");
  expect(screen.queryByPlaceholderText("Record name")).toBeNull();
  fireEvent.change(screen.getByLabelText("Segment name"),{target:{value:"Clinic"}});
  fireEvent.click(screen.getByText("Add rule"));
  fireEvent.change(screen.getByLabelText("Combine rules"),{target:{value:"or"}});
  fireEvent.change(screen.getAllByLabelText("Filter field")[1],{target:{value:"city"}});
  fireEvent.change(screen.getAllByLabelText("Filter value")[1],{target:{value:"Meerut"}});
  fireEvent.click(screen.getByText("Preview matches"));
  await screen.findByText(/Asha Example/);
  fireEvent.click(screen.getByText("Save segment"));
  await screen.findByText("Segment saved.");
  const filter = api.post.mock.calls[0][1].filter_ast;
  expect(filter.op).toBe("or");
  expect(api.post).toHaveBeenLastCalledWith("/governance/segments/save",expect.objectContaining({ name:"Clinic",filter_ast:filter }));
});

it("reports segment access failures without offering writes", async () => {
  api.get.mockRejectedValue({response:{data:{detail:"Tenant access denied"}}});
  render(<Segments permissions={["segments:read"]}/>);
  expect(await screen.findByRole("alert")).toHaveTextContent("Tenant access denied");
  expect(screen.queryByText("Save segment")).toBeNull();
});

it("explains missing Gmail setup without enabling authorization", async () => {
  api.get.mockResolvedValue({data:{configured:false}});
  render(<GmailSettings/>);
  await screen.findByText(/optional Gmail schema/);
  expect(screen.queryByText("Connect Gmail")).toBeNull();
});

it("repairs only after confirmation and refreshes permissions", async () => {
  const fetchMe=vi.fn();
  useAuth.mockReturnValue({activeOrg:{id:"one",name:"Example",slug:"example"},fetchMe,
    roles:[{name:"Organization Administrator",is_system_role:true}],permissions:["organization:update","roles:assign"]});
  const confirm=vi.spyOn(window,"confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
  api.post.mockResolvedValue({data:{added:{"Organization Administrator":["campaigns.distribution.manage"]}}});
  render(<OrganizationProfile/>);
  fireEvent.click(screen.getByText("Repair distribution permissions"));
  expect(api.post).not.toHaveBeenCalled();
  fireEvent.click(screen.getByText("Repair distribution permissions"));
  await waitFor(() => expect(fetchMe).toHaveBeenCalled());
  expect(confirm).toHaveBeenCalledTimes(2);
  expect(api.post).toHaveBeenCalledWith("/organizations/one/reconcile-distribution");
});
