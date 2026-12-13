import { Brand, ThemeSwitch } from "../../components/ui/Brand";
import { useState } from "react";
import { useAuth } from "../../context";
import Button from "../../components/ui/Button";
import Input from "../../components/ui/Input";
import FormField from "../../components/ui/FormField";
import Alert from "../../components/ui/Alert";
import StatusBadge from "../../components/ui/StatusBadge";
import apiClient from "../../api/client";

const OrgSelect = ({ onSelectComplete }) => {
  const { activeOrg, organizations, selectOrg, createOrg } = useAuth();
  const [isSwitching, setIsSwitching] = useState(null);
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [orgName, setOrgName] = useState("");
  const [orgSlug, setOrgSlug] = useState("");
  const [isCreating, setIsCreating] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");

  const handleSwitch = async (orgId) => {
    setIsSwitching(orgId);
    setErrorMessage("");
    try {
      await selectOrg(orgId);
      if (onSelectComplete) {
        onSelectComplete();
      }
    } catch (err) {
      setErrorMessage(err.message || "Failed to switch organization context.");
    } finally {
      setIsSwitching(null);
    }
  };

  const handleCreateOrg = async (e) => {
    e.preventDefault();
    setIsCreating(true);
    setErrorMessage("");
    try {
      if (createOrg) {
        await createOrg(orgName, orgSlug);
      } else {
        const res = await apiClient.post("/organizations", {
          name: orgName.trim(),
          slug: orgSlug.trim().toLowerCase(),
        });
        await selectOrg(res.data.id);
      }
      setShowCreateForm(false);
      setOrgName("");
      setOrgSlug("");
      if (onSelectComplete) {
        onSelectComplete();
      }
    } catch (err) {
      setErrorMessage(
        err.message || err.response?.data?.detail || "Failed to create organization."
      );
    } finally {
      setIsCreating(false);
    }
  };

  return (
    <div className="max-w-2xl mx-auto my-8 p-8 bg-base-100 border border-base-300 rounded-2xl shadow-sm space-y-6">
      <div>
        <div className="flex items-center justify-between mb-8"><Brand/><ThemeSwitch/></div>
        <h1 className="text-3xl font-bold">Organization workspaces</h1>
        <p className="text-sm text-base-content/70 mt-1">
          Choose an organization to manage its campaigns and contacts.
        </p>
      </div>

      {errorMessage && (
        <Alert variant="error" title="Action Error">
          {errorMessage}
        </Alert>
      )}

      <div className="space-y-3">
        {organizations.length === 0 ? (
          <div className="p-8 text-center bg-base-200/60 border border-base-300 rounded-lg text-base-content/70 space-y-3">
            <p className="text-sm">You are not currently an active member of any organization.</p>
            <p className="text-xs text-base-content/60">
              Provision an institutional tenant below or ask your department administrator for an invitation.
            </p>
          </div>
        ) : (
          organizations.map((org) => {
            const isActive = activeOrg?.id === org.id;
            return (
              <div
                key={org.id}
                className={`flex items-center justify-between p-4 border rounded-lg transition-colors ${
                  isActive
                    ? "border-primary bg-primary/10"
                    : "border-base-300 hover:border-primary/50 bg-base-100/90 backdrop-blur-sm"
                }`}
              >
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-base-content">{org.name}</span>
                    <span className="text-xs font-mono text-base-content/60">({org.slug})</span>
                    {isActive && (
                      <span className="text-xs font-bold text-primary bg-primary/10 px-2 py-0.5 rounded">
                        Active Context
                      </span>
                    )}
                  </div>
                  <div className="mt-1">
                    <StatusBadge status={org.status} />
                  </div>
                </div>

                <div>
                  {isActive ? (
                    <Button variant="outline" size="sm" disabled>
                      Selected
                    </Button>
                  ) : (
                    <Button
                      variant="primary"
                      size="sm"
                      isLoading={isSwitching === org.id}
                      onClick={() => handleSwitch(org.id)}
                    >
                      Switch To
                    </Button>
                  )}
                </div>
              </div>
            );
          })
        )}
      </div>

      <button className="btn btn-ghost" onClick={onSelectComplete}>Back to workspace</button>
      <div className="pt-4 border-t border-base-300">
        {!showCreateForm ? (
          <Button
            variant="outline"
            onClick={() => setShowCreateForm(true)}
            className="w-full"
          >
            + Provision New Organization
          </Button>
        ) : (
          <form onSubmit={handleCreateOrg} className="p-4 bg-base-200/60 border border-base-300 rounded-lg space-y-4">
            <h3 className="font-semibold text-sm text-base-content">Provision Organization</h3>
            <FormField label="Department / Institution Name" required>
              <Input
                placeholder="e.g. Department of Public Health"
                value={orgName}
                onChange={(e) => setOrgName(e.target.value)}
                disabled={isCreating}
                required
              />
            </FormField>
            <FormField label="Tenant Identifier / Slug" required helperText="Lowercase letters, numbers and hyphens">
              <Input
                placeholder="e.g. dept-public-health"
                value={orgSlug}
                onChange={(e) => setOrgSlug(e.target.value)}
                disabled={isCreating}
                required
              />
            </FormField>

            <div className="flex justify-end gap-2 pt-2">
              <Button
                variant="ghost"
                size="sm"
                type="button"
                onClick={() => setShowCreateForm(false)}
                disabled={isCreating}
              >
                Cancel
              </Button>
              <Button
                variant="primary"
                size="sm"
                type="submit"
                isLoading={isCreating}
              >
                Create & Switch
              </Button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
};

export default OrgSelect;
