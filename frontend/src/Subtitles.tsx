import { Button, Input, Checkbox, Select, ConfigProvider } from "antd";
import { type CSSProperties, useEffect, useId, useState } from "react";
import {
  subtitles,
  reloading,
  type ModelId,
  type Files,
  type Project,
  type Cue,
} from "./api";
import { Hint, Language, Model, VoiceRow, Pick, Result, useDesk } from "./shared";
const timestamp = (s: number) => new Date(s * 1000).toISOString().slice(11, 23);
export function Subtitles() {
  const { data, t, label, selected, run, busy, notice, progress } = useDesk();
  const [lang, language] = useState("auto");
  const [model, quality] = useState<ModelId>(
    data.gpu && data.quality ? "1.7b" : "0.6b",
  );
  const [file, setFile] = useState<File>();
  const [detect, toggle] = useState(true);
  const [project, set] = useState<Project>();
  const [draft, edit] = useState<Cue>();
  const [video, pick] = useState<File>();
  const [keep, mix] = useState(false);
  const [files, show] = useState<Files>();
  const [stopping, stop] = useState(false);
  const step2Id = useId();
  const rolePrefix = useId();

  useEffect(() => {
    if (!reloading) return;
    run(async () => {
      // The original generation can still own the page lock after a reload.
      for (;;) {
        try {
          const saved = await subtitles.restore();
          if (!saved) return;
          const { source, filename, detect, model, ...project } = saved;
          set(project);
          setFile(new File([source], filename));
          language(project.lang);
          toggle(detect);
          if (model) quality(model);
          show(project.files ?? undefined);
          return;
        } catch (e) {
          if (!(e instanceof Error) || e.message !== "btn.generating") throw e;
          await new Promise((resolve) => setTimeout(resolve, 500));
        }
      }
    }, "generate");
  }, []);
  const cues = project?.cues || [];
  const current = draft && cues[draft.idx];
  const dirty =
    current &&
    draft &&
    (current.text !== draft.text.trim() || current.speaker !== draft.speaker);
  const pending = cues.filter((c) => c.status !== "ok").length;
  const generating = busy === "generate";
  const roles = Object.keys(project?.speakers || {});
  const speaker = (s: string) => (s === "默认" ? t("sub.default") : s);
  useEffect(() => {
    const cue = progress?.cue;
    if (generating && cue)
      set((p) => {
        if (!p || p.cues[cue.idx]?.status === cue.status) return p;
        const cues = p.cues.slice();
        cues[cue.idx] = cue;
        return { ...p, cues };
      });
  }, [progress, generating]);
  function parse(f: File, detectRoles: boolean) {
    run(async () => {
      toggle(detectRoles);
      const p = await subtitles
        .parse(f, lang, selected, detectRoles)
        .catch((error) => {
          toggle(detect);
          throw error;
        });
      set(p);
      setFile(f);
      edit(undefined);
      show(undefined);
      pick(undefined);
    });
  }
  function change(request: () => Promise<Project>, editing = false) {
    run(async () => {
      const p = await request();
      language(p.lang);
      set(p);
      show(p.files ?? undefined);
      if (editing && draft) edit(p.cues[draft.idx]);
      if (p.error) notice(t(p.error));
    });
  }
  function generate() {
    if (dirty) return notice(t("sub.unsaved"));
    if (!pending) return notice(t("sub.all_done"));
    run(async () => {
      stop(false);
      show(undefined);
      const p = await subtitles.generate(model);
      set(p);
      show(p.files ?? undefined);
      if (p.error) notice(t(p.error));
      else if (p.stopped) notice(t("sub.stopped"));
      else if (p.failed) notice(t("sub.gen_failed_n", { n: p.failed }));
    }, "generate");
  }
  function selectCue(c: Cue) {
    if (busy) return;
    if (dirty) return notice(t("sub.unsaved"));
    edit(c);
  }
  const tableLabels = {
    "--col-1": '"#"',
    "--col-2": JSON.stringify(t("sub.col_time")),
    "--col-3": JSON.stringify(t("sub.col_speaker")),
    "--col-4": JSON.stringify(t("sub.col_text")),
    "--col-5": JSON.stringify(t("sub.col_status")),
  } as CSSProperties;
  return (
    <>
      <fieldset disabled={!!busy} className="desk sub">
        <article>
          <h2>{t("sub.step1")}</h2>
          <p>{t("sub.guide")}</p>
          <Pick
            file={file}
            title={t(file ? "sub.replace_file" : "sub.file")}
            accept=".vtt,.lrc,.srt"
            onPick={(f) => parse(f, detect)}
          />
          {file && (
            <Button
              type="link"
              className="link"
              onClick={() =>
                run(async () => {
                  await subtitles.clear();
                  setFile(undefined);
                  set(undefined);
                  edit(undefined);
                  show(undefined);
                  pick(undefined);
                })
              }
            >
              × {t("edit.cancel")}
            </Button>
          )}
          <div className="row detect-row">
            <Checkbox
              checked={detect}
              onChange={(e) =>
                file ? parse(file, e.target.checked) : toggle(e.target.checked)
              }
            >
              {t("sub.detect_speakers")}
            </Checkbox>
            <Hint
              text={t("sub.detect_speakers_info")}
              name={t("sub.detect_speakers")}
            />
          </div>
          <div className="row">
            <h3>{t("field.lang")}</h3>
            <Language
              value={lang}
              onChange={(lang) =>
                project
                  ? change(() => subtitles.language(lang))
                  : language(lang)
              }
            />
          </div>
          <Model value={model} onChange={quality} />
          <section>
            <h3>{t("sub.roles")}</h3>
            {roles.length
              ? roles.map((s, i) => {
                  const id = `${rolePrefix}-${i}`;
                  return (
                    <div className="field-row" key={s}>
                      <label htmlFor={id}>{speaker(s)}</label>
                      <Select
                        id={id}
                        className="role-voice"
                        aria-label={speaker(s)}
                        value={
                          data.voices.some((v) => v.id === project!.speakers[s])
                            ? project!.speakers[s]
                            : undefined
                        }
                        placeholder={t("err.need_voice")}
                        onChange={(id) => change(() => subtitles.role(s, id))}
                        options={data.voices.map((v) => ({
                          value: v.id,
                          label: label(v.name),
                        }))}
                      />
                    </div>
                  );
                })
              : data.voices.map((v) => <VoiceRow key={v.id} voice={v} />)}
          </section>
        </article>
        {project && (
          <div>
            <article>
              <h2 id={step2Id}>{t("sub.step2")}</h2>
              <p>
                {t("sub.parsed_done", {
                  n: cues.length,
                  m: (
                    cues.reduce((a, c) => Math.max(a, c.end), 0) / 60
                  ).toFixed(1),
                })}
                {project.dropped > 0 &&
                  " · " + t("sub.dropped", { d: project.dropped })}
              </p>
              <div
                className="table"
                tabIndex={0}
                role="region"
                aria-labelledby={step2Id}
              >
                <table style={tableLabels}>
                  <caption className="visually-hidden">{t("sub.step2")}</caption>
                  <thead>
                    <tr>
                      <th scope="col">#</th>
                      <th scope="col" aria-label={t("sub.col_time")}>
                        <span aria-hidden="true">↦</span>
                      </th>
                      <th scope="col">{t("sub.col_speaker")}</th>
                      <th scope="col">{t("sub.col_text")}</th>
                      <th scope="col">{t("sub.col_status")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {cues.map((c) => (
                      <tr
                        key={c.idx}
                        data-selected={c.idx === draft?.idx ? "true" : undefined}
                        aria-current={c.idx === draft?.idx ? "true" : undefined}
                        tabIndex={0}
                        onKeyDown={(e) => {
                          if (e.key === "Enter") {
                            e.preventDefault();
                            selectCue(c);
                          } else if (e.key === " ") {
                            e.preventDefault();
                          }
                        }}
                        onKeyUp={(e) => {
                          if (e.key === " ") selectCue(c);
                        }}
                        onClick={() => selectCue(c)}
                      >
                        <td>{c.idx + 1}</td>
                        <td>
                          {timestamp(c.start)}
                          <br />
                          {timestamp(c.end)}
                        </td>
                        <td>{speaker(c.speaker)}</td>
                        <td>{c.text}</td>
                        <td>{t("st." + c.status)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {draft && current ? (
                <section>
                  <h3>
                    {t("sub.edit_title")} · {draft.idx + 1}
                  </h3>
                  <Input.TextArea
                    aria-label={t("sub.edit_text")}
                    value={draft.text}
                    onChange={(e) => edit({ ...draft, text: e.target.value })}
                  />
                  <div className="row">
                    <Select
                      aria-label={t("sub.edit_speaker")}
                      value={draft.speaker}
                      onChange={(speaker) => edit({ ...draft, speaker })}
                      options={roles.map((s) => ({
                        value: s,
                        label: speaker(s),
                      }))}
                    />

                    <Button
                      onClick={() => change(() => subtitles.edit(draft), true)}
                    >
                      {t("sub.save_only")}
                    </Button>
                    <Button
                      onClick={() =>
                        change(
                          () =>
                            subtitles.edit({ ...draft, model, reroll: true }),
                          true,
                        )
                      }
                    >
                      {t("sub.save_reroll")}
                    </Button>
                    <Button onClick={() => edit(undefined)}>
                      {t("edit.cancel")}
                    </Button>
                  </div>
                  {current.audio && <audio controls src={current.audio} />}
                </section>
              ) : (
                <p>{t("sub.select_hint")}</p>
              )}
              <div className="row">
                <Button type="primary" className="primary" onClick={generate}>
                  {generating
                    ? t("btn.generating")
                    : pending
                      ? t("sub.gen_all_n", { n: pending })
                      : t("sub.gen_all")}
                </Button>
                {generating &&
                  progress &&
                  t("prog.cues", { d: progress.done, t: progress.total })}
              </div>
            </article>
            {(files || pending < cues.length) && (
              <article>
                <h2>{t("sub.step3")}</h2>
                {files && <Result files={files} />}
                <Pick
                  file={video}
                  accept="video/*"
                  title={t("sub.video_opt")}
                  onPick={pick}
                />
                <div className="row">
                  {video && (
                    <>
                      <Button onClick={() => pick(undefined)}>
                        {t("edit.cancel")}
                      </Button>
                      <Select
                        aria-label={t("sub.mux_mode")}
                        value={String(keep)}
                        onChange={(value) => mix(value === "true")}
                        options={[
                          { value: "false", label: t("sub.mux_replace") },
                          { value: "true", label: t("sub.mux_keep") },
                        ]}
                      />
                    </>
                  )}
                  <Button
                    onClick={() =>
                      dirty
                        ? notice(t("sub.unsaved"))
                        : run(async () =>
                            show(await subtitles.export(keep, video)),
                          )
                    }
                  >
                    {t("sub.export")}
                  </Button>
                </div>
              </article>
            )}
          </div>
        )}
      </fieldset>
      {generating && (
        <ConfigProvider componentDisabled={false}>
          <Button
            type="primary"
            danger
            className="stop"
            disabled={stopping || !progress}
            onClick={async () => {
              stop(true);
              try {
                await subtitles.stop();
              } catch {
                stop(false);
                notice(t("err.connection"));
              }
            }}
          >
            {t(stopping ? "btn.stopping" : "sub.stop")}
          </Button>
        </ConfigProvider>
      )}
    </>
  );
}
