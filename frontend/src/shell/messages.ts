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
      emptyTitle: "Training overview is not available yet",
      emptyDescription:
        "Daily training and progress will appear here in a later stage.",
    },
    training: {
      title: "Training",
      description: "A workspace for training plans and practice sessions.",
      emptyTitle: "Training tools are not available yet",
      emptyDescription:
        "Plan editing and session controls will be added in later stages.",
    },
    library: {
      title: "Library",
      description: "A workspace for chess study materials.",
      emptyTitle: "The training library is not available yet",
      emptyDescription:
        "Training resources will appear here when the library is implemented.",
    },
    settings: {
      title: "Settings",
      description:
        "Manage your player profile, training schedule and campaign.",
      emptyTitle: "Settings are not available yet",
      emptyDescription:
        "Profile and preference controls will be added in later stages.",
    },
  },
} as const;
