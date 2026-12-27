import { useCallback, useEffect, useRef, useState } from "react";
import type { LanguageCode } from "../types";

interface SpeechRecognitionResultAlternative {
  transcript: string;
  confidence: number;
}

interface SpeechRecognitionResultLike {
  0: SpeechRecognitionResultAlternative;
  isFinal: boolean;
  length: number;
}

interface SpeechRecognitionEventLike {
  results: ArrayLike<SpeechRecognitionResultLike>;
}

interface SpeechRecognitionErrorEventLike {
  error: string;
}

interface SpeechRecognitionLike {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event: SpeechRecognitionErrorEventLike) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
}

type SpeechRecognitionCtor = new () => SpeechRecognitionLike;

function getSpeechRecognitionCtor(): SpeechRecognitionCtor | null {
  if (typeof window === "undefined") return null;
  const win = window as unknown as {
    SpeechRecognition?: SpeechRecognitionCtor;
    webkitSpeechRecognition?: SpeechRecognitionCtor;
  };
  return win.SpeechRecognition ?? win.webkitSpeechRecognition ?? null;
}

function bcp47ForLanguage(language: LanguageCode): string {
  return language === "hi" ? "hi-IN" : "en-IN";
}

export function useVoiceAsk(language: LanguageCode = "en") {
  const ctor = getSpeechRecognitionCtor();
  const isSupported = ctor !== null;
  const ttsSupported =
    typeof window !== "undefined" && "speechSynthesis" in window;

  const [isListening, setIsListening] = useState(false);
  const [voiceError, setVoiceError] = useState<string | null>(null);
  const [readAloud, setReadAloud] = useState(false);
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);

  useEffect(() => {
    return () => {
      recognitionRef.current?.abort();
      if (ttsSupported) {
        window.speechSynthesis.cancel();
      }
    };
  }, [ttsSupported]);

  const stopListening = useCallback(() => {
    recognitionRef.current?.stop();
    setIsListening(false);
  }, []);

  const startListening = useCallback(
    (onTranscript: (text: string) => void) => {
      const Ctor = getSpeechRecognitionCtor();
      if (!Ctor) {
        setVoiceError("Voice input is not supported in this browser.");
        return;
      }

      setVoiceError(null);
      if (recognitionRef.current) {
        recognitionRef.current.abort();
      }

      const recognition = new Ctor();
      recognition.lang = bcp47ForLanguage(language);
      recognition.continuous = false;
      recognition.interimResults = false;

      recognition.onresult = (event) => {
        const parts: string[] = [];
        for (let i = 0; i < event.results.length; i += 1) {
          parts.push(event.results[i][0].transcript);
        }
        const transcript = parts.join(" ").trim();
        if (transcript) {
          onTranscript(transcript);
        }
      };

      recognition.onerror = (event) => {
        if (event.error !== "aborted") {
          setVoiceError(
            event.error === "not-allowed"
              ? "Microphone permission denied."
              : `Voice capture failed (${event.error}).`
          );
        }
        setIsListening(false);
      };

      recognition.onend = () => {
        setIsListening(false);
      };

      recognitionRef.current = recognition;
      try {
        recognition.start();
        setIsListening(true);
      } catch {
        setVoiceError("Could not start microphone.");
        setIsListening(false);
      }
    },
    [language]
  );

  const speak = useCallback(
    (text: string) => {
      if (!ttsSupported || !readAloud || !text) return;
      try {
        window.speechSynthesis.cancel();
        const utterance = new SpeechSynthesisUtterance(text);
        utterance.lang = bcp47ForLanguage(language);
        utterance.rate = 1.05;
        window.speechSynthesis.speak(utterance);
      } catch {
        // ignore synthesis errors
      }
    },
    [ttsSupported, readAloud, language]
  );

  return {
    isSupported,
    isListening,
    voiceError,
    startListening,
    stopListening,
    ttsSupported,
    readAloud,
    setReadAloud,
    speak,
  };
}
