export const messages = {
  brand: "ChessForge",
  navigation: "Main navigation",
  skip: "Skip to content",
  retry: "Retry connection",
  checking: "Checking backend connection…",
  connected: "Backend connected",
  unavailable: "Backend unavailable",
  missingTitle: "Page unavailable",
  missingDescription:
    "This workspace is unavailable in this build. Choose a page from the sidebar.",
  pages: {
    overview: {
      title: "Overview",
      description: "Your chess training at a glance.",
    },
    training: {
      title: "Training",
      description: "Build training programs and schedule daily missions.",
    },
    calendar: {
      title: "Calendar",
      description: "Browse scheduled missions and training history.",
    },
    library: {
      title: "Library",
      description: "Find and manage your chess training resources.",
    },
    analysis: {
      title: "Analysis",
      description: "Your games, preserved evidence and analysis workload.",
    },
    settings: {
      title: "Settings",
      description:
        "Manage your player profile, training schedule and local data.",
    },
  },
} as const;
