/**
 * Gregorian to Ethiopian Date Converter
 * Based on the Beyene-Kudlek algorithm.
 * Reference: http://www.geez.org/Calendars/
 */

const JD_EPOCH_OFFSET_AMETE_MIHRET = 1723856; // ዓ/ም (Amete Mihret)
const JD_EPOCH_OFFSET_GREGORIAN = 1721426;

// Helper: Modulo that works for negative numbers
function mod(i, j) {
  return i - j * Math.floor(i / j);
}

// Helper: Check if a Gregorian year is a leap year
function isGregorianLeap(year) {
  return (year % 4 === 0 && year % 100 !== 0) || year % 400 === 0;
}

/**
 * Converts a Gregorian date to Julian Day Number (JDN).
 */
function gregorianToJDN(year, month, day) {
  const s = Math.floor(year / 4) - Math.floor((year - 1) / 4) -
            Math.floor(year / 100) + Math.floor((year - 1) / 100) +
            Math.floor(year / 400) - Math.floor((year - 1) / 400);
  const t = Math.floor((14 - month) / 12);
  const n = 31 * t * (month - 1) +
            (1 - t) * (59 + s + 30 * (month - 3) + Math.floor((3 * month - 7) / 5)) +
            day - 1;
  const j = JD_EPOCH_OFFSET_GREGORIAN +
            365 * (year - 1) +
            Math.floor((year - 1) / 4) -
            Math.floor((year - 1) / 100) +
            Math.floor((year - 1) / 400) + n;
  return j;
}

/**
 * Guesses the correct Ethiopian era (Amete Mihret or Amete Alem) from a JDN.
 */
function guessEra(jdn) {
  const JD_AM = JD_EPOCH_OFFSET_AMETE_MIHRET;
  const JD_AA = -285019; // Amete Alem offset
  return jdn >= JD_AM + 365 ? JD_AM : JD_AA;
}

/**
 * Converts a Julian Day Number (JDN) to an Ethiopian date.
 * Returns { year, month, day }.
 */
function jdnToEthiopic(jdn, era = JD_EPOCH_OFFSET_AMETE_MIHRET) {
  const r = mod(jdn - era, 1461);
  const n = mod(r, 365) + 365 * Math.floor(r / 1460);
  const year = 4 * Math.floor((jdn - era) / 1461) +
               Math.floor(r / 365) -
               Math.floor(r / 1460);
  const month = Math.floor(n / 30) + 1;
  const day = mod(n, 30) + 1;
  return { year, month, day };
}

/**
 * Main conversion function: Gregorian → Ethiopian.
 * Accepts (year, month, day) or a Date object.
 * Returns { year, month, day }.
 */
function gregorianToEthiopic(yearOrDate, month, day) {
  let y, m, d;
  if (yearOrDate instanceof Date) {
    y = yearOrDate.getFullYear();
    m = yearOrDate.getMonth() + 1; // JS months are 0-indexed
    d = yearOrDate.getDate();
  } else {
    y = yearOrDate;
    m = month;
    d = day;
  }
  const jdn = gregorianToJDN(y, m, d);
  return jdnToEthiopic(jdn, guessEra(jdn));
}

// Export for Node.js / module systems
if (typeof module !== 'undefined' && module.exports) {
  module.exports = {
    gregorianToEthiopic,
    gregorianToJDN,
    jdnToEthiopic,
    isGregorianLeap,
  };
}