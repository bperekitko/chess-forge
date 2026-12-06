import {
  BookOpen,
  CalendarDays,
  CalendarCheck,
  ChartNoAxesColumnIncreasing,
  Clock,
  Crown,
  Dumbbell,
  Flag,
  Flame,
  Grid3X3,
  House,
  Layers,
  Play,
  Puzzle,
  Search,
  Settings,
  Star,
  Target,
  Trophy,
  UserRound,
} from "lucide-react";

const icons = {
  search: Search,
  book: BookOpen,
  puzzle: Puzzle,
  crown: Crown,
  flag: Flag,
  rating: ChartNoAxesColumnIncreasing,
  activity: Grid3X3,
  star: Star,
  overview: House,
  training: Play,
  dumbbell: Dumbbell,
  profile: UserRound,
  calendar: CalendarDays,
  library: Layers,
  settings: Settings,
  target: Target,
  streak: Flame,
  trophy: Trophy,
  perfect: CalendarCheck,
  clock: Clock,
};

export function Icon({ name }: { name: keyof typeof icons }) {
  const LucideIcon = icons[name];
  return (
    <LucideIcon
      aria-hidden="true"
      focusable="false"
      className="ui-icon"
      data-icon={name}
      strokeWidth={2}
    />
  );
}
