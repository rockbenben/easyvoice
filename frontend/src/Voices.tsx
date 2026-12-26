import { Button, Input } from "antd";
import {
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
  type KeyboardEvent,
  type PointerEvent,
} from "react";
import { GripVertical, Mic, Square } from "lucide-react";
import { library, type Library } from "./api";
import { Pick, VoiceRow, useDesk } from "./shared";

function prefersReducedMotion() {
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

export function Voices({
  refresh,
  active,
}: {
  refresh: (lib: Library) => void;
  active: boolean;
}) {
  const { data, t, label, notice, announce, run, listen } = useDesk();
  const [name, setName] = useState("");
  const [edit, setEdit] = useState("");
  const [draft, rename] = useState("");
  const [remove, confirm] = useState("");
  const [file, setFile] = useState<File>();
  const [url, setUrl] = useState("");
  const recorder = useRef<MediaRecorder | null>(null);
  const [recording, setRecording] = useState(false);

  // Reordering state (pointer drag + keyboard grab-move-drop)
  const [localOrder, setLocalOrder] = useState<string[] | null>(null);
  const [grabbed, setGrabbed] = useState<string | null>(null);
  const [draggingId, setDraggingId] = useState<string | null>(null);
  const grabbedOriginal = useRef<string[] | null>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const rowRefs = useRef<Map<string, HTMLDivElement>>(new Map());
  const handleRefs = useRef<Map<string, HTMLButtonElement>>(new Map());
  const flipRects = useRef<Map<string, DOMRect> | null>(null);
  const refocusId = useRef<string | null>(null);
  const dragRef = useRef<{
    id: string;
    pointerId: number;
    handle: HTMLButtonElement;
    startY: number;
    fromIndex: number;
    targetIndex: number;
  } | null>(null);

  const addHeadingId = useId();
  const voiceNameId = useId();

  const serverIds = data.voices.map((v) => v.id);
  const orderedVoices = (() => {
    if (
      !localOrder ||
      localOrder.length !== data.voices.length ||
      localOrder.some((id) => !serverIds.includes(id))
    ) {
      return data.voices;
    }
    const byId = new Map(data.voices.map((v) => [v.id, v]));
    return localOrder.map((id) => byId.get(id)!);
  })();

  useEffect(() => {
    setLocalOrder(null);
  }, [data.voices]);

  useEffect(() => {
    if (!file) {
      setUrl("");
      return;
    }
    const src = URL.createObjectURL(file);
    setUrl(src);
    return () => URL.revokeObjectURL(src);
  }, [file]);
  useEffect(() => {
    if (!active && recorder.current?.state === "recording")
      recorder.current.stop();
  }, [active]);

  // FLIP animation + focus restoration after order changes
  useLayoutEffect(() => {
    const prevRects = flipRects.current;
    if (prevRects && !prefersReducedMotion()) {
      for (const [id, before] of prevRects) {
        const el = rowRefs.current.get(id);
        if (!el) continue;
        const after = el.getBoundingClientRect();
        const dy = before.top - after.top;
        if (Math.abs(dy) > 0.5) {
          el.animate([{ translate: `0 ${dy}px` }, { translate: "0 0" }], {
            duration: 180,
            easing: "cubic-bezier(0.2, 0, 0, 1)",
          });
        }
      }
    }
    flipRects.current = null;
    if (refocusId.current) {
      const id = refocusId.current;
      refocusId.current = null;
      const row = rowRefs.current.get(id);
      row?.scrollIntoView({ block: "nearest", inline: "nearest" });
      handleRefs.current.get(id)?.focus({ preventScroll: true });
    }
  });

  function captureRects() {
    const map = new Map<string, DOMRect>();
    for (const [id, el] of rowRefs.current) {
      map.set(id, el.getBoundingClientRect());
    }
    flipRects.current = map;
  }

  function clearDropMarker() {
    const list = listRef.current;
    if (!list) return;
    list.removeAttribute("data-drop");
    list.style.removeProperty("--drop-x");
    list.style.removeProperty("--drop-y");
    list.style.removeProperty("--drop-w");
  }

  function updateDropMarker(targetIndex: number, fromIndex: number) {
    const list = listRef.current;
    if (!list) return;
    if (targetIndex === fromIndex) {
      clearDropMarker();
      return;
    }
    const rows = orderedVoices
      .map((v) => rowRefs.current.get(v.id))
      .filter((el): el is HTMLDivElement => Boolean(el));
    if (!rows.length) return;
    const listRect = list.getBoundingClientRect();
    let y: number;
    if (targetIndex <= 0) {
      y = rows[0].getBoundingClientRect().top - 5;
    } else if (targetIndex >= rows.length - 1 && targetIndex > fromIndex) {
      y = rows[rows.length - 1].getBoundingClientRect().bottom + 5;
    } else {
      const insertBefore = targetIndex > fromIndex ? targetIndex + 1 : targetIndex;
      const prev = rows[insertBefore - 1]?.getBoundingClientRect();
      const next = rows[insertBefore]?.getBoundingClientRect();
      y = prev && next ? (prev.bottom + next.top) / 2 : (next?.top ?? prev!.bottom);
    }
    list.setAttribute("data-drop", "true");
    list.style.setProperty("--drop-x", `${listRect.left}px`);
    list.style.setProperty("--drop-y", `${y}px`);
    list.style.setProperty("--drop-w", `${listRect.width}px`);
  }

  function finishPointerDrag(commit: boolean) {
    const state = dragRef.current;
    if (!state) return;
    dragRef.current = null;
    document.documentElement.classList.remove("dragging");
    clearDropMarker();
    const row = rowRefs.current.get(state.id);
    if (row) {
      row.style.removeProperty("translate");
    }
    setDraggingId(null);
    const { id, fromIndex, targetIndex } = state;
    if (!commit || targetIndex === fromIndex) {
      if (!commit) {
        const v = orderedVoices.find((item) => item.id === id);
        if (v) announce(t("voice.reorder_cancelled", { name: label(v.name) }));
      }
      return;
    }
    const next = orderedVoices.map((v) => v.id);
    next.splice(fromIndex, 1);
    next.splice(targetIndex, 0, id);
    captureRects();
    setLocalOrder(next);
    const v = orderedVoices.find((item) => item.id === id);
    if (v) {
      announce(
        t("voice.reorder_moved", {
          name: label(v.name),
          pos: targetIndex + 1,
          total: next.length,
        }),
      );
    }
    run(async () => refresh(await library.order(next)));
  }

  useEffect(() => {
    if (!draggingId) return;
    function onKeyDown(e: globalThis.KeyboardEvent) {
      if (e.key === "Escape") {
        e.preventDefault();
        finishPointerDrag(false);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [draggingId, orderedVoices]);

  function onHandlePointerDown(
    e: PointerEvent<HTMLButtonElement>,
    id: string,
    index: number,
  ) {
    if (e.button !== 0 || dragRef.current || edit === id) return;
    e.preventDefault();
    const handle = e.currentTarget;
    handle.setPointerCapture(e.pointerId);
    document.documentElement.classList.add("dragging");
    setGrabbed(null);
    grabbedOriginal.current = null;
    dragRef.current = {
      id,
      pointerId: e.pointerId,
      handle,
      startY: e.clientY,
      fromIndex: index,
      targetIndex: index,
    };
    setDraggingId(id);
  }

  function onHandlePointerMove(e: PointerEvent<HTMLButtonElement>) {
    const state = dragRef.current;
    if (!state || e.pointerId !== state.pointerId) return;
    const row = rowRefs.current.get(state.id);
    if (row) {
      row.style.translate = `0 ${e.clientY - state.startY}px`;
    }
    const ids = orderedVoices.map((v) => v.id);
    let target = ids.length - 1;
    for (let i = 0; i < ids.length; i++) {
      const el = rowRefs.current.get(ids[i]);
      if (!el) continue;
      // Use layout position excluding drag translate
      const rect = el.getBoundingClientRect();
      const offset = ids[i] === state.id ? e.clientY - state.startY : 0;
      const midY = rect.top - offset + rect.height / 2;
      if (e.clientY < midY) {
        target = i;
        break;
      }
    }
    if (target !== state.targetIndex) {
      state.targetIndex = target;
      updateDropMarker(target, state.fromIndex);
    }
  }

  function onHandlePointerUp(e: PointerEvent<HTMLButtonElement>) {
    const state = dragRef.current;
    if (!state || e.pointerId !== state.pointerId) return;
    if (e.currentTarget.hasPointerCapture(e.pointerId)) {
      e.currentTarget.releasePointerCapture(e.pointerId);
    }
    finishPointerDrag(true);
  }

  function onHandlePointerCancel(e: PointerEvent<HTMLButtonElement>) {
    const state = dragRef.current;
    if (!state || e.pointerId !== state.pointerId) return;
    finishPointerDrag(false);
  }

  function commitKeyboardOrder(id: string) {
    const orig = grabbedOriginal.current;
    const cur = localOrder;
    setGrabbed(null);
    grabbedOriginal.current = null;
    if (cur && orig && cur.some((x, i) => x !== orig[i])) {
      const v = orderedVoices.find((item) => item.id === id);
      if (v) announce(t("voice.reorder_dropped", { name: label(v.name) }));
      run(async () => refresh(await library.order(cur)));
    }
  }

  function onHandleKeyDown(
    e: KeyboardEvent<HTMLButtonElement>,
    id: string,
    index: number,
  ) {
    const v = orderedVoices[index];
    if (!v) return;
    if (e.key === " " || e.key === "Enter") {
      e.preventDefault();
      if (grabbed === id) {
        commitKeyboardOrder(id);
      } else {
        setGrabbed(id);
        grabbedOriginal.current = orderedVoices.map((item) => item.id);
        setLocalOrder(grabbedOriginal.current);
        announce(t("voice.reorder_grabbed", { name: label(v.name) }));
      }
      return;
    }
    if (grabbed !== id) return;
    if (e.key === "Escape") {
      e.preventDefault();
      if (grabbedOriginal.current) {
        captureRects();
        refocusId.current = id;
        setLocalOrder(grabbedOriginal.current);
      }
      setGrabbed(null);
      grabbedOriginal.current = null;
      announce(t("voice.reorder_cancelled", { name: label(v.name) }));
      return;
    }
    if (e.key === "ArrowUp" || e.key === "ArrowDown") {
      e.preventDefault();
      const delta = e.key === "ArrowUp" ? -1 : 1;
      const nextIndex = index + delta;
      if (nextIndex < 0 || nextIndex >= orderedVoices.length) return;
      const next = orderedVoices.map((item) => item.id);
      next.splice(index, 1);
      next.splice(nextIndex, 0, id);
      captureRects();
      refocusId.current = id;
      setLocalOrder(next);
      announce(
        t("voice.reorder_moved", {
          name: label(v.name),
          pos: nextIndex + 1,
          total: next.length,
        }),
      );
    }
  }

  async function record() {
    if (recording) {
      recorder.current?.stop();
      return;
    }
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const r = (recorder.current = new MediaRecorder(stream));
      const chunks: Blob[] = [];
      r.ondataavailable = (e) => chunks.push(e.data);
      r.onstop = () => {
        r.stream.getTracks().forEach((track) => track.stop());
        setRecording(false);
        setFile(new File(chunks, "voice.webm", { type: r.mimeType }));
      };
      r.start();
      setRecording(true);
    } catch {
      stream?.getTracks().forEach((track) => track.stop());
      notice(t("voice.mic"));
    }
  }

  function addVoice() {
    if (recording) return;
    run(async () => {
      if (!file) return notice(t("err.need_ref_audio"));
      refresh(await library.add(name, file));
      notice(t("voice.added", { name }));
      setFile(undefined);
      setName("");
    });
  }

  return (
    <div className="desk voices">
      <article>
        <h2 id={addHeadingId}>{t("voice.add_title")}</h2>
        <p>{t("voice.hint")}</p>
        <form
          aria-labelledby={addHeadingId}
          onSubmit={(e) => {
            e.preventDefault();
            addVoice();
          }}
        >
          <Pick
            file={file}
            title={t("voice.ref")}
            accept="audio/*"
            onPick={setFile}
          />
          <Button htmlType="button" onClick={record}>
            {recording ? <Square /> : <Mic />}
            {t(recording ? "voice.stop" : "voice.record")}
          </Button>
          {url && <audio src={url} controls onPlay={() => listen()} />}
          <div className="field-row">
            <label htmlFor={voiceNameId}>{t("voice.name")}</label>
            <Input
              id={voiceNameId}
              placeholder={t("voice.name_ph")}
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </div>
          <Button
            type="primary"
            htmlType="submit"
            className="primary"
            disabled={recording}
          >
            {t("voice.add")}
          </Button>
        </form>
      </article>
      <article>
        <h2>{t("voice.manage_title")}</h2>
        <p>{t("voice.manage_hint")}</p>
        {!orderedVoices.length && t("voice.empty")}
        <div className="voice-list" ref={listRef}>
          {orderedVoices.map((v, index) => (
            <div
              className="manager row"
              key={v.id}
              ref={(el) => {
                if (el) rowRefs.current.set(v.id, el);
                else rowRefs.current.delete(v.id);
              }}
              data-dragging={draggingId === v.id ? "true" : undefined}
              data-grabbed={grabbed === v.id ? "true" : undefined}
            >
              <button
                type="button"
                className="handle"
                ref={(el) => {
                  if (el) handleRefs.current.set(v.id, el);
                  else handleRefs.current.delete(v.id);
                }}
                disabled={edit === v.id}
                aria-label={t("voice.reorder", { name: label(v.name) })}
                aria-pressed={grabbed === v.id}
                onPointerDown={(e) => onHandlePointerDown(e, v.id, index)}
                onPointerMove={onHandlePointerMove}
                onPointerUp={onHandlePointerUp}
                onPointerCancel={onHandlePointerCancel}
                onKeyDown={(e) => onHandleKeyDown(e, v.id, index)}
                onBlur={() => {
                  if (grabbed === v.id && refocusId.current !== v.id) {
                    commitKeyboardOrder(v.id);
                  }
                }}
              >
                <GripVertical />
              </button>
              {edit === v.id ? (
                <form
                  className="row rename-form"
                  onSubmit={(e) => {
                    e.preventDefault();
                    run(async () => {
                      refresh(await library.rename(v.id, draft));
                      setEdit("");
                    });
                  }}
                >
                  <Input
                    aria-label={t("voice.name")}
                    value={draft}
                    onChange={(e) => rename(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Escape") setEdit("");
                    }}
                  />
                  <Button htmlType="submit">{t("edit.save")}</Button>
                  <Button htmlType="button" onClick={() => setEdit("")}>
                    {t("edit.cancel")}
                  </Button>
                </form>
              ) : (
                <>
                  <VoiceRow voice={v} />
                  {remove === v.id ? (
                    <>
                      <span>{t("voice.del_confirm")}</span>
                      <Button
                        onClick={() =>
                          run(async () => {
                            listen();
                            refresh(await library.remove(v.id));
                            confirm("");
                          })
                        }
                      >
                        {t("voice.del_yes")}
                      </Button>
                      <Button onClick={() => confirm("")}>
                        {t("voice.del_no")}
                      </Button>
                    </>
                  ) : (
                    <>
                      <Button
                        onClick={() => {
                          setEdit(v.id);
                          rename(v.name);
                        }}
                      >
                        {t("voice.rename")}
                      </Button>
                      <Button onClick={() => confirm(v.id)}>
                        {t("voice.del_yes")}
                      </Button>
                    </>
                  )}
                </>
              )}
              <span className="reorder-hint" aria-hidden="true">
                {t(
                  grabbed === v.id
                    ? "voice.reorder_hint_grabbed"
                    : "voice.reorder_hint",
                )}
              </span>
            </div>
          ))}
        </div>
      </article>
    </div>
  );
}
