// Agent and verdict colours, shared by the 3D scene, the 2D fallback and the panels (mirrors art/STYLE.md).
export const AGENT_COLOR: Record<string, string> = {
  scout: "#9B6BFF", trapper: "#FF8A3D", timing: "#7FB2FF", tactician: "#4FD1FF", critic: "#FF5C7A", reviewer: "#FFC94D", ledger: "#3EE6B0", system: "#8FA3BF",
};
export const VERDICT_COLOR = { accepted: "#3EE68A", struck: "#6B7280", disputed: "#FFB020", pending: "#B48CFF" } as const;
export const ROUTE_COLOR = "#B48CFF";
export const OBJECTION_COLOR = "#FF4D5E";
export const CONFIRM_COLOR = "#FFB020";
