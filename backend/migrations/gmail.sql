-- Optional, independent of the personal workspace migration. Apply as schema owner.
BEGIN;
CREATE TABLE gmail_grants (
 organization_id uuid PRIMARY KEY REFERENCES organizations(id) ON DELETE CASCADE,
 connection_id uuid NOT NULL UNIQUE,
 status varchar(16) NOT NULL CHECK (status IN ('pending','active','revoked','disconnecting')),
 ciphertext text NOT NULL,
 updated timestamptz NOT NULL
);
CREATE TABLE gmail_deliveries (
 id uuid PRIMARY KEY,
 organization_id uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
 connection_id uuid NOT NULL,
 version_id uuid NOT NULL,
 member_id uuid NOT NULL,
 status varchar(16) NOT NULL CHECK(status IN ('reserved','accepted','unknown','rejected','blocked')),
 created timestamptz NOT NULL,
 UNIQUE(organization_id,version_id,member_id),
 FOREIGN KEY (organization_id,version_id) REFERENCES campaign_versions(organization_id,id),
 FOREIGN KEY (organization_id,member_id) REFERENCES audience_members(organization_id,id)
);
CREATE INDEX gmail_rate ON gmail_deliveries(organization_id,created);
ALTER TABLE gmail_grants ENABLE ROW LEVEL SECURITY;
ALTER TABLE gmail_grants FORCE ROW LEVEL SECURITY;
ALTER TABLE gmail_deliveries ENABLE ROW LEVEL SECURITY;
ALTER TABLE gmail_deliveries FORCE ROW LEVEL SECURITY;
CREATE POLICY gmail_grant_owner ON gmail_grants
 USING (organization_id = nullif(current_setting('app.current_org',true),'')::uuid)
 WITH CHECK (organization_id = nullif(current_setting('app.current_org',true),'')::uuid);
CREATE POLICY gmail_delivery_owner ON gmail_deliveries
 USING (organization_id = nullif(current_setting('app.current_org',true),'')::uuid)
 WITH CHECK (organization_id = nullif(current_setting('app.current_org',true),'')::uuid);
REVOKE ALL ON gmail_grants, gmail_deliveries FROM PUBLIC, sandeshvani_app;
GRANT SELECT,INSERT,UPDATE,DELETE ON gmail_grants TO sandeshvani_app;
GRANT SELECT,INSERT,UPDATE(status) ON gmail_deliveries TO sandeshvani_app;
COMMIT;
