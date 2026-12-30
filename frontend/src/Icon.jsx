import React from "react";

const paths = {
  mic: "M9 5a3 3 0 0 1 6 0v6a3 3 0 0 1-6 0ZM5 10v1a7 7 0 0 0 14 0v-1m-7 8v4m-3 0h6",
  stop: "M7 7h10v10H7z",
  speaker: "M4 9h4l5-4v14l-5-4H4zm12 0a4 4 0 0 1 0 6m2-8a7 7 0 0 1 0 10",
  "speaker-off": "M4 9h4l5-4v14l-5-4H4zm12 1 4 4m0-4-4 4",
  book: "M6 3h14v18H6a3 3 0 0 1 0-6h14M3 18V6a3 3 0 0 1 3-3M8 8h7M8 11h4",
  phone: "M7 2h10a2 2 0 0 1 2 2v16a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2M11 18h2",
  exit: "M10 4H4v16h6m-1-8h12m-5-5 5 5-5 5",
  search: "M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0Zm-2 5 6 6",
  grid: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  list: "M3 5h2m4 0h12M3 12h2m4 0h12M3 19h2m4 0h12",
  next: "M4 12h16m-6-6 6 6-6 6",
  download: "M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5",
  people: "M14 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM3 20v-1a6 5 0 0 1 6-5h2a6 5 0 0 1 6 5v1M18 4q5 3 0 6m1 4q3 1 3 6",
  clock: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM12 7v5l3 2",
  credit: "M5 19 19 5M7 5h12v12",
  payment: "M19 5 5 19M5 7v12h12",
  chat: "M20 11a7 7 0 0 1-7 7H8l-4 3v-7a7 7 0 0 1 7-10h2a7 7 0 0 1 7 7ZM8 10h8m-8 4h5",
  close: "m6 6 12 12M18 6 6 18"
};

export default function Icon({ name }) {
  return (
    <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none"
      stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d={paths[name]} />
    </svg>
  );
}
