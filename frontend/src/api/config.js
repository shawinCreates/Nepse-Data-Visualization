// Single source of truth for the backend URL.
// Override in a .env file at the project root with:
//   VITE_API_BASE_URL=http://localhost:8000/api
export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000/api";
