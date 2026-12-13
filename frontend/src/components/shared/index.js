/**
 * components/shared/index.js
 *
 * Barrel for application-wide shared components that are used across
 * multiple pages and workspaces but are more domain-specific than the
 * primitive components/ui/ layer.
 *
 * Currently re-exports from components/ui/ for uniform import paths.
 * Move genuinely shared app-domain components here as they emerge.
 */
export { default as Button } from "../ui/Button";
export { default as Alert } from "../ui/Alert";
export { default as StatusBadge } from "../ui/StatusBadge";
export { default as DataTable } from "../ui/DataTable";
export { default as FormField } from "../ui/FormField";
export { default as Input } from "../ui/Input";
export { default as LoadingSkeleton } from "../ui/LoadingSkeleton";
export { default as EmptyState } from "../ui/EmptyState";
export { default as ConfirmDialog } from "../ui/ConfirmDialog";
