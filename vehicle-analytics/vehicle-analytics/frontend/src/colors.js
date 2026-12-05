// Map classifier colour labels to swatch colours for the UI.
export const COLOR_HEX = {
  black: "#1f1f1f", white: "#f5f5f5", silver: "#c0c0c0", gray: "#808080", grey: "#808080",
  red: "#e53935", blue: "#1e88e5", green: "#43a047", yellow: "#fdd835", brown: "#795548",
  orange: "#fb8c00", unknown: "#546e7a",
};
export const hex = (name) => COLOR_HEX[(name || "unknown").toLowerCase()] || "#546e7a";
