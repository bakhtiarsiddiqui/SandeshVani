import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import DistributionStudio from "../distribution/DistributionStudio";
import * as distApi from "../../api/endpoints/distribution";
import * as govApi from "../../api/endpoints/governance";

vi.mock("../../api/endpoints/governance", () => ({
  listCampaigns: vi.fn(),
}));

vi.mock("../../api/endpoints/distribution", () => ({
  listSchedules: vi.fn(),
  createSchedule: vi.fn(),
  updateSchedule: vi.fn(),
  cancelSchedule: vi.fn(),
  duplicateCampaign: vi.fn(),
  executeCampaignDistribution: vi.fn(),
  listExecutions: vi.fn(),
  pauseExecution: vi.fn(),
  resumeExecution: vi.fn(),
  cancelExecution: vi.fn(),
  listDistributionMessages: vi.fn(),
  getMessageEvents: vi.fn(),
  getExecutionAnalytics: vi.fn(),
  compareExecutionAnalytics: vi.fn(),
  exportExecutionAnalytics: vi.fn(),
  listFeedback: vi.fn(),
  submitFeedback: vi.fn(),
  runSimulation: vi.fn(),
  listSimulationConfigs: vi.fn(),
  createSimulationConfig: vi.fn(),
  updateSimulationConfig: vi.fn(),
  listSimulationProfiles: vi.fn(),
  createSimulationProfile: vi.fn(),
}));

const ADMIN_PERMS = [
  "campaigns.distribution.manage",
  "campaigns.analytics.view",
  "campaigns.simulation.manage",
  "distribution:mock_execute",
  "analytics:read",
];

const MOCK_ANALYTICS = {
  execution_id: "exec-1111-aaaa",
  campaign_id: "camp-1",
  campaign_title: "Monsoon Prevention Drive",
  execution_status: "completed",
  execution_mode: "hybrid_sim",
  execution_speed: "accelerated",
  audience_mode: "hybrid",
  target_audience_size: 10000,
  simulated: true,
  total_messages: 10000,
  delivered_count: 9380,
  failed_count: 620,
  retrying_count: 0,
  permanently_failed_count: 620,
  queued_count: 0,
  cancelled_count: 0,
  delivery_rate: 93.8,
  failure_rate: 6.2,
  total_engagement_events: 14200,
  unique_engaged_messages: 7100,
  engagement_rate: 75.7,
  engagement_by_type: { open: 7100, read: 5200, click: 1900 },
  channel_breakdown: [
    {
      channel: "whatsapp",
      total_messages: 10000,
      delivered: 9380,
      failed: 620,
      retrying: 0,
      permanently_failed: 620,
      queued: 0,
      cancelled: 0,
      delivery_rate: 93.8,
      engagement_count: 14200,
      engagement_rate: 75.7,
      events_by_type: { open: 7100, read: 5200, click: 1900 },
    },
  ],
  language_breakdown: [
    {
      language: "hi",
      total_messages: 5000,
      delivered: 4700,
      failed: 300,
      permanently_failed: 300,
      delivery_rate: 94.0,
      engagement_count: 7200,
      engagement_rate: 76.6,
    },
  ],
  timeline: [{ bucket_label: "Whatsapp", delivered: 9380, failed: 620, engagement: 14200 }],
  feedback_summary: {
    total: 4,
    synthetic_count: 3,
    real_count: 1,
    positive: 3,
    neutral: 1,
    negative: 0,
    average_score: 82.5,
  },
};

describe("DistributionStudio Milestone 3 Workspace", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    govApi.listCampaigns.mockResolvedValue([
      { id: "camp-1", name: "Monsoon Prevention Drive", purpose_code: "monsoon_health", status: "approved" },
    ]);
    distApi.listExecutions.mockResolvedValue([
      {
        id: "exec-1111-aaaa",
        status: "completed",
        target_audience_size: 10000,
        channels: ["whatsapp"],
        delivered_count: 9380,
        summary: { delivered: 9380 },
      },
    ]);
    distApi.compareExecutionAnalytics.mockResolvedValue({
      items: [
        {
          execution_id: "exec-1111-aaaa",
          campaign_title: "Monsoon Prevention Drive",
          status: "completed",
          total_messages: 10000,
          delivered_count: 9380,
          delivery_rate: 93.8,
          failure_rate: 6.2,
          engagement_rate: 75.7,
          positive_feedback_ratio: 75.0,
        },
      ],
    });
    distApi.listSchedules.mockResolvedValue([]);
    distApi.listSimulationConfigs.mockResolvedValue([
      {
        id: "cfg-1",
        version_number: 1,
        name: "Default Hybrid Simulation",
        default_audience_size: 10000,
        simulation_speed: "accelerated",
        is_active: true,
      },
    ]);
    distApi.listSimulationProfiles.mockResolvedValue([
      {
        id: "prof-1",
        name: "Urban Citizen",
        preferred_channel: "whatsapp",
        preferred_language: "hi",
        engagement_propensity: 1.1,
        reachability_score: 0.95,
      },
    ]);
    distApi.getExecutionAnalytics.mockResolvedValue(MOCK_ANALYTICS);
    distApi.listFeedback.mockResolvedValue([
      {
        id: "fb-1",
        channel: "whatsapp",
        language: "hi",
        source: "synthetic",
        sentiment_category: "positive",
        sentiment_score: 88,
        feedback_text: "Clear guidance on safe water.",
      },
    ]);
    distApi.listDistributionMessages.mockResolvedValue({
      items: [
        {
          id: "msg-1",
          recipient_key: "sim-exec1111-000000",
          channel: "whatsapp",
          language: "hi",
          status: "delivered",
          retry_count: 0,
        },
      ],
      total: 1,
    });
  });

  it("does not send management requests based on legacy mock permissions", async () => {
    render(<DistributionStudio permissions={["analytics:read","distribution:mock_execute"]}/>);
    expect(screen.getByRole("alert")).toHaveTextContent("Repair distribution permissions");
    expect(screen.queryByText("Run Hybrid Simulation Now")).toBeNull();
    expect(distApi.listSchedules).not.toHaveBeenCalled();
  });

  it("shows an actionable analytics empty state without loading privileged endpoints", async () => {
    distApi.compareExecutionAnalytics.mockResolvedValue({ items:[] });
    render(<DistributionStudio initialTab="analytics" permissions={["campaigns.analytics.view"]}/>);
    await screen.findByText(/No distribution runs yet/);
    expect(distApi.listExecutions).not.toHaveBeenCalled();
    expect(distApi.getExecutionAnalytics).not.toHaveBeenCalled();
  });

  it("renders hybrid simulation notice, 9 navigation tabs, SVG charts, and triggers execution", async () => {
    distApi.executeCampaignDistribution.mockResolvedValue({
      id: "exec-2222-bbbb",
      status: "completed",
      target_audience_size: 10000,
      channels: ["whatsapp", "sms"],
    });

    render(<DistributionStudio permissions={ADMIN_PERMS} initialTab="overview" />);

    expect(await screen.findByText(/HYBRID SIMULATION MODE/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Scheduler" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Delivery Tracking" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Simulation Settings" })).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByRole("img", { name: /Channel delivery and engagement rates/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Run Hybrid Simulation Now/i }));
    await waitFor(() => {
      expect(distApi.executeCampaignDistribution).toHaveBeenCalledWith(
        "camp-1",
        expect.objectContaining({
          channels: ["whatsapp", "sms"],
          languages: ["en", "hi"],
          audience_mode: "hybrid",
          target_audience_size: 10000,
          simulation_speed: "accelerated",
          run_immediately: true,
        })
      );
    });
  });

  it("supports submitting real citizen feedback and creating simulation profiles", async () => {
    distApi.submitFeedback.mockResolvedValue({
      id: "fb-real-1",
      source: "real",
      sentiment_category: "positive",
    });
    distApi.createSimulationProfile.mockResolvedValue({
      id: "prof-2",
      name: "Rural SMS Reader",
    });

    render(<DistributionStudio permissions={ADMIN_PERMS} initialTab="feedback" />);

    const textarea = await screen.findByPlaceholderText(/verified citizen feedback/i);
    fireEvent.change(textarea, {
      target: { value: "Thank you for sending clear instructions on WhatsApp!" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Submit Real Feedback/i }));

    await waitFor(() => {
      expect(distApi.submitFeedback).toHaveBeenCalledWith(
        expect.objectContaining({
          execution_id: "exec-1111-aaaa",
          source: "real",
        })
      );
    });

    fireEvent.click(screen.getByRole("button", { name: "Simulation Settings" }));
    const profileInput = await screen.findByPlaceholderText(/Persona profile name/i);
    fireEvent.change(profileInput, { target: { value: "Rural SMS Reader" } });
    fireEvent.click(screen.getByRole("button", { name: "Add Profile" }));

    await waitFor(() => {
      expect(distApi.createSimulationProfile).toHaveBeenCalledWith(
        expect.objectContaining({
          name: "Rural SMS Reader",
        })
      );
    });
  });

  it("hides distribution launch controls for analytics-only users", async () => {
    render(
      <DistributionStudio
        permissions={["campaigns.analytics.view", "analytics:read"]}
        initialTab="overview"
      />
    );
    await waitFor(() => {
      expect(distApi.compareExecutionAnalytics).toHaveBeenCalled();
    });
    expect(screen.queryByRole("button", { name: /Run Hybrid Simulation Now/i })).not.toBeInTheDocument();
  });
});
