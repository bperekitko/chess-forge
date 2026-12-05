const paths = {
  search: "M20 20l-5-5m2-5a7 7 0 1 1-14 0 7 7 0 0 1 14 0z",
  book: "M12 5c-3-2-6-2-9-1v15c3-1 6-1 9 1 3-2 6-2 9-1V4c-3-1-6-1-9 1zm0 0v15",
  puzzle:
    "M9 3H4v5a2 2 0 1 1 0 4v8h6a2 2 0 1 1 4 0h6v-6a2 2 0 1 0 0-4V3h-7a2 2 0 1 1-4 0z",
  crown: "m2 6 5 5 5-8 5 8 5-5-3 13H5zm3 16h14",
  flag: "M4 22V3m0 1c6-4 9 4 16 0l-3 5 3 4c-7 4-10-4-16 0",
  rating: "M5 20v-6m5 6V10m5 10V6m5 14V3",
  activity:
    "M3 3h4v4H3zm7 0h4v4h-4zm7 0h4v4h-4zM3 10h4v4H3zm7 0h4v4h-4zm7 0h4v4h-4zM3 17h4v4H3zm7 0h4v4h-4zm7 0h4v4h-4z",
  star: "m12 2 3.1 6.3 7 .9-5 5 1.2 7L12 18l-6.3 3.2 1.2-7-5-5 7-.9z",
  overview: "M3 11 12 3l9 8M5 10v11h5v-6h4v6h5V10",
  training: "M5 3l15 9-15 9z",
  dumbbell: "M2 10v4m3-6v8m3-10v12m0-6h8m0-6v12m3-10v8m3-6v4",
  profile: "M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0zm-12 14a8 8 0 0 1 16 0z",
  calendar:
    "M7 3v4m10-4v4M3 10h18M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z",
  library: "m12 3 9 5-9 5-9-5zm-9 9 9 5 9-5M3 16l9 5 9-5",
  settings:
    "M10 3h4l.6 2.4 1.8 1 2.4-.7 2 3.5-1.8 1.8v2l1.8 1.8-2 3.5-2.4-.7-1.8 1L14 21h-4l-.6-2.4-1.8-1-2.4.7-2-3.5L5 13v-2L3.2 9.2l2-3.5 2.4.7 1.8-1zM15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0z",
  target: "M21 12a9 9 0 1 1-9-9m5 9a5 5 0 1 1-5-5m0 5 8-8m-4 0h4v4",
  streak:
    "M12 22c-4.4 0-7.5-3-7.5-7 0-2.5 1.3-4.5 3.7-6.4-.3 2 1.3 2.7 1.3 2.7C11.3 9.5 12 6 11.6 2c5 3 7.9 7.5 7.9 12.7 0 4.1-3.1 7.3-7.5 7.3Zm0 0c-1.8 0-3-1.4-3-3s1-2.9 3-4.8c2 1.9 3 3.2 3 4.8s-1.2 3-3 3",
  trophy:
    "M7 3h10v6a5 5 0 0 1-10 0zm0 2H3v2a4 4 0 0 0 4 4m10-6h4v2a4 4 0 0 1-4 4m-5 3v6m-4 1h8",
  perfect:
    "M7 3v4m10-4v4M3 10h18M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2zm4 10 2 2 4-4",
  clock: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0zm-9-5v5l3 2",
};

export function Icon({ name }: { name: keyof typeof paths }) {
  return (
    <svg
      aria-hidden="true"
      focusable="false"
      className="ui-icon"
      data-icon={name}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={paths[name]} />
    </svg>
  );
}
