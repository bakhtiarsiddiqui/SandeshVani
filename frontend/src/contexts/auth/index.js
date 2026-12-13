/**
 * contexts/auth/ — granular auth context re-exports.
 * Provides named, path-stable re-exports for new code that wants
 * to import from the logical contexts/auth/ namespace.
 */
export { AuthProvider } from "../../context/AuthContext";
export { default as useAuth } from "../../context/useAuth";
export { default as AuthContext } from "../../context/authContextDefinition";
