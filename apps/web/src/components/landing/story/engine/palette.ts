/** Colours read from the live design tokens, so the world follows the theme. */
export type Palette = {
  paper: string;
  ink: string;
  mark: string;
  primary: string;
  bg: string;
  font: string;
  dark: boolean;
};

export function readPalette(): Palette {
  const css = getComputedStyle(document.documentElement);
  const v = (name: string, fallback: string) => css.getPropertyValue(name).trim() || fallback;
  const dark = document.documentElement.classList.contains("dark");
  return {
    paper: v("--paper", "#fffef8"),
    ink: v("--paper-ink", "#23302a"),
    mark: v("--highlight", "#ddf07e"),
    primary: v("--primary", "#1d5e52"),
    bg: v("--bg", "#f2f4f0"),
    font: getComputedStyle(document.body).fontFamily,
    dark,
  };
}
