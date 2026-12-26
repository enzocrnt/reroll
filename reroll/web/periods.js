/* Time periods. A period is { kind, days }: "days" holds the dates that define it. */

import { MONTHS, SHORT_MONTHS } from './common.js';

export const PERIODS = [
    ['day', 'Day'], ['range', 'Range'], ['days', 'Several days'], ['month', 'Month'], ['year', 'Year'],
    ['all', 'All time'], ['anniversary', 'On this day'],
];

const DAY = 24 * 60 * 60 * 1000;
const parse = day => day.split('-').map(Number);
const addDays = (day, count) => new Date(Date.parse(`${day}T00:00Z`) + count * DAY).toISOString().slice(0, 10);

export function today() {
    const now = new Date();
    return new Date(now - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

/** Every day in the period that has photos, oldest first. */
export function daysIn({ kind, days }, calendar) {
    const available = Object.keys(calendar);
    const [first, last] = days;
    const tests = {
        day: day => day === first,
        range: day => day >= first && day <= last,
        days: day => days.includes(day),
        month: day => day.startsWith(first.slice(0, 7)),
        year: day => day.startsWith(first.slice(0, 4)),
        all: () => true,
        anniversary: day => day.slice(5) === first.slice(5) && day.slice(0, 4) < first.slice(0, 4),
    };
    return available.filter(tests[kind]);
}

/** The next or previous period with photos, or null when there isn't one. */
export function step(period, direction, calendar) {
    const available = Object.keys(calendar);
    const next = test => (direction > 0 ? available.find(test) : available.findLast(test));
    const [first, last] = period.days;
    if (period.kind === 'range') {
        const length = Math.round((Date.parse(last) - Date.parse(first)) / DAY) + 1;
        const beyond = next(day => (direction > 0 ? day > last : day < first));
        if (!beyond) return null;
        // Move by whole lengths, straight to the stretch that holds the nearest photos.
        const distance = direction > 0 ? Date.parse(beyond) - Date.parse(first) : Date.parse(last) - Date.parse(beyond);
        const shift = direction * Math.floor(Math.round(distance / DAY) / length) * length;
        return { kind: 'range', days: [addDays(first, shift), addDays(last, shift)] };
    }
    const size = { day: 10, month: 7, year: 4 }[period.kind];
    if (!size) return null;
    const current = first.slice(0, size);
    const found = next(day => (direction > 0 ? day.slice(0, size) > current : day.slice(0, size) < current));
    return found ? startOf(period.kind, found) : null;
}

/** The day, month or year that contains a date. */
export function startOf(kind, day) {
    return { kind, days: [kind === 'month' ? `${day.slice(0, 7)}-01` : kind === 'year' ? `${day.slice(0, 4)}-01-01` : day] };
}

function describe({ kind, days }, months, calendar) {
    const date = day => `${months[parse(day)[1] - 1]} ${parse(day)[2]}`;
    const [first] = days;
    if (kind === 'day') return `${date(first)}, ${parse(first)[0]}`;
    if (kind === 'month') return `${MONTHS[parse(first)[1] - 1]} ${parse(first)[0]}`;
    if (kind === 'year') return first.slice(0, 4);
    if (kind === 'anniversary') return `On this day, ${date(first)}`;
    if (kind === 'all') {
        const years = Object.keys(calendar || {}).map(day => day.slice(0, 4));
        if (!years.length) return '';
        return years[0] === years.at(-1) ? years[0] : `${years[0]}–${years.at(-1)}`;
    }
    if (kind === 'range') return describeRange(days[0], days[1], date);
    return describeDays(days, date);
}

function describeRange(first, last, date) {
    if (first === last) return `${date(first)}, ${first.slice(0, 4)}`;
    if (first.slice(0, 7) === last.slice(0, 7)) return `${date(first)}–${parse(last)[2]}, ${first.slice(0, 4)}`;
    if (first.slice(0, 4) === last.slice(0, 4)) return `${date(first)} – ${date(last)}, ${first.slice(0, 4)}`;
    return `${date(first)}, ${first.slice(0, 4)} – ${date(last)}, ${last.slice(0, 4)}`;
}

/** Up to five separate days are listed. More than that reads better as a range. */
function describeDays(days, date) {
    const sorted = [...days].sort();
    const [first, last] = [sorted[0], sorted.at(-1)];
    const together = sorted.every((day, index) => !index || addDays(sorted[index - 1], 1) === day);
    if (sorted.length > 5 || together) return describeRange(first, last, date);
    const sameYear = first.slice(0, 4) === last.slice(0, 4);
    const parts = sorted.map((day, index) => {
        const sameMonth = index && sorted[index - 1].slice(0, 7) === day.slice(0, 7);
        return (sameMonth ? String(parse(day)[2]) : date(day)) + (sameYear ? '' : `, ${day.slice(0, 4)}`);
    });
    const list = sameYear ? `${parts.slice(0, -1).join(', ')} and ${parts.at(-1)}` : parts.join(' · ');
    return sameYear ? `${list}, ${first.slice(0, 4)}` : list;
}

/** The name shown on screen, such as "November 13, 2026". */
export const label = (period, calendar) =>
    (period.kind === 'all' ? 'All time' : describe(period, MONTHS, calendar));

/** The first caption of a new batch, such as "Nov. 13, 2026". */
export const caption = (period, calendar) => describe(period, SHORT_MONTHS, calendar);

/** The name of a batch. Batches from older versions only have a day. */
export const batchName = batch =>
    label(batch.period || { kind: 'day', days: [batch.day] });
