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

/** Like `decimal`, but never rounded up: a score just under a limit must not look equal to it. */
export function decimalDown(value: number, language: Language, digits: number): string {
  const scale = 10 ** digits;
  return decimal(Math.floor(value * scale + 1e-6) / scale, language, digits); // 1e-6: 0.57 * 100 is 56.999...
}
