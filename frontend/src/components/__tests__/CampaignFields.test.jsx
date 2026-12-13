import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import Segments from "../../pages/workspaces/Segments";
import { anchors } from "../ai/anchors";
import { exportContacts } from "../audienceCsv";
import api from "../../api/client";

vi.mock("../../api/client", () => ({getActiveOrgId:()=>null,getAccessToken:()=>null,default:{get:vi.fn(),post:vi.fn()}}));

it("normalizes local dates and numbers while retaining duplicate tokens", () => {
  const original = anchors("{{district}} {{date}} {{date}} 2026-12-15 0–5 1075");
  expect(anchors("{{date}} ०-५ १५ दिसंबर २०२६ {{district}} {{date}} १०७५")).toEqual(original);
  expect(anchors("{{date}} 0-5 2026-12-16 {{district}} 1075")).not.toEqual(original);
});

it("sends a typed age range rule when demographics are available",async () => {
  api.get.mockResolvedValue({data:{data:[],demographics_enabled:true}});
  api.post.mockResolvedValue({data:{id:"saved"}});
  render(<Segments permissions={["segments:read","segments:create","segments:update"]}/>);
  await screen.findByText("No saved segments yet.");
  fireEvent.change(screen.getByLabelText("Segment name"),{target:{value:"Adults"}});
  fireEvent.change(screen.getByLabelText("Filter field"),{target:{value:"age"}});
  fireEvent.change(screen.getByLabelText("Age operator"),{target:{value:"gte"}});
  fireEvent.change(screen.getByLabelText("Age value"),{target:{value:"18"}});
  fireEvent.click(screen.getByText("Save segment"));
  await waitFor(()=>expect(api.post).toHaveBeenCalledWith("/governance/segments/save",expect.objectContaining({
    filter_ast:{field:"age",operator:"gte",value:18},
  })));
});

it("exports all filtered pages with demographic headers and quoted data",async () => {
  api.get.mockResolvedValueOnce({data:{data:[{full_name:"Asha",age:32,gender:"Woman",occupation:"Teacher, Hindi"}],pagination:{next_cursor:"next"}}})
    .mockResolvedValueOnce({data:{data:[{full_name:"=unsafe"}],pagination:{}}});
  let blob;
  const url = vi.spyOn(URL,"createObjectURL").mockImplementation(b=>{blob=b;return "blob:test";});
  const click = vi.spyOn(HTMLAnchorElement.prototype,"click").mockImplementation(()=>{});
  try {
    await exportContacts({age:"32"},true);
    expect(api.get).toHaveBeenLastCalledWith("/audiences",{params:{limit:100,cursor:"next",age:"32"}});
    const csv = await blob.text();
    expect(csv).toContain("age,gender,occupation");
    expect(csv).toContain('"32","Woman","Teacher, Hindi"');
    expect(csv).toContain("'=unsafe");
  } finally { click.mockRestore();url.mockRestore(); }
});
