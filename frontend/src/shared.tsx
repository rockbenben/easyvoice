import { Button, Select, Segmented, Tooltip } from "antd";
import { createContext, useContext, useRef, useState, useEffect } from "react";
import {
  Download,
  Play,
  Square,
  Upload,
  Languages,
  Check,
  CircleHelp,
} from "lucide-react";
import type { Files, Init, Translate, Voice, Progress, ModelId } from "./api";
import { service } from "./api";

export const Context = createContext<{
  t: Translate;
  label: (name: string) => string;
  data: Init;
  busy: string;
  progress?: Progress;
  run: (task: () => Promise<void>, kind?: string) => void;
  notice: (message: string) => void;
  announce: (message: string) => void;
  select: (id: string) => void;
  selected: string;
  listen: (id?: string) => void;
  playing?: string;
}>(null!);
export const useDesk = () => useContext(Context);
export function usePlayer() {
  const audio = useRef<HTMLAudioElement | null>(null);
  const [playing, set] = useState<string>();
  function listen(id?: string) {
    audio.current?.pause();
    set(undefined);
    if (!id || id === playing) return;
    const a = (audio.current = new Audio("/api/voices/" + id));
    set(id);
    a.onended = () => {
      if (audio.current === a) set(undefined);
    };
    a.play().catch(() => {
      if (audio.current === a) set(undefined);
    });
  }
  return { listen, playing };
}
export function useProgress(busy: string) {
  const [progress, set] = useState<Progress>();
  useEffect(() => {
    set(undefined);
    if (!["speech", "generate"].includes(busy)) return;
    let alive = true,
      timer: number;
    async function poll() {
      try {
        const p = await service.progress();
        if (alive && p?.total)
          set((prev) => (prev?.done === p.done ? prev : p));
      } catch {}
      if (alive) timer = window.setTimeout(poll, 450);
    }
    poll();
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [busy]);
  return progress;
}
export function Hint({ text, name }: { text: string; name: string }) {
  const { t } = useDesk();
  return (
    <Tooltip title={text} trigger={["hover", "focus", "click"]}>
      <button
        type="button"
        className="hint-btn"
        aria-label={t("a11y.help", { name })}
      >
        <CircleHelp />
      </button>
    </Tooltip>
  );
}
export function Language({
  id,
  value,
  onChange,
}: {
  id?: string;
  value: string;
  onChange: (lang: string) => void;
}) {
  const { t, data } = useDesk();
  return (
    <Select
      id={id}
      prefix={<Languages />}
      aria-label={t("field.lang")}
      value={value}
      onChange={onChange}
      options={[
        { value: "auto", label: t("console.lang_auto") },
        ...data.languages.map((l) => ({
          value: l.code,
          label: t(l.label_key),
        })),
      ]}
    />
  );
}
export function Model({
  value,
  onChange,
}: {
  value: ModelId;
  onChange: (model: ModelId) => void;
}) {
  const { data, t } = useDesk();
  return (
    data.gpu && (
      <section>
        <h3>{t("model.title")}</h3>
        <Segmented<ModelId>
          block
          className="options"
          value={value}
          onChange={onChange}
          options={[
            { value: "0.6b", label: t("model.fast") },
            { value: "1.7b", label: t("model.quality") },
          ]}
        />
        {value === "1.7b" && !data.quality && (
          <small>{t("model.dl_hint")}</small>
        )}
      </section>
    )
  );
}
export function VoiceRow({ voice }: { voice: Voice }) {
  const { t, label, select, selected, listen, playing } = useDesk();
  const title = label(voice.name);
  const parts = title.match(/^(.+?)\s*[（(]([^）)]+)[）)]$/);
  const name = parts?.[1] || title;
  const detail = parts?.[2];
  const active = voice.id === selected;
  return (
    <div className={"voice " + (active ? "active" : "")}>
      <Button
        type="text"
        className="identity"
        aria-pressed={active}
        onClick={() => select(voice.id)}
      >
        <span className="wave" aria-hidden="true">
          {[8, 15, 22, 12, 18, 9].map((n, i) => (
            <i key={i} style={{ height: n }} />
          ))}
        </span>
        <span>
          {name}
          {detail && <small>{detail}</small>}
        </span>
      </Button>
      {active && <Check className="chosen" aria-hidden="true" />}
      <Button
        shape="circle"
        className="play"
        aria-label={t("voice.ref_preview") + " " + name}
        onClick={() => listen(voice.id)}
      >
        {playing === voice.id ? (
          <Square fill="currentColor" />
        ) : (
          <Play fill="currentColor" />
        )}
      </Button>
    </div>
  );
}
export function Result({ files }: { files: Files }) {
  const { t, listen } = useDesk();
  return (
    <div className="result">
      <audio onPlay={() => listen()} controls src={files.wav} />
      <div className="row">
        <a download href={files.wav}>
          <Download />
          WAV
        </a>
        {files.srt && (
          <a download href={files.srt}>
            <Download />
            SRT
          </a>
        )}
        {files.video && (
          <a download href={files.video}>
            <Download />
            MP4
          </a>
        )}
      </div>
      {files.video && <video controls src={files.video} />}
      {Boolean(files.skipped) && (
        <small>{t("sub.export_skipped", { n: files.skipped! })}</small>
      )}
      {files.video === null && <small>{t("sub.mux_failed")}</small>}
    </div>
  );
}
export function Pick({
  file,
  accept,
  onPick,
  title,
}: {
  file?: File;
  accept: string;
  onPick: (f: File) => void;
  title: string;
}) {
  const input = useRef<HTMLInputElement>(null);
  const { t } = useDesk();
  return (
    <>
      <input
        hidden
        type="file"
        ref={input}
        accept={accept}
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) onPick(f);
          e.target.value = "";
        }}
      />
      <Button
        className="pick"
        type="dashed"
        htmlType="button"
        onClick={() => input.current?.click()}
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          if (!e.currentTarget.matches(":disabled") && e.dataTransfer.files[0])
            onPick(e.dataTransfer.files[0]);
        }}
      >
        <Upload />
        {file?.name || title}
        <small>{file ? title : t("file.choose")}</small>
      </Button>
    </>
  );
}
