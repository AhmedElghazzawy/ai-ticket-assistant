// Numbers written as each language writes them: "%42" and "1,6" in Turkish, "42%" and "1.6" in English.
import type { Language } from "./types";

const LOCALES: Record<Language, string> = { tr: "tr-TR", en: "en-GB" };

/** A ratio (0.42) as a whole percentage. */
export function percent(ratio: number, language: Language): string {
  const options: Intl.NumberFormatOptions = { style: "percent", maximumFractionDigits: 0 };
  return new Intl.NumberFormat(LOCALES[language], options).format(ratio);
}

/** A number with exactly `digits` decimals. */
export function decimal(value: number, language: Language, digits: number): string {
  const options = { minimumFractionDigits: digits, maximumFractionDigits: digits };
  return new Intl.NumberFormat(LOCALES[language], options).format(value);
}
