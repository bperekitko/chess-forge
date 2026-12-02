import type { SavedConfiguration } from "./configuration";

export const testConfiguration: SavedConfiguration = {
  profile: {
    display_name: "Test Player",
    chess_com_username: null,
    rating: null,
  },
  schedule: { days: ["tuesday", "saturday"], session_minutes: 25 },
  campaign: null,
  revision: 1,
};
