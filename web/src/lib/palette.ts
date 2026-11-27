import { currentTheme } from "./theme";

/** Validated categorical palette (dataviz skill reference instance), fixed order. */
const CAT_LIGHT = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"];
const CAT_DARK = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"];
/** Sequential blue ramp, light -> dark. */
export const SEQ = ["#b6d5f8", "#84b9f3", "#519ced", "#257de0", "#1b64be", "#1757ac", "#0e3d7e"];
export const SEQ_DARK = ["#1757ac", "#1b64be", "#2370cd", "#338ced", "#519ced", "#84b9f3", "#b6d5f8"];

export const categorical = () => (currentTheme() === "dark" ? CAT_DARK : CAT_LIGHT);
export const sequential = () => (currentTheme() === "dark" ? SEQ_DARK : SEQ);
export const ACCENT = () => (currentTheme() === "dark" ? "#f0804c" : "#e4602a");
export const SECOND = () => (currentTheme() === "dark" ? "#338ced" : "#257de0");
export const MUTED = () => (currentTheme() === "dark" ? "#3a3631" : "#d9d3c8");
