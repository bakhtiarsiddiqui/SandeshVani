import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import App from '../App';

const mockPost = vi.fn();
const mockGet = vi.fn();

vi.mock('../api/client', () => ({
  default: {
    post: (...args) => mockPost(...args),
    get: (...args) => mockGet(...args),
    interceptors: {
      request: { use: vi.fn() },
      response: { use: vi.fn() },
    },
    defaults: { headers: { common: {} } },
  },
  setAccessToken: vi.fn(),
  clearAccessToken: vi.fn(),
  setCsrfToken: vi.fn(),
  setActiveOrgId: vi.fn(),
  registerAuthFailureCallback: vi.fn(),
}));

beforeEach(() => {
  vi.clearAllMocks();
});

describe('Direct Admin Dashboard Access & Organization Flow', () => {
  it('navigates directly to the Admin Dashboard upon login with an active organization (no interstitial)', async () => {
    // 1. Initial refresh fails -> shows login
    mockPost.mockRejectedValueOnce({ response: { status: 401 } });

    // 2. Login succeeds
    mockPost.mockResolvedValueOnce({
      data: {
        access_token: 'valid.admin.jwt',
        csrf_token: 'csrf-token-123',
        user: { id: 'u1', email: 'admin@district.gov.in', full_name: 'District Admin' },
        active_organization: { id: 'org-1', name: 'National Health Mission', slug: 'nhm-district' },
        organizations: [{ id: 'org-1', name: 'National Health Mission', slug: 'nhm-district' }],
        roles: ['Organization Administrator'],
        permissions: ['campaigns:read', 'members:read', 'roles:read'],
      },
    });

    // 3. /auth/me returns active organization snapshot
    mockGet.mockImplementation((url) => {
      if (url === '/platform/me') {
        return Promise.resolve({ data: { platform_roles: [], platform_permissions: [] } });
      }
      return Promise.resolve({
        data: {
          user: { id: 'u1', email: 'admin@district.gov.in', full_name: 'District Admin' },
          active_organization: { id: 'org-1', name: 'National Health Mission', slug: 'nhm-district' },
          organizations: [{ id: 'org-1', name: 'National Health Mission', slug: 'nhm-district' }],
          roles: ['Organization Administrator'],
          permissions: ['campaigns:read', 'members:read', 'roles:read'],
        },
      });
    });

    render(<App />);

    // Wait for login screen
    const signInBtn = await screen.findByRole('button', { name: /sign in/i });
    expect(signInBtn).toBeInTheDocument();

    // Fill credentials
    await userEvent.type(screen.getByPlaceholderText(/officer@department\.gov\.in/i), 'admin@district.gov.in');
    await userEvent.type(screen.getByPlaceholderText(/••••••••/), 'ValidPassword123!');
    await userEvent.click(signInBtn);

    // Should land directly on Admin Dashboard
    await waitFor(() => {
      expect(screen.getByText('National Health Mission')).toBeInTheDocument();
    });

    // Verify there is NO mandatory "Institutional Organizations" interstitial page heading
    expect(screen.queryByRole('heading', { name: 'Institutional Organizations' })).not.toBeInTheDocument();

    // Verify user info is visible
    expect(screen.getByText('admin@district.gov.in')).toBeInTheDocument();
  });

  it('navigates directly to the Admin Dashboard when user has no organization, displaying contextual first-run setup card', async () => {
    // 1. Initial refresh fails
    mockPost.mockRejectedValueOnce({ response: { status: 401 } });

    // 2. Login succeeds with no organizations
    mockPost.mockResolvedValueOnce({
      data: {
        access_token: 'new.admin.jwt',
        csrf_token: 'csrf-new-123',
        user: { id: 'u2', email: 'newadmin@district.gov.in', full_name: 'New Admin' },
        active_organization: null,
        organizations: [],
        roles: [],
        permissions: [],
      },
    });

    // 3. /auth/me returns no active organization
    mockGet.mockImplementation((url) => {
      if (url === '/platform/me') {
        return Promise.resolve({ data: { platform_roles: [], platform_permissions: [] } });
      }
      return Promise.resolve({
        data: {
          user: { id: 'u2', email: 'newadmin@district.gov.in', full_name: 'New Admin' },
          active_organization: null,
          organizations: [],
          roles: [],
          permissions: [],
        },
      });
    });

    render(<App />);

    const signInBtn = await screen.findByRole('button', { name: /sign in/i });
    await userEvent.type(screen.getByPlaceholderText(/officer@department\.gov\.in/i), 'newadmin@district.gov.in');
    await userEvent.type(screen.getByPlaceholderText(/••••••••/), 'ValidPassword123!');
    await userEvent.click(signInBtn);

    // Should land directly on Admin Dashboard (Overview)
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Institutional Organization Setup' })).toBeInTheDocument();
    });

    // Does NOT show the blocking full-page Institutional Organizations page
    expect(screen.queryByText(/You are not currently an active member of any organization\./i)).not.toBeInTheDocument();

    // Overview setup form is available
    expect(screen.getByPlaceholderText(/Department of Public Health/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Provision Organization & Activate/i })).toBeInTheDocument();
  });

  it('allows provisioning an organization from the Overview setup card and updates context immediately', async () => {
    // Session restoration with no active org
    mockPost.mockResolvedValueOnce({
      data: { access_token: 'init.token', csrf_token: 'csrf' },
    });
    mockGet.mockImplementation((url) => {
      if (url === '/platform/me') {
        return Promise.resolve({ data: { platform_roles: [], platform_permissions: [] } });
      }
      return Promise.resolve({
        data: {
          user: { id: 'u3', email: 'director@health.gov.in', full_name: 'Director' },
          active_organization: null,
          organizations: [],
          roles: [],
          permissions: [],
        },
      });
    });

    render(<App />);

    // Wait for Overview with setup card
    const nameInput = await screen.findByPlaceholderText(/Department of Public Health/i);
    expect(screen.getByPlaceholderText(/dept-public-health/i)).toBeInTheDocument();
    const provisionBtn = screen.getByRole('button', { name: /Provision Organization & Activate/i });

    // Mock organization creation API response
    const newOrg = { id: 'new-org-id', name: 'State Health Board', slug: 'state-health-board', status: 'active' };
    mockPost.mockImplementation((url) => {
      if (url === '/organizations') {
        return Promise.resolve({ data: newOrg });
      }
      if (url === '/auth/select-org') {
        return Promise.resolve({
          data: {
            access_token: 'org-scoped.jwt.token',
            active_organization: newOrg,
            roles: ['Organization Administrator'],
            permissions: ['campaigns:create', 'members:create'],
          },
        });
      }
      return Promise.reject(new Error(`Unexpected POST url: ${url}`));
    });

    // When fetchMe is re-called after provisioning:
    mockGet.mockImplementation((url) => {
      if (url === '/platform/me') {
        return Promise.resolve({ data: { platform_roles: [], platform_permissions: [] } });
      }
      return Promise.resolve({
        data: {
          user: { id: 'u3', email: 'director@health.gov.in', full_name: 'Director' },
          active_organization: newOrg,
          organizations: [newOrg],
          roles: ['Organization Administrator'],
          permissions: ['campaigns:create', 'members:create'],
        },
      });
    });

    await userEvent.type(nameInput, 'State Health Board');
    await userEvent.click(provisionBtn);

    // After provisioning, the header updates with the new organization name
    await waitFor(() => {
      expect(screen.getByText('State Health Board')).toBeInTheDocument();
    });

    // The first-run setup card disappears because activeOrg is now set!
    expect(screen.queryByRole('heading', { name: 'Institutional Organization Setup' })).not.toBeInTheDocument();
  });

  it('renders all 12 workspaces in grouped sidebar navigation when activeOrg is null and supports contextual workspace access', async () => {
    // Session restoration with null active_organization
    mockPost.mockResolvedValueOnce({
      data: { access_token: 'valid.token', csrf_token: 'csrf-1' },
    });
    mockGet.mockImplementation((url) => {
      if (url === '/platform/me') {
        return Promise.resolve({ data: { platform_roles: [], platform_permissions: [] } });
      }
      return Promise.resolve({
        data: {
          user: { id: 'u4', email: 'officer@up.gov.in', full_name: 'Nodal Officer' },
          active_organization: null,
          organizations: [],
          roles: [],
          permissions: [],
        },
      });
    });

    render(<App />);

    // Wait for Overview to mount
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Institutional Organization Setup' })).toBeInTheDocument();
    });

    // Verify all 4 SaaS navigation section groups are rendered in the sidebar
    const sidebar = screen.getByRole('complementary', { name: /sidebar navigation/i });
    expect(within(sidebar).getByText('MAIN')).toBeInTheDocument();
    expect(within(sidebar).getByText('CAMPAIGN OPERATIONS')).toBeInTheDocument();
    expect(within(sidebar).getByText('GOVERNANCE')).toBeInTheDocument();
    expect(within(sidebar).getByText('ADMINISTRATION')).toBeInTheDocument();

    // Verify all 12 workspaces are rendered in the sidebar
    const expectedWorkspaces = [
      'Overview',
      'Campaign Management',
      'AI Campaign Assistant',
      'Audience Management',
      'Audience Segmentation',
      'Governance & Approvals',
      'Audit Logs',
      'Organization Management',
      'Communication Channels',
      'Analytics & Reports',
      'User & Role Management',
      'Settings',
    ];
    for (const name of expectedWorkspaces) {
      expect(within(sidebar).getByRole('button', { name: new RegExp(name, 'i') })).toBeInTheDocument();
    }

    // Click on AI Campaign Assistant in sidebar -> should show contextual organization requirement card
    await userEvent.click(within(sidebar).getByRole('button', { name: /AI Campaign Assistant/i }));
    await waitFor(() => {
      expect(screen.getByText(/Organization Context Required/i)).toBeInTheDocument();
    });
    expect(screen.getByRole('button', { name: /Go to Organization Setup/i })).toBeInTheDocument();

    // Click on Organization Management in sidebar -> should navigate directly to Organization Administration (operational without activeOrg)
    await userEvent.click(within(sidebar).getByRole('button', { name: /Organization Management/i }));
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Organization Administration' })).toBeInTheDocument();
    });
    expect(screen.getByText('Tenant Organizations')).toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: /\+ Create Organization/i }).length).toBeGreaterThanOrEqual(1);
  });
});
