import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { Power } from "lucide-react";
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
      <header>
        <div className="brand">
          <img src={logo} />
          EasyVoice{" "}
          <small>{t(data.gpu ? "banner.gpu_short" : "banner.cpu_short")}</small>
        </div>
        <nav>
          {["tts", "subtitle", "voices"].map((k) => (
            <button
              key={k}
              aria-current={tab === k}
              onClick={() => {
                player.listen();
                history.replaceState({ ...history.state, tab: k }, "");
                go(k);
              }}
            >
              {t("tab." + k)}
            </button>
          ))}
        </nav>
        <div className="row locale">
          {Object.entries(locales).map(([k, v]) => (
            <button
              key={k}
              aria-pressed={locale === k}
              onClick={() => {
                switchTo(k);
                history.replaceState(null, "", location.pathname);
              }}
            >
              {v}
            </button>
          ))}
          <button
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
          </button>
        </div>
      </header>
      {message && (
        <div role="status" onClick={() => notice("")}>
          {message}
        </div>
      )}
      <fieldset hidden={tab !== "tts"} disabled={!!busy}>
        <Reader locale={locale} refresh={refresh} manage={() => go("voices")} />
      </fieldset>
      <div hidden={tab !== "subtitle"}>
        <Subtitles />
      </div>
      <fieldset hidden={tab !== "voices"} disabled={!!busy}>
        <Voices refresh={refresh} active={tab === "voices"} />
      </fieldset>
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
                  ? ["AI 工具箱", "AI 繪圖提示詞", "AI 思想家圓桌", "AI Short"]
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
