import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import AIStudio from "../ai/AIStudio";
import * as aiApi from "../../api/endpoints/ai";
import * as govApi from "../../api/endpoints/governance";

vi.mock("../../api/endpoints/ai", () => ({
  getAiErrorMessage: vi.fn((err, fallback) => err?.message || fallback),
  createGenerationJob: vi.fn(),
  getGenerationJob: vi.fn(),
  cancelGenerationJob: vi.fn(),
  translateContent: vi.fn(),
  personalizeContent: vi.fn(),
  analyzeTone: vi.fn(),
  runQualityCheck: vi.fn(),
}));

vi.mock("../../api/endpoints/governance", () => ({
  listSegments: vi.fn(),
  createSegment: vi.fn(),
  createSegmentVersion: vi.fn(),
  listCampaigns: vi.fn(),
  getCampaignDetail: vi.fn(),
  createCampaign: vi.fn(),
  createCampaignVersion: vi.fn(),
  createCampaignContentRevision: vi.fn(),
  submitCampaignVersion: vi.fn(),
  decideCampaignApproval: vi.fn(),
  executeMockCampaign: vi.fn(),
  getExecutionAnalytics: vi.fn(),
}));

const FULL_PERMISSIONS = [
  "campaigns:read",
  "campaigns:create",
  "campaigns:update",
  "campaigns:content:update",
  "campaigns:submit",
  "segments:read",
  "segments:create",
  "approvals:approve",
  "approvals:reject",
  "distribution:mock_execute",
];

describe("AIStudio Workspace Component (Feature 1 Live Integration)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    govApi.listSegments.mockResolvedValue([
      {
        id: "seg-1",
        name: "Meerut Citizens",
        description: "Hindi & English residents in Meerut",
        status: "active",
        latest_version_id: "seg-ver-1",
        latest_version_number: 1,
        matched_count: 12,
      },
    ]);
    govApi.listCampaigns.mockResolvedValue([
      { id: "camp-1", name: "Pulse Polio 2026", status: "draft" },
    ]);
    govApi.getCampaignDetail.mockResolvedValue({
      id: "camp-1",
      name: "Pulse Polio 2026",
      status: "submitted",
      versions: [
        {
          id: "ver-1",
          version_number: 1,
          status: "submitted",
          channels: ["sms"],
          languages: ["en", "hi"],
          content_hash: "abcdef1234567890",
          created_by: "other-user",
          submitted_by: "other-user",
        },
      ],
    });
    aiApi.runQualityCheck.mockResolvedValue({
      disclaimer: "Automated heuristic pre-review checks only. Not legal certification.",
      passed: true,
      score: 100,
      char_count: 85,
      char_limit: 160,
      checks: [
        { id: "channel_limit", label: "Channel Character Budget", passed: true, severity: "info", detail: "85 / 160 characters." },
      ],
      warnings: [],
    });
  });

  it("renders all five Feature 1 navigation tabs and switches sections", async () => {
    render(<AIStudio permissions={FULL_PERMISSIONS} />);

    expect(screen.getByRole("tab", { name: /Content Generation/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Multilingual Translation/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Audience Personalization/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Sentiment & Tone/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Quality & Compliance/i })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /Multilingual Translation/i }));
    expect(screen.getByText(/Multilingual Translation Engine/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /Audience Personalization/i }));
    expect(await screen.findByText(/Meerut Citizens/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /Sentiment & Tone/i }));
    expect(screen.getByText(/Sentiment & Tone Optimization Suite/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /Quality & Compliance/i }));
    expect(await screen.findByText(/Campaign Governance, Approval & Mock Execution/i)).toBeInTheDocument();
  });

  it("shows a terminal quota error and lets the author retry", async () => {
    aiApi.createGenerationJob.mockResolvedValue({ id:"quota",status:"queued",stage:"queued" });
    aiApi.getGenerationJob.mockResolvedValue({ id:"quota",status:"failed",stage:"failed",error_code:"RATE_LIMITED" });
    render(<AIStudio permissions={FULL_PERMISSIONS} />);
    fireEvent.click(screen.getByRole("button", { name:/Generate AI Campaign Draft/i }));
    await screen.findByText(/Provider quota reached/, {}, {timeout:3000});
    expect(screen.getByRole("button", { name:/Generate AI Campaign Draft/i })).toBeEnabled();
    expect(screen.queryByText("Cancel Job")).toBeNull();
  });

  it("cancels an outstanding job and stops polling", async () => {
    aiApi.createGenerationJob.mockResolvedValue({ id:"cancel",status:"queued",stage:"queued" });
    aiApi.cancelGenerationJob.mockResolvedValue({ id:"cancel",status:"cancelled",stage:"cancelled" });
    render(<AIStudio permissions={FULL_PERMISSIONS} />);
    fireEvent.click(screen.getByRole("button", { name:/Generate AI Campaign Draft/i }));
    fireEvent.click(await screen.findByText("Cancel Job"));
    await waitFor(() => expect(screen.queryByText("Cancel Job")).toBeNull());
    expect(aiApi.cancelGenerationJob).toHaveBeenCalledWith("cancel");
  });

  it("enqueues durable generation job, polls completion, and displays 3 variations", async () => {
    aiApi.createGenerationJob.mockResolvedValue({
      id: "job-uuid-1234",
      status: "queued",
      stage: "queued",
      sensitive: false,
    });
    aiApi.getGenerationJob.mockResolvedValue({
      id: "job-uuid-1234",
      status: "completed",
      stage: "completed",
      sensitive: false,
      result: {
        text: "Pulse Polio Drive on 2026-12-15 at District PHCs. Free. Helpline 1075.",
        provider: "gemini",
        model: "gemini-2.0-flash",
        validation_warnings: [],
        variations: [
          { index: 0, label: "Direct & Concise", text: "Pulse Polio Drive on 2026-12-15 at District PHCs. Free. Helpline 1075.", char_count: 68, within_limit: true, validation_warnings: [] },
          { index: 1, label: "Detailed & Structured", text: "Official Notice: Pulse Polio Drive 2026-12-15 at District PHCs (Free). Call 1075.", char_count: 80, within_limit: true, validation_warnings: [] },
          { index: 2, label: "Community-Friendly", text: "Bring children to Pulse Polio Drive on 2026-12-15 at District PHCs! Free. Call 1075.", char_count: 84, within_limit: true, validation_warnings: [] },
        ],
      },
    });

    render(<AIStudio permissions={FULL_PERMISSIONS} />);
    fireEvent.click(screen.getByRole("button", { name: /Generate AI Campaign Draft/i }));

    await waitFor(() => {
      expect(aiApi.createGenerationJob).toHaveBeenCalledTimes(1);
    });
    expect(await screen.findByText(/Option 1: Direct & Concise/i, {}, { timeout: 3000 })).toBeInTheDocument();
    expect(screen.getByText(/Option 2: Detailed & Structured/i)).toBeInTheDocument();
    expect(screen.getByText(/Option 3: Community-Friendly/i)).toBeInTheDocument();
  });

  it("runs translation, segment personalization, rule-based tone analysis, and governance approval", async () => {
    aiApi.translateContent.mockResolvedValue({
      original_text: "Pulse Polio Drive on 2026-12-15. Helpline 1075.",
      translated_text: "पल्स पोलियो अभियान 2026-12-15 को। हेल्पलाइन 1075।",
      source_language: "en",
      target_language: "hi",
      provider: "gemini",
      model: "gemini-2.0-flash",
      preservation_warnings: [],
      sensitive_masked: false,
    });
    aiApi.personalizeContent.mockResolvedValue({
      original_text: "Pulse Polio Drive on 2026-12-15. Helpline 1075.",
      personalized_text: "Hello {{name}} in {{district}}, join Pulse Polio Drive on 2026-12-15. Helpline 1075.",
      variations: [],
      segment_summary: {
        name: "Meerut Citizens",
        matched_count: 12,
        consent_eligible_count: 9,
      },
      privacy_notice: "Only aggregate segment metadata was provided to the AI model.",
    });
    aiApi.analyzeTone.mockResolvedValue({
      analyzer_type: "rule_based_deterministic",
      detected_tone: "Direct / Administrative",
      sentiment_polarity: "Neutral / Informative",
      clarity_score: 92,
      urgency_level: "Standard",
      issues: [],
      suggestions: ["Clear actionable phrasing."],
      original_text: "Pulse Polio Drive",
      optimized_text: "Official Public Notice: Pulse Polio Drive",
    });
    govApi.decideCampaignApproval.mockResolvedValue({
      id: "appr-1",
      decision: "approved",
      version_hash: "abcdef1234567890",
    });

    render(<AIStudio permissions={FULL_PERMISSIONS} />);

    // Translation tab
    fireEvent.click(screen.getByRole("tab", { name: /Multilingual Translation/i }));
    fireEvent.change(screen.getByLabelText(/Source message to translate/i), {
      target: { value: "Pulse Polio Drive on 2026-12-15. Helpline 1075." },
    });
    fireEvent.click(screen.getByRole("button", { name: /Translate Content/i }));
    expect(await screen.findByDisplayValue(/पल्स पोलियो अभियान/i)).toBeInTheDocument();

    const output = screen.getByLabelText("Translated message output");
    const accept = screen.getByRole("button", { name: "Accept Translation" });
    expect(accept).toBeEnabled();
    fireEvent.change(output, { target: { value: "अभियान 2026-12-16 को। हेल्पलाइन 1075।" } });
    expect(accept).toBeDisabled();
    expect(screen.getByRole("button", { name: /Use & Proceed/ })).toBeDisabled();
    fireEvent.change(output, { target: { value: "अभियान 2026-12-15 को। हेल्पलाइन 1075।" } });
    expect(accept).toBeEnabled();

    // Personalization tab
    fireEvent.click(screen.getByRole("tab", { name: /Audience Personalization/i }));
    expect(await screen.findByText(/Meerut Citizens/i)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/Base message for personalization/i), {
      target: { value: "Pulse Polio Drive on 2026-12-15. Helpline 1075." },
    });
    fireEvent.click(screen.getByRole("button", { name: /Generate Segment-Personalized Variant/i }));
    expect(await screen.findByText(/9 \/ 12/i)).toBeInTheDocument();

    // Sentiment tab
    fireEvent.click(screen.getByRole("tab", { name: /Sentiment & Tone/i }));
    fireEvent.change(screen.getByLabelText(/Original message for tone analysis/i), {
      target: { value: "Pulse Polio Drive" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Analyze & Optimize Tone/i }));
    expect(await screen.findByDisplayValue(/Official Public Notice: Pulse Polio Drive/i)).toBeInTheDocument();

    // Governance tab
    fireEvent.click(screen.getByRole("tab", { name: /Quality & Compliance/i }));
    expect(await screen.findByText(/Channel Character Budget/i)).toBeInTheDocument();
    // Quality checks and governance detail are loaded independently.  Wait for
    // the submitted version controls rather than assuming the former implies
    // the latter is already rendered.
    fireEvent.change(await screen.findByPlaceholderText(/Document review verification details/i), {
      target: { value: "Verified facts and compliance checks." },
    });
    fireEvent.click(screen.getByRole("button", { name: /Approve Campaign Version/i }));
    await waitFor(() => {
      expect(govApi.decideCampaignApproval).toHaveBeenCalledWith(
        "camp-1",
        "ver-1",
        { decision: "approved", rationale: "Verified facts and compliance checks." }
      );
    });
  });
});
