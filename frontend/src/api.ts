export type Voice = { id: string; name: string };
export type Settings = {
  lang: string;
  voice_id: string;
  temperature: number;
  top_p: number;
  speed: number;
};
export type Library = {
  voices: Voice[];
  presets: (Settings & { _name: string })[];
  selected?: string;
};
export type Init = Library & {
  gpu: boolean;
  quality: boolean;
  split: number;
  languages: { code: string; label_key: string }[];
  labels: Record<string, string>;
  translations: Record<string, Record<string, string>>;
};
export type Cue = {
  idx: number;
  speaker: string;
  text: string;
  start: number;
  end: number;
  status: "pending" | "dirty" | "ok" | "error";
  audio: string | null;
};
export type Files = {
  wav: string;
  srt?: string;
  video?: string | null;
  skipped?: number;
};
export type Project = {
  lang: string;
  speakers: Record<string, string>;
  cues: Cue[];
  dropped: number;
  error?: string | null;
  files?: Files | null;
  failed?: number;
  stopped?: boolean;
};
export type Progress = { done: number; total: number; cue?: Cue };
export type Translate = (
  key: string,
  args?: Record<string, string | number>,
) => string;
export type ModelId = "0.6b" | "1.7b";
type SpeechRequest = Settings & {
  model: ModelId;
  text: string;
  locale: string;
  top_k: number;
  repetition_penalty: number;
  max_new_tokens: number;
  seed: number;
};
type Restored = Project & {
  filename: string;
  source: string;
  detect: boolean;
  model: ModelId | null;
};
type Edit = Pick<Cue, "idx" | "speaker" | "text"> & {
  reroll?: boolean;
  model?: ModelId;
};

// Reuse the current history entry on reload only. A new tab gets its own project.
const navigation = performance.getEntriesByType("navigation")[0] as
  PerformanceNavigationTiming | undefined;
export const reloading =
  navigation?.type === "reload" &&
  typeof history.state?.evPage === "string" &&
  /^[0-9a-f-]{36}\/$/.test(history.state.evPage);
const page: string = reloading
  ? history.state.evPage
  : crypto.randomUUID() + "/";
history.replaceState({ ...history.state, evPage: page }, "");
const query = (data: Record<string, string>) => "?" + new URLSearchParams(data);
function upload(file: File, key = "file") {
  const body = new FormData();
  body.append(key, file);
  return body;
}
async function api<T>(
  path: string,
  method: "GET" | "POST" | "DELETE" | "PATCH" = "GET",
  body?: unknown,
): Promise<T> {
  const form = body instanceof FormData;
  const res = await fetch("/api/" + path, {
    method,
    headers: {
      "X-EasyVoice": "1",
      ...(!form && body ? { "Content-Type": "application/json" } : {}),
    },
    body: form ? body : JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok)
    throw new Error(
      typeof data?.detail === "string" ? data.detail : "err.gen_failed",
    );
  return data;
}

export const service = {
  init: () => api<Init>("init"),
  exit: () => api<null>("exit", "POST"),
  async progress() {
    const value = await api<Progress | { total?: undefined }>(
      page + "progress",
    );
    return value.total === undefined ? undefined : value;
  },
};
export const library = {
  add: (name: string, file: File) =>
    api<Library>("voices" + query({ name }), "POST", upload(file)),
  order: (ids: string[]) => api<Library>("voices/order", "POST", ids),
  rename: (id: string, name: string) =>
    api<Library>("voices/" + id + query({ name }), "PATCH"),
  remove: (id: string) => api<Library>("voices/" + id, "DELETE"),
  savePreset: (data: Settings & { name: string }) =>
    api<Library>("presets", "POST", data),
  removePreset: (name: string) =>
    api<Library>("presets" + query({ name }), "DELETE"),
};
export const speech = (data: SpeechRequest) =>
  api<Files>(page + "speech", "POST", data);
export const subtitles = {
  restore: () => api<Restored | null>(page + "project"),
  clear: () => api<null>(page + "project", "DELETE"),
  parse: (file: File, lang: string, voice_id: string, detect: boolean) =>
    api<Project>(
      page + "parse" + query({ lang, voice_id, detect: String(detect) }),
      "POST",
      upload(file),
    ),
  language: (lang: string) =>
    api<Project>(page + "language" + query({ lang }), "PATCH"),
  role: (speaker: string, voice_id: string) =>
    api<Project>(page + "role" + query({ speaker, voice_id }), "PATCH"),
  edit: ({ idx, text, speaker, model, reroll }: Edit) =>
    api<Project>(page + "cue", "PATCH", { idx, text, speaker, model, reroll }),
  generate: (model: ModelId) =>
    api<Project>(page + "generate" + query({ model }), "POST"),
  stop: () => api<null>(page + "stop", "POST"),
  export: (keep: boolean, video?: File) =>
    api<Files>(
      page + "export" + query({ keep: String(keep) }),
      "POST",
      video ? upload(video, "video") : undefined,
    ),
};
