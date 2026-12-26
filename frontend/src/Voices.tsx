import { Button, Input } from "antd";
import { useEffect, useState, useRef } from "react";
import { GripVertical, Mic, Square } from "lucide-react";
import { library, type Library } from "./api";
import { Pick, VoiceRow, useDesk } from "./shared";

export function Voices({
  refresh,
  active,
}: {
  refresh: (lib: Library) => void;
  active: boolean;
}) {
  const { data, t, notice, run, listen } = useDesk();
  const [name, setName] = useState("");
  const [edit, setEdit] = useState("");
  const [draft, rename] = useState("");
  const [remove, confirm] = useState("");
  const [file, setFile] = useState<File>();
  const [url, setUrl] = useState("");
  const recorder = useRef<MediaRecorder | null>(null);
  const [recording, setRecording] = useState(false);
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
  return (
    <div className="desk voices">
      <article>
        <h2>{t("voice.add_title")}</h2>
        <p>{t("voice.hint")}</p>
        <Pick
          file={file}
          title={t("voice.ref")}
          accept="audio/*"
          onPick={setFile}
        />
        <Button onClick={record}>
          {recording ? <Square /> : <Mic />}
          {t(recording ? "voice.stop" : "voice.record")}
        </Button>
        {url && <audio src={url} controls onPlay={() => listen()} />}
        <label>
          {t("voice.name")}
          <Input
            placeholder={t("voice.name_ph")}
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </label>
        <Button
          type="primary"
          className="primary"
          disabled={recording}
          onClick={() =>
            run(async () => {
              if (!file) return notice(t("err.need_ref_audio"));
              refresh(await library.add(name, file));
              notice(t("voice.added", { name }));
              setFile(undefined);
              setName("");
            })
          }
        >
          {t("voice.add")}
        </Button>
      </article>
      <article>
        <h2>{t("voice.manage_title")}</h2>
        <p>{t("voice.manage_hint")}</p>
        {!data.voices.length && t("voice.empty")}
        {data.voices.map((v) => (
          <div
            className="manager row"
            key={v.id}
            draggable={edit !== v.id}
            onDragStart={(e) => e.dataTransfer.setData("text/plain", v.id)}
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              const id = e.dataTransfer.getData("text/plain");
              const order = data.voices.map((v) => v.id);
              if (!order.includes(id) || id === v.id) return;
              const index = order.indexOf(v.id);
              order.splice(order.indexOf(id), 1);
              order.splice(index, 0, id);
              run(async () => refresh(await library.order(order)));
            }}
          >
            <GripVertical />
            {edit === v.id ? (
              <>
                <Input value={draft} onChange={(e) => rename(e.target.value)} />
                <Button
                  onClick={() =>
                    run(async () => {
                      refresh(await library.rename(v.id, draft));
                      setEdit("");
                    })
                  }
                >
                  {t("edit.save")}
                </Button>
                <Button onClick={() => setEdit("")}>{t("edit.cancel")}</Button>
              </>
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
          </div>
        ))}
      </article>
    </div>
  );
}
