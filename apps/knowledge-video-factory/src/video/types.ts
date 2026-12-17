export type DataPoint = {year: number; value: number};

export type Caption = {
  text: string;
  startFrame: number;
  endFrame: number;
};

export type VisualSpec = {
  template: string;
  atCue?: string;
  untilCue?: string;
  eyebrow?: string;
  title?: string;
  subtitle?: string;
  stat?: string;
  statSuffix?: string;
  leftLabel?: string;
  rightLabel?: string;
  numerator?: string;
  denominator?: string;
  points?: DataPoint[];
  highlightYears?: number[];
  cards?: Array<{value?: string; title: string; body?: string; tone?: "blue" | "red" | "gold"}>;
  current?: number;
  low?: number;
  high?: number;
  median?: number;
  peak?: number;
  conclusion?: string;
  bullets?: string[];
  sources?: string[];
  [key: string]: unknown;
};

export type Shot = {
  id: string;
  kind: "motion" | "video" | "image";
  from: number;
  durationInFrames: number;
  src?: string;
  trimBefore: number;
  fit: "contain" | "cover";
  role?: "evidence" | "illustration" | "generated";
};

export type PreparedScene = {
  id: string;
  from: number;
  durationInFrames: number;
  audioStartFrame: number;
  audioPath?: string;
  shots?: Shot[];
  audioPlaybackRate?: number;
  displayText: string;
  sourceIds: string[];
  template: string;
  visual: VisualSpec;
  captions: Caption[];
  captionTiming?: "srt-segments" | "weighted-duration" | "measured-word-boundaries";
  semanticEvents?: Array<{id: string; frame: number; t: number}>;
  visualStartFrame?: number;
  visualDurationInFrames?: number;
};

export type VideoProps = {
  project: string;
  title: string;
  seriesLabel: string;
  fps: number;
  width: number;
  height: number;
  totalFrames: number;
  scenes: PreparedScene[];
  brand?: {tagline?: string; series?: string; issue?: string};
  cover?: {titleLines?: string[]; stat?: string; statNote?: string; peakLabel?: string; currentLabel?: string};
  layerOnly?: boolean;
  coverMode?: boolean;
};
