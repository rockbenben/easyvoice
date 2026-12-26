import { readPreference, savePreference } from "./storage";
import {
  Button,
  Input,
  Slider,
  Segmented,
  Select,
  InputNumber,
  Tooltip,
} from "antd";
import { useEffect, useId, useState } from "react";
import {
  AudioLines,
  NotebookPen,
  RotateCcw,
  SlidersHorizontal,
  Library as LibraryIcon,
  ChevronRight,
  Bookmark,
} from "lucide-react";
import {
  library,
  speech,
  type ModelId,
  type Files,
  type Library,
  type Settings,
  type Init,
  type Translate,
} from "./api";
import { Hint, Language, Model, VoiceRow, Result, useDesk } from "./shared";

const defaults = {
  lang: "auto",
  temperature: 0.9,
  top_p: 0.9,
  speed: 1,
  top_k: 50,
  repetition_penalty: 1,
  max_new_tokens: 2048,
  seed: 0,
  model: "0.6b" as ModelId,
};
const styles = {
  stable: [0.5, 0.85],
  natural: [0.9, 0.9],
  lively: [1.2, 0.95],
};
function restored(data: Init): typeof defaults {
  let saved;
  try {
    saved = JSON.parse(readPreference("ev.settings") || "{}");
  } catch {}
  return {
    ...defaults,
    model: data.gpu && data.quality ? "1.7b" : "0.6b",
    ...saved,
  };
}
function estimate(text: string, t: Translate, split: number) {
  const n = text.trim().length;
  if (!n) return "";
  const cjk =
    text.match(/[\u3000-\u30ff\u3400-\u9fff\uac00-\ud7af\uff00-\uffef]/g)
      ?.length || 0;
  const words =
    text.match(/[A-Za-z0-9\u00c0-\u024f\u0400-\u04ff]+/g)?.length || 0;
  const secs = Math.max(1, cjk / 4 + words / 2.6 || n / 4);
  return (
    t(secs >= 60 ? "field.text_count_min" : "field.text_count", {
      n,
      m: (secs / 60).toFixed(1),
      s: Math.round(secs),
    }) + (n > split ? " · " + t("field.text_auto") : "")
  );
}

export function Reader({
  locale,
  manage,
  refresh,
}: {
  locale: string;
  manage: () => void;
  refresh: (lib: Library) => void;
}) {
  const { data, t, label, selected, select, busy, run, notice, progress } =
    useDesk();
  const [settings, set] = useState(() => restored(data));
  const [text, write] = useState("");
  const [files, show] = useState<Files>();
  const [name, rename] = useState("");
  const [preset, choose] = useState("");
  const presetsHeadingId = useId();
  const maxTokensId = useId();
  const seedId = useId();

  useEffect(() => {
    savePreference("ev.settings", JSON.stringify(settings));
  }, [settings]);
  function update(change: Partial<typeof defaults>) {
    set({ ...settings, ...change });
    choose("");
  }
  function apply({
    _name,
    voice_id,
    lang,
    speed,
    temperature,
    top_p,
  }: Settings & { _name: string }) {
    if (!data.voices.some((v) => v.id === voice_id)) {
      notice(t("err.voice_missing"));
      return;
    }
    select(voice_id);
    update({ lang, speed, temperature, top_p });
    choose(_name);
    rename("");
  }
  const slider = (
    key: "speed" | "temperature" | "top_p" | "top_k" | "repetition_penalty",
    min: number,
    max: number,
    step = 0.05,
  ) => {
    const title =
      key === "speed"
        ? "field.speed"
        : "adv." + (key === "repetition_penalty" ? "rep_pen" : key);
    return (
      <section>
        <div className="row">
          <h3 className="label-with-hint">
            {t(title)}
            <Hint text={t(title + "_info")} name={t(title)} />
          </h3>
          <output>
            {settings[key]}
            {key === "speed" ? "×" : ""}
          </output>
          <Button
            type="link"
            className="link"
            aria-label={t(title) + " ↺"}
            onClick={() => update({ [key]: defaults[key] })}
          >
            <RotateCcw />
          </Button>
        </div>
        <Slider
          aria-label={t(title)}
          min={min}
          max={max}
          step={step}
          value={settings[key]}
          onChange={(value) => update({ [key]: value })}
        />
      </section>
    );
  };
  const generating = busy === "speech";
  function generate() {
    run(async () => {
      const result = await speech({
        ...settings,
        text,
        locale,
        voice_id: selected,
      });
      show(result);
    }, "speech");
  }
  function savePreset() {
    run(async () => {
      refresh(
        await library.savePreset({
          ...settings,
          voice_id: selected,
          name,
        }),
      );
      choose(name.trim());
      notice(t("preset.saved", { name }));
    });
  }
  return (
    <div className="desk">
      <div>
        <article className="paper">
          <div className="row toolbar">
            <h2>
              <NotebookPen />
              {t("stage.title")}
            </h2>
            {["intro", "short", "en"].map((k) => (
              <Button
                className="sample"
                key={k}
                onClick={() => write(t("sample." + k + "_text"))}
              >
                {t("sample." + k)}
              </Button>
            ))}
          </div>
          <Input.TextArea
            variant="borderless"
            aria-label={t("field.text")}
            placeholder={t("field.text_ph")}
            value={text}
            onKeyDown={(e) => {
              if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
                e.preventDefault();
                generate();
              }
            }}
            onChange={(e) => write(e.target.value)}
          />
          <div className="score" aria-hidden="true">
            <svg viewBox="0 0 760 86" preserveAspectRatio="none">
              {Array.from({ length: 19 }, (_, i) => {
                const y = i * 1.55;
                return (
                  <path
                    key={i}
                    stroke={i < 9 ? "#12a582" : "#49a8b8"}
                    fill="none"
                    d={`M-10 46 C90 46 113 ${13 + y} 184 ${42 + y / 2} S281 ${80 - y * 1.7} 354 ${42 - y / 2} S439 ${2 + y * 2.4} 516 ${40 + y} S630 ${64 - y * 1.7} 699 46 L770 46`}
                  />
                );
              })}
            </svg>
          </div>
          <div className="count">
            {generating && progress
              ? t("prog.chars", { d: progress.done, t: progress.total })
              : estimate(text, t, data.split)}
          </div>
          <div className="row actions">
            <Language
              value={settings.lang}
              onChange={(lang) => update({ lang })}
            />
            <Tooltip title="Ctrl + Enter" trigger={["hover", "focus"]}>
              <Button
                type="primary"
                className="primary"
                loading={generating}
                onClick={generate}
              >
                {!generating && <AudioLines />}
                {t(generating ? "btn.generating" : "btn.generate")}
              </Button>
            </Tooltip>
          </div>
        </article>
        {files && (
          <article>
            <h2>{t("field.result")}</h2>
            <Result files={files} />
          </article>
        )}
        <article className="presets">
          <h2 id={presetsHeadingId}>
            <Bookmark />
            {t("console.presets_head")}
          </h2>
          <div className="row chips">
            {data.presets.map((p) => (
              <Button
                key={p._name}
                title={label(p._name)}
                aria-pressed={preset === p._name && selected === p.voice_id}
                onClick={() => apply(p)}
              >
                {data.labels[p._name]
                  ? label(p._name).split(/[（(]/)[0]
                  : p._name}
              </Button>
            ))}
          </div>
          <form
            className="row"
            aria-labelledby={presetsHeadingId}
            onSubmit={(e) => {
              e.preventDefault();
              savePreset();
            }}
          >
            <Input
              aria-label={t("preset.name")}
              value={name}
              placeholder={t("preset.name_ph")}
              onChange={(e) => rename(e.target.value)}
            />
            <Button htmlType="submit">{t("preset.save")}</Button>
            <Button
              htmlType="button"
              disabled={
                !preset ||
                (!!name.trim() && preset !== name.trim()) ||
                !data.presets.some(
                  (p) => p._name === preset && p.voice_id === selected,
                )
              }
              onClick={() =>
                run(async () => {
                  refresh(await library.removePreset(preset));
                  notice(t("preset.deleted", { name: label(preset) }));
                  choose("");
                  rename("");
                })
              }
            >
              {t("preset.delete")}
            </Button>
          </form>
        </article>
      </div>
      <article className="panel">
        <div className="row">
          <h2>
            <LibraryIcon />
            {t("console.voice_head")}
          </h2>
          <Button type="link" className="link" onClick={manage}>
            {t("console.voice_manage")} <ChevronRight />
          </Button>
        </div>
        <div className="list">
          {data.voices.map((v) => (
            <VoiceRow key={v.id} voice={v} />
          ))}
        </div>
        <section>
          <h3 className="label-with-hint">
            {t("style.title")}
            <Hint text={t("style.info")} name={t("style.title")} />
          </h3>
          <Segmented
            className="options"
            block
            value={
              settings.temperature <= 0.65
                ? "stable"
                : settings.temperature > 1
                  ? "lively"
                  : "natural"
            }
            options={Object.keys(styles).map((value) => ({
              label: t("style." + value),
              value,
            }))}
            onChange={(value) => {
              const [temperature, top_p] = styles[value as keyof typeof styles];
              update({ temperature, top_p });
            }}
          />
        </section>
        {slider("speed", 0.5, 2)}
        <Model value={settings.model} onChange={(model) => update({ model })} />
        <details>
          <summary>
            <SlidersHorizontal /> {t("console.more_title")}
          </summary>
          <small>{t("adv.hint")}</small>
          {slider("temperature", 0.1, 1.5)}
          {slider("top_p", 0.1, 1)}
          {slider("top_k", 1, 100, 1)}
          {slider("repetition_penalty", 1, 2)}
          <div className="field-row">
            <label htmlFor={maxTokensId} className="label-with-hint">
              {t("adv.max_tokens")}
              <Hint
                text={t("adv.max_tokens_info")}
                name={t("adv.max_tokens")}
              />
            </label>
            <Select
              id={maxTokensId}
              value={settings.max_new_tokens}
              onChange={(max_new_tokens) => update({ max_new_tokens })}
              options={[750, 2048, 3750, 7500, 22500, 65536].map((value) => ({
                value,
                label: t("adv.tok_est", { m: (value / 750).toFixed(1) }),
              }))}
            />
          </div>
          {settings.max_new_tokens > 8192 && <small>{t("adv.tok_slow")}</small>}
          <div className="field-row">
            <label htmlFor={seedId} className="label-with-hint">
              {t("adv.seed")}
              <Hint text={t("adv.seed_info")} name={t("adv.seed")} />
            </label>
            <InputNumber
              id={seedId}
              min={0}
              max={Number.MAX_SAFE_INTEGER}
              precision={0}
              value={settings.seed}
              onChange={(seed) => update({ seed: seed ?? 0 })}
            />
          </div>
        </details>
      </article>
    </div>
  );
}
