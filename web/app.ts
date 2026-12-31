const glyphs = {
  Home: "M3 11 12 3l9 8M5 10v11h5v-7h4v7h5V10",
  Library: "M4 4v16M8 4v16M12 4v16M16 5l4 14",
  Discover: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M16 8l-3 5-5 3 3-5Z",
  Categories: "M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z",
  Maps: "M3 6l6-3 6 3 6-3v15l-6 3-6-3-6 3ZM9 3v15M15 6v15",
  Adventures: "M3 5q5-2 9 1 4-3 9-1v15q-5-2-9 1-4-3-9-1ZM12 6v15",
  Tokens:
    "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M15 10a3 3 0 1 1-6 0 3 3 0 0 1 6 0M6 18q6-7 12 0",
  Assets: "M12 3l10 5-10 5L2 8ZM2 12l10 5 10-5M2 16l10 5 10-5",
  Books: "M5 4q0-1 2-1h12v18H7q-2 0-2-2ZM5 19q0-2 2-2h12M9 7h6",
  Audio: "M3 14v-4M8 19V5M13 22V2M18 17V7M22 14v-4",
  "3D models": "M12 2l9 5v10l-9 5-9-5V7ZM12 22V12L3 7M12 12l9-5",
  Foundry: "M12 2 2 10l4 10h12l4-10ZM2 10h20M6 20l6-18 6 18Z",
  saved: "M6 4q0-1 1-1h10q1 0 1 1v17l-6-4-6 4Z",
};
const icon = (n) =>
  '<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path d="' +
  (glyphs[n] || glyphs.saved) +
  '"/></svg>';
