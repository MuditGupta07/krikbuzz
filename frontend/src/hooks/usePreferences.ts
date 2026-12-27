import { useCallback, useEffect, useState } from "react";
import type { LanguageCode, ThemeId } from "../types";

const THEME_KEY = "krikbuzz_theme";
const LANG_KEY = "krikbuzz_lang";
const SFX_KEY = "krikbuzz_sfx";

const THEME_ORDER: ThemeId[] = ["afterdark", "light", "midnight"];

function readTheme(): ThemeId {
  try {
    const val = localStorage.getItem(THEME_KEY);
    if (val === "afterdark" || val === "light" || val === "midnight") return val;
  } catch {
    // ignore
  }
  return "afterdark";
}

function readLang(): LanguageCode {
  try {
    const val = localStorage.getItem(LANG_KEY);
    if (val === "en" || val === "hinglish" || val === "hi") return val;
  } catch {
    // ignore
  }
  return "en";
}

function readSfx(): boolean {
  try {
    return localStorage.getItem(SFX_KEY) === "1";
  } catch {
    return false;
  }
}

export function usePreferences() {
  const [theme, setThemeState] = useState<ThemeId>(readTheme);
  const [language, setLanguageState] = useState<LanguageCode>(readLang);
  const [sfxEnabled, setSfxEnabledState] = useState<boolean>(readSfx);
  // Muted/paused by default to respect browser autoplay policies
  const [commentaryPlaying, setCommentaryPlaying] = useState<boolean>(false);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    const metaTheme = document.querySelector('meta[name="theme-color"]');
    if (metaTheme) {
      metaTheme.setAttribute(
        "content",
        theme === "light" ? "#F8FAFC" : theme === "midnight" ? "#050505" : "#090D0B"
      );
    }
    try {
      localStorage.setItem(THEME_KEY, theme);
    } catch {
      // ignore
    }
  }, [theme]);

  const setTheme = useCallback((next: ThemeId) => {
    setThemeState(next);
  }, []);

  const cycleTheme = useCallback(() => {
    setThemeState((prev) => {
      const idx = THEME_ORDER.indexOf(prev);
      return THEME_ORDER[(idx + 1) % THEME_ORDER.length];
    });
  }, []);

  const setLanguage = useCallback((next: LanguageCode) => {
    setLanguageState(next);
    try {
      localStorage.setItem(LANG_KEY, next);
    } catch {
      // ignore
    }
  }, []);

  const toggleSfx = useCallback(() => {
    setSfxEnabledState((prev) => {
      const next = !prev;
      try {
        localStorage.setItem(SFX_KEY, next ? "1" : "0");
      } catch {
        // ignore
      }
      return next;
    });
  }, []);

  const toggleCommentary = useCallback(() => {
    setCommentaryPlaying((prev) => {
      const next = !prev;
      if (!next && typeof window !== "undefined" && "speechSynthesis" in window) {
        window.speechSynthesis.cancel();
      }
      return next;
    });
  }, []);

  return {
    theme,
    setTheme,
    cycleTheme,
    language,
    setLanguage,
    sfxEnabled,
    toggleSfx,
    commentaryPlaying,
    toggleCommentary,
  };
}
