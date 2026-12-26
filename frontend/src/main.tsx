import { readPreference, savePreference } from "./storage";
import { Button, ConfigProvider, Segmented, theme } from "antd";
import enUS from "antd/locale/en_US";
import zhCN from "antd/locale/zh_CN";
import zhTW from "antd/locale/zh_TW";
import { useCallback, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  AudioLines,
  Captions,
  Library as LibraryIcon,
  Power,
  X,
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

type DocWithAriaNotify = Document & {
  ariaNotify?: (message: string, options?: { priority?: string }) => void;
};

function preferredLocale() {
  const lang =
    new URLSearchParams(location.search).get("__lang") ||
    readPreference("ev.locale") ||
    navigator.language;
  return /^en/i.test(lang)
    ? "en"
    : /^zh-(hant|tw|hk|mo)/i.test(lang)
      ? "zh-Hant"
      : "zh-Hans";
}
function useDarkMode() {
  const [dark, setDark] = useState(
    () =>
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-color-scheme: dark)").matches,
  );
  useEffect(() => {
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const onChange = (e: MediaQueryListEvent) => setDark(e.matches);
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, []);
  return dark;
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
    const id = readPreference("ev.voice");
    return data.voices.find((v) => v.id === id)?.id || data.voices[0]?.id || "";
  });
  const [busy, working] = useState("");
  const [message, setMessage] = useState("");
  const [liveText, setLiveText] = useState("");
  const [toastPaused, setToastPaused] = useState(false);
  const [closed, exit] = useState(false);
  const toastRef = useRef<HTMLDivElement>(null);
  const announceTimer = useRef<number>(0);
  const dark = useDarkMode();
  const player = usePlayer();
  const progress = useProgress(busy);

  const announce = useCallback((text: string) => {
    window.clearTimeout(announceTimer.current);
    if (!text) return;
    const doc = document as DocWithAriaNotify;
    if (typeof doc.ariaNotify === "function") {
      doc.ariaNotify(text);
      return;
    }
    setLiveText("");
    announceTimer.current = window.setTimeout(() => setLiveText(text), 40);
  }, []);

  const notice = useCallback(
    (text: string) => {
      setMessage(text);
      if (text) announce(text);
    },
    [announce],
  );

  useEffect(() => {
    savePreference("ev.voice", selected);
  }, [selected]);
  useEffect(() => {
    document.documentElement.lang = locale;
    savePreference("ev.locale", locale);
  }, [locale]);
  useEffect(() => {
    if (!message || toastPaused) return;
    const id = window.setTimeout(() => setMessage(""), 6500);
    return () => window.clearTimeout(id);
  }, [message, toastPaused]);
  useEffect(() => {
    const el = toastRef.current;
    if (!el || typeof el.showPopover !== "function") return;
    try {
      if (message) {
        if (!el.matches(":popover-open")) el.showPopover();
      } else if (el.matches(":popover-open")) {
        el.hidePopover();
      }
    } catch {}
  }, [message]);

  const strings = data.translations[locale] || data.translations["zh-Hans"];
  const t: Translate = (key, args = {}) =>
    (strings[key] || data.translations["zh-Hans"][key] || key)
      .replaceAll("**", "")
      .replace(/\{(\w+)\}/g, (_, k) => String(args[k]));
  const label = (name: string) =>
    Object.hasOwn(data.labels, name) ? t(data.labels[name]) : name;

  useEffect(() => {
    document.title = `${t("tab." + tab)} · ${t("app.title")}`;
  }, [tab, locale]);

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
  if (closed)
    return (
      <main className="closed-view">
        <article>{t("app.exit_done")}</article>
      </main>
    );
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
        announce,
        progress,
        ...player,
      }}
    >
      <ConfigProvider
        locale={locale === "en" ? enUS : locale === "zh-Hant" ? zhTW : zhCN}
        button={{ autoInsertSpace: false }}
        theme={{
          algorithm: dark ? theme.darkAlgorithm : theme.defaultAlgorithm,
          token: dark
            ? {
                colorPrimary: "#0f8a68",
                colorText: "#e4f0ec",
                colorTextSecondary: "#9ab5ac",
                colorBorder: "#29463e",
                colorBgLayout: "#0d1614",
                colorBgContainer: "#14221f",
                colorBgElevated: "#192b27",
                colorTextPlaceholder: "#708e84",
                controlHeight: 36,
                borderRadius: 9,
                fontFamily: '"Segoe UI","Microsoft YaHei UI",sans-serif',
              }
            : {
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
            Segmented: dark
              ? {
                  trackBg: "#0f1c19",
                  itemSelectedBg: "#1d3831",
                  itemSelectedColor: "#63e0b8",
                }
              : { trackBg: "#edf3f1", itemSelectedColor: "#08664f" },
          },
        }}
      >
        <header>
          <a href="#page-heading" className="skip-link visually-hidden">
            {t("a11y.skip_main")}
          </a>
          <div className="bar">
            <div className="brand">
              <img src={logo} alt="" width={37} height={37} />
              EasyVoice{" "}
              <small>
                {t(data.gpu ? "banner.gpu_short" : "banner.cpu_short")}
              </small>
            </div>
            <nav aria-label={t("a11y.nav")}>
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
                  aria-current={tab === k ? "page" : undefined}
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
          </div>
        </header>
        <div
          className="toast-region"
          role="region"
          aria-label={t("a11y.notifications")}
        >
          <div
            ref={toastRef}
            className="toast"
            popover="manual"
            role="status"
            aria-live="off"
            data-open={message ? "true" : undefined}
            onMouseEnter={() => setToastPaused(true)}
            onMouseLeave={() => setToastPaused(false)}
            onFocus={() => setToastPaused(true)}
            onBlur={(e) => {
              if (!e.currentTarget.contains(e.relatedTarget))
                setToastPaused(false);
            }}
          >
            <span className="toast-text">{message}</span>
            {message && (
              <button
                type="button"
                className="toast-close"
                aria-label={t("a11y.close")}
                onClick={() => setMessage("")}
              >
                <X />
              </button>
            )}
          </div>
          <span
            className="visually-hidden"
            aria-live="polite"
            aria-atomic="true"
          >
            {liveText}
          </span>
        </div>
        <main>
          <h1 id="page-heading" tabIndex={-1} className="visually-hidden">
            {t("app.title")} · {t("tab." + tab)}
          </h1>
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
        </main>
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
// The API translation catalog may itself be unavailable during startup.
const connectionFailure = {
  "zh-Hans": "连接失败，请检查启动窗口并刷新页面。",
  "zh-Hant": "連線失敗，請檢查啟動視窗並重新整理頁面。",
  en: "Connection failed. Check the console and reload.",
};
document.querySelector<HTMLLinkElement>('link[rel="icon"]')!.href = favicon;
const root = createRoot(document.getElementById("root")!);
service
  .init()
  .then((data) => root.render(<App initial={data} />))
  .catch(() =>
    root.render(
      <main className="closed-view" lang={preferredLocale()}>
        <article>
          EasyVoice · {connectionFailure[preferredLocale()]}
        </article>
      </main>,
    ),
  );
