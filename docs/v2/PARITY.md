# Screen and workflow verification

The table describes tested scenarios. Navigation follows the existing role and permission mapping in workspaceAccess.js. Authorization remains server-side. No endpoint was added. The public entry is now / and the login form is at /login. Existing token query parameters retain priority.

| Screen | Access context | Evidence and scope | Dark | Light |
|---|---|---|---|---|
| Home | Public | Section links, Support, registration CTA, persistent theme, 360 px width and RTL example | [Dark](dark/view-landing.png) | [Light](light/view-landing.png) |
| Sign in | Public | Form validation, local API login, session refresh and sign out | [Dark](dark/view-login.png) | [Light](light/view-login.png) |
| Registration | Public | Form navigation in Chromium. Synthetic account creation via API | [Dark](dark/view-register.png) | [Light](light/view-register.png) |
| Verification | Token link | Token form and URL cleanup path. Test mail sink used by API fixture | [Dark](dark/view-verify.png) | [Light](light/view-verify.png) |
| Recovery | Public | Support link, refresh, back and forward navigation. No live email | [Dark](dark/view-recover.png) | [Light](light/view-recover.png) |
| Reset password | Token link | Reset form, token cleanup and empty token after reload. No real email | [Dark](dark/view-reset.png) | [Light](light/view-reset.png) |
| Organization selector | Membership | Workspace list, current selection and return to workspace | [Dark](dark/view-org-select.png) | [Light](light/view-org-select.png) |
| Switch organization | Membership | Two-organization browser fixture, scope confirmed after switching | [Dark](dark/view-switch.png) | [Light](light/view-switch.png) |
| My profile | Authenticated | Display name saved through local API. Dialog dismissal and focus tested with fixture | [Dark](dark/view-profile.png) | [Light](light/view-profile.png) |
| Overview | Campaign and analytics grants | Organization creation, real campaign count, simulated totals and recent runs | [Dark](dark/view-overview.png) | [Light](light/view-overview.png) |
| AI Campaign Assistant | Campaign access | Provider configuration, job history and studio navigation | [Dark](dark/view-ai-campaigns.png) | [Light](light/view-ai-campaigns.png) |
| Campaigns | Campaign read and create | Created record, saved version, checked placeholders and submitted for review | [Dark](dark/view-campaigns.png) | [Light](light/view-campaigns.png) |
| Communication channels | Template grants | Template creation, message content and version save | [Dark](dark/view-content.png) | [Light](light/view-content.png) |
| Approvals | Independent reviewer | Approved a submitted version as a second user | [Dark](dark/view-approvals.png) | [Light](light/view-approvals.png) |
| Contacts | Audience grants | Created and edited a contact, deactivated and reactivated it, and imported CSV | [Dark](dark/view-audience.png) | [Light](light/view-audience.png) |
| Segments | Segment grants | Previewed, saved and reloaded a two-contact segment | [Dark](dark/view-segments.png) | [Light](light/view-segments.png) |
| Consent | Consent and processing basis grants | Recorded processing basis and channel consent on synthetic contact | [Dark](dark/view-consent.png) | [Light](light/view-consent.png) |
| Distribution and scheduling | Distribution grants | Launched simulated run and inspected attempts. Schedule UI retained | [Dark](dark/view-distribution.png) | [Light](light/view-distribution.png) |
| Delivery analytics | Analytics grants | Checked totals, engagement, feedback, channel and language breakdowns, CSV download | [Dark](dark/view-analytics.png) | [Light](light/view-analytics.png) |
| Organization | Organization administrator | Directory and profile render. Provisioned tenant and saved organization name | [Dark](dark/view-organization.png) | [Light](light/view-organization.png) |
| Team and permissions | Member and role grants | Added registered reviewer and confirmed reviewer access | [Dark](dark/view-roles.png) | [Light](light/view-roles.png) |
| Audit log | Audit read | Loaded latest events and found version submission | [Dark](dark/view-audit.png) | [Light](light/view-audit.png) |
| Organization settings | Organization update | Saved profile, checked Gmail unavailable state and repaired standard distribution grants | [Dark](dark/view-org-settings.png) | [Light](light/view-org-settings.png) |
| Platform administration | Platform operator | Browser fixture only. Checked all four existing tabs and sample labels | [Dark](dark/view-platform.png) | [Light](light/view-platform.png) |
| Generated drafts | Local Ollama | Three distinct variations and required campaign facts | [Dark](ai-dark/generation.png) | [Light](ai-light/generation.png) |
| Hindi translation | Local Ollama | Devanagari output and zero preservation warnings | [Dark](ai-dark/translation.png) | [Light](ai-light/translation.png) |
| Independent decision | Reviewer | Approved version and recorded rationale | [Dark](ai-dark/approval.png) | [Light](ai-light/approval.png) |
| Delivery events | Distribution grants | Simulated deliveries and attempt history | [Dark](ai-dark/tracking.png) | [Light](ai-light/tracking.png) |
| Simulation scheduler | Distribution grants | Created a future simulation, paused it, resumed it and confirmed cancellation. | [Dark](dark/scheduler.png) | [Light](light/scheduler.png) |
| Request changes | Independent reviewer | Requested a clarification, saved a new version, resubmitted it and obtained approval. | [Dark](dark/changes-requested.png) | [Light](light/changes-requested.png) |
| Approver | Server role after refresh | Reviewed the submitted campaign. Verified overview, campaigns, approvals and analytics access. | [Dark](dark/role-approver.png) | [Light](light/role-approver.png) |
| Campaign Manager | Server role after refresh | Verified eight destinations, including contact creation, campaign creation and distribution. Approval access disappeared after revocation. | [Dark](dark/role-manager.png) | [Light](light/role-manager.png) |
| Communication Team | Server role after refresh | Verified six destinations including AI and templates. Contact creation, campaign creation, segments and distribution were unavailable. | [Dark](dark/role-communications.png) | [Light](light/role-communications.png) |
