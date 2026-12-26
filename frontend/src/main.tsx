import { Button, ConfigProvider, Segmented } from "antd";
import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  AudioLines,
  Captions,
  Library as LibraryIcon,
  Power,
} from "lucide-react";
import favicon from "../../app/assets/brand/favicon.png";
import logo from "../../app/assets/brand/logo-mark.png";
import {
  service,
  reloading,
  type Init,
  type Library,
  type Translate,
} from "./api";
import { Context, usePlayer, useProgress } from "./shared";
import { Reader } from "./Reader";
import { Subtitles } from "./Subtitles";
import { Voices } from "./Voices";
import "./style.css";

function preferredLocale() {
  const lang =
    new URLSearchParams(location.search).get("__lang") ||
    localStorage.getItem("ev.locale") ||
    navigator.language;
  return /^en/i.test(lang)
    ? "en"
    : /^zh-(hant|tw|hk|mo)/i.test(lang)
      ? "zh-Hant"
      : "zh-Hans";
}
const locales = { "zh-Hans": "简", "zh-Hant": "繁", en: "EN" };
function App({ initial }: { initial: Init }) {
  const [data, set] = useState(initial);
  const [locale, switchTo] = useState(preferredLocale);
  const [tab, go] = useState(
    reloading && history.state.tab === "subtitle" ? "subtitle" : "tts",
  );
  function navigate(next: string) {
    history.replaceState({ ...history.state, tab: next }, "");
    go(next);
  }
  const [selected, select] = useState(() => {
    const id = localStorage.getItem("ev.voice");
    return data.voices.find((v) => v.id === id)?.id || data.voices[0]?.id || "";
  });
  const [busy, working] = useState("");
  const [message, notice] = useState("");
  const [closed, exit] = useState(false);
  const player = usePlayer();
  const progress = useProgress(busy);
  useEffect(() => {
    localStorage.setItem("ev.voice", selected);
  }, [selected]);
  useEffect(() => {
    document.documentElement.lang = locale;
    localStorage.setItem("ev.locale", locale);
  }, [locale]);
  useEffect(() => {
    const id = setTimeout(() => notice(""), 6500);
    return () => clearTimeout(id);
  }, [message]);
  const strings = data.translations[locale] || data.translations["zh-Hans"];
  const t: Translate = (key, args = {}) =>
    (strings[key] || data.translations["zh-Hans"][key] || key)
      .replaceAll("**", "")
      .replace(/\{(\w+)\}/g, (_, k) => String(args[k]));
  const label = (name: string) =>
    Object.hasOwn(data.labels, name) ? t(data.labels[name]) : name;
  function refresh(lib: Library) {
    set({ ...data, ...lib });
    select(
      lib.selected ||
        (lib.voices.some((v) => v.id === selected)
          ? selected
          : lib.voices[0]?.id || ""),
    );
  }
  async function run(task: () => Promise<void>, kind = "update") {
    if (busy) return;
    working(kind);
    notice("");
    try {
      await task();
    } catch (e) {
      notice(
        t(
          e instanceof Error && Object.hasOwn(strings, e.message)
            ? e.message
            : "err.connection",
        ),
      );
    } finally {
      working("");
    }
  }
  if (closed) return <article>{t("app.exit_done")}</article>;
  return (
    <Context.Provider
      value={{
        data,
        t,
        label,
        selected,
        select,
        busy,
        run,
        notice,
        progress,
        ...player,
      }}
    >
      <ConfigProvider
        button={{ autoInsertSpace: false }}
        theme={{
          token: {
            colorPrimary: "#08775d",
            colorText: "#193932",
            colorTextSecondary: "#526e66",
            colorBorder: "#ceded8",
            colorBgLayout: "#f3f7f6",
            colorTextPlaceholder: "#758b83",
            controlHeight: 36,
            borderRadius: 9,
            fontFamily: '"Segoe UI","Microsoft YaHei UI",sans-serif',
          },
          components: {
            Button: { defaultShadow: "none", primaryShadow: "none" },
            Segmented: { trackBg: "#edf3f1", itemSelectedColor: "#08664f" },
          },
        }}
      >
        <header>
          <div className="brand">
            <img src={logo} alt="" />
            EasyVoice{" "}
            <small>
              {t(data.gpu ? "banner.gpu_short" : "banner.cpu_short")}
            </small>
          </div>
          <nav>
            {["tts", "subtitle", "voices"].map((k) => (
              <Button
                key={k}
                type="text"
                icon={
                  k === "tts" ? (
                    <AudioLines />
                  ) : k === "subtitle" ? (
                    <Captions />
                  ) : (
                    <LibraryIcon />
                  )
                }
                aria-current={tab === k}
                onClick={() => {
                  player.listen();
                  navigate(k);
                }}
              >
                {t("tab." + k)}
              </Button>
            ))}
          </nav>
          <div className="row locale">
            <Segmented
              value={locale}
              options={Object.entries(locales).map(([value, label]) => ({
                value,
                label,
              }))}
              onChange={(k) => {
                switchTo(k);
                history.replaceState(history.state, "", location.pathname);
              }}
            />
            <Button
              disabled={!!busy}
              onClick={() =>
                run(async () => {
                  await service.exit();
                  exit(true);
                })
              }
            >
              <Power />
              {t("app.exit")}
            </Button>
          </div>
        </header>
        {message && (
          <div role="status" onClick={() => notice("")}>
            {message}
          </div>
        )}
        <ConfigProvider componentDisabled={!!busy}>
          <fieldset hidden={tab !== "tts"} disabled={!!busy}>
            <Reader
              locale={locale}
              refresh={refresh}
              manage={() => navigate("voices")}
            />
          </fieldset>
          <div hidden={tab !== "subtitle"}>
            <Subtitles />
          </div>
          <fieldset hidden={tab !== "voices"} disabled={!!busy}>
            <Voices refresh={refresh} active={tab === "voices"} />
          </fieldset>
        </ConfigProvider>
        <footer>
          <a
            href="https://github.com/rockbenben/easyvoice"
            target="_blank"
            rel="noreferrer"
          >
            EasyVoice · GitHub
          </a>
          {t("footer.more")}
          {[
            "tools.newzone.top",
            "prompt.newzone.top",
            "talk.newzone.top",
            "www.aishort.top",
          ].map((host, i) => (
            <a
              key={host}
              href={"https://" + host}
              target="_blank"
              rel="noreferrer"
            >
              {
                (locale === "en"
                  ? [
                      "AI Toolbox",
                      "AI Image Prompts",
                      "AI Thinkers’ Roundtable",
                      "AI Short",
                    ]
                  : locale === "zh-Hant"
                    ? [
                        "AI 工具箱",
                        "AI 繪圖提示詞",
                        "AI 思想家圓桌",
                        "AI Short",
                      ]
                    : [
                        "AI 工具箱",
                        "AI 绘图提示词",
                        "AI 思想家圆桌",
                        "AI Short",
                      ])[i]
              }
            </a>
          ))}
        </footer>
      </ConfigProvider>
    </Context.Provider>
  );
}
document.querySelector<HTMLLinkElement>('link[rel="icon"]')!.href = favicon;
const root = createRoot(document.getElementById("root")!);
service
  .init()
  .then((data) => root.render(<App initial={data} />))
  .catch(() =>
    root.render(
      <article>
        EasyVoice · 连接失败，请检查启动窗口 / Check the console and reload.
      </article>,
    ),
  );
