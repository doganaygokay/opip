import { storage } from "../utils/storage";
import { MESSAGES } from "./messages.tr";
import { TURKISH } from "./tr";

/**
 * The English text is the key, so English needs no dictionary and the code stays readable.
 * The language is fixed while a page is open; choosing another one loads the page again.
 */
export const LANGUAGES = { en: "English", tr: "Türkçe" } as const;
export type Language = keyof typeof LANGUAGES;
type Params = Record<string, string | number>;

const KEY = "opip.language";

function initialLanguage(): Language {
  const stored = storage.get(KEY);
  if (stored === "en" || stored === "tr") return stored;
  return navigator.language.toLowerCase().startsWith("tr") ? "tr" : "en";
}

export const language: Language = initialLanguage();

/** For Intl: numbers and dates follow the language. */
export const locale = language === "tr" ? "tr-TR" : "en-GB";

export function setLanguage(next: Language) {
  if (next === language) return;
  storage.set(KEY, next);
  window.location.reload();
}

const fill = (text: string, params: Params) =>
  text.replace(/\{(\w+)\}/g, (whole, name: string) => String(params[name] ?? whole));

/** Text of the interface. Use a literal as the key: a test looks for its translation. */
export function t(english: string, params: Params = {}): string {
  return fill(language === "tr" ? (TURKISH[english] ?? english) : english, params);
}

const whole = new Intl.NumberFormat(locale, { maximumFractionDigits: 0 });

const decimal = new Intl.NumberFormat(locale);

/** Like t(), with another English text for exactly one. {count} is filled in. */
export function plural(count: number, one: string, many: string, params: Params = {}): string {
  return t(count === 1 ? one : many, { count: whole.format(count), ...params });
}

/** The backend answers in English. Its messages are recognised by their text, with gaps for values. */
export function matcher(templates: Record<string, string>) {
  const patterns = Object.entries(templates).map(([english, translated]) => ({
    expression: new RegExp(
      `^${english
        .split("{}")
        .map((part) => part.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"))
        .join("(.*?)")}$`,
      "s",
    ),
    translated,
  }));
  const translate = (message: string): string | undefined => {
    for (const { expression, translated } of patterns) {
      const found = expression.exec(message);
      if (!found) continue;
      // {1} is the first gap. A gap can hold a message of its own. {1:number} follows the language.
      return translated.replace(/\{(\d)(:number)?\}/g, (_, index: string, number?: string) => {
        const value = found[Number(index)] ?? "";
        if (number) return decimal.format(Number(value.replaceAll(",", "")));
        return translate(value) ?? value;
      });
    }
    return undefined;
  };
  return translate;
}

const translateMessage = matcher(MESSAGES);

/** A message of the backend. Text without a translation is shown as it came. */
export const tm = (message: string): string =>
  language === "tr" ? (translateMessage(message) ?? message) : message;

document.documentElement.lang = language;
