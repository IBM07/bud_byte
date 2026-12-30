/**
 * Colours of the paper, ink, marker and screens in the room. They are the LIGHT theme's
 * tokens in both themes (palette.test.ts keeps them equal): a note is white paper at night
 * too, and the world shader (uDark) darkens the whole room. With the dark tokens a note was
 * darkened twice and came out black.
 */
export type Palette = {
  paper: string;
  ink: string;
  mark: string;
  primary: string;
  font: string;
  dark: boolean;
};

export function readPalette(): Palette {
  return {
    paper: "#fffef8",
    ink: "#23302a",
    mark: "#ddf07e",
    primary: "#1d5e52",
    font: getComputedStyle(document.body).fontFamily,
    dark: document.documentElement.classList.contains("dark"),
  };
}
