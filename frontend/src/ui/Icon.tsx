import {
  BookOpen,
  ClipboardList,
  ExternalLink,
  CircleCheck,
  Check,
  X,
  CircleDashed,
  BedDouble,
  LockKeyhole,
  Pause,
  Square,
  SkipForward,
  SlidersHorizontal,
  CalendarDays,
  CalendarCheck,
  ChartNoAxesColumnIncreasing,
  Clock,
  Cpu,
  Gauge,
  Monitor,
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
  clipboard: ClipboardList,
  external: ExternalLink,
  checkCircle: CircleCheck,
  check: Check,
  close: X,
  partial: CircleDashed,
  rest: BedDouble,
  lock: LockKeyhole,
  pause: Pause,
  stop: Square,
  skip: SkipForward,
  adjust: SlidersHorizontal,
  search: Search,
  book: BookOpen,
  puzzle: Puzzle,
  crown: Crown,
  flag: Flag,
  rating: ChartNoAxesColumnIncreasing,
  activity: Grid3X3,
  analysis: ChartNoAxesColumnIncreasing,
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
  cpu: Cpu,
  gauge: Gauge,
  monitor: Monitor,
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
