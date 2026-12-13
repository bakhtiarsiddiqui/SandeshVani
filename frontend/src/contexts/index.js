/**
 * contexts/ — canonical auth context re-export.
 *
 * The implementation lives in context/ (singular) for backward compatibility.
 * New code should import from here (src/contexts) rather than src/context.
 * Both paths resolve identically; no duplicate state is created.
 */
export { AuthProvider, useAuth } from "../context";
export { default as AuthContext } from "../context/authContextDefinition";
