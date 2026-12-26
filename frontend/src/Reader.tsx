import { useEffect, useState } from "react";
import { AudioLines, NotebookPen, RotateCcw } from "lucide-react";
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
import { Language, Model, VoiceRow, Result, useDesk } from "./shared";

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
    saved = JSON.parse(localStorage.getItem("ev.settings") || "{}");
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
  useEffect(() => {
    localStorage.setItem("ev.settings", JSON.stringify(settings));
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
      <section title={t(title + "_info")}>
        <div className="row">
          <h3>{t(title)}</h3>
          <output>{settings[key]}</output>
          <button
            className="link"
            aria-label={t(title) + " ↺"}
            onClick={() => update({ [key]: defaults[key] })}
          >
            <RotateCcw />
          </button>
        </div>
        <input
          aria-label={t(title)}
          type="range"
          min={min}
          max={max}
          step={step}
          value={settings[key]}
          onChange={(e) => update({ [key]: +e.target.value })}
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
              <button
                className="sample"
                key={k}
                onClick={() => write(t("sample." + k + "_text"))}
              >
                {t("sample." + k)}
              </button>
            ))}
          </div>
          <textarea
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
            <button className="primary" onClick={generate}>
              <AudioLines />
              {t(generating ? "btn.generating" : "btn.generate")}
            </button>
          </div>
        </article>
        {files && (
          <article>
            <h2>{t("field.result")}</h2>
            <Result files={files} />
          </article>
        )}
      </div>
      <article className="panel">
        <div className="row">
          <h2>{t("console.voice_head")}</h2>
          <button className="link" onClick={manage}>
            {t("console.voice_manage")}
          </button>
        </div>
        <div className="list">
          {data.voices.map((v) => (
            <VoiceRow key={v.id} voice={v} />
          ))}
        </div>
        <section title={t("style.info")}>
          <h3>{t("style.title")}</h3>
          <div className="options">
            {Object.entries(styles).map(([key, [temperature, top_p]]) => (
              <button
                key={key}
                aria-pressed={
                  (settings.temperature <= 0.65
                    ? "stable"
                    : settings.temperature > 1
                      ? "lively"
                      : "natural") === key
                }
                onClick={() => update({ temperature, top_p })}
              >
                {t("style." + key)}
              </button>
            ))}
          </div>
        </section>
        {slider("speed", 0.5, 2)}
        <Model value={settings.model} onChange={(model) => update({ model })} />
        <section>
          <h3>{t("console.presets_head")}</h3>
          <div className="row chips">
            {data.presets.map((p) => (
              <button
                key={p._name}
                title={label(p._name)}
                aria-pressed={preset === p._name && selected === p.voice_id}
                onClick={() => apply(p)}
              >
                {data.labels[p._name]
                  ? label(p._name).split(/[（(]/)[0]
                  : p._name}
              </button>
            ))}
          </div>
          <div className="row">
            <input
              value={name}
              placeholder={t("preset.name_ph")}
              onChange={(e) => rename(e.target.value)}
            />
            <button
              onClick={() =>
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
                })
              }
            >
              {t("preset.save")}
            </button>
            <button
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
            </button>
          </div>
        </section>
        <details>
          <summary>{t("console.more_title")}</summary>
          <small>{t("adv.hint")}</small>
          {slider("temperature", 0.1, 1.5)}
          {slider("top_p", 0.1, 1)}
          {slider("top_k", 1, 100, 1)}
          {slider("repetition_penalty", 1, 2)}
          <label title={t("adv.max_tokens_info")}>
            {t("adv.max_tokens")}
            <select
              value={settings.max_new_tokens}
              onChange={(e) => update({ max_new_tokens: +e.target.value })}
            >
              {[750, 2048, 3750, 7500, 22500, 65536].map((n) => (
                <option key={n} value={n}>
                  {t("adv.tok_est", { m: (n / 750).toFixed(1) })}
                </option>
              ))}
            </select>
          </label>
          {settings.max_new_tokens > 8192 && <small>{t("adv.tok_slow")}</small>}
          <label title={t("adv.seed_info")}>
            {t("adv.seed")}
            <input
              type="number"
              min={0}
              value={settings.seed}
              onChange={(e) =>
                update({ seed: Math.max(0, Math.trunc(+e.target.value)) })
              }
            />
          </label>
        </details>
      </article>
    </div>
  );
}
